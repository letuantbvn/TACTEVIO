"""Locally configured integrations. No remote shell or plugin upload."""
import ctypes, json, socket, struct, subprocess, time, urllib.request, ipaddress, importlib.util
from pathlib import Path
import psutil
import app_focus as AF
from contextvars import ContextVar
from contextlib import contextmanager
from pc_server import execute as legacy_execute, VK
import integration_registry as IR
import plugin_sdk as PL
VK.update(IR.EXTRA_KEYS)
U=ctypes.windll.user32
def monitor():
    gpu=None
    try:
        r=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=2,creationflags=0x08000000)
        if r.returncode==0:gpu=int(r.stdout.splitlines()[0])
    except Exception:pass
    return {'cpu':psutil.cpu_percent(),'ram':psutil.virtual_memory().percent,'gpu':gpu}
def foreground():
    return AF.foreground()
@contextmanager
def action_guard(check):
    token=_action_check.set(check)
    try:yield
    finally:_action_check.reset(token)
_action_check=ContextVar('action_check',default=lambda app:True)
def activate_app(name,processes,check):
    try:AF.activate(name,processes,check)
    except AF.FocusError as e:raise IR.FocusMismatch(str(e)) from e
def audio_sessions():
    import comtypes
    from pycaw.pycaw import AudioUtilities
    comtypes.CoInitialize()
    try:return [(s.Process.name(),s.SimpleAudioVolume) for s in AudioUtilities.GetAllSessions() if s.Process]
    finally:pass # caller uninitializes after use
def audio_list():
    import comtypes
    try:
        sessions=audio_sessions()
        return [{'name':n,'volume':round(v.GetMasterVolume()*100),'muted':bool(v.GetMute())} for n,v in sessions]
    finally:comtypes.CoUninitialize()
def volume(target,value):
    import comtypes
    from pycaw.pycaw import AudioUtilities
    if target=='master':
        comtypes.CoInitialize()
        try:AudioUtilities.GetSpeakers().EndpointVolume.SetMasterVolumeLevelScalar(value/100,None)
        finally:comtypes.CoUninitialize()
    else:
        try:
            found=False
            for n,v in audio_sessions():
                if n.lower()==target.lower():v.SetMasterVolume(value/100,None);found=True
            if not found:raise ValueError('Audio session not found')
        finally:comtypes.CoUninitialize()
def text_input(value):
    # Unicode via Win32 SendInput; use UTF-16 code units.
    from ctypes import wintypes
    ULONG_PTR=ctypes.c_size_t
    class KI(ctypes.Structure):_fields_=[('wVk',wintypes.WORD),('wScan',wintypes.WORD),('dwFlags',wintypes.DWORD),('time',wintypes.DWORD),('dwExtraInfo',ULONG_PTR)]
    class MI(ctypes.Structure):_fields_=[('dx',wintypes.LONG),('dy',wintypes.LONG),('mouseData',wintypes.DWORD),('dwFlags',wintypes.DWORD),('time',wintypes.DWORD),('dwExtraInfo',ULONG_PTR)]
    class HI(ctypes.Structure):_fields_=[('uMsg',wintypes.DWORD),('wParamL',wintypes.WORD),('wParamH',wintypes.WORD)]
    class UNION(ctypes.Union):_fields_=[('ki',KI),('mi',MI),('hi',HI)]
    class INPUT(ctypes.Structure):_fields_=[('type',wintypes.DWORD),('u',UNION)]
    raw=value.encode('utf-16-le');units=struct.unpack('<'+'H'*(len(raw)//2),raw)
    items=[]
    for unit in units:
        for flag in (4,6):
            i=INPUT();i.type=1;i.u.ki=KI(0,unit,flag,0,0);items.append(i)
    if items:
        arr=(INPUT*len(items))(*items)
        if U.SendInput(len(items),arr,ctypes.sizeof(INPUT))!=len(items):raise RuntimeError('Windows input blocked')
def pointer(data):
    op=data.get('op')
    if op=='move':
        dx=max(-250,min(250,int(data['dx'])));dy=max(-250,min(250,int(data['dy'])))
        U.mouse_event(1,dx,dy,0,0)
    elif op=='left':U.mouse_event(2,0,0,0,0);U.mouse_event(4,0,0,0,0)
    elif op=='double':
        for _ in range(2):U.mouse_event(2,0,0,0,0);U.mouse_event(4,0,0,0,0)
    elif op=='right':U.mouse_event(8,0,0,0,0);U.mouse_event(16,0,0,0,0)
    elif op=='middle':U.mouse_event(0x20,0,0,0,0);U.mouse_event(0x40,0,0,0,0)
    elif op=='scroll':
        dy=max(-480,min(480,int(data.get('dy',0))))
        dx=max(-480,min(480,int(data.get('dx',0))))
        if dy:U.mouse_event(0x800,0,0,dy,0)
        if dx:U.mouse_event(0x1000,0,0,dx,0)
    else:raise ValueError('Unknown pointer operation')
def wol(mac,broadcast):
    raw=bytes.fromhex(mac.replace(':','').replace('-',''))
    if len(raw)!=6:raise ValueError('Invalid MAC')
    ip=ipaddress.ip_address(broadcast)
    if not (ip.is_private or str(ip)=='255.255.255.255'):raise ValueError('Private broadcast only')
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1);s.sendto(b'\xff'*6+raw*16,(broadcast,9))
def run_steps(button,root):
    if any(PL.managed(s) for s in button['steps']):
        if len(button['steps'])!=1:raise ValueError('Managed plugin must be standalone')
        for step in PL.Registry(root).resolve(button['steps'][0]):legacy_execute({'steps':[step]})
        return
    for s in button['steps']:
        t=s['type']
        if t=='app_hotkey':IR.guarded_hotkey(s,foreground,legacy_execute,VK,activate_app,lambda:_action_check.get()(s['app_id']))
        elif t=='obs_native':IR.OBS.invoke(s['op'])
        elif t in ('hotkey','app','url','delay'):legacy_execute({'steps':[s]})
        elif t=='text':text_input(str(s['text'])[:1000])
        elif t=='volume':volume(s.get('target','master'),max(0,min(100,int(s['value']))))
        elif t=='wol':wol(s['mac'],s.get('broadcast','255.255.255.255'))
        elif t=='http':
            req=urllib.request.Request(s['url'],data=s.get('body','').encode() if s.get('method','GET')=='POST' else None,method=s.get('method','GET'))
            with urllib.request.urlopen(req,timeout=5) as r:r.read(1024)
        elif t=='mqtt':
            import paho.mqtt.publish as publish
            publish.single(s['topic'],s.get('payload',''),hostname=s['host'],port=int(s.get('port',1883)),auth={'username':s['username'],'password':s.get('password','')} if s.get('username') else None,tls={} if s.get('tls') else None)
        elif t=='obs':
            import obsws_python as obs
            c=obs.ReqClient(host=s.get('host','127.0.0.1'),port=int(s.get('port',4455)),password=s.get('password',''),timeout=3)
            try:
                op=s['op']
                if op=='scene':c.set_current_program_scene(s['scene'])
                elif op=='record_start':c.start_record()
                elif op=='record_stop':c.stop_record()
                elif op=='stream_start':c.start_stream()
                elif op=='stream_stop':c.stop_stream()
                else:raise ValueError('Unknown OBS action')
            finally:c.disconnect()
        elif t=='plugin':
            name=s['name']
            if not name.isidentifier():raise ValueError('Invalid plugin name')
            path=root/'plugins'/(name+'.py')
            spec=importlib.util.spec_from_file_location('local_streamdesk_'+name,path)
            mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.run(s.get('args',{}))
        else:raise ValueError('Unknown action')
