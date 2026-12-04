"""Smart Connection primitives; no credentials or action payloads in diagnostics."""
import collections, hashlib, ipaddress, json, pathlib, re, secrets, socket, threading, time, uuid
import psutil
from zeroconf import Zeroconf,ServiceInfo,IPVersion
LOCK=threading.RLock()
PRIVATE=[ipaddress.ip_network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','169.254.0.0/16')]
def interfaces():
    out=[]
    for name,rows in psutil.net_if_addrs().items():
        stats=psutil.net_if_stats().get(name)
        if stats and not stats.isup:continue
        for row in rows:
            if row.family!=socket.AF_INET or not row.netmask:continue
            try:
                addr=ipaddress.ip_address(row.address)
                if any(addr in n for n in PRIVATE):out.append((str(addr),ipaddress.ip_network(row.address+'/'+row.netmask,strict=False)))
            except ValueError:pass
    return out
def lan_allowed(address):
    try:
        ip=ipaddress.ip_address(address)
        if ip.is_loopback:return True
        return any(ip in n for n in PRIVATE) and any(ip in n for _,n in interfaces())
    except ValueError:return False
def server_id(root):
    p=pathlib.Path(root)/'server_identity.json'
    with LOCK:
        if p.exists():return str(uuid.UUID(json.loads(p.read_text('utf-8'))['id']))
        value=str(uuid.uuid4());tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps({'id':value}),encoding='utf-8');tmp.replace(p);return value
class Discovery:
    def __init__(self,identity,port,stop):
        self.identity=identity;self.port=port;self.stop=stop
    def run(self):
        z=info=None;last=None
        try:
            while not self.stop.is_set():
                ips=sorted({a for a,_ in interfaces()})
                if ips!=last:
                    if z:
                        try:z.unregister_service(info)
                        finally:z.close()
                        z=info=None
                    if ips:
                        z=Zeroconf(interfaces=ips,ip_version=IPVersion.V4Only)
                        typ='_streamdesk._tcp.local.'
                        info=ServiceInfo(typ,'StreamDesk-'+self.identity[:12]+'.'+typ,addresses=[socket.inet_aton(a) for a in ips],port=self.port,properties={'id':self.identity,'version':'3.1.0','name':socket.gethostname()[:60]},server='streamdesk-'+self.identity[:12]+'.local.')
                        z.register_service(info)
                    last=ips
                self.stop.wait(5)
        finally:
            if z:
                try:z.unregister_service(info)
                finally:z.close()
class Gate:
    """One gate per PC server instance; bounded history, sessions and replay window."""
    def __init__(self,root):
        self.root=pathlib.Path(root);self.id=server_id(root);self.lock=threading.RLock()
        self.sessions={};self.seen=collections.OrderedDict();self.rates={};self.pending={};self.audit=collections.deque(maxlen=400)
        try:
            for row in json.loads((self.root/'connection_history.json').read_text('utf-8'))[-400:]:
                if row.get('event') in ('session_connected','session_disconnected','pair_requested','pair_approved','pair_denied','device_revoked','permissions_changed') and type(row.get('at')) is int:self.audit.append({'at':row['at'],'event':row['event']})
        except (OSError,ValueError,TypeError,AttributeError):pass
    def event(self,event):
        with self.lock:
            self.audit.append({'at':int(time.time()),'event':event})
            # Only event type and timestamp, no IP, token, action, text or device name.
            try:
                p=self.root/'connection_history.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(list(self.audit)),encoding='utf-8');tmp.replace(p)
            except OSError:pass
    def rate(self,key,limit=120,window=10):
        now=time.monotonic()
        with self.lock:
            if len(self.rates)>2048:
                self.rates={k:v for k,v in self.rates.items() if now-v[0]<window}
                if len(self.rates)>2048:return False
            start,n=self.rates.get(key,(now,0))
            if now-start>=window:start,n=now,0
            self.rates[key]=(start,n+1);return n<limit
    def begin(self,token,address,close):
        key=hashlib.sha256(token.encode()).hexdigest()
        with self.lock:
            if len(self.sessions)>=32:raise RuntimeError('Session limit')
            sid=uuid.uuid4().hex;self.sessions[sid]={'key':key,'ip':address,'since':time.time(),'close':close}
        self.event('session_connected');return sid
    def end(self,sid):
        with self.lock:removed=self.sessions.pop(sid,None)
        if removed:self.event('session_disconnected')
    def disconnect(self,key):
        with self.lock:items=[(sid,x['close']) for sid,x in self.sessions.items() if x['key']==key]
        for sid,close in items:
            self.end(sid)
            try:close()
            except OSError:pass
    def active(self,sid,token):
        with self.lock:return self.sessions.get(sid,{}).get('key')==hashlib.sha256(token.encode()).hexdigest()
    def rows(self):
        with self.lock:return [{k:v for k,v in x.items() if k!='close'} for x in self.sessions.values()]
    def command(self,token,data):
        # Legacy requests without envelope remain supported. New clients require an active session.
        if not any(k in data for k in ('request_id','expires_at','session_id')):return None
        rid=data.get('request_id');expiry=data.get('expires_at');sid=data.get('session_id')
        if not isinstance(rid,str) or not re.fullmatch('[0-9a-f]{32}',rid) or type(expiry)!=int or not isinstance(sid,str):return 'Invalid command envelope'
        now=int(time.time()*1000)
        if expiry<now or expiry>now+15000:return 'Command expired'
        with self.lock:
            if not self.active(sid,token):return 'Session inactive'
            key=(hashlib.sha256(token.encode()).hexdigest(),rid)
            while self.seen and next(iter(self.seen.values()))<now-120000:self.seen.popitem(last=False)
            if key in self.seen:return 'Duplicate command'
            if len(self.seen)>=20000:return 'Command capacity reached'
            self.seen[key]=now
        return None
    def request_pair(self,name):
        with self.lock:
            now=time.time()
            self.pending={k:v for k,v in self.pending.items() if v['until']>now}
            if len(self.pending)>=8:raise ValueError('Pair request capacity')
            ticket=secrets.token_hex(32);self.pending[ticket]={'name':str(name)[:80],'until':now+120,'state':'pending'}
            return ticket
    def requests(self):
        with self.lock:return [(k,v['name']) for k,v in self.pending.items() if v['until']>time.time() and v['state']=='pending']
    def decide(self,ticket,token=None):
        with self.lock:
            p=self.pending.get(ticket)
            if not p or p['until']<time.time() or p['state']!='pending':return False
            p.update(state='approved' if token else 'denied',token=token)
        self.event('pair_approved' if token else 'pair_denied');return True
    def pair_status(self,ticket):
        with self.lock:
            p=self.pending.get(ticket)
            if not p or p['until']<time.time():return {'state':'expired'}
            if p['state']=='pending':return {'state':'pending'}
            self.pending.pop(ticket)
            return {'state':p['state'],**({'token':p['token']} if p['state']=='approved' else {})}
def required_effects(steps):
    out=set()
    for s in steps:
        t=s['type']
        if t in ('hotkey','text','app_hotkey'):out.add('input')
        elif t=='plugin' and isinstance(s.get('name'),str) and s['name'].startswith('market_'):out.update(('advanced','input'))
        elif t=='volume':out.add('audio')
        elif t in ('app','url','wol','http','mqtt','obs','plugin','obs_native'):out.add('advanced')
        elif t=='if':out|=required_effects(s.get('then',[]))|required_effects(s.get('else',[]))
        elif t=='loop':out|=required_effects(s.get('body',[]))
    return out
