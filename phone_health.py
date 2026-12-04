"""Bounded opt-in phone health reports. No persistent device telemetry."""
import threading,time,math
LOCK=threading.Lock()
REPORTS={}
def validate(data):
    level=data.get('level');temp=data.get('temperature');charging=data.get('charging')
    if type(level)!=int or not 0<=level<=100:raise ValueError('Invalid battery level')
    if temp is not None and (type(temp) not in (float,int) or not math.isfinite(temp) or not -40<=temp<=100):raise ValueError('Invalid battery temperature')
    if type(charging)!=bool:raise ValueError('Invalid charging state')
    transport=data.get('transport')
    if transport not in ('USB','LAN'):raise ValueError('Invalid transport')
    return dict(level=level,temperature=temp,charging=charging,transport=transport)
def update(key,data):
    row=validate(data)
    with LOCK:
        now=time.monotonic()
        for k in list(REPORTS):
            if now-REPORTS[k]['received']>180:REPORTS.pop(k)
        if len(REPORTS)>=100 and key not in REPORTS:raise ValueError('Report capacity reached')
        REPORTS[key]=dict(row,received=now)
def remove(key):
    with LOCK:REPORTS.pop(key,None)
def snapshot(devices):
    with LOCK:
        now=time.monotonic();rows=[]
        for k,r in REPORTS.items():
            if k not in devices or now-r['received']>90:continue
            rows.append(dict(name=devices[k].get('name','Android'),**{x:v for x,v in r.items() if x!='received'},age=int(now-r['received'])))
        return rows
