"""Create a local Windows Setup EXE from the already signed release; no private key bundled."""
import os,pathlib,subprocess,zipfile
import release_security as R
root=pathlib.Path(__file__).resolve().parent;d=root/'dist';b=root/'build';b.mkdir(exist_ok=True)
R.verify(d/'release_v402.json')
payload=b/'installer_payload.zip'
with zipfile.ZipFile(payload,'w',compression=zipfile.ZIP_STORED) as z:
    for name in ('Install_PC.ps1','Uninstall_PC.ps1','README.md'):z.write(root/name,name)
    for name in ('release_v402.json','release_v402.sig','TACTEVIO_PC_v4.0.2.exe','TACTEVIO_v4.0.2.apk'):z.write(d/name,name)
    for name in ('editing_example.sdplugin','TACTEVIO_Application_Packs_v2.6.6.json','TACTEVIO_Blender_Addon_v0.2.0.zip','TACTEVIO_Figma_DevPlugin_v0.2.0.zip','TACTEVIO_Photoshop_UXP_DevPlugin_v0.2.0.zip','TACTEVIO_SCS_Telemetry_x64.dll','TACTEVIO_VSCode_v0.2.0.vsix'):
        z.write(d/'extensions'/name,'extensions/'+name)
csc=pathlib.Path(os.environ['WINDIR'])/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
out=d/'TACTEVIO_Setup_v4.0.2.exe'
subprocess.run([str(csc),'/nologo','/target:winexe','/platform:anycpu','/optimize+','/reference:System.Windows.Forms.dll','/reference:System.Drawing.dll','/reference:System.IO.Compression.dll','/reference:System.IO.Compression.FileSystem.dll','/resource:'+str(payload)+',TACTEVIO.Bundle','/win32icon:'+str(root/'assets'/'app.ico'),'/out:'+str(out),str(root/'Installer.cs')],check=True)
print('SETUP_BUILT',out.name,out.stat().st_size)
