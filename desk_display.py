"""Desk Display configuration and on-demand Windows GSMTC sampler."""
import base64, copy, io, json, os, pathlib, re, subprocess, threading, time
from PIL import Image

KINDS = ('clock','media','cpu','gpu','ram','network','disk')
COLORS = dict(zip(KINDS, ('#73d8b6','#b5a5ef','#73d8b6','#b4d779','#b5a5ef','#efba69','#67b9df')))
def widget(kind, weight=1):
    return dict(kind=kind, weight=weight, color=COLORS[kind])
def default():
    return {'pages':[{'name':'Overview','rows':[[widget('clock'),widget('media')],[widget(k) for k in ('cpu','gpu','ram','network')]]}], 'media_enabled':True}
def validate(data):
    if not isinstance(data,dict): raise ValueError('Invalid configuration')
    pages=data.get('pages')
    if not isinstance(pages,list) or not 1<=len(pages)<=8: raise ValueError('1–8 pages required')
    result=[]
    for page in pages:
        name=page.get('name','').strip()[:40]; rows=page.get('rows')
        if not name or not isinstance(rows,list) or not 1<=len(rows)<=3: raise ValueError('Invalid page')
        clean=[]
        for row in rows:
            if not isinstance(row,list) or not 1<=len(row)<=4: raise ValueError('1–4 widgets per row')
            out=[]
            for item in row:
                k=item.get('kind'); w=item.get('weight',1); c=item.get('color','')
                if k not in KINDS or type(w)!=int or not 1<=w<=4 or not isinstance(c,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',c): raise ValueError('Invalid widget')
                out.append(dict(kind=k,weight=w,color=c))
            clean.append(out)
        result.append(dict(name=name,rows=clean))
    return dict(pages=result,media_enabled=data.get('media_enabled') is True)
def load(root):
    try:return validate(json.loads((root/'desk_display.json').read_text('utf-8')))
    except (OSError,ValueError,TypeError,AttributeError):return default()
def save(root,data):
    data=validate(data); path=root/'desk_display.json'; tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8'); os.replace(tmp,path)

PS=r'''
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$propsType=[Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]
$streamType=[Windows.Storage.Streams.IRandomAccessStreamWithContentType,Windows.Storage.Streams,ContentType=WindowsRuntime]
$null=[Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1 } | Select-Object -First 1
function Await($op,$type) {
    $task=$asTask.MakeGenericMethod($type).Invoke($null,@($op))
    if (-not $task.Wait(4000)) {throw 'WinRT timeout'}
    $task.Result
}
$m=Await ($managerType::RequestAsync()) $managerType
$sessions=@($m.GetSessions() | ForEach-Object {[string]$_.SourceAppUserModelId})
$s=$m.GetCurrentSession()
if ($selected) {$s=$m.GetSessions() | Where-Object {$_.SourceAppUserModelId -eq $selected} | Select-Object -First 1}
if ($null -eq $s) { @{status='idle';sources=$sessions} | ConvertTo-Json -Compress; exit }
$p=Await ($s.TryGetMediaPropertiesAsync()) $propsType
$t=$s.GetTimelineProperties(); $state=[string]$s.GetPlaybackInfo().PlaybackStatus
$pos=$t.Position.TotalSeconds
if ($state -eq 'Playing') {$pos += [Math]::Max(0,([DateTimeOffset]::Now-$t.LastUpdatedTime).TotalSeconds)}
$r=@{sources=$sessions;seekable=$s.GetPlaybackInfo().Controls.IsPlaybackPositionEnabled;sampled_at=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();status='ready';title=[string]$p.Title;artist=[string]$p.Artist;album=[string]$p.AlbumTitle;source=[string]$s.SourceAppUserModelId;playing=($state -eq 'Playing');position=[Math]::Max(0,$pos-$t.StartTime.TotalSeconds);duration=[Math]::Max(0,($t.EndTime-$t.StartTime).TotalSeconds)}
$r | ConvertTo-Json -Compress
try {
 if ($null -ne $p.Thumbnail) {
  $stream=Await ($p.Thumbnail.OpenReadAsync()) $streamType
  try {
   $random=[Windows.Storage.Streams.IRandomAccessStream,Windows.Storage.Streams,ContentType=WindowsRuntime]
   $size=$random.GetProperty('Size').GetValue($stream)
   if ($size -gt 0 -and $size -le 2097152) {
    $input=$random.GetMethod('GetInputStreamAt').Invoke($stream,@([uint64]0))
    $readerType=[Windows.Storage.Streams.DataReader,Windows.Storage.Streams,ContentType=WindowsRuntime]
    $reader=$readerType.GetConstructors()[0].Invoke(@($input))
    $n=Await ($reader.LoadAsync([uint32]$size)) ([uint32])
    if($n -eq $size){$bytes=New-Object byte[] $n; $reader.ReadBytes($bytes); $r.art=[Convert]::ToBase64String($bytes)}
   }
  } finally {}
 }
} catch {}
if ($r.art) {@{art=$r.art} | ConvertTo-Json -Compress}
'''
def read_media(source=""):
    if os.name!='nt':return {'status':'unavailable'}
    try:
        shell=pathlib.Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
        try:raw=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(("$selected=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+base64.b64encode(source.encode()).decode()+"'))\n"+PS).encode('utf-16le')).decode()],capture_output=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW,check=True).stdout
        except subprocess.TimeoutExpired as e:raw=e.stdout or b''
        if len(raw)>3000000:raise ValueError('Large media response')
        lines=raw.decode('utf-8-sig').splitlines();d=json.loads(lines[0])
        if len(lines)>1:
            try:d.update(json.loads(lines[1]))
            except ValueError:pass
        sources=[x[:240] for x in d.get('sources',[]) if isinstance(x,str)][:20] if isinstance(d.get('sources'),list) else []
        if d.get('status')!='ready':return {'status':'idle','sources':sources}
        r={k:str(d.get(k,'') or '')[:240] for k in ('title','artist','album','source')}
        r.update(sources=sources,seekable=d.get('seekable') is True,sampled_at=int(d.get('sampled_at',time.time()*1000)),status='ready',playing=bool(d.get('playing')),duration=max(0,min(86400,float(d.get('duration',0)))),position=max(0,min(86400,float(d.get('position',0)))))
        if r['duration']:r['position']=min(r['position'],r['duration'])
        try:
            if d.get('art'):
                with Image.open(io.BytesIO(base64.b64decode(d['art'],validate=True))) as img:
                    if img.width*img.height>16000000:raise ValueError('Artwork too large')
                    img.thumbnail((192,192)); out=io.BytesIO();img.convert('RGB').save(out,'JPEG',quality=82)
                    encoded=base64.b64encode(out.getvalue()).decode()
                    if len(encoded)<48000:r['art']=encoded
        except Exception:pass
        return r
    except Exception:return {'status':'unavailable'}
_lock=threading.Lock(); _state={'status':'loading'}; _last=0; _busy=False
def _refresh():
    global _state,_last,_busy
    try: value=read_media()
    except Exception:value={'status':'unavailable'}
    with _lock:_state=value;_last=time.monotonic();_busy=False
def media():
    global _busy
    with _lock:
        now=time.monotonic()
        if not _busy and now-_last>=4:
            _busy=True;threading.Thread(target=_refresh,daemon=True).start()
        result=copy.deepcopy(_state) if now-_last<20 else {'status':'loading'}
        stamp=result.pop('sampled_at',None)
        if stamp and result.get('playing'):
            result['position']+=max(0,min(20,time.time()-stamp/1000))
            if result.get('duration'):result['position']=min(result['position'],result['duration'])
        return result
