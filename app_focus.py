"""Best-effort Windows foreground activation; never launches a process or injects focus-stealing keys."""
import ctypes
from ctypes import wintypes as W
import time
import psutil

class FocusError(RuntimeError):pass

U=ctypes.WinDLL('user32',use_last_error=True)
ENUM=ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
for name,args,ret in (
    ('GetForegroundWindow',[],W.HWND),
    ('GetWindowThreadProcessId',[W.HWND,ctypes.POINTER(W.DWORD)],W.DWORD),
    ('EnumWindows',[ENUM,W.LPARAM],W.BOOL),
    ('IsWindowVisible',[W.HWND],W.BOOL),
    ('IsWindow',[W.HWND],W.BOOL),
    ('IsIconic',[W.HWND],W.BOOL),
    ('GetWindow',[W.HWND,W.UINT],W.HWND),
    ('ShowWindowAsync',[W.HWND,ctypes.c_int],W.BOOL),
    ('SetForegroundWindow',[W.HWND],W.BOOL),
):
    fn=getattr(U,name);fn.argtypes=args;fn.restype=ret

def process_name(hwnd):
    if not hwnd:return ''
    pid=W.DWORD()
    if not U.GetWindowThreadProcessId(hwnd,ctypes.byref(pid)):return ''
    try:return psutil.Process(pid.value).name().lower()
    except (psutil.Error,OSError):return ''

def foreground():
    return process_name(U.GetForegroundWindow())

def windows(processes):
    allowed=set(processes);found=[]
    @ENUM
    def collect(hwnd,_):
        try:
            if U.IsWindowVisible(hwnd) and not U.GetWindow(hwnd,4) and process_name(hwnd) in allowed:
                found.append((bool(U.IsIconic(hwnd)),hwnd))
        except Exception:pass
        return True
    U.EnumWindows(collect,0)
    return [hwnd for _,hwnd in sorted(found,key=lambda row:row[0])]

def activate(name,processes,check=lambda:True):
    allowed=set(processes)
    if not check():raise FocusError('Command expired or permission changed; not sent')
    if foreground() in allowed:return
    candidates=windows(allowed)
    if not candidates:raise FocusError(name+': no open desktop window; open the application on PC')
    hwnd=candidates[0]
    if not check() or not U.IsWindow(hwnd) or process_name(hwnd) not in allowed:raise FocusError(name+': window or authorization changed; retry')
    if U.IsIconic(hwnd):
        U.ShowWindowAsync(hwnd,9)
        restore_until=time.monotonic()+.25
        while U.IsIconic(hwnd) and time.monotonic()<restore_until:
            if not check():raise FocusError('Command expired or permission changed; not sent')
            time.sleep(.025)
    if not check() or not U.IsWindow(hwnd) or process_name(hwnd) not in allowed:raise FocusError(name+': window or authorization changed; retry')
    U.SetForegroundWindow(hwnd)
    until=time.monotonic()+.8
    while time.monotonic()<until:
        if not check():raise FocusError('Command expired or permission changed; not sent')
        if foreground() in allowed:return
        time.sleep(.04)
    raise FocusError(name+': Windows denied focus; select its window on PC and retry')
