"""TACTEVIO declarative SDK v1. No executable package code, network or file extraction."""
import copy,hashlib,json,re,threading,os,tempfile
from pathlib import Path
from pc_server import VK
import integration_registry as IR
LOCK=threading.RLock()
PREFIX='market_'
MAX_PACKAGE=65536
MAX_INSTALLED=40
ID=re.compile(r'[a-z][a-z0-9_]{0,39}')
DIGEST=re.compile(r'[a-f0-9]{64}')
KEYS=set(VK)|set(IR.EXTRA_KEYS)
ICONS={'apps-outline','copy-outline','clipboard-outline','save-outline','reply-outline','forward-outline','search-outline','play-outline','pause-outline','skip-next-outline','skip-prev-outline','volume-off-outline','volume-up-outline','volume-down-outline','desktop-outline','folder-outline','edit-outline','settings-outline','arrow-left-outline','arrow-right-outline','checked-box-outline'}
def check(b,message):
    if not b:raise ValueError(message)
def string(v,n):
    check(isinstance(v,str) and 1<=len(v)<=n and all(c.isprintable() for c in v),'Invalid string')
    return v
def version(v):
    check(isinstance(v,str) and re.fullmatch(r'(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})',v),'Version must be numeric major.minor.patch')
    return tuple(map(int,v.split('.')))
def validate(p):
    check(isinstance(p,dict) and set(p)=={'sdk','id','name','version','author','description','category','actions'},'Invalid manifest fields')
    check(type(p['sdk']) is int and p['sdk']==1,'Unsupported SDK')
    check(isinstance(p['id'],str) and ID.fullmatch(p['id']),'Invalid package ID')
    version(p['version'])
    for k,n in [('name',60),('author',60),('description',240),('category',40)]:string(p[k],n)
    actions=p['actions'];check(isinstance(actions,list) and 1<=len(actions)<=24,'1-24 actions required')
    ids=set()
    for a in actions:
        check(isinstance(a,dict) and set(a)=={'id','label','icon','steps'},'Invalid action fields')
        check(isinstance(a['id'],str) and ID.fullmatch(a['id']) and a['id'] not in ids,'Invalid or duplicate action ID');ids.add(a['id'])
        string(a['label'],48);check(isinstance(a['icon'],str) and a['icon'] in ICONS,'Unsupported Basil icon')
        steps=a['steps'];check(isinstance(steps,list) and 1<=len(steps)<=4,'1-4 steps per action')
        elapsed=0;hotkeys=0
        for s in steps:
            check(isinstance(s,dict),'Invalid step')
            if s.get('type')=='hotkey':
                check(set(s)=={'type','keys'} and isinstance(s['keys'],list) and 1<=len(s['keys'])<=5 and all(isinstance(k,str) and k in KEYS for k in s['keys']) and len(set(s['keys']))==len(s['keys']),'Invalid hotkey');hotkeys+=1
            elif s.get('type')=='delay':
                check(set(s)=={'type','ms'} and type(s['ms']) is int and 0<=s['ms']<=500,'Invalid delay');elapsed+=s['ms']
            else:raise ValueError('SDK v1 permits hotkey and delay only')
        check(elapsed<=1000 and hotkeys>0,'Action requires hotkey and at most 1s delay')
    check(len(canonical(p))<=MAX_PACKAGE,'Package too large')
    return p
def canonical(p):return json.dumps(p,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
def fingerprint(p):return hashlib.sha256(canonical(validate(p))).hexdigest()
def strict_json(raw):
    def pairs(items):
        d={}
        for k,v in items:
            check(k not in d,'Duplicate JSON key');d[k]=v
        return d
    try:return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=pairs)
    except RecursionError as e:raise ValueError('JSON nesting too deep') from e
def read_package(path):
    with open(path,'rb') as f:raw=f.read(MAX_PACKAGE+1)
    check(len(raw)<=MAX_PACKAGE,'Package too large')
    return validate(strict_json(raw))
def atomic_write(path,raw):
    path=Path(path);tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,prefix=path.name+'.',suffix='.tmp',delete=False) as f:
            tmp=Path(f.name);f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None and tmp.exists():tmp.unlink()
def write_package(path,p):atomic_write(path,canonical(validate(p)))
def action_ref(s):
    check(isinstance(s,dict) and set(s)=={'type','name','args'} and s['type']=='plugin','Invalid plugin step')
    name=s['name'];args=s['args']
    check(isinstance(name,str) and name.startswith(PREFIX) and ID.fullmatch(name[len(PREFIX):]),'Invalid managed plugin ID')
    check(isinstance(args,dict) and set(args)=={'action','sha256'} and isinstance(args['action'],str) and ID.fullmatch(args['action']) and isinstance(args['sha256'],str) and DIGEST.fullmatch(args['sha256']),'Invalid managed plugin reference')
    return name[len(PREFIX):],args['action'],args['sha256']
def managed(s):return s.get('type')=='plugin' and isinstance(s.get('name'),str) and s['name'].startswith(PREFIX)
def tile(p,a):
    validate(p);check(a in p['actions'],'Unknown action')
    return dict(label=a['label'],icon=a['icon'],color='#F1A85D',kind='button',steps=[dict(type='plugin',name=PREFIX+p['id'],args=dict(action=a['id'],sha256=fingerprint(p)))])
class Registry:
    def __init__(self,root):self.path=Path(root)/'marketplace_registry.json'
    def _read(self):
        if not self.path.exists():return {}
        with self.path.open('rb') as f:raw=f.read(6_000_001)
        check(len(raw)<=6_000_000,'Registry too large');rows=strict_json(raw)
        check(isinstance(rows,dict) and len(rows)<=MAX_INSTALLED,'Invalid registry')
        for k,r in rows.items():
            check(isinstance(r,dict) and set(r)=={'package','sha256','enabled','previous'},'Invalid record')
            check(validate(r['package'])['id']==k and fingerprint(r['package'])==r['sha256'] and type(r['enabled']) is bool,'Registry checksum mismatch')
            if r['previous'] is not None:check(validate(r['previous'])['id']==k,'Invalid rollback package')
        return rows
    def rows(self):
        with LOCK:return self._read()
    def _save(self,rows):
        raw=canonical(rows);check(len(raw)<=6_000_000,'Registry too large')
        atomic_write(self.path,raw)
    def install(self,p):
        p=copy.deepcopy(validate(p));key=p['id'];digest=fingerprint(p)
        with LOCK:
            rows=self._read();old=rows.get(key)
            if old:
                if old['sha256']==digest:return False
                check(version(p['version'])>version(old['package']['version']),'Update must increase version')
            else:check(len(rows)<MAX_INSTALLED,'Plugin capacity reached')
            rows[key]=dict(package=p,sha256=digest,enabled=False,previous=old['package'] if old else None)
            self._save(rows);return True
    def enable(self,key,on,expected_digest=None):
        with LOCK:
            rows=self._read();r=rows[key]
            if expected_digest is not None:check(r['sha256']==expected_digest,'Package changed; review again')
            r['enabled']=bool(on);self._save(rows)
    def rollback(self,key):
        with LOCK:
            rows=self._read();r=rows[key];p=r['previous'];check(p is not None,'No rollback available')
            rows[key]=dict(package=p,sha256=fingerprint(p),enabled=False,previous=None);self._save(rows)
    def remove(self,key):
        with LOCK:
            rows=self._read();rows.pop(key);self._save(rows)
    def resolve(self,s):
        key,action,digest=action_ref(s)
        with LOCK:
            r=self._read().get(key)
            check(r is not None and r['enabled'],'Plugin not installed or disabled')
            check(r['sha256']==digest,'Plugin version changed: rebind tile or rollback')
            a=next((x for x in r['package']['actions'] if x['id']==action),None)
            check(a is not None,'Plugin action not found')
            return copy.deepcopy(a['steps'])
def rebind_button(button,registry):
    steps=button.get('steps',[])
    check(len(steps)==1 and managed(steps[0]),'Select a managed plugin tile')
    key,action,old=action_ref(steps[0]);r=registry.rows().get(key)
    check(r is not None and r['enabled'],'Plugin not installed or disabled')
    a=next((a for a in r['package']['actions'] if a['id']==action),None)
    check(a is not None,'Action removed from installed version')
    new=tile(r['package'],a)['steps'][0];registry.resolve(new)
    return new
def usage(pages,registry):
    rows=registry.rows();out=[]
    for page in pages:
        for b in page.get('buttons',[]):
            steps=b.get('steps',[])
            if len(steps)!=1 or not managed(steps[0]):continue
            try:
                key,action,digest=action_ref(steps[0]);r=rows.get(key)
                state='missing' if not r else 'version mismatch' if digest!=r['sha256'] else 'disabled' if not r['enabled'] else 'ready' if any(a['id']==action for a in r['package']['actions']) else 'action missing'
            except (ValueError,TypeError,KeyError):key='invalid';state='invalid reference'
            out.append({'profile':str(page.get('name','')),'tile':str(b.get('label','')),'plugin':key,'state':state})
    return out
def _pack(id,name,category,description,actions):
    return dict(sdk=1,id=id,name=name,version='1.0.0',author='TACTEVIO',description=description,category=category,actions=[dict(id=k,label=l,icon=i,steps=[dict(type='hotkey',keys=keys.split())]) for k,l,i,keys in actions])
def catalog():
    return [
        _pack('editing','Editing Essentials','Productivity','Common editing shortcuts in the active Windows application.',[
            ('copy','Copy','copy-outline','CTRL C'),('paste','Paste','clipboard-outline','CTRL V'),('save','Save','save-outline','CTRL S'),('undo','Undo','reply-outline','CTRL Z'),('redo','Redo','forward-outline','CTRL Y')]),
        _pack('media','Media Controls','Audio & Media','Windows media and volume keys.',[
            ('play','Play / Pause','play-outline','MEDIA_PLAY'),('next','Next track','skip-next-outline','MEDIA_NEXT'),('previous','Previous track','skip-prev-outline','MEDIA_PREV'),('mute','Mute','volume-off-outline','VOLUME_MUTE'),('up','Volume up','volume-up-outline','VOLUME_UP'),('down','Volume down','volume-down-outline','VOLUME_DOWN')]),
        _pack('navigation','Navigation Keys','Productivity','Keyboard navigation and search in the active application.',[
            ('find','Find','search-outline','CTRL F'),('pageup','Page up','arrow-left-outline','PAGEUP'),('pagedown','Page down','arrow-right-outline','PAGEDOWN'),('selectall','Select all','checked-box-outline','CTRL A')])]
