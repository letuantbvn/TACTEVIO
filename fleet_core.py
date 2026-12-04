"""Read-only fleet client, isolated credentials and bounded polling (Windows)."""
import base64, ctypes, hashlib, hmac, http.client, ipaddress, json, math, os, re, ssl, time, uuid
from ctypes import wintypes
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
from cryptography import x509
from datetime import datetime, timezone
import smart_connection as SC
import fleet_health as H

MAX_DEVICES=12
FIELDS=('cpu','ram','gpu','disk','network_rx_bps','network_tx_bps','network_latency_ms','uptime_s','process_count','timestamp_ms')
class TrustError(Exception):pass
class HttpError(Exception):
    def __init__(self,status):self.status=status;super().__init__(str(status))
class Blob(ctypes.Structure):
    _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
def _dpapi(data,encrypt):
    if os.name!='nt':raise RuntimeError('Windows DPAPI required')
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data);src=Blob(len(data),buf);out=Blob()
    fn=ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):raise OSError('Credential protection failed')
    try:return ctypes.string_at(out.pbData,out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree.argtypes=[ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree(out.pbData)
def seal(token):return base64.b64encode(_dpapi(token.encode('ascii'),True)).decode('ascii')
def unseal(blob):return _dpapi(base64.b64decode(blob,validate=True),False).decode('ascii')
def identity(value):return str(uuid.UUID(value))
def endpoint(host,port,lan=SC.lan_allowed):
    ip=ipaddress.IPv4Address(host)
    if not lan(str(ip)) or not 1<=int(port)<=65535:raise ValueError('Local LAN endpoint required')
    return str(ip),int(port)
def parse_link(link):
    u=urlsplit(link.strip())
    if u.scheme!='streamdesk' or u.username or u.password or u.query or u.fragment:raise ValueError('Invalid pairing link')
    host,port=endpoint(u.hostname,u.port)
    parts=u.path.strip('/').split('/')
    if len(parts)!=4 or parts[0]!='v3' or not re.fullmatch('[0-9a-f]{64}',parts[2]) or not re.fullmatch('[0-9a-f]{32}',parts[3]):raise ValueError('Modern pairing link required')
    return dict(host=host,port=port,server_id=identity(parts[1]),pin=parts[2]),parts[3]
def post(record,path,data,token='',timeout=3):
    host,port=endpoint(record['host'],record['port'])
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT);ctx.check_hostname=False;ctx.verify_mode=ssl.CERT_NONE;ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    conn=http.client.HTTPSConnection(host,port,timeout=timeout,context=ctx)
    try:
        conn.connect()
        der=conn.sock.getpeercert(binary_form=True)
        if not hmac.compare_digest(hashlib.sha256(der).hexdigest(),record['pin']):raise TrustError('Certificate mismatch')
        cert=x509.load_der_x509_certificate(der);now=datetime.now(timezone.utc)
        if not cert.not_valid_before_utc<=now<=cert.not_valid_after_utc:raise TrustError('Certificate expired')
        headers={'Content-Type':'application/json','Connection':'close'}
        if token:headers['Authorization']='Bearer '+token
        conn.request('POST',path,json.dumps(data),headers)
        response=conn.getresponse()
        if response.status!=200:raise HttpError(response.status)
        raw=response.read(65537)
        if len(raw)>65536:raise ValueError('Response too large')
        result=json.loads(raw)
        if not isinstance(result,dict):raise ValueError('Invalid response')
        return result
    finally:conn.close()
def sanitize(raw):
    if not isinstance(raw,dict):raise ValueError('Invalid metrics')
    result={}
    for k in FIELDS:
        v=raw.get(k)
        if type(v) in (int,float) and 0<=v<=1e18 and math.isfinite(v) and (k not in ('cpu','ram','gpu','disk') or v<=100):result[k]=v
        else:result[k]=None
    result['status']=raw.get('status') if raw.get('status') in ('ready','warming_up','degraded') else 'unknown'
    return result
def sample_state(metrics,age_ms):
    if metrics.get('status')!='ready':return metrics.get('status','unknown')
    return 'live' if type(age_ms) in (int,float) and 0<=age_ms<=5000 else 'stale'
def fetch(record,token,request=post):
    start=time.monotonic()
    r=request(record,'/fleet/metrics',{},token)
    if identity(r['server_id'])!=record['server_id']:raise TrustError('Server identity mismatch')
    metrics=sanitize(r['monitor']);state=sample_state(metrics,r.get('sample_age_ms'))
    return {'metrics':metrics if state=='live' else {},'sample_state':state,'rtt_ms':round((time.monotonic()-start)*1000,1)}
class Registry:
    def __init__(self,path,protect=seal,unprotect=unseal):
        self.path=Path(path);self.protect=protect;self.unprotect=unprotect;self.records={}
        if self.path.exists():
            rows=json.loads(self.path.read_text('utf-8'))
            if not isinstance(rows,list) or len(rows)>MAX_DEVICES:raise ValueError('Invalid registry')
            for row in rows:
                key=identity(row['server_id'])
                if key in self.records:raise ValueError('Duplicate identity')
                self.records[key]=row
    def _save(self,records):
        tmp=self.path.with_suffix('.tmp');tmp.write_text(json.dumps(list(records.values()),indent=2),encoding='utf-8');os.replace(tmp,self.path);self.records=records
    def add(self,record,token,alias):
        key=identity(record['server_id']);host,port=endpoint(record['host'],record['port'])
        if key not in self.records and len(self.records)>=MAX_DEVICES:raise ValueError('Fleet limit reached')
        if not re.fullmatch('[0-9a-f]{64}',record['pin']) or not re.fullmatch('[0-9a-f]{64}',token):raise ValueError('Invalid credential')
        if key in self.records and self.records[key]['pin']!=record['pin']:raise TrustError('Remove old identity explicitly before re-enrollment')
        rows=dict(self.records);rows[key]=dict(server_id=key,host=host,port=port,pin=record['pin'],credential=self.protect(token),alias=str(alias).strip()[:60] or 'PC',favorite=bool(rows.get(key,{}).get('favorite')))
        self._save(rows)
    def edit(self,key,alias=None,favorite=None):
        rows=dict(self.records);row=dict(rows[key])
        if alias is not None:row['alias']=str(alias).strip()[:60] or 'PC'
        if favorite is not None:row['favorite']=bool(favorite)
        rows[key]=row;self._save(rows)
    def remove(self,key):
        rows=dict(self.records);rows.pop(key,None);self._save(rows)
    def token(self,row):return self.unprotect(row['credential'])
class Aggregator:
    """One outstanding job per PC, max four workers; stale data never presented as live."""
    def __init__(self,registry,fetcher=fetch):
        self.registry=registry;self.fetcher=fetcher;self.pool=ThreadPoolExecutor(max_workers=4);self.pending={};self.results={};self.due={};self.closed=False;self.discovery=H.DiscoveryCache()
    def _poll(self,row):
        try:return {'state':'online',**self.fetcher(row,self.registry.token(row))}
        except TrustError:return {'state':'trust error'}
        except HttpError as e:return {'state':{401:'revoked',403:'denied',404:'upgrade required',429:'rate limited'}.get(e.status,'unavailable')}
        except (OSError,TimeoutError):
            try:
                result=H.recover(row,self.registry.token(row),self.fetcher,self.discovery.scan())
                if result:return {'state':'online',**result}
            except Exception:pass
            return {'state':'offline'}
        except Exception:return {'state':'unavailable'}
    def tick(self):
        if self.closed:return []
        now=time.monotonic();records=self.registry.records
        for key,(future,row) in list(self.pending.items()):
            if not future.done():continue
            self.pending.pop(key)
            if records.get(key)==row:
                result=future.result();result['received']=now
                verified=result.pop('verified_endpoint',None)
                if verified:
                    host,port=endpoint(*verified);updated=dict(records);updated[key]=dict(row,host=host,port=port)
                    try:self.registry._save(updated);records=self.registry.records
                    except OSError:result={'state':'unavailable','received':now}
                self.results[key]=result;self.due[key]=now+(2 if result['state']=='online' else 8)
        for key in list(self.results):
            if key not in records:self.results.pop(key,None);self.due.pop(key,None)
        for key,row in records.items():
            if key not in self.pending and now>=self.due.get(key,0) and len(self.pending)<MAX_DEVICES:
                self.pending[key]=(self.pool.submit(self._poll,dict(row)),dict(row))
        out=[]
        for key,row in sorted(records.items(),key=lambda x:(not x[1]['favorite'],x[1]['alias'].casefold())):
            res=dict(self.results.get(key,{'state':'checking'}));age=now-res.get('received',now)
            if res['state']=='online' and age>10:res={'state':'stale','received':res['received']}
            out.append(dict(server_id=key,alias=row['alias'],favorite=row['favorite'],age_s=round(age,1) if 'received' in res else None,**res))
        return out
    def close(self):
        self.closed=True;self.pool.shutdown(wait=False,cancel_futures=True);self.results.clear()
def enroll(link,alias,stop,request=post):
    row,code=parse_link(link)
    result=request(row,'/pair/request',{'code':code,'name':'Fleet observer: '+alias[:40],'server_id':row['server_id']})
    ticket=result['ticket'];deadline=time.monotonic()+105
    while not stop.is_set() and time.monotonic()<deadline:
        r=request(row,'/pair/status',{'ticket':ticket})
        if r['state']=='approved':
            token=r['token'];verified=request(row,'/fleet/metrics',{},token)
            if identity(verified['server_id'])!=row['server_id'] or verified.get('observer_only') is not True:raise TrustError('Target must approve fleet-only scope; revoke unused credential')
            return row,token
        if r['state']!='pending':raise ValueError('Pairing denied or expired')
        stop.wait(1)
    raise ValueError('Pairing cancelled or expired')
