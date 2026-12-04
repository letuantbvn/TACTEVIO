import pathlib, subprocess, shutil, os, sys, zipfile
root=pathlib.Path(__file__).resolve().parent
sdk=root/'.sdk'
android=next(sdk.rglob('android.jar'))
tools=next(sdk.rglob('aapt2.exe')).parent
jdk=pathlib.Path(shutil.which('javac')).resolve().parent
if not (jdk/'java.exe').exists() or not (jdk/'keytool.exe').exists():
    jdk=next(pathlib.Path(r'C:\Program Files\Java').glob('jdk-*'))/'bin'
out=root/'build';out.mkdir(exist_ok=True)
classes=out/'classes';shutil.rmtree(classes,ignore_errors=True);classes.mkdir(exist_ok=True)
zxing=root/'libs'/'zxing-core.jar'
dist=root/'dist';dist.mkdir(exist_ok=True)
def run(*args):
    print('>', ' '.join(map(str,args[:3])),flush=True)
    subprocess.run([str(x) for x in args],check=True,cwd=root)
run(tools/'aapt2.exe','compile','--dir',root/'android_res','-o',out/'compiled.zip')
run(tools/'aapt2.exe','link','-o',out/'resources.apk','-I',android,'--manifest',root/'AndroidManifest.xml','-A',root/'android_assets',out/'compiled.zip')
run(jdk/'javac.exe','--release','8','-encoding','UTF-8','-classpath',str(android)+os.pathsep+str(zxing),'-d',classes,root/'MainActivity.java',root/'Net.java',root/'DeviceVault.java',root/'DiscoveryManager.java',root/'FleetCenter.java',root/'DeskDisplay.java',root/'DisplayLockState.java',root/'SmartDeskState.java',root/'SmartDesk.java',root/'StackState.java',root/'ProductivityTimer.java',root/'Productivity.java',root/'ContextState.java',root/'IntelligentDeck.java')
run(jdk/'java.exe','-cp',tools/'lib'/'d8.jar','com.android.tools.r8.D8','--min-api','23','--lib',android,'--output',out,*classes.rglob('*.class'),zxing)
with zipfile.ZipFile(out/'resources.apk') as src,zipfile.ZipFile(out/'unsigned.apk','w') as dst:
    for item in src.infolist():dst.writestr(item,src.read(item.filename))
    dst.write(out/'classes.dex','classes.dex',compress_type=zipfile.ZIP_DEFLATED)
run(tools/'zipalign.exe','-f','4',out/'unsigned.apk',out/'aligned.apk')
ks=root/'debug.jks'
if not ks.exists():raise RuntimeError('Existing Android signing key required; restore from backup')
versioned=dist/'TACTEVIO_v4.0.2.apk'
run(jdk/'java.exe','-jar',tools/'lib'/'apksigner.jar','sign','--ks',ks,'--ks-pass','pass:android','--key-pass','pass:android','--out',versioned,out/'aligned.apk')
run(jdk/'java.exe','-jar',tools/'lib'/'apksigner.jar','verify','--verbose',versioned)
print('Versioned APK:',versioned,flush=True)
