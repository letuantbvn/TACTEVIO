"""Sign local PC/APK release using a pinned, DPAPI-protected build-host key."""
import os,base64,json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives import serialization,hashes
import fleet_core as F
import release_security as R
ROOT=Path(__file__).resolve().parent
KEY=Path(os.environ['LOCALAPPDATA'])/'StreamDeskBuildKeys'/'release_v38.dpapi'
def key():
    if not KEY.is_file():raise RuntimeError('Restore the original local-v38 DPAPI signing key; never silently regenerate.')
    k=serialization.load_pem_private_key(base64.b64decode(F.unseal(KEY.read_text('ascii'))),password=None)
    if k.public_key().public_numbers().n!=R.LOCAL_V38_N:raise RuntimeError('Signing identity mismatch')
    return k
def sign():
    k=key();d=ROOT/'dist';files={}
    for kind,name in [('pc','TACTEVIO_PC_v4.0.2.exe'),('android','TACTEVIO_v4.0.2.apk')]:
        f=d/name;files[kind]={'name':name,'bytes':f.stat().st_size,'sha256':R.digest(f)}
    m={'schema':1,'product':'TACTEVIO','version':'4.0.2','channel':'local-v38','files':files}
    p=d/'release_v402.json';raw=json.dumps(m,indent=2).encode('utf-8');p.write_bytes(raw)
    p.with_suffix('.sig').write_bytes(base64.b64encode(k.sign(raw,padding.PKCS1v15(),hashes.SHA256())))
    R.verify(p);print('SIGNED_LOCAL_RELEASE_VERIFIED')
if __name__=='__main__':sign()
