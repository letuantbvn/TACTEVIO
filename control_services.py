"""PC telemetry and input controls. Metrics are sampled locally; no cloud upload."""
import time,threading
import integrations as I
import dashboard_metrics as DM
import comtypes
from pycaw.pycaw import AudioUtilities
_LOCK=threading.Lock();_AUDIO_LAST=0.0;_AUDIO_CACHE={}
def audio_state():
    comtypes.CoInitialize()
    try:
        endpoint=AudioUtilities.GetSpeakers().EndpointVolume
        return {'master':round(endpoint.GetMasterVolumeLevelScalar()*100),'master_muted':bool(endpoint.GetMute()),'sessions':I.audio_list()}
    finally:comtypes.CoUninitialize()
def telemetry():
    global _AUDIO_LAST,_AUDIO_CACHE
    d=DM.public_snapshot()
    now=time.monotonic()
    with _LOCK:
        if now-_AUDIO_LAST>=2.0:
            try:_AUDIO_CACHE=audio_state()
            except Exception:_AUDIO_CACHE={}
            _AUDIO_LAST=now
        d['audio']=dict(_AUDIO_CACHE)
    return d
def hotkey(keys):
    if not isinstance(keys,list) or not 1<=len(keys)<=5 or any(not isinstance(k,str) or k not in I.VK for k in keys):raise ValueError('Invalid key')
    I.legacy_execute({'steps':[{'type':'hotkey','keys':keys}]})
def mute(target,on):
    comtypes.CoInitialize()
    try:
        if target=='master':AudioUtilities.GetSpeakers().EndpointVolume.SetMute(bool(on),None)
        else:
            found=False
            for s in AudioUtilities.GetAllSessions():
                if s.Process and s.Process.name().lower()==target.lower():s.SimpleAudioVolume.SetMute(bool(on),None);found=True
            if not found:raise ValueError('Session missing')
    finally:comtypes.CoUninitialize()
