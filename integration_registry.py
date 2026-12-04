"""Application adapters with guarded shortcut dispatch and opt-in OBS native control."""
import copy, math, queue, threading, time, concurrent.futures, logging
import psutil
import obs_events as OE
import obs_details as OD
from profile_packs import APPS,EXTRA_KEYS,OBS_FIXED
FIXED={x[2] for x in OBS_FIXED}
class FocusMismatch(RuntimeError):pass
DYNAMIC={'scene','input_mute','input_volume'}
DETAIL={'preview_scene','source_enabled','filter_enabled'}
OUTPUT={'record_start','record_stop','record_pause','record_resume','stream_start','stream_stop','replay_start','replay_stop','replay_save'}
def validate_step(s,vk):
    t=s['type']
    if t=='app_hotkey':
        if s.get('app_id') not in APPS or not isinstance(s.get('keys'),list) or not 1<=len(s['keys'])<=5 or any(type(k)!=str or k not in vk for k in s['keys']):raise ValueError('Invalid guarded shortcut')
    elif t=='obs_native':
        if s.get('op') not in FIXED-OUTPUT:raise ValueError('Unsupported OBS tile; output controls use dashboard')
    else:raise ValueError('Unknown integration action')
def guarded_hotkey(s,foreground,execute,vk,activate=None,check=lambda:True):
    validate_step(s,vk)
    name,processes,*_=APPS[s['app_id']]
    if not check():raise FocusMismatch('Command expired or permission changed; not sent')
    if foreground().lower() not in processes:
        if activate is None:raise FocusMismatch('Target application is not foreground')
        activate(name,processes,check)
    if not check():raise FocusMismatch('Command expired or permission changed; not sent')
    if foreground().lower() not in processes:raise FocusMismatch(name+': focus not confirmed; select its window on PC and retry')
    execute({'steps':[{'type':'hotkey','keys':s['keys']}]})
def bind_workspace_hotkeys(button,workspace):
    """Upgrade recognized app-bound legacy hotkeys in a dispatch-only copy."""
    process=str(workspace.get('app','')).lower()
    app=workspace.get('pack_app')
    if app not in APPS:app=next((k for k,v in APPS.items() if process in v[1]),None)
    if not app:return button
    result=copy.deepcopy(button)
    def walk(steps):
        for s in steps:
            if s.get('type')=='hotkey':
                s['type']='app_hotkey';s['app_id']=app
            elif s.get('type')=='if':walk(s.get('then',[]));walk(s.get('else',[]))
            elif s.get('type')=='loop':walk(s.get('body',[]))
    walk(result.get('steps',[]))
    return result
def app_states():
    try:running={str(p.info.get('name') or '').lower() for p in psutil.process_iter(['name'])}
    except Exception:running=set()
    return [{'id':k,'name':v[0],'running':bool(running.intersection(v[1])),'mode':'OBS API (opt-in)' if k=='obs' else 'Local bridge + hotkeys' if k in ('vscode','figma','photoshop','blender') else 'COM (opt-in) + hotkeys' if k in ('word','excel','powerpoint','outlook','illustrator') else 'SCS SDK telemetry + hotkeys' if k=='ets2' else 'Guarded hotkeys'} for k,v in APPS.items()]
def validate_obs(op,params):
    if op in DETAIL:return OD.validate_detail(op,params)
    if op not in FIXED|DYNAMIC or not isinstance(params,dict):raise ValueError('Unknown OBS operation')
    keys={'scene':{'name'},'input_mute':{'name','muted'},'input_volume':{'name','value'}}.get(op,set())
    if set(params)!=keys:raise ValueError('Unexpected OBS parameters')
    if 'name' in params and (not isinstance(params['name'],str) or not 1<=len(params['name'])<=200):raise ValueError('Invalid OBS name')
    if op=='input_mute' and type(params['muted'])!=bool:raise ValueError('Invalid mute')
    if op=='input_volume' and (type(params['value']) not in (int,float) or not math.isfinite(params['value']) or not 0<=params['value']<=100):raise ValueError('Volume 0–100')
class OBSAdapter:
    """Single worker owns socket; no password on disk, no automatic retries of commands."""
    def __init__(self,factory=None,event_factory=None):
        self.factory=factory;self.event_factory=event_factory;self.pump=None;self.lock=threading.RLock();self.worker=None;self.stop_event=None;self.jobs=None;self.state={'status':'disabled'};self.output=False
    def publish(self,state):
        with self.lock:self.state=state
    def snapshot(self):
        with self.lock:
            s=copy.deepcopy(self.state)
        if s.get('status')=='ready' and time.monotonic()-s.pop('_mono',0)>15:s={'status':'stale'}
        s.pop('_mono',None)
        with self.lock:pump=self.pump
        if s.get('status')=='ready':s.update(pump.snapshot() if pump else {'event_status':'polling fallback','event_count':0,'meters_enabled':False,'meters':{}})
        return s
    def configure(self,port,password,output=False,meters=False):
        if type(port)!=int or not 1<=port<=65535:raise ValueError('Invalid port')
        if not isinstance(password,str) or not password or len(password)>256:raise ValueError('Authenticated OBS password required')
        self.stop()
        with self.lock:
            if self.worker and self.worker.is_alive():raise RuntimeError('Previous connection still closing')
            self.output=bool(output);self.stop_event=threading.Event();self.jobs=queue.Queue(16);self.state={'status':'connecting'}
            self.worker=threading.Thread(target=self._run,args=(port,password,self.stop_event,self.jobs,bool(meters)),daemon=True);self.worker.start()
    def stop(self):
        with self.lock:
            ev,worker=self.stop_event,self.worker
            if ev:ev.set()
            self.output=False;self.state={'status':'disabled'};pump=self.pump;self.pump=None
        if pump:pump.stop()
        if worker and worker.is_alive():worker.join(.25)
    def invoke(self,op,params=None,check=None):
        params={} if params is None else params;validate_obs(op,params)
        with self.lock:
            if self.state.get('status')!='ready' or not self.jobs or not self.stop_event or self.stop_event.is_set():raise RuntimeError('OBS not ready')
            if op in OUTPUT and not self.output:raise RuntimeError('OBS output controls disabled on PC')
            future=concurrent.futures.Future()
            try:self.jobs.put_nowait((op,copy.deepcopy(params),future,time.monotonic()+4,check))
            except queue.Full:raise RuntimeError('OBS action queue full')
        try:return future.result(timeout=5)
        except concurrent.futures.TimeoutError:
            future.cancel();raise RuntimeError('OBS command result unknown; not retried')
    def _connect(self,port,password):
        if self.factory:return self.factory(port,password)
        import obsws_python as obs
        logging.getLogger('obsws_python').setLevel(logging.CRITICAL)
        return obs.ReqClient(host='127.0.0.1',port=port,password=password,timeout=2)
    def _read(self,c,output):
        version=c.get_version();sc=c.get_scene_list();record=c.get_record_status();stream=c.get_stream_status()
        studio=c.get_studio_mode_enabled();stats=c.get_stats()
        scenes=[str(x['sceneName'])[:200] for x in sc.scenes[:64] if isinstance(x,dict) and isinstance(x.get('sceneName'),str) and len(x['sceneName'])<=200]
        inputs=[]
        # Query selected OBS global audio devices only; other sources can be added later.
        try:
            special=c.get_special_inputs()
            for name in dict.fromkeys(getattr(special,k,None) for k in ('desktop1','desktop2','mic1','mic2','mic3','mic4')):
                if not isinstance(name,str) or not 1<=len(name)<=200:continue
                try:
                    v=c.get_input_volume(name);m=c.get_input_mute(name)
                    inputs.append({'name':name,'volume':max(0,min(100,round(v.input_volume_mul*100))),'muted':bool(m.input_muted)})
                except Exception:pass
        except Exception:pass
        return {'status':'ready','version':str(version.obs_version),'scenes':scenes,'scene':str(sc.current_program_scene_name or '')[:200],
          'recording':bool(record.output_active),'record_paused':bool(getattr(record,'output_paused',False)),'streaming':bool(stream.output_active),
          'stream_time':str(getattr(stream,'output_timecode',''))[:32],'fps':round(float(stats.active_fps),1),'studio':bool(studio.studio_mode_enabled),
          'inputs':inputs,'output_enabled':bool(output),'_mono':time.monotonic()}
    def _perform(self,c,op,p,state,check=lambda:True):
        if op in DETAIL:OD.execute(c,op,p,state,check)
        elif op=='scene':
            if p['name'] not in state.get('scenes',[]):raise ValueError('Unknown scene')
            c.set_current_program_scene(p['name'])
        elif op in ('input_mute','input_volume'):
            if p['name'] not in {x['name'] for x in state.get('inputs',[])}:raise ValueError('Unknown audio input')
            if op=='input_mute':c.set_input_mute(p['name'],p['muted'])
            else:c.set_input_volume(p['name'],vol_mul=p['value']/100)
        elif op in ('studio_on','studio_off'):c.set_studio_mode_enabled(op=='studio_on')
        else:
            method={'transition':'trigger_studio_mode_transition','record_pause':'pause_record','record_resume':'resume_record','record_start':'start_record','record_stop':'stop_record','stream_start':'start_stream','stream_stop':'stop_stream','replay_start':'start_replay_buffer','replay_stop':'stop_replay_buffer','replay_save':'save_replay_buffer'}[op]
            getattr(c,method)()
        return {'accepted':True}
    def _run(self,port,password,stop,jobs,meters=False):
        pump=None;delay=1
        try:
            if not self.factory or self.event_factory:
                pump=OE.EventPump(port,password,meters,self.event_factory)
                with self.lock:
                    if stop.is_set():pump.stop();return
                    self.pump=pump
            while not stop.is_set():
                c=None;state={};next_poll=0;last_poll=0
                try:
                    c=self._connect(port,password)
                    while not stop.is_set():
                        now=time.monotonic()
                        event_dirty=pump and pump.dirty.is_set() and now-last_poll>=.5
                        if now>=next_poll or event_dirty:
                            if pump:pump.take_dirty()
                            last_poll=now
                            state=self._read(c,self.output);state.update(OD.read(c,state))
                            if stop.is_set():break
                            self.publish(state);next_poll=time.monotonic()+4;delay=1
                        try:op,p,f,deadline,check=jobs.get(timeout=.12)
                        except queue.Empty:continue
                        if not f.set_running_or_notify_cancel():continue
                        def authorized():return not stop.is_set() and time.monotonic()<=deadline and (check is None or check())
                        try:
                            if not authorized():raise RuntimeError('Request expired or unauthorized')
                            if op in OUTPUT and not self.output:raise RuntimeError('Output disabled')
                            f.set_result(self._perform(c,op,p,state,authorized));next_poll=0
                        except Exception:f.set_exception(RuntimeError('OBS action rejected or result unknown'))
                except Exception:
                    if not stop.is_set():self.publish({'status':'reconnecting'})
                finally:
                    # Drop all undelivered jobs on request connection failure. Never replay.
                    while True:
                        try:_,_,f,_,_=jobs.get_nowait()
                        except queue.Empty:break
                        if not f.done():f.cancel()
                    if c:
                        try:c.disconnect()
                        except Exception:pass
                if stop.wait(delay):break
                delay=min(15,delay*2)
        finally:
            if pump:pump.stop()
            with self.lock:
                if self.pump is pump:self.pump=None
OBS=OBSAdapter()
