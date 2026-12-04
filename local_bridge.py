"""Explicitly armed local-only, per-app bridge for developer extensions.
No remote scripts, paths, tokens in state, or automatic execution on connection.
Delivery is at most once; missing ACK remains unknown, never replayed."""
import collections,copy,hmac,json,math,re,secrets,threading,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
PORT=18765
SCHEMAS={
 'vscode':{'format':{},'comment':{},'terminal':{},'palette':{},'save':{},'debug_continue':{},'debug_stop':{},'debug_step_over':{},'debug_step_into':{},'debug_step_out':{},'find':{},'explorer':{},'problems':{}},
 'figma':{'zoom_selection':{},'zoom_fit':{},'zoom':{'value':(10,400)},'opacity':{'value':(0,100)},'align_left':{},'align_right':{},'align_top':{},'align_bottom':{},'align_center':{},'align_middle':{},'width':{'value':(1,10000)},'height':{'value':(1,10000)}},
 'photoshop':{'opacity':{'value':(0,100)},'show_layers':{},'hide_layers':{},'fill_opacity':{'value':(0,100)},'lock_layers':{},'unlock_layers':{}},
 'blender':{'frame_next':{},'frame_prev':{},'frame':{'value':(-1048574,1048574)},'play_pause':{},'frame_first':{},'frame_last':{},'select_all':{},'deselect_all':{},'toggle_edit_mode':{}},
 'illustrator':{'opacity':{'value':(0,100)},'stroke_width':{'value':(0,1000)},'artboard_next':{},'artboard_prev':{}},
 'word':{'bold':{},'italic':{},'font_size':{'value':(1,400)},'align_left':{},'align_center':{},'align_right':{}},
 'excel':{'bold':{},'font_size':{'value':(1,400)},'wrap':{},'sheet_next':{},'sheet_prev':{}},
 'powerpoint':{'slide_next':{},'slide_prev':{},'slide_first':{},'slide_last':{},'black_screen':{}},
 'outlook':{'mail':{},'calendar':{},'people':{},'tasks':{}}
}
FIELDS={'vscode':{'language':str,'errors':int,'warnings':int,'debug':bool,'focused':bool,'trusted':bool},
 'figma':{'selection':int,'zoom':float,'opacity':float,'editor':str},
 'photoshop':{'selection':int,'opacity':float,'document_open':bool},
 'blender':{'selection':int,'frame':int,'start':int,'end':int,'mode':str,'playing':bool},
 'illustrator':{'document_open':bool,'selection':int,'opacity':float,'artboards':int,'artboard':int,'focused':bool},
 'word':{'document_open':bool,'bold':bool,'italic':bool,'font_size':float,'focused':bool},
 'excel':{'document_open':bool,'selection':int,'bold':bool,'font_size':float,'sheet_index':int,'sheet_count':int,'focused':bool},
 'powerpoint':{'document_open':bool,'slide':int,'slides':int,'slideshow':bool,'focused':bool},
 'outlook':{'explorer_open':bool,'focused':bool}}

def validate_action(app,op,params):
    if app not in SCHEMAS or op not in SCHEMAS[app] or not isinstance(params,dict) or set(params)!=set(SCHEMAS[app][op]):raise ValueError('Unknown bridge action or parameters')
    for k,(lo,hi) in SCHEMAS[app][op].items():
        v=params[k]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError('Bridge parameter out of range')
        if app=='blender' and op=='frame' and type(v)!=int:raise ValueError('Frame must be integer')
def sanitize(app,state):
    out={}
    if not isinstance(state,dict):return out
    for k,t in FIELDS[app].items():
        v=state.get(k)
        if t==float and type(v) in (int,float) and math.isfinite(v) and abs(v)<=1e7:out[k]=round(v,2)
        elif t==int and type(v)==int and abs(v)<=1e7:out[k]=v
        elif t==bool and type(v)==bool:out[k]=v
        elif t==str and isinstance(v,str) and re.fullmatch(r'[a-zA-Z0-9_+.# -]{1,48}',v):out[k]=v
    return out
class BridgeHub:
    def __init__(self):
        self.lock=threading.RLock();self.apps={};self.server=None;self.thread=None
    def arm(self,app):
        if app not in SCHEMAS:raise ValueError('Unsupported bridge')
        with self.lock:
            if self.server is None:self._start()
            secret=secrets.token_hex(32);self.apps[app]={'secret':secret,'client':'','last':0,'state':{},'pending':None,'inflight':None,'last_result':None}
            return secret
    def disarm(self,app):
        with self.lock:self.apps.pop(app,None)
    def stop(self):
        with self.lock:
            self.apps.clear();srv=self.server;self.server=None
        if srv:srv.shutdown();srv.server_close()
    def snapshot(self):
        with self.lock:
            return {app:self._public(app) for app in SCHEMAS}
    def _public(self,app):
        a=self.apps.get(app)
        if not a:return {'status':'disabled'}
        now=time.monotonic();ready=bool(a['client']) and now-a['last']<=4
        if a['pending'] and now>a['pending']['expires']:a['pending']=None;a['last_result']={'status':'expired'}
        if a['inflight'] and now>a['inflight']['until']:a['inflight']=None;a['last_result']={'status':'unknown'}
        return {'status':'ready' if ready else 'waiting' if not a['client'] else 'stale','state':copy.deepcopy(a['state']) if ready else {},'last_result':copy.deepcopy(a['last_result']),'busy':bool(a['pending'] or a['inflight'])}
    def enqueue(self,app,op,params,check):
        validate_action(app,op,params)
        with self.lock:
            state=self._public(app);a=self.apps.get(app)
            if not a or state['status']!='ready' or state['busy']:raise RuntimeError('Bridge unavailable or busy')
            if (app=='vscode' and a['state'].get('trusted') is False) or (app in ('vscode','illustrator','word','excel','powerpoint','outlook') and a['state'].get('focused') is False):raise RuntimeError('Application is not trusted or focused')
            job=uuid.uuid4().hex;a['pending']={'id':job,'op':op,'params':copy.deepcopy(params),'expires':time.monotonic()+3,'check':check}
            a['last_result']={'id':job,'status':'queued'}
            return job
    def poll(self,app,secret,data):
        if app not in SCHEMAS or not isinstance(data,dict):raise ValueError('Invalid poll')
        client=data.get('client')
        if not isinstance(client,str) or not re.fullmatch('[a-f0-9]{32}',client):raise ValueError('Invalid client ID')
        with self.lock:
            a=self.apps.get(app)
            if not a or not isinstance(secret,str) or not hmac.compare_digest(secret,a['secret']):raise PermissionError('Bridge auth failed')
            # One instance per arm; reconnect same instance, switch via explicit re-arm.
            if a['client'] and a['client']!=client:raise PermissionError('Bridge already bound')
            self._public(app);a['client']=client;a['last']=time.monotonic();a['state']=sanitize(app,data.get('state'))
            ack=data.get('ack')
            if isinstance(ack,dict) and a['inflight'] and ack.get('id')==a['inflight']['id'] and ack.get('status') in ('ok','failed'):
                a['last_result']={'id':ack['id'],'status':ack['status']};a['inflight']=None
            p=a['pending'];command=None
            if p and not a['inflight']:
                a['pending']=None
                try:allowed=time.monotonic()<=p['expires'] and p['check']() and not ((app=='vscode' and a['state'].get('trusted') is False) or (app in ('vscode','illustrator','word','excel','powerpoint','outlook') and a['state'].get('focused') is False))
                except Exception:allowed=False
                if allowed:
                    command={k:p[k] for k in ('id','op','params')};a['inflight']={'id':p['id'],'until':time.monotonic()+10};a['last_result']={'id':p['id'],'status':'dispatched'}
                else:a['last_result']={'id':p['id'],'status':'cancelled'}
            return {'command':command}
    def _start(self):
        hub=self
        class LocalServer(ThreadingHTTPServer):
            daemon_threads=True
            def __init__(self,*a,**k):self.slots=threading.BoundedSemaphore(8);super().__init__(*a,**k)
            def process_request(self,req,addr):
                if not self.slots.acquire(False):self.shutdown_request(req);return
                try:super().process_request(req,addr)
                except Exception:self.slots.release();raise
            def process_request_thread(self,req,addr):
                try:super().process_request_thread(req,addr)
                finally:self.slots.release()
        class Handler(BaseHTTPRequestHandler):
            def setup(self):super().setup();self.connection.settimeout(2)
            def log_message(self,*args):pass
            def origin_allowed(self):
                origin=self.headers.get('Origin')
                return origin is None or origin in ('null','https://www.figma.com','https://figma.com','http://127.0.0.1:18765','http://localhost:18765')
            def valid_host(self):return self.headers.get('Host','') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
            def respond(self,code,data):
                raw=json.dumps(data,ensure_ascii=True).encode();self.send_response(code);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store')
                origin=self.headers.get('Origin')
                if origin and self.origin_allowed():
                    self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin')
                    self.send_header('Access-Control-Allow-Methods','POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type, Authorization')
                    self.send_header('Access-Control-Allow-Private-Network','true')
                self.end_headers();self.wfile.write(raw)
            def do_OPTIONS(self):
                if not self.valid_host() or not self.origin_allowed():return self.respond(403,{})
                self.respond(200,{})
            def do_POST(self):
                try:
                    if not self.valid_host() or not self.origin_allowed() or self.path!='/poll':return self.respond(403,{})
                    n=int(self.headers.get('Content-Length','0'))
                    if not 1<=n<=8192:return self.respond(400,{})
                    d=json.loads(self.rfile.read(n));app=d.pop('app');secret=self.headers.get('Authorization','').removeprefix('Bearer ')
                    self.respond(200,hub.poll(app,secret,d))
                except PermissionError:self.respond(401,{'error':'Unauthorized'})
                except (ValueError,TypeError,KeyError,AttributeError):self.respond(400,{'error':'Invalid request'})
                except OSError:pass
        self.server=LocalServer(('127.0.0.1',PORT),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
HUB=BridgeHub()
