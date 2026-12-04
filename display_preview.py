"""Read-only live preview data for the local designer. No commands or fake metrics."""
import time,datetime,math
import dashboard_metrics as DM
import advanced_display as D
import phone_health as PH

def number(m,key,unit=''):
    v=m.get(key)
    return f'{v:.1f}{unit}' if type(v) in (int,float) and math.isfinite(v) and v>=0 else '—'
def sample(cfg,devices,kinds):
    m=DM.public_snapshot()
    if not m.get('timestamp_ms') or time.time()*1000-m['timestamp_ms']>10000:m={}
    return {'monitor':m,'media':D.media() if 'media' in kinds and cfg['media_enabled'] else {},
            'weather':D.weather(cfg['weather']) if 'weather' in kinds and cfg['weather']['enabled'] else {},
            'phones':PH.snapshot(devices) if 'phone' in kinds else []}
def values(kind,data):
    m=data.get('monitor',{});media=data.get('media',{});weather=data.get('weather',{})
    if kind in D.PRODUCTIVITY:return ('Local on phone','Open widget on Android') if kind in ('timer','checklist','note') else ('On demand','Requires paired phone and PC consent')
    if kind=='clock':
        n=datetime.datetime.now();return n.strftime('%H:%M'),n.strftime('%A, %d %B')
    if kind=='media':
        if media.get('status')!='ready':return 'No live media',media.get('status','Disabled')
        return media.get('title') or '—',media.get('artist') or media.get('source','')
    if kind=='weather':
        if weather.get('status')!='ready':return '—',weather.get('status','Disabled')
        return number(weather,'temperature',' °C') if weather['temperature']>=0 else f"{weather['temperature']:.1f} °C",weather.get('description','')+' / Open-Meteo'
    if kind=='phone':
        rows=data.get('phones',[])
        if len(rows)!=1:return '—','No recent phone report' if not rows else 'Multiple phones — select on device'
        r=rows[0];return str(r['level'])+'%',('Charging' if r['charging'] else 'Battery')+' / '+(str(r['temperature'])+' °C' if r['temperature'] is not None else '—')
    if kind=='cpu':return number(m,'cpu','%'),'Processor load'
    if kind=='gpu':return number(m,'gpu','%'),number(m,'gpu_temp_c',' °C')
    if kind=='ram':return number(m,'ram_used_gb',' GB'),'of '+number(m,'ram_total_gb',' GB')
    if kind=='disk':return number(m,'disk','%'),'Disk usage'
    if kind=='network':
        return number({'rx':m['network_rx_bps']*8/1000000} if m.get('network_rx_bps') is not None else {},'rx',' Mb/s'),'Download'
    return '—','Unavailable'
