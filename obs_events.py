"""OBS WebSocket 5 event subscriber. Loopback only; no request writes."""
import base64,hashlib,json,math,threading,time
import websocket
EVENTS=1|2|4|8|16|32|64|128
METER_FLAG=1<<16
DIRTY={'CurrentProgramSceneChanged','CurrentPreviewSceneChanged','SceneListChanged','SceneCreated','SceneRemoved','SceneNameChanged',
 'SceneItemCreated','SceneItemRemoved','SceneItemListReindexed','SceneItemEnableStateChanged','InputCreated','InputRemoved','InputNameChanged','InputMuteStateChanged','InputVolumeChanged',
 'SourceFilterCreated','SourceFilterRemoved','SourceFilterNameChanged','SourceFilterListReindexed','SourceFilterEnableStateChanged','StudioModeStateChanged','StreamStateChanged','RecordStateChanged','ReplayBufferStateChanged','CurrentSceneCollectionChanged','CurrentSceneTransitionChanged'}
def proof(password,salt,challenge):
    secret=base64.b64encode(hashlib.sha256((password+salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret+challenge).encode()).digest()).decode()
class EventPump:
    def __init__(self,port,password,meters=False,factory=None):
        self.port=port;self.password=password;self.meters=bool(meters);self.factory=factory or websocket.create_connection
        self.stop_event=threading.Event();self.dirty=threading.Event();self.lock=threading.Lock();self.levels={};self.status='connecting';self.count=0;self.last_meter=0
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def set_status(self,status):
        with self.lock:self.status=status
    def take_dirty(self):
        result=self.dirty.is_set();self.dirty.clear();return result
    def snapshot(self):
        with self.lock:
            now=time.monotonic()
            return {'event_status':self.status,'event_count':self.count,'meters_enabled':self.meters,
                    'meters':{n:v for n,(v,t) in self.levels.items() if now-t<=2} if self.meters and self.status=='connected' else {}}
    def handle(self,msg):
        if not isinstance(msg,dict) or msg.get('op')!=5:return
        d=msg.get('d')
        if not isinstance(d,dict):return
        t=d.get('eventType');data=d.get('eventData',{})
        if t=='InputVolumeMeters':
            if not self.meters or not isinstance(data,dict):return
            now=time.monotonic()
            with self.lock:
                # 10 Hz maximum accepted internally; LAN state is independently coalesced.
                if now-self.last_meter<.1:return
                self.last_meter=now;levels={}
                inputs=data.get('inputs')
                if not isinstance(inputs,list):return
                for item in inputs[:64]:
                    if not isinstance(item,dict):continue
                    n=item.get('inputName');channels=item.get('inputLevelsMul')
                    if not isinstance(n,str) or not 1<=len(n)<=200 or not isinstance(channels,list):continue
                    peaks=[ch[1] for ch in channels[:8] if isinstance(ch,list) and len(ch)>1 and type(ch[1]) in (float,int) and math.isfinite(ch[1]) and ch[1]>=0]
                    if peaks:
                        peak=min(1.0,max(peaks));db=max(-60,20*math.log10(max(peak,.001)))
                        levels[n]=(round(db,1),now)
                self.levels=levels
        elif t in DIRTY:
            with self.lock:self.count+=1
            self.dirty.set()
    def run(self):
        delay=1
        while not self.stop_event.is_set():
            ws=None
            try:
                self.set_status('connecting')
                ws=self.factory(f'ws://127.0.0.1:{self.port}',timeout=2,http_proxy_host=None,http_proxy_port=None,suppress_origin=True)
                hello=json.loads(ws.recv())
                if hello.get('op')!=0 or not isinstance(hello.get('d'),dict):raise ValueError('Expected OBS Hello')
                d=hello['d'];auth=d.get('authentication')
                # The configured OBS connection must require authentication.
                if not isinstance(auth,dict) or not isinstance(auth.get('salt'),str) or not isinstance(auth.get('challenge'),str):raise ValueError('OBS authentication required')
                identify={'rpcVersion':1,'authentication':proof(self.password,auth['salt'],auth['challenge']),'eventSubscriptions':EVENTS|(METER_FLAG if self.meters else 0)}
                ws.send(json.dumps({'op':1,'d':identify}))
                result=json.loads(ws.recv())
                if result.get('op')!=2:raise ValueError('OBS identify rejected')
                ws.settimeout(.6);self.set_status('connected');self.dirty.set();delay=1
                while not self.stop_event.is_set():
                    try:raw=ws.recv()
                    except websocket.WebSocketTimeoutException:continue
                    if not raw:raise OSError('Event socket closed')
                    if len(raw)<=262144:
                        try:self.handle(json.loads(raw))
                        except (ValueError,TypeError):pass
            except Exception:
                if not self.stop_event.is_set():self.set_status('polling fallback')
            finally:
                if ws:
                    try:ws.close(timeout=.2)
                    except Exception:pass
                with self.lock:self.levels={}
            if self.stop_event.wait(delay):break
            delay=min(15,delay*2)
        self.set_status('disabled')
    def stop(self):
        self.stop_event.set();self.thread.join(.3)
