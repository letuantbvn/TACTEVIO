"""Daily Productivity: explicit, per-device text exchange and expiring window handles."""
import threading,time,secrets,math
import ctypes
from ctypes import wintypes as W
import psutil
import app_focus as F

MAX_TEXT=2000
TTL=300
LOCK=threading.RLock()
ENABLED={}
BOX={}
DOCK={}
CPU_SAMPLES={}
def enabled(key,kind):
    with LOCK:return kind in ENABLED.get(key,set())
def configure(key,share,dock):
    with LOCK:
        ENABLED[key]={k for k,on in [('share',share),('dock',dock)] if on}
        if not share:BOX.pop(key,None)
        if not dock:DOCK.pop(key,None);CPU_SAMPLES.pop(key,None)
def text_value(v):
    if not isinstance(v,str) or not v.strip() or len(v)>MAX_TEXT or '\x00' in v:raise ValueError('Text must contain 1–2000 characters')
    return v
def put(key,direction,value):
    value=text_value(value)
    with LOCK:
        if not enabled(key,'share'):raise PermissionError('Quick Share not enabled')
        BOX.setdefault(key,{})[direction]=(time.monotonic(),value,secrets.token_hex(12))
def peek(key,direction):
    with LOCK:
        if not enabled(key,'share'):return None
        row=BOX.get(key,{}).get(direction)
        if row and time.monotonic()-row[0]<=TTL:return {'text':row[1],'id':row[2]}
        BOX.get(key,{}).pop(direction,None)
        return None
def clear(key,direction,mid):
    with LOCK:
        row=peek(key,direction)
        if row and row['id']==mid:BOX[key].pop(direction,None);return True
        return False
def reset():
    with LOCK:ENABLED.clear();BOX.clear();DOCK.clear();CPU_SAMPLES.clear()
def prune(devices):
    with LOCK:
        for key in list(ENABLED):
            if key not in devices:ENABLED.pop(key,None);BOX.pop(key,None);DOCK.pop(key,None);CPU_SAMPLES.pop(key,None)
        for key in list(DOCK):
            if time.monotonic()-DOCK[key][0]>60:DOCK.pop(key,None)
        for key in list(CPU_SAMPLES):
            if time.monotonic()-CPU_SAMPLES[key][0]>60:CPU_SAMPLES.pop(key,None)
        for key in list(BOX):
            for direction in list(BOX[key]):peek(key,direction)
def identity(hwnd):
    pid=W.DWORD()
    if not F.U.IsWindow(hwnd) or not F.U.IsWindowVisible(hwnd) or F.U.GetWindow(hwnd,4):return None
    if not F.U.GetWindowThreadProcessId(hwnd,ctypes.byref(pid)):return None
    try:
        p=psutil.Process(pid.value);name=p.name()
        if name.lower() in ('explorer.exe','shellexperiencehost.exe','startmenuexperiencehost.exe','searchhost.exe','lockapp.exe','taskmgr.exe','winlogon.exe','dwm.exe','system','applicationframehost.exe'):return None
        # Only top-level windows with nonempty title; never read or transmit title text.
        if F.U.GetWindowTextLengthW(hwnd)<=0:return None
        return (pid.value,p.create_time(),name)
    except (psutil.Error,OSError):return None
F.U.GetWindowTextLengthW.argtypes=[W.HWND];F.U.GetWindowTextLengthW.restype=ctypes.c_int
def windows():
    rows=[]
    @F.ENUM
    def collect(hwnd,_):
        if len(rows)>=40:return False
        ident=identity(hwnd)
        if ident:rows.append((hwnd,ident))
        return True
    F.U.EnumWindows(collect,0)
    return rows
def list_apps(key):
    if not enabled(key,'dock'):raise PermissionError('App Dock not enabled')
    rows=[];mapping={};samples={};now=time.monotonic()
    with LOCK:stamp,previous=CPU_SAMPLES.get(key,(0,{}))
    for hwnd,ident in windows():
        token=secrets.token_hex(16);mapping[token]=(hwnd,ident)
        cpu=None;ram=None
        try:
            proc=psutil.Process(ident[0])
            if proc.create_time()==ident[1]:
                ts=proc.cpu_times();total=ts.user+ts.system;samples[ident]=total
                ram=round(proc.memory_info().rss/1048576,1)
                if ident in previous and 0.5<=now-stamp<=60:
                    cpu=round(max(0,min(100,(total-previous[ident])*100/(now-stamp)/(psutil.cpu_count() or 1))),1)
        except (psutil.Error,OSError):pass
        rows.append(dict(id=token,name=ident[2],minimized=bool(F.U.IsIconic(hwnd)),active=hwnd==F.U.GetForegroundWindow(),cpu=cpu,ram_mb=ram))
    with LOCK:
        if not enabled(key,'dock'):raise PermissionError('App Dock disabled')
        DOCK[key]=(time.monotonic(),mapping);CPU_SAMPLES[key]=(now,samples)
    return rows
def operate(key,token,op,check):
    if op not in ('focus','minimize','maximize'):raise ValueError('Unsupported window action')
    with LOCK:
        stamp,rows=DOCK.get(key,(0,{}));item=rows.get(token)
    if not item or time.monotonic()-stamp>60 or not enabled(key,'dock'):return False
    hwnd,ident=item
    if not check() or identity(hwnd)!=ident:return False
    if op=='focus':
        if F.U.IsIconic(hwnd):F.U.ShowWindowAsync(hwnd,9)
        if not check() or identity(hwnd)!=ident:return False
        F.U.SetForegroundWindow(hwnd)
        return F.U.GetForegroundWindow()==hwnd
    # Best-effort dispatch, never claims confirmed completion.
    return bool(F.U.ShowWindowAsync(hwnd,6 if op=='minimize' else 3))
