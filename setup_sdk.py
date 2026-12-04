import urllib.request,xml.etree.ElementTree as ET,zipfile,pathlib,concurrent.futures
root=pathlib.Path(__file__).parent / '.sdk'
root.mkdir(exist_ok=True)
base='https://dl.google.com/android/repository/'
xml=ET.fromstring(urllib.request.urlopen(base+'repository2-1.xml',timeout=30).read())
def install(package):
    for p in xml.findall('.//remotePackage'):
        if p.get('path')!=package: continue
        for a in p.findall('./archives/archive'):
            if a.findtext('host-os') not in (None,'windows'): continue
            url=a.findtext('complete/url')
            if not url: continue
            f=root / (package.replace(';','-')+'.zip')
            print('Downloading',url,flush=True)
            urllib.request.urlretrieve(base+url,f)
            with zipfile.ZipFile(f) as z: z.extractall(root/package.replace(';','-'))
            f.unlink()
            print('Ready',package,flush=True)
            return
    raise RuntimeError(package)
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(install,['platforms;android-35','build-tools;35.0.0']))
