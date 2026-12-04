import base64, copy, datetime, hashlib, hmac, ipaddress, json, os, pathlib, secrets, socket, ssl, struct, sys, threading, time, uuid, queue
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
import integrations as I
import integration_registry as IR
import profile_packs as PP
import local_bridge as LB
import telemetry as TM
import studio_model as M
import dynamic_widgets as DW
import control_engine as CE
import workspace_model as WM
import control_services as C
import dashboard_metrics as DM
import desk_display as DD
import advanced_display as AD
import phone_health as PH
import productivity as PR
import intelligent_rules as RULES
import fleet_core as FC
import workflow_engine as W
import smart_connection as SC
import select
import re, math
from websockets.protocol import Protocol,Side,State
from websockets.frames import Opcode
from pc_server import DEFAULT
ROOT=pathlib.Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else pathlib.Path(__file__).resolve().parent
if ROOT.name.lower()=='dist':ROOT=ROOT.parent
CONFIG=ROOT/'deck.json'; DEVICES=ROOT/'devices.json'; CERT=ROOT/'server.crt'; KEY=ROOT/'server.key'
PORT=8765; DISC=8767; LOCK=threading.RLock(); ACTION=threading.Lock(); LOG=queue.Queue(maxsize=512)
PAIR={'code':'','until':0,'tries':0}
def log_event(message):
    try:LOG.put_nowait(str(message)[:240])
    except queue.Full:pass
def strict_body(raw):
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError('Duplicate JSON key')
            result[k]=v
        return result
    def reject_constant(value):raise ValueError('Non-finite number')
    def parse_float(value):
        result=float(value)
        if not math.isfinite(result):raise ValueError('Non-finite number')
        return result
    try:result=json.loads(raw,object_pairs_hook=pairs,parse_constant=reject_constant,parse_float=parse_float)
    except RecursionError as e:raise ValueError('JSON nesting too deep') from e
    pending=[(result,0)]
    while pending:
        obj,depth=pending.pop()
        if depth>32:raise ValueError('JSON nesting too deep')
        if isinstance(obj,dict):pending.extend((v,depth+1) for v in obj.values())
        elif isinstance(obj,list):pending.extend((v,depth+1) for v in obj)
    return result
def atomic(path,obj):
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)
def cert():
    if not CERT.exists() or not KEY.exists():
        if DEVICES.exists() and get_devices():raise RuntimeError('Paired identity missing: restore certificate/key from backup')
        k=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'TACTEVIO Local')])
        now=datetime.datetime.now(datetime.timezone.utc)
        c=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=3650)).sign(k,hashes.SHA256())
        KEY.write_bytes(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()));CERT.write_bytes(c.public_bytes(serialization.Encoding.PEM))
    return x509.load_pem_x509_certificate(CERT.read_bytes()).fingerprint(hashes.SHA256()).hex()
def ips():
    return sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET) if x[4][0]!='127.0.0.1'})
def get_devices():
    return json.loads(DEVICES.read_text('utf-8')) if DEVICES.exists() else {}
def enable_pair(approval=False):
    with LOCK:PAIR.update(code=secrets.token_hex(16),until=time.time()+300,tries=0,approval=approval)
    return PAIR['code']
def consume_pair(code,approval):
    with LOCK:
        if time.time()>PAIR['until'] or PAIR['tries']>=10 or PAIR.get('approval',False)!=approval:raise PermissionError('Pairing closed')
        PAIR['tries']+=1
        if not isinstance(code,str) or not hmac.compare_digest(code,PAIR['code']):raise PermissionError('Invalid pairing code')
        PAIR.update(code='',until=0)
def issue_device(name,perms=None):
    with LOCK:
        devices=get_devices()
        if len(devices)>=100:raise ValueError('Device limit')
        token=secrets.token_hex(32);record={'name':str(name)[:80],'created':time.time()}
        if perms is not None:record.update(permissions=list(perms),permissions_v24=True,protocol_v24=True)
        devices[hashlib.sha256(token.encode()).hexdigest()]=record;atomic(DEVICES,devices);return token
def pair(code,name):
    consume_pair(code,False);return issue_device(name)
def auth(token):
    if len(token)!=64:return False
    with LOCK:return hashlib.sha256(token.encode()).hexdigest() in get_devices()
def permissions(token):
    with LOCK:
        d=get_devices().get(hashlib.sha256(token.encode()).hexdigest(),{})
        p=list(d.get('permissions',['deck','control','input','audio']))
        if set(p)>=set(['deck','control','input','audio']) and 'advanced' not in p and not d.get('permissions_v24'):p.append('advanced')
        return p
def app_permissions(token):
    with LOCK:
        record=get_devices().get(hashlib.sha256(token.encode()).hexdigest())
    if record is None:return {'view':set(),'control':set()}
    acl=record.get('integration_acl')
    if acl is None:return {'view':set(PP.APPS),'control':set(PP.APPS)}
    if not isinstance(acl,dict):return {'view':set(),'control':set()}
    def allowed(key):
        val=acl.get(key,[])
        return {x for x in val if isinstance(x,str) and x in PP.APPS} if isinstance(val,list) else set()
    return {'view':allowed('view'),'control':allowed('control')}
def integration_snapshot(token,include_apps=False):
    view=app_permissions(token)['view']
    result={'obs':IR.OBS.snapshot() if 'obs' in view else {'status':'denied'},
            'bridges':{k:v if k in view else {'status':'denied'} for k,v in LB.HUB.snapshot().items()},
            'telemetry':TM.snapshot() if 'ets2' in view else {'status':'denied'},
            'allowed_control':sorted(app_permissions(token)['control']&view) if 'control' in permissions(token) else []}
    if include_apps:result['apps']=[a for a in IR.app_states() if a['id'] in view]
    return result
def scoped_apps(steps):
    result=set()
    for s in steps:
        t=s.get('type')
        if t=='app_hotkey':result.add(s.get('app_id'))
        elif t in ('obs','obs_native'):result.add('obs')
        elif t=='if':result|=scoped_apps(s.get('then',[]))|scoped_apps(s.get('else',[]))
        elif t=='loop':result|=scoped_apps(s.get('body',[]))
    return result
def load():
    with LOCK:
        if not CONFIG.exists():atomic(CONFIG,DEFAULT)
        return json.loads(CONFIG.read_text('utf-8-sig'))
def validate(pages):
    if not isinstance(pages,list) or not 1<=len(pages)<=30:raise ValueError('1?30 workspaces required')
    candidate=WM.upgrade(copy.deepcopy(pages))
    ids=set();page_ids=set();names=set();image_bytes=0
    for workspace in candidate:
        if not isinstance(workspace.get('name'),str) or not 1<=len(workspace['name'].strip())<=48 or workspace['name'].casefold() in names:raise ValueError('Unique workspace names required')
        names.add(workspace['name'].casefold())
        if 'pack_app' in workspace and (not isinstance(workspace['pack_app'],str) or workspace['pack_app'] not in PP.APPS):raise ValueError('Invalid pack application')
        WM.validate(workspace,page_ids,ids)
        for page in WM.all_pages(workspace):
            for b in page['buttons']:
                if b.get('kind','button') not in ('button','slider','knob','folder','monitor','audio','integration','dynamic','touchpad'):raise ValueError('Invalid widget')
                CE.validate_button(b)
                if b.get('kind')=='integration' and (b.get('target') not in {'obs','ets2',*LB.SCHEMAS} or b.get('steps')):raise ValueError('Invalid integration dashboard tile')
                if b.get('kind')=='dynamic':
                    if b.get('steps'):raise ValueError('Dynamic widgets are display-only; use a button for actions')
                    DW.validate(b.get('widget',{}))
                elif 'widget' in b:raise ValueError('Widget configuration requires kind=dynamic')
                image_bytes+=len(b.get('image',''))
                if len(b.get('image',''))>120000 or image_bytes>9000000:raise ValueError('Icon data too large')
                W.validate(b.get('steps',[]))
    return pages
def save(pages):
    normalized=WM.upgrade(copy.deepcopy(pages))
    validate(normalized)
    global _DECK_CACHE
    with LOCK:atomic(CONFIG,normalized);_DECK_CACHE=None
def public_page(page):
    M.normalize(page)
    fields=('id','name','parent_folder_id','rows','cols','theme')
    return {**{k:page[k] for k in fields if k in page},
            'buttons':[{k:b[k] for k in ('id','label','icon','color','kind','image','target','target_page_id','metric','hold','double','x','y','w','h','widget','dial','touch') if k in b} for b in page['buttons']]}
_DECK_CACHE=None
def public_layout():
    global _DECK_CACHE
    # Cache only validated public data; atomic replace or external edit invalidates.
    with LOCK:
        if not CONFIG.exists():atomic(CONFIG,DEFAULT)
        st=CONFIG.stat();key=(str(CONFIG),st.st_mtime_ns,st.st_size,st.st_ino,st.st_ctime_ns)
        if _DECK_CACHE is not None and _DECK_CACHE[0]==key:return _DECK_CACHE[1],_DECK_CACHE[2]
        pages=WM.upgrade(load());validate(pages)
        public=[]
        for workspace in pages:
            item=public_page(workspace)
            item.update({k:workspace[k] for k in ('app','pack_app') if k in workspace})
            item['subpages']=[public_page(p) for p in workspace['subpages']]
            public.append(item)
        revision=hashlib.sha256(json.dumps(public,sort_keys=True).encode()).hexdigest()
        _DECK_CACHE=(key,public,revision)
        return public,revision
def public_deck():
    pages,revision=public_layout();active=I.foreground()
    selected=next((p['name'] for p in pages if active and (p.get('app','').lower()==active or active in PP.APPS.get(p.get('pack_app'),('',(),'',None))[1])),'')
    return {'name':socket.gethostname(),'pages':copy.deepcopy(pages),'active':selected,'revision':revision}
def find_button(id,routed=False):
    for workspace in WM.upgrade(load()):
        for page in WM.all_pages(workspace):
            b=next((b for b in page['buttons'] if b['id']==id),None)
            if b:return IR.bind_workspace_hotkeys(b,workspace) if routed else b
    return None
def snapshot():
    d=public_deck();d['monitor']=C.telemetry();return d
def frame(obj):
    raw=json.dumps(obj,ensure_ascii=False).encode()
    n=len(raw)
    return b'\x81'+(bytes([n]) if n<126 else b'\x7e'+struct.pack('!H',n) if n<65536 else b'\x7f'+struct.pack('!Q',n))+raw
class BoundedServer(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,*args,**kwargs):
        self.slots=threading.BoundedSemaphore(48);super().__init__(*args,**kwargs)
    def process_request(self,request,address):
        if not SC.lan_allowed(address[0]) or not self.slots.acquire(False):
            self.shutdown_request(request);return
        try:super().process_request(request,address)
        except Exception:self.slots.release();raise
    def process_request_thread(self,request,address):
        wrapped=None
        try:
            request.settimeout(5);wrapped=self.tls.wrap_socket(request,server_side=True)
            super().process_request_thread(wrapped,address)
        except (OSError,ssl.SSLError):pass
        finally:
            if wrapped is None:request.close()
            self.slots.release()
class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def setup(self):super().setup();self.connection.settimeout(8)
    def log_message(self,*a):pass
    def reply(self,n,data):
        if getattr(self,'rid',None):data=dict(data,request_id=self.rid)
        raw=json.dumps(data,ensure_ascii=False).encode();self.send_response(n);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Connection','close');self.end_headers();self.wfile.write(raw);self.close_connection=True
    def allowed(self):
        return SC.lan_allowed(self.client_address[0])
    def token(self):
        vals=self.headers.get_all('Authorization',[])
        return vals[0][7:] if len(vals)==1 and re.fullmatch(r'Bearer [0-9a-f]{64}',vals[0]) else ''
    def authorize_command(self,d,perm,effects=()):
        if not auth(self.token()):self.reply(401,{'error':'Pair again'});return False
        allowed=set(permissions(self.token()))
        if perm not in allowed or not set(effects)<=allowed:self.reply(403,{'error':'Device permission denied'});return False
        with LOCK:
            record=get_devices().get(hashlib.sha256(self.token().encode()).hexdigest(),{})
        if record.get('protocol_v24') and not d.get('session_id'):self.reply(409,{'error':'V2.4 session required'});return False
        err=self.server.gate.command(self.token(),d)
        if err:self.reply(409,{'error':err});return False
        return True
    def integration_authorized(self,d,app):
        token=self.token()
        acl=app_permissions(token)
        return auth(token) and app in acl['view'] and app in acl['control'] and {'advanced','control','deck'}<=set(permissions(token)) and self.server.gate.active(d.get('session_id',''),token) and d.get('expires_at',0)>=int(time.time()*1000)
    def do_POST(self):
        try:
            if not self.allowed():return self.reply(403,{'error':'LAN only'})
            lengths=self.headers.get_all('Content-Length',[])
            if self.headers.get('Transfer-Encoding') is not None or len(lengths)!=1 or not re.fullmatch(r'[0-9]{1,5}',lengths[0]):return self.reply(400,{'error':'Invalid framing'})
            size=int(lengths[0])
            if not 1<=size<=16000:return self.reply(400,{'error':'Invalid size'})
            raw=self.rfile.read(size)
            if len(raw)!=size:return self.reply(400,{'error':'Incomplete body'})
            d=strict_body(raw)
            if not isinstance(d,dict):return self.reply(400,{'error':'Invalid request'})
            gate=self.server.gate;self.rid=d.get('request_id') if isinstance(d.get('request_id'),str) and len(d['request_id'])==32 else None
            if not gate.rate(('ip',self.client_address[0]),600):return self.reply(429,{'error':'Rate limited'})
            if self.path in ('/pair','/pair/request','/pair/status'):
                if not gate.rate(('pair',self.client_address[0]),90):return self.reply(429,{'error':'Pair rate limited'})
                if self.path=='/pair/status':
                    ticket=d.get('ticket');return self.reply(200,gate.pair_status(ticket)) if isinstance(ticket,str) and len(ticket)==64 else self.reply(400,{'error':'Invalid ticket'})
                if self.path=='/pair/request':
                    if not gate.rate('pair_global',20,60):return self.reply(429,{'error':'Pair rate limited'})
                    if d.get('server_id')!=gate.id:return self.reply(400,{'error':'Wrong server identity'})
                    consume_pair(d['code'],True);ticket=gate.request_pair(d.get('name','Android'));gate.event('pair_requested');return self.reply(200,{'ticket':ticket})
                if not gate.rate('pair_global',20,60):return self.reply(429,{'error':'Pair rate limited'})
                return self.reply(200,{'token':pair(d['code'],d.get('name','Android'))})
            if not auth(self.token()):return self.reply(401,{'error':'Pair again'})
            perm={'/deck':'deck','/ping':'deck','/audio':'audio','/volume':'audio','/mute':'audio','/action':'control','/pointer':'input','/text':'input','/key':'input','/integration/state':'advanced','/integration/action':'control'}.get(self.path)
            if perm and perm not in permissions(self.token()):return self.reply(403,{'error':'Device permission denied'})
            if not gate.rate(('device',hashlib.sha256(self.token().encode()).hexdigest()),400):return self.reply(429,{'error':'Rate limited'})
            if self.path=='/intelligent/state':
                token=self.token();sid=d.get('session_id');scopes=set(permissions(token))
                if not isinstance(sid,str) or not gate.active(sid,token) or 'deck' not in scopes:return self.reply(403,{'error':'Active deck session required'})
                key=hashlib.sha256(token.encode()).hexdigest()
                if not gate.rate(('intelligent',key),40,60):return self.reply(429,{'error':'Rate limited'})
                cfg=AD.public(AD.load(ROOT),key,True,True)
                names={p['name'] for p in cfg['pages']}
                workspaces={p['name'] for p in public_layout()[0]}
                return self.reply(200,self.server.rules.snapshot('advanced' in scopes and 'obs' in app_permissions(token)['view'],names,workspaces))
            if self.path.startswith('/productivity/'):
                token=self.token();key=hashlib.sha256(token.encode()).hexdigest();sid=d.get('session_id')
                if not isinstance(sid,str) or not gate.active(sid,token) or 'deck' not in permissions(token):return self.reply(403,{'error':'Active deck session required'})
                route=self.path
                kind='share' if route.startswith('/productivity/share/') else 'dock'
                if not PR.enabled(key,kind):return self.reply(403,{'error':'Enable feature for this phone in Daily Productivity on PC'})
                if not gate.rate(('productivity',key),40,60):return self.reply(429,{'error':'Productivity rate limited'})
                if kind=='dock' and 'control' not in permissions(token):return self.reply(403,{'error':'Control permission required'})
                def allowed():
                    return auth(token) and gate.active(sid,token) and PR.enabled(key,kind) and {'deck','control' if kind=='dock' else 'deck'}<=set(permissions(token))
                if route=='/productivity/share/receive':return self.reply(200,{'message':PR.peek(key,'to_phone')})
                if route=='/productivity/dock/list':return self.reply(200,{'apps':PR.list_apps(key)})
                if route not in ('/productivity/share/send','/productivity/share/clear','/productivity/dock/action'):return self.reply(404,{'error':'Unknown productivity route'})
                if not self.rid or not self.authorize_command(d,'control' if kind=='dock' else 'deck',{'deck'}):return self.reply(400,{'error':'Command envelope required'}) if not self.rid else None
                def current():return allowed() and d['expires_at']>=int(time.time()*1000)
                if not current():return self.reply(409,{'error':'Session or permission changed'})
                if route=='/productivity/share/send':PR.put(key,'to_pc',d.get('text'));return self.reply(200,{'ok':True})
                if route=='/productivity/share/clear':
                    if not PR.clear(key,'to_phone',d.get('id')):return self.reply(409,{'error':'Message expired or replaced'})
                    return self.reply(200,{'ok':True})
                if not PR.operate(key,d.get('id'),d.get('op'),current):return self.reply(409,{'error':'Window changed, expired, or Windows denied action; refresh'})
                return self.reply(200,{'ok':True,'verified':d.get('op')=='focus'})
            if self.path=='/phone/health':
                token=self.token()
                if 'deck' not in permissions(token) or not isinstance(d.get('session_id'),str) or not gate.active(d['session_id'],token):return self.reply(403,{'error':'Active deck session required'})
                key=hashlib.sha256(token.encode()).hexdigest()
                if not gate.rate(('phone_health',key),10,60):return self.reply(429,{'error':'Health report rate limited'})
                if d.get('disabled') is True:PH.remove(key)
                else:PH.update(key,d)
                return self.reply(200,{'ok':True})
            if self.path=='/desk/media/action':
                if not d.get('session_id'):return self.reply(409,{'error':'Modern session required'})
                if not AD.load(ROOT)['media_enabled']:return self.reply(403,{'error':'Media disabled'})
                if not self.authorize_command(d,'input',{'audio','deck'}):return
                if not AD.media_action(d,d['expires_at']):return self.reply(409,{'error':'Media action rejected or unverified'})
                return self.reply(200,{'ok':True,'label':'Media action'})
            if self.path=='/desk/advanced':
                scopes=set(permissions(self.token()))
                if 'deck' not in scopes:return self.reply(403,{'error':'Deck permission required'})
                cfg=AD.load(ROOT);layout=AD.public(cfg,hashlib.sha256(self.token().encode()).hexdigest(),d.get('display_pro') is True,d.get('productivity') is True)
                has_weather=AD.has_kind(layout,'weather')
                m=AD.media(d.get('source','')) if 'audio' in scopes and cfg['media_enabled'] else {'status':'denied'}
                return self.reply(200,{'layout':layout,'media':m,'weather':AD.weather(cfg['weather']) if has_weather else {'status':'disabled'},'input_allowed':'input' in scopes})
            if self.path=='/desk/display':
                scopes=set(permissions(self.token()))
                if 'deck' not in scopes:return self.reply(403,{'error':'Deck permission required'})
                cfg=DD.load(ROOT)
                return self.reply(200,{'layout':cfg,'media':DD.media() if 'audio' in scopes and cfg['media_enabled'] else {'status':'denied'},'input_allowed':'input' in scopes})
            if self.path=='/fleet/metrics':
                scopes=set(permissions(self.token()))
                if not scopes.intersection({'deck','fleet'}):return self.reply(403,{'error':'Fleet permission denied'})
                m=FC.sanitize(DM.public_snapshot());stamp=m.get('timestamp_ms')
                age=max(0,int(time.time()*1000-stamp)) if stamp else None
                return self.reply(200,{'server_id':gate.id,'observer_only':scopes=={'fleet'},'monitor':m,'sample_age_ms':age})
            if self.path=='/ping':return self.reply(200,{'ok':True,'version':'4.0.2','server_id':gate.id,'server_time':int(time.time()*1000)})
            if self.path=='/integration/state':
                if 'deck' not in permissions(self.token()):return self.reply(403,{'error':'Deck permission required'})
                return self.reply(200,integration_snapshot(self.token(),True))
            if self.path=='/integration/action':
                app=d.get('app_id');op=d.get('op');params=d.get('params',{})
                if app=='obs':IR.validate_obs(op,params)
                else:LB.validate_action(app,op,params)
                acl=app_permissions(self.token())
                if app not in acl['view'] or app not in acl['control']:return self.reply(403,{'error':'Application permission denied'})
                if not d.get('session_id'):return self.reply(409,{'error':'Modern session required'})
                if not self.authorize_command(d,'control',{'advanced','deck'}):return
                if app=='obs':
                    result=IR.OBS.invoke(op,params,lambda:self.integration_authorized(d,app))
                    return self.reply(200,dict(result,ok=True,label='OBS / '+op,verified=False))
                job=LB.HUB.enqueue(app,op,params,lambda:self.integration_authorized(d,app))
                return self.reply(200,{'ok':True,'queued':True,'verified':False,'job_id':job,'label':app+' / '+op})
            if self.path=='/key':
                with ACTION:
                    if not self.authorize_command(d,'input'):return
                    C.hotkey(d['keys'])
                return self.reply(200,{'ok':True})
            if self.path=='/mute':
                with ACTION:
                    if not self.authorize_command(d,'audio'):return
                    C.mute(str(d['target']),d['muted'])
                return self.reply(200,{'ok':True})
            if self.path=='/deck':
                snap=snapshot()
                if 'audio' not in permissions(self.token()):snap['monitor']=dict(snap['monitor']);snap['monitor'].pop('audio',None)
                return self.reply(200,snap)
            if self.path=='/audio':return self.reply(200,{'sessions':I.audio_list()})
            if self.path=='/action':
                b=find_button(d['id'],routed=True)
                if not b:return self.reply(404,{'error':'Unknown button'})
                if b.get('kind')=='integration':return self.reply(400,{'error':'Open live controls with V2.6 Android'})
                if b.get('kind')=='touchpad':return self.reply(400,{'error':'Touchpad widgets use pointer gestures'})
                steps=b.get('steps',[])
                if b.get('kind','button')=='button' and len(steps)==1 and steps[0].get('type')=='obs_native':
                    W.validate(steps)
                    if not d.get('session_id'):return self.reply(409,{'error':'Modern session required'})
                    acl=app_permissions(self.token())
                    if 'obs' not in acl['view'] or 'obs' not in acl['control']:return self.reply(403,{'error':'Application permission denied'})
                    if not self.authorize_command(d,'control',{'advanced','deck'}):return
                    IR.OBS.invoke(steps[0]['op'],check=lambda:self.integration_authorized(d,'obs') and (find_button(d['id']) or {}).get('steps')==steps)
                    return self.reply(200,{'ok':True,'label':b['label'],'verified':False})
                with ACTION:
                    b=find_button(d['id'],routed=True)
                    if not b:return self.reply(404,{'error':'Unknown button'})
                    if not scoped_apps(b.get('steps',[]))<=app_permissions(self.token())['control']:return self.reply(403,{'error':'Application permission denied'})
                    W.validate(b.get('steps',[]))
                    effects=SC.required_effects(b.get('steps',[]))
                    if b.get('kind') in ('slider','knob'):effects.add('audio')
                    if not self.authorize_command(d,'control',effects):return
                    if b.get('kind') in ('slider','knob'):
                        if 'audio' not in permissions(self.token()):return self.reply(403,{'error':'Audio permission denied'})
                        I.volume(b.get('target','master'),max(0,min(100,int(d['value']))))
                    else:
                        token=self.token()
                        def still_allowed(app):
                            acl=app_permissions(token)
                            if not auth(token) or app not in acl['control'] or not {'control','input'}<=set(permissions(token)):return False
                            if d.get('session_id'):
                                return self.server.gate.active(d['session_id'],token) and d.get('expires_at',0)>=int(time.time()*1000)
                            return True
                        with I.action_guard(still_allowed):
                            if any(x['type'] in ('if','loop') for x in b.get('steps',[])):W.execute(b,ROOT)
                            else:I.run_steps(b,ROOT)
                log_event('Action: '+b['label']);return self.reply(200,{'ok':True,'label':b['label'],'verified':not any(x['type'] in ('app_hotkey','hotkey','plugin') for x in b.get('steps',[]))})
            if self.path=='/pointer':
                with ACTION:
                    if not self.authorize_command(d,'input'):return
                    I.pointer(d)
                return self.reply(200,{'ok':True})
            if self.path=='/text':
                with ACTION:
                    if not self.authorize_command(d,'input'):return
                    I.text_input(str(d['text'])[:1000])
                return self.reply(200,{'ok':True})
            if self.path=='/volume':
                with ACTION:
                    if not self.authorize_command(d,'audio'):return
                    I.volume(str(d['target']),max(0,min(100,int(d['value']))))
                return self.reply(200,{'ok':True})
            return self.reply(404,{'error':'Unknown route'})
        except IR.FocusMismatch as e:return self.reply(409,{'error':str(e)[:200]})
        except PermissionError:return self.reply(401,{'error':'Pairing denied'})
        except (ValueError,KeyError,TypeError):return self.reply(400,{'error':'Invalid request or action configuration'})
        except Exception as e:
            log_event('Error: '+type(e).__name__);return self.reply(500,{'error':'Action unavailable on PC'})
    def modern_events(self,gate,sid):
        protocol=Protocol(Side.SERVER,max_size=16384)
        updates=queue.Queue(maxsize=1);stop=threading.Event();token=self.token()
        def permitted():return not stop.is_set() and not self.server.stop_event.is_set() and gate.active(sid,token) and auth(token) and 'deck' in permissions(token)
        def producer():
            revision=''
            while permitted():
                try:
                    d=snapshot()
                    if 'advanced' in permissions(token):d['integration']=integration_snapshot(token)
                    if 'audio' not in permissions(token):d['monitor']=dict(d['monitor']);d['monitor'].pop('audio',None)
                    # Always queue full snapshot; sender removes unchanged pages after successful send.
                    try:updates.get_nowait()
                    except queue.Empty:pass
                    updates.put_nowait(d)
                except Exception:pass
                stop.wait(1)
        threading.Thread(target=producer,daemon=True).start()
        sock=self.connection;sock.settimeout(2);last_ping=0;last_pong=time.monotonic();revision=''
        ping_payload=None
        def flush():
            for data in protocol.data_to_send():
                if data:sock.sendall(data)
        try:
            while permitted() and protocol.state==State.OPEN:
                now=time.monotonic()
                if now-last_pong>15:break
                if now-last_ping>=5:
                    ping_payload=secrets.token_bytes(8);protocol.send_ping(ping_payload);last_ping=now;flush()
                try:
                    d=updates.get_nowait()
                    if d['revision']==revision:d.pop('pages',None)
                    revision=d['revision'];d.update(session_id=sid,server_id=gate.id,server_time=int(time.time()*1000),protocol=24)
                    protocol.send_text(json.dumps(d,ensure_ascii=False).encode());flush()
                except queue.Empty:pass
                if sock.pending() or select.select([sock],[],[],.15)[0]:
                    data=sock.recv(65536)
                    if not data:break
                    protocol.receive_data(data)
                    for event in protocol.events_received():
                        if event.opcode==Opcode.PONG and event.data==ping_payload:last_pong=time.monotonic()
                        if event.opcode in (Opcode.TEXT,Opcode.BINARY,Opcode.CONT):
                            # Commands stay on authenticated HTTPS; no undocumented socket command execution.
                            protocol.send_close(1003,'Use HTTPS commands');break
                    flush()
            if protocol.state==State.OPEN:protocol.send_close(1001,'Session ended');flush()
        except (OSError,ssl.SSLError):pass
        finally:stop.set()
    def do_GET(self):
        if self.path!='/events' or not self.allowed() or not auth(self.token()):return self.reply(401,{'error':'Unauthorized'})
        if 'deck' not in permissions(self.token()):return self.reply(403,{'error':'Permission denied'})
        if self.headers.get('Upgrade','').lower()!='websocket' or self.headers.get('Sec-WebSocket-Version')!='13':return self.reply(400,{'error':'Upgrade required'})
        k=self.headers.get('Sec-WebSocket-Key','')
        try:
            if len(base64.b64decode(k,validate=True))!=16:raise ValueError()
        except Exception:return self.reply(400,{'error':'Bad key'})
        accept=base64.b64encode(hashlib.sha1((k+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        gate=self.server.gate
        try:sid=gate.begin(self.token(),self.client_address[0],lambda:self.connection.shutdown(socket.SHUT_RDWR))
        except RuntimeError:return self.reply(503,{'error':'Session limit'})
        modern=self.headers.get('X-StreamDesk-Protocol')=='24'
        self.send_response(101);self.send_header('Upgrade','websocket');self.send_header('Connection','Upgrade');self.send_header('Sec-WebSocket-Accept',accept);self.end_headers()
        self.close_connection=True
        try:
            if modern:return self.modern_events(gate,sid)
            revision=''
            while not self.server.stop_event.is_set() and auth(self.token()) and 'deck' in permissions(self.token()) and gate.active(sid,self.token()):
                d=snapshot()
                if modern:d.update(session_id=sid,server_id=gate.id,server_time=int(time.time()*1000),protocol=24)
                if 'audio' not in permissions(self.token()):d['monitor']=dict(d['monitor']);d['monitor'].pop('audio',None)
                if d['revision']==revision:d.pop('pages',None)
                revision=d['revision'];self.wfile.write(frame(d));self.wfile.flush()
                self.server.stop_event.wait(2)
        except (OSError,ssl.SSLError):pass
        finally:gate.end(sid)
class Server:
    def __init__(self,port=PORT,discovery=True):
        self.fingerprint=cert();self.gate=SC.Gate(ROOT);self.http=BoundedServer(('127.0.0.1' if port==0 and not discovery else '0.0.0.0',port),Handler);self.http.gate=self.gate;self.http.stop_event=threading.Event()
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2;ctx.load_cert_chain(CERT,KEY);self.http.tls=ctx
        self.port=self.http.server_port;self.discovery=discovery
        try:self.rules=RULES.Engine(RULES.load(ROOT))
        except (OSError,ValueError,KeyError,TypeError):self.rules=RULES.Engine();log_event('Intelligent rules invalid; engine disabled')
        self.http.rules=self.rules
    def start(self):
        threading.Thread(target=RULES.run,args=(self.rules,self.http.stop_event),daemon=True).start()
        threading.Thread(target=self.http.serve_forever,daemon=True).start()
        if self.discovery:
            threading.Thread(target=self.discover,daemon=True).start()
            def mdns():
                try:SC.Discovery(self.gate.id,self.port,self.http.stop_event).run()
                except Exception:log_event('mDNS unavailable; UDP fallback active')
            threading.Thread(target=mdns,daemon=True).start()
    def discover(self):
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('',DISC));s.settimeout(1)
                while not self.http.stop_event.is_set():
                    try:
                        data,addr=s.recvfrom(256)
                        if data==b'STREAMDESK_DISCOVER_V2' and SC.lan_allowed(addr[0]):
                            s.sendto(json.dumps({'name':socket.gethostname(),'port':self.port,'server_id':getattr(getattr(self,'gate',None),'id',''),'version':'4.0.2'}).encode(),addr)
                    except socket.timeout:pass
        except OSError:log_event('Discovery unavailable')
    def stop(self):
        self.rules.arm(False);self.http.stop_event.set()
        for row in self.gate.rows():self.gate.disconnect(row['key'])
        self.http.shutdown();self.http.server_close()
