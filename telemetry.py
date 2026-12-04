"""Read-only telemetry from a local SCS SDK plugin file; no process memory access."""
import json,math,os,time
from pathlib import Path
def path():return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'StreamDeskTelemetry'/'truck.json'
def snapshot(source=None,now=None):
    p=Path(source) if source is not None else path();now=time.time() if now is None else now
    try:
        age=now-p.stat().st_mtime
        if age< -1 or age>3:return {'status':'stale'}
        with p.open('rb') as f:raw=f.read(4097)
        if len(raw)>4096:return {'status':'invalid'}
        d=json.loads(raw)
        if d.get('schema')!=1 or d.get('game') not in ('ets2','ats') or type(d.get('paused'))!=bool:return {'status':'invalid'}
        if d.get('active') is not True:return {'status':'offline'}
        out={'status':'paused' if d['paused'] else 'ready','game':d['game'],'age_ms':max(0,round(age*1000))}
        for k,lo,hi in [('speed_mps',-100,150),('rpm',0,20000),('fuel_l',0,3000),('gear',-20,40)]:
            v=d.get(k)
            if type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi:out[k]=round(v,2)
        if 'speed_mps' in out:out['speed_kmh']=round(out.pop('speed_mps')*3.6,1)
        return out
    except FileNotFoundError:return {'status':'offline'}
    except (ValueError,TypeError,AttributeError,OSError):return {'status':'invalid'}
