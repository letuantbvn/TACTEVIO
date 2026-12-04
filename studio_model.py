"""Shared layout model, independent of UI and transport."""
import copy,uuid,json,re
import dynamic_widgets as DW
import control_engine as CE
from pathlib import Path
DEFAULT_THEME={'background':'#111216','surface':'#17191D','accent':'#F1A85D','text':'#F4F5F7','border':'#363940'}
def theme(page):
    out=dict(DEFAULT_THEME)
    for k,v in page.get('theme',{}).items():
        if k in out and isinstance(v,str) and re.fullmatch('#[0-9a-fA-F]{6}',v):out[k]=v
    return out
def slots(page):
    cols=int(page.get('cols',3));rows=max(int(page.get('rows',4)),(len(page['buttons'])+cols-1)//cols)
    if not 1<=cols<=8 or not 1<=rows<=10:raise ValueError('Grid exceeds 8 columns / 10 rows')
    used=set();result=[]
    for b in page['buttons']:
        w=int(b.get('w',1));h=int(b.get('h',1))
        if not 1<=w<=cols or not 1<=h<=rows:raise ValueError('Invalid widget span')
        def cells(x,y):return {(i,j) for i in range(x,x+w) for j in range(y,y+h)}
        def fits(x,y):return x>=0 and y>=0 and x+w<=cols and y+h<=rows and not cells(x,y)&used
        if 'x' in b and 'y' in b:
            x,y=int(b['x']),int(b['y'])
            if not fits(x,y):raise ValueError('Widget overlaps or exceeds grid')
        else:
            pos=next(((x,y) for y in range(rows) for x in range(cols) if fits(x,y)),None)
            if pos is None:raise ValueError('No room in grid')
            x,y=pos
        used|=cells(x,y);result.append((b,x,y,w,h))
    return cols,rows,result
def normalize(page):
    _,rows,positions=slots(page)
    page['rows']=rows
    for b,x,y,w,h in positions:b.update(x=x,y=y,w=w,h=h)
    return page
def add(page,template,x=None,y=None):
    normalize(page);b=copy.deepcopy(template);b['id']=uuid.uuid4().hex
    for k in ('x','y'):b.pop(k,None)
    if x is not None:b.update(x=x,y=y)
    page['buttons'].append(b)
    try:normalize(page)
    except Exception:page['buttons'].pop();raise
    return b
def move(page,id,x,y,w=None,h=None):
    normalize(page);b=next(b for b in page['buttons'] if b['id']==id);before=dict(b)
    b.update(x=x,y=y,w=b['w'] if w is None else w,h=b['h'] if h is None else h)
    try:slots(page)
    except Exception:b.clear();b.update(before);raise
def validate(pages):
    def walk(page):
        yield page
        for child in page.get('subpages',[]):
            yield from walk(child)
    for workspace in pages:
        for page in walk(workspace):
            slots(page)
            for widget in page.get('buttons',[]):
                CE.validate_button(widget)
    return pages
def button(label,icon,steps=None,kind='button',**kw):
    return dict(label=label,icon=icon,color='#F1A85D',steps=steps or [],kind=kind,**kw)
def hotkey(label,icon,*keys):return button(label,icon,[{'type':'hotkey','keys':list(keys)}])
LIBRARY=[
 hotkey('Copy','copy-outline','CTRL','C'),hotkey('Paste','clipboard-outline','CTRL','V'),hotkey('Save','save-outline','CTRL','S'),hotkey('Undo','reply-outline','CTRL','Z'),
 hotkey('Play / Pause','play-outline','MEDIA_PLAY'),hotkey('Mute','volume-off-outline','VOLUME_MUTE'),
 button('Open app','apps-outline',[{'type':'app','args':['notepad.exe']}]),button('Open website','globe-outline',[{'type':'url','url':'https://example.com'}]),
 button('Master volume','volume-up-outline',kind='slider',target='master'),button('Volume dial','settings-adjust-outline',kind='knob',target='master',dial=CE.DIAL_DEFAULTS),
 button('Touch strip','settings-adjust-outline',kind='slider',target='master',w=2),button('Touch Surface','cursor-outline',kind='touchpad',touch=CE.TOUCH_DEFAULTS,w=2),button('CPU','processor-outline',kind='monitor',metric='cpu'),button('RAM','server-outline',kind='monitor',metric='ram'),button('GPU','chart-pie-outline',kind='monitor',metric='gpu'),
 button('Audio mixer','headphone-outline',kind='audio'),button('Folder','folder-outline',kind='folder',target='Media'),
 button('Macro','lightning-outline',[{'type':'hotkey','keys':['CTRL','S']},{'type':'delay','ms':150}]),
 hotkey('Redo','forward-outline','CTRL','Y'),hotkey('Find','search-outline','CTRL','F'),
 hotkey('Previous track','skip-prev-outline','MEDIA_PREV'),hotkey('Next track','skip-next-outline','MEDIA_NEXT'),
 hotkey('Volume up','volume-up-outline','VOLUME_UP'),hotkey('Volume down','volume-down-outline','VOLUME_DOWN'),
 button('Type text','edit-outline',[{'type':'text','text':'Hello'}]),
 button('Set volume','volume-up-outline',[{'type':'volume','target':'master','value':50}]),
 button('Delay','clock-outline',[{'type':'delay','ms':150}])]

LIBRARY += [
 button('CPU Gauge','processor-outline',kind='dynamic',widget=DW.make('gauge','cpu')),
 button('RAM Progress','server-outline',kind='dynamic',widget=DW.make('progress','ram')),
 button('GPU Temperature','thermometer-outline',kind='dynamic',widget=DW.make('metric','gpu_temp_c')),
 button('Network Download','download-outline',kind='dynamic',widget=DW.make('sparkline','network_rx_bps')),
 button('Disk Usage','hard-drive-outline',kind='dynamic',widget=DW.make('progress','disk')),
 button('Network Status','wifi-outline',kind='dynamic',widget=DW.make('status','network_state')),
 button('PC Uptime','clock-outline',kind='dynamic',widget=DW.make('metric','uptime_s')),
 button('Local Clock','clock-outline',kind='dynamic',widget=DW.make('clock')),
]

def templates():
    groups=[
    ('Figma','figma.exe',[hotkey('Undo','reply-outline','CTRL','Z'),hotkey('Group','stack-outline','CTRL','G'),hotkey('Frame','layout-outline','F'),hotkey('Move','cursor-outline','V'),hotkey('Text','edit-outline','T'),hotkey('Duplicate','copy-outline','CTRL','D')]),
    ('VS Code','code.exe',[hotkey('Save','save-outline','CTRL','S'),hotkey('Quick open','search-outline','CTRL','P'),hotkey('Command palette','apps-outline','CTRL','SHIFT','P'),hotkey('Find','search-outline','CTRL','F'),hotkey('Run debug','play-outline','F5'),hotkey('Format','edit-outline','SHIFT','ALT','F')]),
    ('Office Pro','excel.exe',[hotkey('Copy','copy-outline','CTRL','C'),hotkey('Paste','clipboard-outline','CTRL','V'),hotkey('Save','save-outline','CTRL','S'),hotkey('Find','search-outline','CTRL','F'),hotkey('Undo','reply-outline','CTRL','Z'),hotkey('Filter','filter-outline','CTRL','SHIFT','L')]),
    ('ETS2','eurotrucks2.exe',[hotkey('Lights','lightbulb-outline','L'),hotkey('Engine','power-button-outline','E'),hotkey('Map','map-location-outline','M'),hotkey('Camera 1','camera-outline','1'),hotkey('Camera 2','eye-outline','2'),hotkey('Horn','bullhorn-outline','H')])]
    return [{'name':name,'app':app,'rows':2,'cols':3,'buttons':[dict(b,id=uuid.uuid4().hex) for b in bs]} for name,app,bs in groups]
