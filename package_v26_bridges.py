from pathlib import Path
import zipfile,json,shutil
import profile_packs as P,pro_server as S
root=Path.cwd();dist=root/'dist'/'extensions';dist.mkdir(parents=True,exist_ok=True)
packs=P.pack_templates();S.validate(packs)
(dist/'TACTEVIO_Application_Packs_v2.6.6.json').write_text(json.dumps(packs,ensure_ascii=False,indent=2),encoding='utf-8')
for app,name in [('figma','Figma_DevPlugin'),('photoshop','Photoshop_UXP_DevPlugin')]:
    with zipfile.ZipFile(dist/f'TACTEVIO_{name}_v0.2.0.zip','w',zipfile.ZIP_DEFLATED) as z:
        for f in (root/'bridges'/app).iterdir():
            if f.is_file():z.write(f,f.name)
with zipfile.ZipFile(dist/'TACTEVIO_Blender_Addon_v0.2.0.zip','w',zipfile.ZIP_DEFLATED) as z:
    z.write(root/'bridges/blender/streamdesk_bridge.py','streamdesk_bridge/__init__.py')

# Check all ZIP/VSIX packages and JSON manifests.
for path in list(dist.glob('TACTEVIO_*v0.2.0.zip'))+list(dist.glob('TACTEVIO_*v0.2.0.vsix')):
    with zipfile.ZipFile(path) as z:
        if z.testzip():raise RuntimeError('Invalid package '+path.name)
        for n in z.namelist():
            if n.endswith(('manifest.json','package.json')):json.loads(z.read(n))
    print(path.name,path.stat().st_size)
print('Profile pack export',len(packs),'pages',sum(len(p['buttons']) for p in packs),'tiles')
