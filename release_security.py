"""Release signature validation. Local/offline only; never executes downloaded files."""
import base64,hashlib,json,re
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa,padding
from cryptography.hazmat.primitives import hashes
VERSION='4.0.2'
PUBLIC_N=5454428271651659350486635000134975068000072254792949898829929778596335363467015238641307927786737453103115867176145667191909727908599576953633885223182759158340794323548723210753668480450589745925467372272783157775296106716559191929691887142579486166716063867966804709088345076132977486950084837500906933655367737435695142319749605086660391953676412281625375178652412817731426636573457639415393939890278090687595188763746928631333355696320598481081213593360841763377424142891016159339824184654360405397965001635127124949943750872692828360743871651717628764068871295604746878861012770022792021300257467180004566958474745281871678975644076000721608568353379150465972184995246102106661664496148351139119281498625646079322969945989178993101771091948730834360663559699840081922725530713425844037124288590582414907084328053274617033946996529229237425501992368872237403392782664832243379231442915331427071988301233994960425574300713
PUBLIC_E=65537
LOCAL_V38_N=4414401514828233174010125739233759136373684603245384679819140696776296756677308007707721449159455963056721629079444317886820674372165358396293238668280388754073186164912216360398086309707141261202339362526509632490021881023336685153986384623390004126843591043732713929089484880715693694729681434792907269015285633687892395535750415450077059841214909585934788794429204969598204397625689593939587961047484198599663332550217187965637031083644184010135954150006435744450279323370577932804576122484084316769495308328392916750798372006178167613699480531223384094836861747593585225835304239005071255489419320434999902321657615389888165640049399673478277986682452868631268847838452952816080936373152667938053333883496455432824304938233214772850559104938245505558534277304855453947715485740075034873231529915914163062336135663050289947602912836914452648008054012741579376705205557891374853869455773068462876125348068099572500949845399
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def version(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}',s):raise ValueError('Invalid release version')
    return tuple(map(int,s.split('.')))
def verify(path,public=None,*,apk_only=False):
    p=Path(path)
    if p.name not in ('release_v30.json','release_v31.json','release_v32.json','release_v33.json','release_v34.json','release_v341.json','release_v35.json','release_v36.json','release_v37.json','release_v38.json','release_v381.json','release_v39.json','release_v391.json','release_v392.json','release_v40.json','release_v401.json','release_v402.json','release.json'):raise ValueError('Select a signed release manifest')
    if p.stat().st_size>65536:raise ValueError('Manifest too large')
    raw=p.read_bytes();sigpath=p.with_suffix('.sig')
    if sigpath.stat().st_size>1024:raise ValueError('Invalid signature size')
    sig=base64.b64decode(sigpath.read_bytes(),validate=True)
    m=json.loads(raw)
    local=version(m['version'])>=(3,8,0)
    if local and m.get('channel')!='local-v38':raise ValueError('Unexpected release channel')
    key=public or rsa.RSAPublicNumbers(PUBLIC_E,LOCAL_V38_N if local else PUBLIC_N).public_key()
    key.verify(sig,raw,padding.PKCS1v15(),hashes.SHA256())
    branded=version(m['version'])>=(4,0,2)
    if m.get('product')!=('TACTEVIO' if branded else 'Stream Desk Pro') or m.get('schema')!=1:raise ValueError('Wrong product')
    v=m['version'];version(v)
    files=m['files']
    if set(files)!= {'pc','android'}:raise ValueError('Unexpected release files')
    for kind,suffix in [('pc','.exe'),('android','.apk')]:
        r=files[kind];expected=('TACTEVIO_' if branded else 'StreamDesk_')+('PC_' if kind=='pc' else '')+'v'+v+suffix
        if r['name']!=expected or not re.fullmatch('[a-f0-9]{64}',r['sha256']) or type(r['bytes']) is not int or not 0<r['bytes']<=512*1024*1024:raise ValueError('Invalid file metadata')
        if apk_only and kind=='pc':continue
        f=p.parent/expected
        if f.is_symlink() or not f.is_file() or f.stat().st_size!=r['bytes'] or digest(f)!=r['sha256']:raise ValueError('File integrity mismatch: '+kind)
    return m
