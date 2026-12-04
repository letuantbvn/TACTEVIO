"""Bounded foreground fleet history, alert evaluation and privacy-safe exports."""
from collections import deque
import math,time,json,threading,socket,statistics
from pathlib import Path
from zeroconf import Zeroconf,ServiceBrowser,IPVersion
import smart_connection as SC

METRICS=('cpu','ram','gpu','disk','rx_mbps','tx_mbps','rtt_ms')
DEFAULTS={'cpu':90,'ram':90,'gpu':95,'disk':90,'rtt_ms':250}
STATES={'online','offline','stale','checking','trust error','revoked','denied','upgrade required','rate limited','unavailable','local / live','local / warming_up','local / degraded','local / stale','local / unknown'}
def number(v):
    return v if type(v) in (int,float) and 0<=v<=1e18 and math.isfinite(v) else None
def config(raw):
    out={}
    for k,v in DEFAULTS.items():
        x=number(raw.get(k,v))
        out[k]=x if x is not None and 1<=x<=(5000 if k=='rtt_ms' else 100) else v
    out['enabled']=raw.get('enabled') is True
    out['offline']=raw.get('offline',True) is True
    return out
def load(path):
    try:return config(json.loads(Path(path).read_text('utf-8')))
    except Exception:return config({})
def save(path,c):
    p=Path(path);tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(config(c),indent=2),encoding='utf-8');tmp.replace(p)
class History:
    def __init__(self,settings=None):
        self.settings=config(settings or {});self.samples={};self.events=deque(maxlen=300);self.seen={};self.states={};self.active={};self.streak={};self.reconnects={};self.rtts={};self.last_poll={}
    def configure(self,c):
        self.settings=config(c);self.active.clear();self.streak.clear()
    def _event(self,key,kind,detail,at):
        self.events.append(dict(device=key,kind=kind,detail=detail,at=round(at,1)))
    def update(self,rows,now=None):
        now=time.time() if now is None else now;keys={r['server_id'] for r in rows}
        for k in list(self.samples):
            if k not in keys:
                for d in (self.samples,self.seen,self.states,self.reconnects,self.rtts,self.last_poll):d.pop(k,None)
                for d in (self.active,self.streak):
                    for pair in list(d):
                        if pair[0]==k:d.pop(pair,None)
        for row in rows:
            k=row['server_id'];state=row.get('state','checking');state=state if state in STATES else 'unavailable'
            self.samples.setdefault(k,deque(maxlen=180));self.rtts.setdefault(k,deque(maxlen=60))
            prev=self.states.get(k)
            if prev!=state:
                self._event(k,'connection',state,now)
                if prev not in (None,'checking','online') and state=='online':
                    self.reconnects[k]=self.reconnects.get(k,0)+1;self._event(k,'reconnect','online',now)
                self.states[k]=state
            stamp=row.get('received') if k!='local' else int(now//2)
            # Only once per completed remote poll, and once per 2 seconds locally.
            if stamp is None or stamp==self.seen.get(k):continue
            self.seen[k]=stamp;self.last_poll[k]=now
            valid=state in ('online','local / live');m=row.get('metrics',{}) if valid else {}
            v={x:number(m.get(x)) for x in ('cpu','ram','gpu','disk')}
            for dest,src in [('rx_mbps','network_rx_bps'),('tx_mbps','network_tx_bps')]:
                n=number(m.get(src));v[dest]=n*8/1e6 if n is not None else None
            v['rtt_ms']=number(row.get('rtt_ms')) if state=='online' else None
            if v['rtt_ms'] is not None:self.rtts[k].append(v['rtt_ms'])
            self.samples[k].append(dict(at=round(now,1),**v))
            if not self.settings['enabled']:continue
            for metric in DEFAULTS:
                value=v[metric];limit=self.settings[metric];pair=(k,metric)
                self._evaluate(pair,value is not None and value>=limit,value is not None and value<limit*(.9 if metric=='rtt_ms' else .95),now)
            if k!='local' and self.settings['offline']:
                self._evaluate((k,'connection'),state not in ('online','checking'),state=='online',now)
    def _evaluate(self,pair,high,clear,now):
        if high:
            self.streak[pair]=min(2,self.streak.get(pair,0)+1)
            if self.streak[pair]>=2 and not self.active.get(pair):
                self.active[pair]=True;self._event(pair[0],'alert',pair[1],now)
        else:
            self.streak[pair]=0
            if clear and self.active.pop(pair,False):self._event(pair[0],'recovered',pair[1],now)
    def stats(self,k):
        r=list(self.rtts.get(k,[]))
        return dict(mean=round(statistics.mean(r),1) if r else None,jitter=round(statistics.mean(abs(b-a) for a,b in zip(r,r[1:])),1) if len(r)>1 else None,reconnects=self.reconnects.get(k,0),samples=len(r))
    def export(self):
        # No aliases, identities, addresses, credentials, raw exceptions, or device timestamps.
        ids={k:'PC-'+str(i+1) for i,k in enumerate(self.samples)}
        return {'schema':1,'scope':'current session','generated_at':int(time.time()),'thresholds':dict(self.settings),'devices':[{'device':ids[k],'stats':self.stats(k),'samples':list(self.samples[k])} for k in ids],'events':[dict(e,device=ids[e['device']]) for e in self.events if e['device'] in ids]}

class DiscoveryCache:
    """Untrusted mDNS/UDP hints only; short bounded scan shared by all workers."""
    def __init__(self):self.lock=threading.Lock();self.at=-100;self.rows=[]
    def scan(self):
        with self.lock:
            if time.monotonic()-self.at<12:return list(self.rows)
            found={};guard=threading.Lock();z=None;browser=None
            def add(host,port,id):
                try:
                    import uuid
                    id=str(uuid.UUID(id));port=int(port)
                    if not SC.lan_allowed(host) or not 1<=port<=65535:return
                    with guard:
                        if len(found)<64:found[(host,port,id)]=(host,port,id)
                except Exception:pass
            def handler(zeroconf,service_type,name,state_change):
                try:
                    from zeroconf import ServiceStateChange
                    if state_change not in (ServiceStateChange.Added,ServiceStateChange.Updated):return
                    info=zeroconf.get_service_info(service_type,name,timeout=350)
                    if info:
                        id=info.properties.get(b'id',b'').decode('ascii')
                        for host in info.parsed_addresses(IPVersion.V4Only):add(host,info.port,id)
                except Exception:pass
            try:
                ips=[a for a,_ in SC.interfaces()]
                if ips:
                    z=Zeroconf(interfaces=ips,ip_version=IPVersion.V4Only)
                    browser=ServiceBrowser(z,'_streamdesk._tcp.local.',handlers=[handler])
                with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                    s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1);s.settimeout(.2)
                    for target in {str(n.broadcast_address) for _,n in SC.interfaces()}:
                        try:s.sendto(b'STREAMDESK_DISCOVER_V2',(target,8767))
                        except OSError:pass
                    end=time.monotonic()+1.5
                    while time.monotonic()<end:
                        try:
                            data,addr=s.recvfrom(1024);j=json.loads(data);add(addr[0],j['port'],j['server_id'])
                        except Exception:pass
            except Exception:pass
            finally:
                if browser:
                    try:browser.cancel()
                    except Exception:pass
                if z:
                    try:z.close()
                    except Exception:pass
            with guard:self.rows=list(found.values())
            self.at=time.monotonic();return list(self.rows)
def recover(row,token,fetcher,candidates):
    """Only accept same server ID, verified through existing pin and token."""
    checked=0
    for host,port,id in candidates:
        if id!=row['server_id'] or (host,port)==(row['host'],row['port']):continue
        checked+=1
        if checked>2:break
        try:
            candidate=dict(row,host=host,port=port)
            result=fetcher(candidate,token)
            return dict(result,verified_endpoint=(host,port))
        except Exception:pass
    return None
