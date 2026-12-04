"""V3.7 normalized canvas model; local-only configuration and opt-in weather."""
import copy,json,math,os,re,threading,time,urllib.request,urllib.parse
import desk_display as legacy
PRODUCTIVITY=('timer','checklist','note','dock','share')
KINDS=legacy.KINDS+('weather','phone')+PRODUCTIVITY
COLORS={**legacy.COLORS,'weather':'#76c9ed','phone':'#73d8b6','timer':'#f1a85d','checklist':'#73d8b6','note':'#b5a5ef','dock':'#76c9ed','share':'#b5a5ef'}
def integer(v,lo,hi):
    if type(v)!=int or not lo<=v<=hi:raise ValueError('Invalid integer')
    return v
def color(v):
    if not isinstance(v,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',v):raise ValueError('Invalid color')
    return v
def string(v,n):
    if not isinstance(v,str) or len(v)>n:raise ValueError('Invalid text')
    return v.strip()
def tile(kind,x,y,w,h):
    return dict(kind=kind,x=x,y=y,w=w,h=h,color=COLORS[kind],background='#17191f',opacity=100,radius=12,font=100)
def migrate(cfg):
    pages=[]
    for p in cfg['pages']:
        widgets=[];rows=p['rows'];y=0
        for i,row in enumerate(rows):
            h=(i+1)*1000//len(rows)-y;total=sum(w['weight'] for w in row);x=0;acc=0
            for w in row:
                acc+=w['weight'];right=acc*1000//total;t=tile(w['kind'],x,y,right-x,h);t['color']=w['color'];widgets.append(t);x=right
            y+=h
        pages.append(dict(name=p['name'],match='',widgets=widgets))
    return dict(schema=37,pages=pages,media_enabled=cfg['media_enabled'],oled=False,dim_seconds=120,weather={'enabled':False,'label':'','lat':0,'lon':0},profiles={})
def template(name):
    if name=='Monitor':return dict(name='Monitor',match='',widgets=[tile(k,(i%3)*333,(i//3)*500,333,500) for i,k in enumerate(('cpu','gpu','ram','network','disk','clock'))])
    if name=='Music':return dict(name='Music',match='',widgets=[tile('media',0,0,650,1000),tile('clock',650,0,350,500),tile('weather',650,500,350,500)])
    if name=='Productivity':return dict(name='Productivity',match='',widgets=[tile(k,(i%3)*333,(i//3)*500,333,500) for i,k in enumerate(('timer','checklist','note','dock','share','clock'))])
    return migrate(legacy.default())['pages'][0]
def portrait_layout(widgets):
    # Independent copy of every widget; distribute into at most six rows.
    ws=copy.deepcopy(widgets);cols=2 if len(ws)<=12 else 3
    rows=(len(ws)+cols-1)//cols
    for i,t in enumerate(ws):
        row,col=divmod(i,cols);count=min(cols,len(ws)-row*cols)
        x=col*1000//count;y=row*1000//rows
        t.update(x=x,y=y,w=(col+1)*1000//count-x,h=(row+1)*1000//rows-y)
    return ws
def validate_widgets(ws):
    if not isinstance(ws,list) or not 1<=len(ws)<=16:raise ValueError('1–16 widgets per orientation')
    clean=[]
    for t in ws:
        k=t['kind']
        if k not in KINDS:raise ValueError('Unknown widget')
        x=integer(t['x'],0,900);y=integer(t['y'],0,850);w=integer(t['w'],100,1000-x);h=integer(t['h'],150,1000-y)
        item=dict(kind=k,x=x,y=y,w=w,h=h,color=color(t['color']),background=color(t['background']),opacity=integer(t['opacity'],10,100),radius=integer(t['radius'],0,32),font=integer(t['font'],60,150))
        if 'stack' in t:
            stack=t['stack']
            if not isinstance(stack,list) or not 2<=len(stack)<=6 or any(not isinstance(v,str) or v not in KINDS for v in stack) or len(set(stack))!=len(stack) or k!=stack[0]:raise ValueError('Stack needs 2–6 unique widgets; first matches kind')
            interval=integer(t.get('interval',0),0,60)
            if interval and interval<10:raise ValueError('Stack interval must be Off or 10–60 seconds')
            item.update(stack=list(stack),interval=interval)
        clean.append(item)
    return clean
def validate(data):
    if not isinstance(data,dict) or data.get('schema')!=37:raise ValueError('Expected schema 37')
    pages=data.get('pages')
    if not isinstance(pages,list) or not 1<=len(pages)<=8:raise ValueError('1–8 pages')
    result=[]
    for p in pages:
        name=string(p['name'],40)
        if not name or any(q['name']==name for q in result):raise ValueError('Unique nonempty page names required')
        clean=validate_widgets(p['widgets'])
        portrait=validate_widgets(p.get('portrait_widgets',portrait_layout(clean)))
        result.append(dict(name=name,match=string(p.get('match',''),80),widgets=clean,portrait_widgets=portrait))
    orientation=data.get('orientation','landscape')
    if orientation not in ('landscape','portrait','auto'):raise ValueError('Invalid orientation')
    weather=data.get('weather',{});lat=weather.get('lat',0);lon=weather.get('lon',0)
    if type(lat) not in (float,int) or type(lon) not in (float,int) or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('Invalid weather coordinates')
    profiles=data.get('profiles',{})
    if not isinstance(profiles,dict) or len(profiles)>100:raise ValueError('Invalid profiles')
    names={p['name'] for p in result};profiles={k:v for k,v in profiles.items() if isinstance(k,str) and re.fullmatch(r'[a-f0-9]{64}',k) and isinstance(v,list) and all(isinstance(n,str) and n in names for n in v) and v and len(v)==len(set(v))}
    return dict(schema=37,pages=result,orientation=orientation,media_enabled=data.get('media_enabled') is True,oled=data.get('oled') is True,dim_seconds=integer(data.get('dim_seconds',120),30,1800),weather=dict(enabled=weather.get('enabled') is True,label=string(weather.get('label',''),60),lat=lat,lon=lon),profiles=profiles)
def load(root):
    try:return validate(json.loads((root/'advanced_display.json').read_text('utf-8')))
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return validate(migrate(legacy.load(root)))
def save(root,data):
    data=validate(data);path=root/'advanced_display.json';tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8');os.replace(tmp,path)
def public(cfg,device,pro=False,productivity=False):
    names=cfg['profiles'].get(device);pages=cfg['pages']
    if names:pages=[next(p for p in pages if p['name']==n) for n in names]
    pages=copy.deepcopy(pages)
    if not productivity:
        for p in pages:
            for field in ('widgets','portrait_widgets'):
                for t in p.get(field,[]):
                    stack=[k for k in t.get('stack',[t['kind']]) if k not in PRODUCTIVITY]
                    t['kind']=stack[0] if stack else 'clock'
                    if len(stack)>=2:t['stack']=stack
                    else:t.pop('stack',None);t.pop('interval',None)
    if pro:return dict(schema=37,pages=pages,orientation=cfg.get('orientation','landscape'),oled=cfg['oled'],dim_seconds=cfg['dim_seconds'])
    # Older Android clients see the first stack item and landscape layout only.
    basic=[dict(name=p['name'],match=p['match'],widgets=[{k:v for k,v in t.items() if k not in ('stack','interval')} for t in p['widgets']]) for p in pages]
    return dict(schema=37,pages=basic,oled=cfg['oled'],dim_seconds=cfg['dim_seconds'])
def has_kind(layout,kind):
    return any(kind in t.get('stack',[t['kind']]) for p in layout['pages'] for field in ('widgets','portrait_widgets') for t in p.get(field,[]))
_lock=threading.Lock();_weather={};_pending=set()
def description(c):
    if c==0:return 'Clear'
    if c<=3:return 'Cloudy'
    if c in (45,48):return 'Fog'
    if 51<=c<=57:return 'Drizzle'
    if 61<=c<=67 or 80<=c<=82:return 'Rain'
    if 71<=c<=77 or 85<=c<=86:return 'Snow'
    if c>=95:return 'Thunderstorm'
    return 'Unknown'
def fetch_weather(lat,lon):
    url='https://api.open-meteo.com/v1/forecast?'+urllib.parse.urlencode(dict(latitude=lat,longitude=lon,current='temperature_2m,weather_code,relative_humidity_2m',timezone='auto'))
    with urllib.request.urlopen(url,timeout=8) as response:
        data=json.loads(response.read(65537))
    c=data['current'];temp=float(c['temperature_2m']);humidity=float(c['relative_humidity_2m'])
    if not math.isfinite(temp) or not math.isfinite(humidity):raise ValueError('Invalid weather')
    return dict(status='ready',temperature=temp,humidity=humidity,description=description(int(c['weather_code'])))
def _refresh(key):
    try:r=fetch_weather(*key)
    except Exception:r={'status':'unavailable'}
    with _lock:
        if len(_weather)>=16:_weather.clear()
        _weather[key]=(time.monotonic(),r);_pending.discard(key)
def weather(cfg):
    if not cfg['enabled']:return {'status':'disabled'}
    key=(round(cfg['lat'],3),round(cfg['lon'],3));now=time.monotonic()
    with _lock:
        stamp,r=_weather.get(key,(0,{'status':'loading'}))
        if now-stamp> (600 if r['status']=='ready' else 60) and key not in _pending and len(_pending)<2:
            _pending.add(key);threading.Thread(target=_refresh,args=(key,),daemon=True).start()
        return dict(r if now-stamp<1200 else {'status':'loading'},label=cfg['label'],provider='Open-Meteo')

# Per-source bounded media cache; client selection never changes Windows' global session.
_media_lock=threading.Lock();_media_cache={};_media_pending=set()
def _read_source(source):
    try:r=legacy.read_media(source)
    except Exception:r={'status':'unavailable'}
    with _media_lock:
        if len(_media_cache)>=8 and source not in _media_cache:_media_cache.pop(min(_media_cache,key=lambda k:_media_cache[k][0]))
        _media_cache[source]=(time.monotonic(),r);_media_pending.discard(source)
def media(source=''):
    if not isinstance(source,str) or len(source)>240:raise ValueError('Invalid source')
    with _media_lock:
        now=time.monotonic();stamp,r=_media_cache.get(source,(0,{'status':'loading'}))
        if now-stamp>=4 and source not in _media_pending and len(_media_pending)<2:
            _media_pending.add(source);threading.Thread(target=_read_source,args=(source,),daemon=True).start()
        result=copy.deepcopy(r) if now-stamp<20 else {'status':'loading'}
        sampled=result.pop('sampled_at',None)
        if sampled and result.get('playing'):
            result['position']+=max(0,min(20,time.time()-sampled/1000))
            if result.get('duration'):result['position']=min(result['position'],result['duration'])
        return result

# Commands are restricted to a known operation and an exact media session.
ACTION_PS=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$propsType=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1 } | Select-Object -First 1
function Await($op,$type) {
 $task=$asTask.MakeGenericMethod($type).Invoke($null,@($op))
 if(-not $task.Wait(1800)){throw 'Timeout'}
 $task.Result
}
$m=Await ($managerType::RequestAsync()) $managerType
$matches=@($m.GetSessions() | Where-Object {$_.SourceAppUserModelId -ceq $req.source})
if($matches.Count -ne 1){throw 'Media source missing or ambiguous'}
$s=$matches[0]
if($req.op -eq 'seek'){
 $p=Await ($s.TryGetMediaPropertiesAsync()) $propsType
 if($p.Title -cne $req.title){throw 'Track changed'}
 $t=$s.GetTimelineProperties()
 if(-not $s.GetPlaybackInfo().Controls.IsPlaybackPositionEnabled -or $req.position -gt ($t.EndTime-$t.StartTime).TotalSeconds){throw 'Seek unavailable'}
 $ticks=[int64]($t.StartTime.Ticks + [double]$req.position*10000000)
}
if([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() -gt $req.expires){throw 'Expired'}
switch($req.op){
 'seek' {$ok=Await ($s.TryChangePlaybackPositionAsync($ticks)) ([bool])}
 'toggle' {$ok=Await ($s.TryTogglePlayPauseAsync()) ([bool])}
 'next' {$ok=Await ($s.TrySkipNextAsync()) ([bool])}
 'previous' {$ok=Await ($s.TrySkipPreviousAsync()) ([bool])}
}
@{ok=$ok} | ConvertTo-Json -Compress
'''
def media_action(data, expires):
    import base64,subprocess,pathlib
    op=data.get('op');source=string(data.get('source',''),240)
    if op not in ('seek','toggle','next','previous') or not source:raise ValueError('Invalid media action')
    req={'op':op,'source':source,'expires':expires}
    if op=='seek':
        pos=data.get('position')
        if type(pos) not in (int,float) or not math.isfinite(pos) or not 0<=pos<=86400:raise ValueError('Invalid seek position')
        req.update(position=pos,title=string(data.get('title',''),240))
    encoded=base64.b64encode(json.dumps(req).encode()).decode()
    ps="$req=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+encoded+"')) | ConvertFrom-Json\n"+ACTION_PS
    shell=pathlib.Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    try:
        r=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(ps.encode('utf-16le')).decode()],capture_output=True,timeout=6,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
        ok=json.loads(r.stdout.decode('utf-8-sig')).get('ok') is True
    except Exception:ok=False
    if ok:
        with _media_lock:_media_cache.clear()
    return ok
