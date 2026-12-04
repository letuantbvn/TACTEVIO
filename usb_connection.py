"""Opt-in USB transport, fixed app launch and verified APK installation."""
import os, pathlib, shutil, subprocess, re
USB_PORT=18765
LOCAL='tcp:'+str(USB_PORT)
def find_adb(root,chosen=None):
    candidates=[chosen,shutil.which('adb'),pathlib.Path(os.environ.get('LOCALAPPDATA',''))/'Android/Sdk/platform-tools/adb.exe',
                pathlib.Path(root)/'platform-tools/adb.exe',pathlib.Path(root)/'.sdk/platform-tools/adb.exe']
    for env in ('ANDROID_HOME','ANDROID_SDK_ROOT'):
        if os.environ.get(env):candidates.append(pathlib.Path(os.environ[env])/'platform-tools/adb.exe')
    for value in candidates:
        if value:
            p=pathlib.Path(value)
            if p.is_file() and p.name.lower()=='adb.exe':return str(p.resolve())
    return None
def serial_ok(serial):
    return isinstance(serial,str) and bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',serial)) and not serial.startswith('emulator-')
def parse_reverse(output):
    rows={}
    for line in output.splitlines():
        fields=line.split()
        if len(fields)>=2 and fields[-2].startswith('tcp:'):rows[fields[-2]]=fields[-1]
    return rows
class ADB:
    def __init__(self,path):self.path=path
    def run(self,*args,timeout=4):
        # Always use the local ADB server and no shell. Never enable ADB over Wi-Fi.
        env=dict(os.environ)
        for k in ('ADB_SERVER_SOCKET','ANDROID_ADB_SERVER_ADDRESS','ANDROID_ADB_SERVER_PORT','ANDROID_SERIAL'):env.pop(k,None)
        r=subprocess.run([self.path,'-H','127.0.0.1','-P','5037',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env)
        if r.returncode:raise RuntimeError('ADB unavailable, unauthorized, or more than one USB device. Unlock phone and approve debugging.')
        return r.stdout.strip()
    def wired(self):
        s=self.run('-d','get-serialno')
        if not serial_ok(s):raise RuntimeError('No single authorized physical USB device')
        return s
    def target(self,serial,*args):
        if not serial_ok(serial) or self.wired()!=serial:raise RuntimeError('Selected USB phone not connected')
        return self.run('-s',serial,*args)
    def ensure(self,serial,port):
        remote='tcp:'+str(port)
        existing=parse_reverse(self.target(serial,'reverse','--list')).get(LOCAL)
        if existing==remote:return False
        if existing is not None:raise RuntimeError('USB port 18765 is already used by another tunnel')
        self.target(serial,'reverse','--no-rebind',LOCAL,remote)
        if parse_reverse(self.target(serial,'reverse','--list')).get(LOCAL)!=remote:raise RuntimeError('USB tunnel verification failed')
        return True
    def launch(self,serial):
        return self.target(serial,'shell','am','start','-n','vn.streamdesk.remote/.MainActivity','--ez','desk_display','true')
    def install(self,serial,apk):
        if not serial_ok(serial) or self.wired()!=serial:raise RuntimeError('Selected USB phone not connected')
        out=self.run('-s',serial,'install','-r',str(apk),timeout=120)
        if not any(line.strip()=='Success' for line in out.splitlines()):raise RuntimeError('Android did not confirm APK install')
        return out
    def remove(self,serial,port):
        if parse_reverse(self.target(serial,'reverse','--list')).get(LOCAL)=='tcp:'+str(port):
            self.target(serial,'reverse','--remove',LOCAL)
