"""Opt-in COM integration, active objects only, on separate STA workers.
No document names/content, macros, arbitrary scripts, mail send or automatic saves."""
import threading,time,uuid
import local_bridge as B
import integrations as I
PROG={'word':'Word.Application','excel':'Excel.Application','powerpoint':'PowerPoint.Application','illustrator':'Illustrator.Application','outlook':'Outlook.Application'}
PROCESSES={'word':'winword.exe','excel':'excel.exe','powerpoint':'powerpnt.exe','illustrator':'illustrator.exe','outlook':'outlook.exe'}
def active(app):
    import comtypes.client
    return comtypes.client.GetActiveObject(PROG[app],dynamic=True)
def uniform(values):
    values=list(values)
    return values[0] if values and all(v==values[0] for v in values) else None
def state(app,a):
    if app=='outlook':return {'explorer_open':a.ActiveExplorer() is not None}
    if app=='word':
        if a.Documents.Count<1:return {'document_open':False}
        s=a.Selection;return {'document_open':True,'bold':s.Font.Bold==-1,'italic':s.Font.Italic==-1,'font_size':float(s.Font.Size) if 1<=s.Font.Size<=400 else None}
    if app=='excel':
        if a.Workbooks.Count<1:return {'document_open':False}
        r=a.Selection
        return {'document_open':True,'selection':min(int(r.CountLarge),10000000),'bold':bool(r.Font.Bold) if r.Font.Bold is not None else None,'font_size':float(r.Font.Size) if r.Font.Size is not None else None,'sheet_index':int(a.ActiveSheet.Index),'sheet_count':int(a.ActiveWorkbook.Worksheets.Count)}
    if app=='powerpoint':
        if a.Presentations.Count<1:return {'document_open':False}
        d=a.ActivePresentation;show=a.SlideShowWindows.Count>0
        n=int(a.SlideShowWindows.Item(1).View.CurrentShowPosition) if show else int(a.ActiveWindow.View.Slide.SlideIndex)
        return {'document_open':True,'slide':n,'slides':int(d.Slides.Count),'slideshow':bool(show)}
    if a.Documents.Count<1:return {'document_open':False}
    d=a.ActiveDocument;sel=d.Selection
    try:items=list(sel)[:100] if sel is not None else []
    except TypeError:items=[]
    return {'document_open':True,'selection':len(items),'opacity':uniform(float(x.Opacity) for x in items),'artboards':int(d.Artboards.Count),'artboard':int(d.Artboards.GetActiveArtboardIndex())+1}
def invoke(app,a,op,p):
    B.validate_action(app,op,p)
    if app=='word':
        if a.Documents.Count<1:raise ValueError('No document')
        s=a.Selection
        if op=='bold':s.Font.Bold=0 if s.Font.Bold==-1 else -1
        elif op=='italic':s.Font.Italic=0 if s.Font.Italic==-1 else -1
        elif op=='font_size':s.Font.Size=p['value']
        elif op in ('align_left','align_center','align_right'):s.ParagraphFormat.Alignment={'align_left':0,'align_center':1,'align_right':2}[op]
        else:raise ValueError('Unsupported')
    elif app=='excel':
        if a.Workbooks.Count<1:raise ValueError('No workbook')
        r=a.Selection
        if int(r.CountLarge)>10000:raise ValueError('Select at most 10000 cells')
        if op=='bold':r.Font.Bold=not bool(r.Font.Bold)
        elif op=='font_size':r.Font.Size=p['value']
        elif op=='wrap':r.WrapText=not bool(r.WrapText)
        elif op in ('sheet_next','sheet_prev'):
            w=a.ActiveWorkbook;n=int(a.ActiveSheet.Index)+(1 if op=='sheet_next' else -1)
            if not 1<=n<=w.Worksheets.Count:raise ValueError('Sheet out of range')
            w.Worksheets.Item(n).Activate()
        else:raise ValueError('Unsupported')
    elif app=='outlook':
        e=a.ActiveExplorer()
        if e is None:raise ValueError('No active Explorer')
        e.CurrentFolder=a.Session.GetDefaultFolder({'mail':6,'calendar':9,'people':10,'tasks':13}[op])
    elif app=='powerpoint':
        if a.Presentations.Count<1:raise ValueError('No presentation')
        if a.SlideShowWindows.Count>0:
            v=a.SlideShowWindows.Item(1).View
            if op=='slide_next':v.Next()
            elif op=='slide_prev':v.Previous()
            elif op=='slide_first':v.First()
            elif op=='slide_last':v.Last()
            elif op=='black_screen':v.State=3 if int(v.State)!=3 else 1
            else:raise ValueError('Unsupported')
        else:
            if op=='black_screen':raise ValueError('Start slideshow locally')
            v=a.ActiveWindow.View;count=int(a.ActivePresentation.Slides.Count);n=int(v.Slide.SlideIndex)
            n={'slide_next':n+1,'slide_prev':n-1,'slide_first':1,'slide_last':count}[op]
            if not 1<=n<=count:raise ValueError('Slide out of range')
            v.GotoSlide(n)
    else:
        if a.Documents.Count<1:raise ValueError('No document')
        d=a.ActiveDocument
        if op in ('artboard_next','artboard_prev'):
            n=int(d.Artboards.GetActiveArtboardIndex())+(1 if op=='artboard_next' else -1)
            if not 0<=n<d.Artboards.Count:raise ValueError('Artboard out of range')
            d.Artboards.SetActiveArtboardIndex(n)
        else:
            sel=d.Selection;items=list(sel) if sel is not None else []
            if not 1<=len(items)<=100:raise ValueError('Select 1–100 objects')
            if op=='opacity':
                for x in items:x.Opacity=p['value']
            elif op=='stroke_width':
                # Only paths with a stroke property; avoid partial updates where possible.
                if not all(hasattr(x,'StrokeWidth') for x in items):raise ValueError('Path selection required')
                for x in items:x.StrokeWidth=p['value']
            else:raise ValueError('Unsupported')
class Workers:
    def __init__(self):self.jobs={}
    def arm(self,app):
        if app not in PROG:raise ValueError('Unsupported COM host')
        self.stop(app)
        old=self.jobs.get(app)
        if old and old[1].is_alive():raise RuntimeError('Previous COM worker still closing')
        secret=B.HUB.arm(app);stop=threading.Event();t=threading.Thread(target=self.run,args=(app,secret,stop),daemon=True);self.jobs[app]=(stop,t);t.start()
    def stop(self,app):
        B.HUB.disarm(app);item=self.jobs.get(app)
        if item:
            item[0].set();item[1].join(.15)
            if not item[1].is_alive():self.jobs.pop(app,None)
    def stop_all(self):
        for app in list(self.jobs):self.stop(app)
    def run(self,app,secret,stop):
        import comtypes
        comtypes.CoInitialize()
        client=uuid.uuid4().hex;ack=None
        try:
            while not stop.is_set():
                try:
                    a=active(app);s=state(app,a);s['focused']=I.foreground()==PROCESSES[app]
                except Exception:
                    stop.wait(.7);continue
                try:
                    reply=B.HUB.poll(app,secret,{'client':client,'state':s,'ack':ack});ack=None
                except PermissionError:break
                if (c:=reply.get('command')) is not None:
                    status='failed'
                    try:
                        if stop.is_set() or I.foreground()!=PROCESSES[app]:raise RuntimeError('Focus changed')
                        invoke(app,a,c['op'],c['params']);status='ok'
                    except Exception:pass
                    ack={'id':c['id'],'status':status}
                a=None;stop.wait(.6)
        finally:comtypes.CoUninitialize()
WORKERS=Workers()
