"""Bounded local event rules; only presentation actions, never arbitrary commands."""
import copy,collections,json,math,os,re,threading,time,uuid
METRICS={'cpu':(0,100),'gpu':(0,100),'ram':(0,100),'disk':(0,100),'gpu_temp_c':(0,120),'disk_free_gb':(0,1000000),'idle_seconds':(0,86400)}
TRIGGERS=tuple(METRICS)+('foreground','obs_recording')
ACTIONS=('notify','workspace','display','dim')
def validate(rows):
    if not isinstance(rows,list) or len(rows)>32:raise ValueError('Maximum 32 rules')
    out=[];ids=set()
    for r in rows:
        if not isinstance(r,dict):raise ValueError('Invalid rule')
        ident=r.get('id');name=r.get('name');trigger=r.get('trigger');action=r.get('action')
        if not isinstance(ident,str) or not re.fullmatch('[a-f0-9]{32}',ident) or ident in ids:raise ValueError('Invalid rule ID')
        if not isinstance(name,str) or not 1<=len(name.strip())<=80:raise ValueError('Rule name required')
        if trigger not in TRIGGERS or action not in ACTIONS:raise ValueError('Unknown trigger/action')
        if type(r.get('enabled'))!=bool:raise ValueError('Invalid enabled')
        target=r.get('target','');value=r.get('value')
        if trigger in METRICS:
            lo,hi=METRICS[trigger]
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError('Invalid threshold')
            op=r.get('op')
            if op not in ('>=','<='):raise ValueError('Invalid comparison')
        elif trigger=='foreground':
            if not isinstance(value,str) or not re.fullmatch(r'[\w .()+-]{1,100}\.exe',value,re.I):raise ValueError('Use executable name, e.g. Code.exe')
            value=value.lower();op='is'
        else:value=True;op='is'
        if action in ('workspace','display'):
            if not isinstance(target,str) or not 1<=len(target.strip())<=80:raise ValueError('Select target')
        else:target=''
        if action=='dim' and (trigger!='idle_seconds' or op!='>=' or value<30):raise ValueError('Dim requires PC idle >= 30s')
        for key,lo,hi in [('hold',0,600),('cooldown',10,3600),('priority',0,100)]:
            if type(r.get(key))!=int or not lo<=r[key]<=hi:raise ValueError('Invalid '+key)
        ids.add(ident);out.append(dict(id=ident,name=name.strip(),enabled=r['enabled'],trigger=trigger,op=op,value=value,action=action,target=target,hold=r['hold'],cooldown=r['cooldown'],priority=r['priority']))
    return out
def make(name,trigger,value,action='notify',target='',hold=30,cooldown=120,priority=50,op='>='):
    return dict(id=uuid.uuid4().hex,name=name,enabled=False,trigger=trigger,op=op,value=value,action=action,target=target,hold=hold,cooldown=cooldown,priority=priority)
def defaults():
    return [make('High CPU','cpu',90),make('High GPU','gpu',95),make('GPU temperature','gpu_temp_c',85),make('Low disk space','disk_free_gb',10,op='<='),make('Idle display','idle_seconds',300,'dim',hold=5),make('OBS recording','obs_recording',True,hold=2)]
def load(root):
    p=root/'intelligent_rules.json'
    if not p.exists():return defaults()
    return validate(json.loads(p.read_text('utf-8')))
def save(root,rows):
    rows=validate(rows);p=root/'intelligent_rules.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf-8');os.replace(tmp,p)
def matches(r,s):
    v=s.get(r['trigger'])
    if r['trigger']=='foreground':return isinstance(v,str) and v.lower()==r['value']
    if r['trigger']=='obs_recording':return v is True
    if type(v) not in (int,float) or not math.isfinite(v) or v<0:return False
    return v>=r['value'] if r['op']=='>=' else v<=r['value']
class Engine:
    def __init__(self,rows=()):
        self.lock=threading.RLock();self.rows=validate(list(rows));self.armed=False;self.states={};self.events=collections.deque(maxlen=80);self.context={};self.seq=0;self.epoch=uuid.uuid4().hex;self.last_sample={}
    def configure(self,rows):
        with self.lock:self.rows=validate(rows);self.states={};self.context={};self.events.clear();self.armed=False;self.last_sample={};self.sample_at=0
    def arm(self,on):
        with self.lock:self.armed=bool(on);self.states={};self.context={};self.last_sample={}
    def clear(self):
        with self.lock:self.events.clear()
    def step(self,s,now,wall):
        with self.lock:
            if not self.armed:return
            self.last_sample={k:v for k,v in s.items() if k in TRIGGERS};self.sample_at=time.monotonic()
            candidates={}
            for r in self.rows:
                if not r['enabled']:continue
                st=self.states.setdefault(r['id'],dict(since=None,active=False,last=-1e20,activation=0))
                if not matches(r,s):
                    st.update(since=None,active=False);continue
                if st['since'] is None:st['since']=now
                if now-st['since']<r['hold']:continue
                if not st['active']:
                    if now-st['last']<r['cooldown']:continue
                    self.seq+=1;st.update(active=True,last=now,activation=self.seq)
                    # Configured label only, never foreground title or private content.
                    self.events.append(dict(id=str(self.seq),at=int(wall*1000),title=r['name'],trigger=r['trigger'],action=r['action'],severity='warning' if r['action']=='notify' and r['trigger'] in METRICS else 'info'))
                if r['action']!='notify':
                    key=r['action'];entry=(r['priority'],r['id'],r,st)
                    if key not in candidates or entry[:2]>candidates[key][:2]:candidates[key]=entry
            self.context={key:dict(id=str(st['activation']),target=r['target']) for key,(_,_,r,st) in candidates.items()}
    def snapshot(self,allow_obs=True,display_names=None,workspace_names=None):
        with self.lock:
            # OBS-derived state is omitted for clients lacking Advanced permission.
            context=copy.deepcopy(self.context) if time.monotonic()-getattr(self,'sample_at',0)<=8 else {}
            if not allow_obs:
                for k,v in list(context.items()):
                    if any(r['trigger']=='obs_recording' and self.states.get(r['id'],{}).get('activation')==int(v['id']) for r in self.rows):context.pop(k)
            if display_names is not None and context.get('display',{}).get('target') not in display_names:context.pop('display',None)
            if workspace_names is not None and context.get('workspace',{}).get('target') not in workspace_names:context.pop('workspace',None)
            return dict(epoch=self.epoch,armed=self.armed,events=[{k:v for k,v in e.items() if k!='trigger'} for e in self.events if allow_obs or e['trigger']!='obs_recording'],context=context)
def idle_seconds():
    import ctypes
    from ctypes import wintypes as W
    class LAST(ctypes.Structure):_fields_=[('cbSize',W.UINT),('dwTime',W.DWORD)]
    x=LAST();x.cbSize=ctypes.sizeof(x)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(x)):return None
    return ((ctypes.windll.kernel32.GetTickCount()&0xffffffff)-x.dwTime)%2**32/1000
def sample():
    import dashboard_metrics as DM, integrations as I, integration_registry as IR
    m=DM.public_snapshot();now=time.time()*1000
    s={k:m.get(k) for k in METRICS} if 0<=now-m.get('timestamp_ms',0)<=10000 else {}
    s['foreground']=I.foreground();s['idle_seconds']=idle_seconds();obs=IR.OBS.snapshot()
    s['obs_recording']=obs.get('recording') if obs.get('status')=='ready' else None
    return s
def run(engine,stop):
    previous=time.monotonic()
    while not stop.is_set():
        try:
            now=time.monotonic()
            if now-previous>8:engine.step({},now,time.time())
            previous=now
            with engine.lock:armed=engine.armed
            if armed:engine.step(sample(),time.monotonic(),time.time())
        except Exception:
            engine.step({},time.monotonic(),time.time())
        stop.wait(2)
