"""Curated Windows shortcut packs; actions are guarded at dispatch, never background injected."""
import uuid
import copy
APPS={
 'obs':('OBS Studio',('obs64.exe','obs32.exe'),'video-outline','#a7aab5'),
 'figma':('Figma',('figma.exe',),'figma-outline','#a394eb'),
 'photoshop':('Photoshop',('photoshop.exe',),'adobe-photoshop-outline','#31a8ff'),
 'illustrator':('Illustrator',('illustrator.exe',),'adobe-illustrator-outline','#ff9a00'),
 'blender':('Blender',('blender.exe',),'apps-outline','#ea7600'),
 'vscode':('VS Code',('code.exe','code - insiders.exe'),'edit-outline','#007acc'),
 'ets2':('ETS2 / ATS',('eurotrucks2.exe','amtrucks.exe'),'map-location-outline','#77cba0'),
 'word':('Word',('winword.exe',),'edit-outline','#4472c4'),
 'excel':('Excel',('excel.exe',),'apps-outline','#21a366'),
 'powerpoint':('PowerPoint',('powerpnt.exe',),'desktop-outline','#d24726'),
 'outlook':('Outlook',('outlook.exe','olk.exe'),'apps-outline','#0078d4'),
}
# Only chord keys available in the existing Windows VK table. Labels are editable.
# Figma and Adobe use Windows shortcuts; Blender defaults assume pointer in relevant editor.
PACKS=[
 ('Figma Design Pro','figma',[
 ('Move','cursor-outline','V'),('Frame','layout-outline','F'),('Rectangle','apps-outline','R'),('Ellipse','apps-outline','O'),('Pen','edit-outline','P'),('Text','edit-outline','T'),('Auto layout','layout-outline','SHIFT A'),('Group','stack-outline','CTRL G'),('Ungroup','stack-outline','CTRL SHIFT G'),('Duplicate','copy-outline','CTRL D'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL SHIFT Z'),('Zoom selection','search-outline','SHIFT 2'),('Zoom fit','search-outline','SHIFT 1'),('Quick actions','search-outline','CTRL /'),('Export','file-download-outline','CTRL SHIFT E')]),
 ('Figma Layers','figma',[
 ('Group','stack-outline','CTRL G'),('Ungroup','stack-outline','CTRL SHIFT G'),('Create component','apps-outline','CTRL ALT K'),('Duplicate','copy-outline','CTRL D'),('Lock','lock-outline','CTRL SHIFT L'),('Visibility','eye-outline','CTRL SHIFT H'),('Rename','edit-outline','CTRL R'),('Select all','checked-box-outline','CTRL A'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL SHIFT Z'),('Copy','copy-outline','CTRL C'),('Paste','clipboard-outline','CTRL V')]),
 ('Photoshop Creative Pro','photoshop',[
 ('Move','cursor-outline','V'),('Brush','edit-outline','B'),('Eraser','edit-outline','E'),('Crop','layout-outline','C'),('Marquee','apps-outline','M'),('Lasso','cursor-outline','L'),('Text','edit-outline','T'),('Zoom','search-outline','Z'),('New layer','stack-outline','CTRL SHIFT N'),('Duplicate layer','copy-outline','CTRL J'),('Free transform','settings-adjust-outline','CTRL T'),('Deselect','checked-box-outline','CTRL D'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL SHIFT Z'),('Fit canvas','image-outline','CTRL 0'),('Save','save-outline','CTRL S')]),
 ('Photoshop Brush & Layers','photoshop',[
 ('Brush smaller','edit-outline','LBRACKET'),('Brush larger','edit-outline','RBRACKET'),('Softer','edit-outline','SHIFT LBRACKET'),('Harder','edit-outline','SHIFT RBRACKET'),('Swap colors','palette-outline','X'),('Default colors','palette-outline','D'),('New layer','stack-outline','CTRL SHIFT N'),('Duplicate','copy-outline','CTRL J'),('Group layers','folder-outline','CTRL G'),('Select all','checked-box-outline','CTRL A'),('Undo','reply-outline','CTRL Z'),('Deselect','checked-box-outline','CTRL D')]),
 ('Illustrator Vector Pro','illustrator',[
 ('Selection','cursor-outline','V'),('Direct select','cursor-outline','A'),('Pen','edit-outline','P'),('Type','edit-outline','T'),('Rectangle','apps-outline','M'),('Ellipse','apps-outline','L'),('Brush','edit-outline','B'),('Artboard','layout-outline','SHIFT O'),('Group','stack-outline','CTRL G'),('Ungroup','stack-outline','CTRL SHIFT G'),('Outline view','eye-outline','CTRL Y'),('Fit artboard','search-outline','CTRL 0'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL SHIFT Z'),('Copy','copy-outline','CTRL C'),('Save','save-outline','CTRL S')]),
 ('Illustrator Appearance','illustrator',[
 ('Swap fill/stroke','palette-outline','SHIFT X'),('Default colors','palette-outline','D'),('Fill/stroke focus','palette-outline','X'),('No fill/stroke','palette-outline','SLASH'),('Scale','settings-adjust-outline','S'),('Rotate','refresh-outline','R'),('Reflect','settings-adjust-outline','O'),('Hand','cursor-outline','H'),('Zoom','search-outline','Z'),('Lock selection','lock-outline','CTRL 2'),('Unlock all','lock-outline','CTRL ALT 2'),('Deselect','checked-box-outline','CTRL SHIFT A')]),
 ('Blender Modeling Pro','blender',[
 ('Move','cursor-outline','G'),('Rotate','refresh-outline','R'),('Scale','settings-adjust-outline','S'),('Edit mode','edit-outline','TAB'),('Extrude','stack-outline','E'),('Inset','layout-outline','I'),('Bevel','edit-outline','CTRL B'),('Loop cut','edit-outline','CTRL R'),('Duplicate','copy-outline','SHIFT D'),('Search','search-outline','F3'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL SHIFT Z'),('Front view','desktop-outline','NUM1'),('Top view','desktop-outline','NUM7'),('Camera view','camera-outline','NUM0'),('Frame selected','search-outline','NUMDECIMAL')]),
 ('Blender Animation','blender',[
 ('Play / pause','play-outline','SPACE'),('Previous frame','skip-prev-outline','LEFT'),('Next frame','skip-next-outline','RIGHT'),('First frame','skip-prev-outline','SHIFT LEFT'),('Last frame','skip-next-outline','SHIFT RIGHT'),('Insert keyframe','add-outline','I'),('Search','search-outline','F3'),('Undo','reply-outline','CTRL Z'),('Save','save-outline','CTRL S'),('Render image','image-outline','F12'),('Render animation','video-outline','CTRL F12'),('Cancel','pause-outline','ESC')]),
 ('VS Code Developer Pro','vscode',[
 ('Command palette','apps-outline','CTRL SHIFT P'),('Quick open','search-outline','CTRL P'),('Save','save-outline','CTRL S'),('Save all','save-outline','CTRL K, S'),('Find','search-outline','CTRL F'),('Search workspace','search-outline','CTRL SHIFT F'),('Format document','edit-outline','SHIFT ALT F'),('Toggle comment','edit-outline','CTRL SLASH'),('Explorer','folder-outline','CTRL SHIFT E'),('Source control','stack-outline','CTRL SHIFT G'),('Terminal','desktop-outline','CTRL BACKTICK'),('Problems','checked-box-outline','CTRL SHIFT M'),('Go to definition','cursor-outline','F12'),('Rename symbol','edit-outline','F2'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL Y')]),
 ('VS Code Debug','vscode',[
 ('Start / continue','play-outline','F5'),('Stop','pause-outline','SHIFT F5'),('Restart','refresh-outline','CTRL SHIFT F5'),('Step over','skip-next-outline','F10'),('Step into','cursor-outline','F11'),('Step out','forward-outline','SHIFT F11'),('Breakpoint','add-outline','F9'),('Run view','apps-outline','CTRL SHIFT D'),('Problems','checked-box-outline','CTRL SHIFT M'),('Terminal','desktop-outline','CTRL BACKTICK'),('Quick open','search-outline','CTRL P'),('Save','save-outline','CTRL S')]),
 ('ETS2 Truck Controls','ets2',[
 ('Engine','power-button-outline','E'),('Lights','lightbulb-outline','L'),('High beam','lightbulb-outline','K'),('Left indicator','arrow-left-outline','LBRACKET'),('Right indicator','arrow-right-outline','RBRACKET'),('Hazard','apps-outline','F'),('Wipers','settings-adjust-outline','P'),('Horn','bullhorn-outline','H'),('Cruise','settings-adjust-outline','C'),('Parking brake','pause-outline','SPACE'),('Map','map-location-outline','M'),('Camera 1','camera-outline','1'),('Camera 2','camera-outline','2'),('Camera 3','camera-outline','3'),('Camera 4','camera-outline','4'),('Route advisor','map-location-outline','F3')]),
 ('OBS Studio Pro','obs',[]),
 ('Word Productivity','word',[
 ('Bold','edit-outline','CTRL B'),('Italic','edit-outline','CTRL I'),('Underline','edit-outline','CTRL U'),('Align left','layout-outline','CTRL L'),('Center','layout-outline','CTRL E'),('Align right','layout-outline','CTRL R'),('Find','search-outline','CTRL F'),('Save','save-outline','CTRL S'),('Undo','reply-outline','CTRL Z'),('Redo','forward-outline','CTRL Y'),('Copy','copy-outline','CTRL C'),('Paste','clipboard-outline','CTRL V')]),
 ('Excel Productivity','excel',[
 ('Bold','edit-outline','CTRL B'),('Italic','edit-outline','CTRL I'),('Format cells','settings-adjust-outline','CTRL 1'),('Filter','apps-outline','CTRL SHIFT L'),('AutoSum','add-outline','ALT EQUALS'),('Next sheet','skip-next-outline','CTRL PAGEDOWN'),('Previous sheet','skip-prev-outline','CTRL PAGEUP'),('New sheet','add-outline','SHIFT F11'),('Find','search-outline','CTRL F'),('Save','save-outline','CTRL S'),('Undo','reply-outline','CTRL Z'),('Copy','copy-outline','CTRL C')]),
 ('PowerPoint Presenter','powerpoint',[
 ('Start show','play-outline','F5'),('From current','play-outline','SHIFT F5'),('Next slide','skip-next-outline','RIGHT'),('Previous slide','skip-prev-outline','LEFT'),('Black screen','desktop-outline','B'),('End show','pause-outline','ESC'),('New slide','add-outline','CTRL M'),('Duplicate','copy-outline','CTRL D'),('Save','save-outline','CTRL S'),('Undo','reply-outline','CTRL Z'),('Find','search-outline','CTRL F'),('Group','stack-outline','CTRL G')]),
 ('Outlook Productivity','outlook',[
 ('New draft','edit-outline','CTRL N'),('Search','search-outline','CTRL E'),('Mail','apps-outline','CTRL 1'),('Calendar','apps-outline','CTRL 2'),('People','apps-outline','CTRL 3'),('Tasks','checked-box-outline','CTRL 4'),('Reply draft','reply-outline','CTRL R'),('Forward draft','forward-outline','CTRL F')])
]
OBS_FIXED=[
 ('Studio mode on','desktop-outline','studio_on'),('Studio mode off','desktop-outline','studio_off'),('Transition','refresh-outline','transition'),
 ('Pause recording','pause-outline','record_pause'),('Resume recording','play-outline','record_resume'),('Stop recording','pause-outline','record_stop'),
 ('Start recording','video-outline','record_start'),('Start stream','video-outline','stream_start'),('Stop stream','pause-outline','stream_stop'),
 ('Replay start','play-outline','replay_start'),('Save replay','save-outline','replay_save'),('Replay stop','pause-outline','replay_stop')]
EXTRA_KEYS={'LBRACKET':0xDB,'RBRACKET':0xDD,'SLASH':0xBF,'BACKTICK':0xC0,'EQUALS':0xBB,'PAGEUP':0x21,'PAGEDOWN':0x22,'NUMDECIMAL':0x6E,**{'NUM'+str(i):0x60+i for i in range(10)}}
def chords(raw):
    return [x.strip().replace('/','SLASH').split() for x in raw.split(',')]
def pack_templates():
    out=[]
    for name,app,rows in PACKS:
        _,processes,_,color=APPS[app];bs=[]
        for label,icon,keys in rows:
            steps=[{'type':'app_hotkey','app_id':app,'keys':chord} for chord in chords(keys)]
            bs.append(dict(id=uuid.uuid4().hex,label=label,icon=icon,color=color,kind='button',steps=steps))
        if app=='obs':
            for label,icon,op in OBS_FIXED:
                if op.startswith(('record_','stream_','replay_')):continue # output controls live in confirmed dashboard
                bs.append(dict(id=uuid.uuid4().hex,label=label,icon=icon,color=color,kind='button',steps=[{'type':'obs_native','op':op}]))
        if name in ('OBS Studio Pro','Figma Design Pro','Photoshop Creative Pro','Blender Modeling Pro','VS Code Developer Pro','Illustrator Vector Pro','ETS2 Truck Controls','Word Productivity','Excel Productivity','PowerPoint Presenter','Outlook Productivity'):
            bs.insert(0,dict(id=uuid.uuid4().hex,label='Live controls',icon=APPS[app][2],color=color,kind='integration',target=app,steps=[]))
        out.append(dict(name=name,app=processes[0],pack_app=app,pack_version=1,cols=4,rows=(len(bs)+3)//4,buttons=bs))
    return out
def merge(pages,selected):
    result=copy.deepcopy(pages);names={p['name'] for p in result}
    for p in selected:
        if p['name'] not in names:result.append(copy.deepcopy(p));names.add(p['name'])
    if len(result)>30:raise ValueError('Profile limit 30; select fewer packs')
    return result
