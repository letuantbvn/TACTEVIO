"""V3.1 guided editors. Editing never executes actions or publishes a profile."""
import copy, json
from pathlib import Path
from PySide6.QtCore import Qt,QEvent
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,
    QPlainTextEdit,QComboBox,QSpinBox,QPushButton,QListWidget,QFileDialog,QMessageBox)
import integrations as I
import workflow_engine as W

CATEGORIES=('All actions','Keyboard','Media & audio','System','Monitoring','Navigation','Automation')
def category(b):
    k=b.get('kind','button');steps=b.get('steps',[])
    if k in ('slider','knob','audio'):return 'Media & audio'
    if k in ('monitor','dynamic'):return 'Monitoring'
    if k=='folder':return 'Navigation'
    if len(steps)>1:return 'Automation'
    s=steps[0] if steps else {}
    if s.get('type')=='hotkey':
        return 'Media & audio' if any(x.startswith(('MEDIA_','VOLUME_')) for x in s.get('keys',[])) else 'Keyboard'
    if s.get('type') in ('app','url','text'):return 'System'
    if s.get('type')=='volume':return 'Media & audio'
    return 'Automation'
def search_text(b):
    return ' '.join([b['label'],b.get('kind','button'),category(b),json.dumps(b.get('widget',{}),ensure_ascii=False)]+[str(s.get('type',''))+' '+' '.join(map(str,s.get('keys',[]))) for s in b.get('steps',[])]).casefold()
def matches(b,query,group):
    return (group==CATEGORIES[0] or category(b)==group) and all(t in search_text(b) for t in query.casefold().split())
def btn(text,cb):
    b=QPushButton(text);b.clicked.connect(cb);return b
def describe(s):
    t=s.get('type','unknown')
    if t=='hotkey':return 'Hotkey  |  '+' + '.join(s.get('keys',[]))
    if t=='app':return 'Open app  |  '+str((s.get('args') or [''])[0])
    if t=='url':return 'Website  |  '+s.get('url','')
    if t=='text':return 'Text  |  '+s.get('text','').replace('\n',' ')[:75]
    if t=='delay':return 'Delay  |  '+str(s.get('ms',0))+' ms'
    if t=='volume':return 'Volume  |  '+str(s.get('target','master'))+' / '+str(s.get('value',0))+'%'
    return t.upper()+'  |  Advanced action (preserved)'
TYPES={'Hotkey':'hotkey','Open application':'app','Open website':'url','Type text':'text','Delay':'delay','Set volume':'volume'}
FIELDS={'hotkey':{'type','keys'},'app':{'type','args'},'url':{'type','url'},'text':{'type','text'},'delay':{'type','ms'},'volume':{'type','target','value'}}
def editable(s):
    t=s.get('type')
    return t in FIELDS and set(s)<=FIELDS[t] and (t!='app' or (isinstance(s.get('args'),list) and len(s['args'])==1))
def validate_simple(s):
    t=s['type']
    if t=='hotkey' and (len(set(s['keys']))!=len(s['keys'])):raise ValueError('Do not repeat keys')
    if t=='app' and (not s['args'][0].strip() or len(s['args'][0])>1024 or '\x00' in s['args'][0]):raise ValueError('Choose an executable or enter its path')
    if t=='text' and not 1<=len(s['text'])<=1000:raise ValueError('Text must be 1–1000 characters')
    if t=='volume' and (not s['target'].strip() or len(s['target'])>128 or not 0<=s['value']<=100):raise ValueError('Invalid volume target/value')
    if t=='url':
        from urllib.parse import urlsplit
        u=urlsplit(s['url'])
        if not u.hostname or u.scheme not in ('http','https') or u.username or u.password or any(c.isspace() for c in s['url']):raise ValueError('Enter a valid HTTP(S) website')
    W.validate([s]);return s
def chord(key,mods):
    K=Qt.Key;M=Qt.KeyboardModifier
    if key in (K.Key_Control,K.Key_Shift,K.Key_Alt,K.Key_Meta):return None
    names={K.Key_Return:'ENTER',K.Key_Enter:'ENTER',K.Key_Escape:'ESC',K.Key_Tab:'TAB',K.Key_Backtab:'TAB',K.Key_Space:'SPACE',K.Key_Backspace:'BACKSPACE',K.Key_Delete:'DELETE',K.Key_Up:'UP',K.Key_Down:'DOWN',K.Key_Left:'LEFT',K.Key_Right:'RIGHT',K.Key_PageUp:'PAGEUP',K.Key_PageDown:'PAGEDOWN',K.Key_BracketLeft:'LBRACKET',K.Key_BracketRight:'RBRACKET',K.Key_Slash:'SLASH',K.Key_Equal:'EQUALS',K.Key_QuoteLeft:'BACKTICK',K.Key_MediaPlay:'MEDIA_PLAY',K.Key_MediaTogglePlayPause:'MEDIA_PLAY',K.Key_MediaNext:'MEDIA_NEXT',K.Key_MediaPrevious:'MEDIA_PREV',K.Key_VolumeUp:'VOLUME_UP',K.Key_VolumeDown:'VOLUME_DOWN',K.Key_VolumeMute:'VOLUME_MUTE'}
    if K.Key_A<=key<=K.Key_Z:n=chr(key)
    elif K.Key_0<=key<=K.Key_9:n=('NUM' if mods&M.KeypadModifier else '')+chr(key)
    elif K.Key_F1<=key<=K.Key_F12:n='F'+str(key-K.Key_F1+1)
    else:n=names.get(key)
    if not n or n not in I.VK:return None
    return [s for flag,s in [(M.ControlModifier,'CTRL'),(M.ShiftModifier,'SHIFT'),(M.AltModifier,'ALT'),(M.MetaModifier,'WIN')] if mods&flag]+[n]
class Capture(QLineEdit):
    def __init__(self,keys):
        super().__init__(' + '.join(keys));self.keys=list(keys);self.setReadOnly(True);self.setPlaceholderText('Click here and press a shortcut')
    def event(self,e):
        if e.type()==QEvent.Type.ShortcutOverride:e.accept();return True
        if e.type()==QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Tab,Qt.Key.Key_Backtab,Qt.Key.Key_Escape):self.keyPressEvent(e);return True
        return super().event(e)
    def keyPressEvent(self,e):
        if not e.isAutoRepeat():
            result=chord(e.key(),e.modifiers())
            if result:self.keys=result;self.setText(' + '.join(result))
        e.accept()
class StepDialog(QDialog):
    def __init__(self,parent,node=None):
        super().__init__(parent);self.setWindowTitle('Configure action');self.resize(480,320);self.result_node=None
        self.original=copy.deepcopy(node) if node else None
        if node and not editable(node):raise ValueError('This action requires Advanced JSON; its original parameters are preserved.')
        v=QVBoxLayout(self);self.types=QComboBox();self.types.addItems(TYPES);v.addWidget(self.types)
        self.panel=QVBoxLayout();v.addLayout(self.panel,1)
        self.error=QLabel('Editing only — actions will not run here.');self.error.setWordWrap(True);v.addWidget(self.error)
        row=QHBoxLayout();row.addWidget(btn('Cancel',self.reject));row.addWidget(btn('Save action',self.save));v.addLayout(row)
        if node:self.types.setCurrentText(next(n for n,t in TYPES.items() if t==node['type']))
        self.types.currentTextChanged.connect(self.rebuild);self.rebuild()
    def rebuild(self,*_):
        while self.panel.count():
            i=self.panel.takeAt(0)
            if i.widget():i.widget().deleteLater()
        t=TYPES[self.types.currentText()];s=self.original if self.original and self.original['type']==t else {}
        if t=='hotkey':
            self.capture=Capture(s.get('keys',[]));self.panel.addWidget(QLabel('Focus the field and press your shortcut.'));self.panel.addWidget(self.capture)
            media=QComboBox();media.addItems(['Choose media key…']+[k for k in sorted(I.VK) if k.startswith(('MEDIA_','VOLUME_'))])
            def choose(k):
                if k in I.VK:self.capture.keys=[k];self.capture.setText(k)
            media.currentTextChanged.connect(choose);self.panel.addWidget(media)
        elif t=='app':
            self.value=QLineEdit((s.get('args') or ['notepad.exe'])[0]);self.panel.addWidget(QLabel('Executable path'));self.panel.addWidget(self.value);self.panel.addWidget(btn('Browse applications…',self.browse))
        elif t=='url':
            self.value=QLineEdit(s.get('url','https://'));self.panel.addWidget(QLabel('Website address (HTTP / HTTPS)'));self.panel.addWidget(self.value)
        elif t=='text':
            self.value=QPlainTextEdit(s.get('text',''));self.panel.addWidget(QLabel('Text to type into the foreground application'));self.panel.addWidget(self.value)
        elif t=='delay':
            self.value=QSpinBox();self.value.setRange(0,2000);self.value.setSuffix(' ms');self.value.setValue(s.get('ms',150));self.panel.addWidget(self.value)
        else:
            self.target=QLineEdit(s.get('target','master'));self.panel.addWidget(QLabel('Audio target (master or process name)'));self.panel.addWidget(self.target)
            self.value=QSpinBox();self.value.setRange(0,100);self.value.setSuffix('%');self.value.setValue(s.get('value',50));self.panel.addWidget(self.value)
    def browse(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose Windows application','','Executables (*.exe)')
        if path:self.value.setText(str(Path(path)))
    def save(self):
        t=TYPES[self.types.currentText()];s={'type':t}
        if t=='hotkey':s['keys']=list(self.capture.keys)
        elif t=='app':s['args']=[self.value.text().strip()]
        elif t=='url':s['url']=self.value.text().strip()
        elif t=='text':s['text']=self.value.toPlainText()
        elif t=='delay':s['ms']=self.value.value()
        else:s.update(target=self.target.text().strip(),value=self.value.value())
        try:self.result_node=validate_simple(s);self.accept()
        except Exception as e:self.error.setText(str(e))
class WorkflowDialog(QDialog):
    def __init__(self,parent,steps):
        super().__init__(parent);self.setWindowTitle('Action editor / Multi Action');self.resize(680,510);self.steps=copy.deepcopy(steps)
        v=QVBoxLayout(self);v.addWidget(QLabel('Actions run in this order. Advanced nodes are preserved.'))
        self.list=QListWidget();v.addWidget(self.list,1);self.list.itemDoubleClicked.connect(lambda _:self.edit())
        row=QHBoxLayout();v.addLayout(row)
        for name,cb in [('Add action',self.add),('Edit',self.edit),('Remove',self.remove),('Up',lambda:self.shift(-1)),('Down',lambda:self.shift(1))]:row.addWidget(btn(name,cb))
        self.message=QLabel('Changes are saved to the draft only.');self.message.setWordWrap(True);v.addWidget(self.message)
        row=QHBoxLayout();row.addWidget(btn('Cancel',self.reject));row.addWidget(btn('Save actions',self.save));v.addLayout(row);self.refresh()
    def refresh(self,row=0):
        self.list.clear()
        for i,s in enumerate(self.steps):self.list.addItem(f'{i+1:02d}  '+describe(s))
        if self.steps:self.list.setCurrentRow(min(row,len(self.steps)-1))
    def add(self):
        d=StepDialog(self)
        if d.exec():self.replace(self.steps+[d.result_node],len(self.steps))
    def edit(self):
        i=self.list.currentRow()
        if i<0:return
        if not editable(self.steps[i]):self.message.setText('Advanced action: use Advanced settings / JSON. No changes made.');return
        d=StepDialog(self,self.steps[i])
        if d.exec():
            nodes=copy.deepcopy(self.steps);nodes[i]=d.result_node;self.replace(nodes,i)
    def replace(self,nodes,row):
        try:W.validate(nodes)
        except Exception as e:self.message.setText(str(e));return
        self.steps=nodes;self.refresh(row)
    def remove(self):
        i=self.list.currentRow()
        if i>=0:self.replace(self.steps[:i]+self.steps[i+1:],max(0,i-1))
    def shift(self,delta):
        i=self.list.currentRow();j=i+delta
        if 0<=i<len(self.steps) and 0<=j<len(self.steps):
            nodes=list(self.steps);nodes[i],nodes[j]=nodes[j],nodes[i];self.replace(nodes,j)
    def save(self):
        try:W.validate(self.steps);self.accept()
        except Exception as e:self.message.setText(str(e))
