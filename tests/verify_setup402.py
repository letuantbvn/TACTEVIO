from pathlib import Path
import subprocess,tempfile,json,hashlib,os,shutil,winreg
import release_security as R
root=Path.cwd();d=root/'dist';m=R.verify(d/'release_v402.json')
previous=d/'StreamDesk_Setup_v4.0.1.exe'
if previous.exists():assert R.verify(d/'release_v401.json')['version']=='4.0.1'
dest=Path(tempfile.mkdtemp(prefix='TACTEVIO402-QA-'))
ps=Path(os.environ['WINDIR'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
def run(args,timeout=60):
    r=subprocess.run([str(a) for a in args],capture_output=True,text=True,errors='replace',timeout=timeout)
    if r.returncode:raise RuntimeError(f'Exit {r.returncode}: {r.stdout} {r.stderr}')
    return r
reg=r'Software\Microsoft\Windows\CurrentVersion\Uninstall\StreamDeskPro_'+hashlib.sha256(str(dest).upper().encode('utf-8')).hexdigest().upper()[:12]
try:
    if previous.exists():
        run([previous,'--destination',dest,'--yes','--no-shortcut'])
        assert json.loads((dest/'installed_release.json').read_text())['version']=='4.0.1'
    marker='{"qa":"preserve"}'
    for f in ['deck.json','devices.json','advanced_display.json','intelligent_rules.json']:(dest/f).write_text(marker)
    run([d/'TACTEVIO_Setup_v4.0.2.exe','--destination',dest,'--yes','--no-shortcut'])
    assert json.loads((dest/'installed_release.json').read_text())['version']=='4.0.2'
    assert not (dest/'StreamDesk_PC.exe').exists()
    assert not list((dest/'dist'/'extensions').glob('StreamDesk_*'))
    assert len(list((dest/'dist'/'extensions').glob('TACTEVIO_*')))==6
    assert R.digest(dest/'TACTEVIO_PC.exe')==m['files']['pc']['sha256']
    assert R.verify(dest/'Android'/'release_v402.json',apk_only=True)==m
    apk=dest/'Android'/'TACTEVIO_v4.0.2.apk'
    assert R.digest(apk)==m['files']['android']['sha256']
    assert not (dest/'Android'/'StreamDesk_v4.0.1.apk').exists()
    assert not (dest/'Android'/'release_v401.json').exists()
    assert not (dest/'Android'/'release_v401.sig').exists()
    assert all((dest/f).read_text()==marker for f in ['deck.json','devices.json','advanced_display.json','intelligent_rules.json'])
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,reg) as k:
        assert winreg.QueryValueEx(k,'DisplayVersion')[0]=='4.0.2'
        assert winreg.QueryValueEx(k,'DisplayName')[0].startswith('TACTEVIO')
        assert winreg.QueryValueEx(k,'Publisher')[0]=='TACTEVIO'
    print('PASS upgrade, data preservation, signed installed APK manifest, registry, old APK removal',flush=True)
    # Exercise the same staging path used by Smart USB, with fake ADB only.
    from usb_connection_ui import Session
    from types import SimpleNamespace
    s=Session();s.serial='fixture'
    def install(serial,path):
        assert serial=='fixture' and R.digest(path)==m['files']['android']['sha256']
        return 'Success'
    s.adb=SimpleNamespace(install=install)
    assert s.install(dest)=='Success'
    with apk.open('ab') as f:f.write(b'tampered')
    try:s.install(dest)
    except ValueError:pass
    else:raise AssertionError('Tampered APK accepted')
    print('PASS APK staging and tamper rejection',flush=True)
    run([ps,'-NoProfile','-NonInteractive','-File',dest/'Uninstall_PC.ps1','-Destination',dest,'-NoShortcut'])
    assert not (dest/'TACTEVIO_PC.exe').exists()
    assert not (dest/'Android'/'release_v402.json').exists()
    assert all((dest/f).read_text()==marker for f in ['deck.json','devices.json','advanced_display.json','intelligent_rules.json'])
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,reg):raise AssertionError('Registry entry retained')
    except FileNotFoundError:pass
    print('PASS uninstall retains user data',flush=True);shutil.rmtree(dest)
except Exception:
    print('QA retained:',dest,flush=True);raise
print('Setup SHA256:',R.digest(d/'TACTEVIO_Setup_v4.0.2.exe'))
