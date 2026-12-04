"""Side-effect-free workflow simulation and curated template browser."""
import copy,json,time
from dataclasses import dataclass
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QLineEdit,QComboBox,QListWidget,QPlainTextEdit,QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QFileDialog)
import workflow_engine as W
import profile_packs as P
import studio_ux as UX

def hot(app,*keys):return {'type':'app_hotkey','app_id':app,'keys':list(keys)}
def delay(ms):return {'type':'delay','ms':ms}
def guard(app,steps):return {'type':'if','condition':'process_running','process':P.APPS[app][1][0],'then':steps,'else':[]}
def catalog():
    data=[
      ('Office','Word - format paragraph','Open Word with a test document; bold and align center.',[guard('word',[hot('word','CTRL','B'),delay(100),hot('word','CTRL','E')])]),
      ('Office','Excel - filter and save','Open a test workbook with a selected table.',[guard('excel',[hot('excel','CTRL','SHIFT','L'),delay(150),hot('excel','CTRL','S')])]),
      ('Office','PowerPoint - save and present','Save presentation, start slide show from current slide.',[guard('powerpoint',[hot('powerpoint','CTRL','S'),delay(200),hot('powerpoint','SHIFT','F5')])]),
      ('Adobe','Photoshop - duplicate layer','Open an editable image and select a layer.',[guard('photoshop',[hot('photoshop','CTRL','J'),delay(100),hot('photoshop','CTRL','T')])]),
      ('Adobe','Illustrator - group and fit','Select objects in a test document.',[guard('illustrator',[hot('illustrator','CTRL','G'),delay(100),hot('illustrator','CTRL','0')])]),
      ('3D','Blender - save and front view','Pointer must be over the correct Blender editor.',[guard('blender',[hot('blender','CTRL','S'),delay(150),hot('blender','NUM1')])]),
      ('Design','Figma - group and zoom','Desktop Figma with a selection.',[guard('figma',[hot('figma','CTRL','G'),delay(100),hot('figma','SHIFT','2')])]),
      ('Developer','VS Code - format and save','Open a document with a configured formatter.',[guard('vscode',[hot('vscode','SHIFT','ALT','F'),delay(200),hot('vscode','CTRL','S')])]),
      ('Streaming','OBS - Studio mode on','Requires configured and authorized OBS native connection.',[{'type':'obs_native','op':'studio_on'}]),
      ('Streaming','OBS - transition','Requires configured OBS; affects live preview/program.',[{'type':'obs_native','op':'transition'}]),
      ('Automation','Repeat delay','Demonstrates bounded repeat without sending input.',[{'type':'loop','count':3,'body':[delay(250)]}]),
      ('Automation','Foreground condition','Demonstrates a true/false branch without sending input.',[{'type':'if','condition':'foreground','process':'notepad.exe','then':[delay(100)],'else':[delay(200)]}])]
    for _,_,_,steps in data:W.validate(steps)
    return copy.deepcopy(data)

def simulate(steps,foreground='',running=(),fail_at=None):
    """No OS/process/network access; foreground and running are scenario inputs."""
    start=time.perf_counter()
    W.validate(steps);running={x.strip().casefold() for x in running if x.strip()}
    foreground=foreground.strip().casefold()
    if foreground:running.add(foreground)
    events=[];elapsed=0;failed=False
    def log(path,node,status,detail,ms=0):
        nonlocal elapsed
        elapsed+=ms
        events.append({'path':list(path),'type':node['type'],'status':status,'detail':detail,'estimated_ms':ms,'cumulative_delay_ms':elapsed})
    def walk(seq,base):
        nonlocal failed
        for i,n in enumerate(seq):
            path=base+(i,);kind=n['type']
            if fail_at is not None and len(events)==fail_at:
                log(path,n,'error','Injected simulation error; execution stopped');failed=True;return
            if kind=='if':
                process=n['process'].casefold();ok=foreground==process if n['condition']=='foreground' else process in running
                branch='then' if ok else 'else';log(path,n,'branch','TRUE' if ok else 'FALSE')
                walk(n.get(branch,[]),path+(branch,))
            elif kind=='loop':
                log(path,n,'repeat',str(n['count'])+' iterations')
                for iteration in range(n['count']):
                    walk(n.get('body',[]),path+('body',))
                    if failed:return
            else:
                ms=int(n['ms']) if kind=='delay' else 0
                if kind=='app_hotkey' and not running.intersection(P.APPS[n['app_id']][1]):
                    log(path,n,'error','Target not running in scenario');failed=True;return
                detail='Configured wait' if kind=='delay' else 'Would dispatch '+kind+' (not executed)'
                if kind=='app_hotkey':detail+='; real focus/permission check still required'
                log(path,n,'simulated',detail,ms)
            if failed:return
    walk(steps,())
    return {'mode':'simulation','ok':not failed,'events':events,'configured_delay_ms':elapsed,'simulation_ms':round((time.perf_counter()-start)*1000,3),'worst_case_steps':W.validate(steps)}

def btn(t,f):
    b=QPushButton(t);b.clicked.connect(f);return b

class DebugDialog(QDialog):
    def __init__(self,parent,steps):
        super().__init__(parent);self.steps=copy.deepcopy(steps);self.report=None
        self.setWindowTitle('Workflow Debugger - Simulation');self.resize(920,600)
        v=QVBoxLayout(self);intro=QLabel('Dry run only. No input, network, launch, OBS or real waiting. Enter a hypothetical PC state.');intro.setWordWrap(True);v.addWidget(intro)
        f=QFormLayout();v.addLayout(f);self.foreground=QLineEdit('notepad.exe');self.running=QLineEdit('notepad.exe');self.running.setPlaceholderText('winword.exe, excel.exe')
        self.failure=QLineEdit();self.failure.setPlaceholderText('Optional zero-based trace index')
        f.addRow('Foreground process',self.foreground);f.addRow('Running processes (comma separated)',self.running);f.addRow('Inject failure at event',self.failure)
        row=QHBoxLayout();v.addLayout(row);row.addWidget(btn('Simulate',self.run));self.export_btn=btn('Export trace',self.export);self.export_btn.setEnabled(False);row.addWidget(self.export_btn);row.addStretch()
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['Node path','Type','Status','Detail','Delay (ms)']);self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);v.addWidget(self.table,1)
        self.summary=QLabel('Ready');self.summary.setWordWrap(True);v.addWidget(self.summary);v.addWidget(btn('Close',self.reject))
    def run(self):
        self.report=None;self.export_btn.setEnabled(False);self.table.setRowCount(0)
        try:
            raw=self.failure.text().strip();idx=int(raw) if raw else None
            if idx is not None and not 0<=idx<W.MAX_STEPS:raise ValueError('Failure index must be 0-59')
            self.report=simulate(self.steps,self.foreground.text(),self.running.text().split(','),idx)
            events=self.report['events'];self.table.setRowCount(len(events))
            for row,e in enumerate(events):
                for col,val in enumerate(('/'.join(map(str,e['path'])),e['type'],e['status'],e['detail'],str(e['estimated_ms']))):self.table.setItem(row,col,QTableWidgetItem(val))
            self.summary.setText(('Simulation completed' if self.report['ok'] else 'Simulation stopped')+' | '+str(len(events))+' events | configured delay '+str(self.report['configured_delay_ms'])+' ms | simulation CPU/wall '+str(self.report['simulation_ms'])+' ms (not real runtime)')
            self.export_btn.setEnabled(True)
        except Exception as e:self.summary.setText(str(e))
    def export(self):
        if self.report is None:return
        from pathlib import Path
        file,_=QFileDialog.getSaveFileName(self,'Export simulation','','JSON (*.json)')
        if file:
            try:Path(file).write_text(json.dumps(self.report,indent=2),encoding='utf-8')
            except OSError as e:self.summary.setText(str(e))

class TemplatesDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent);self.items=catalog();self.steps=None;self.setWindowTitle('Workflow Templates');self.resize(700,500)
        v=QVBoxLayout(self);self.search=QLineEdit();self.search.setPlaceholderText('Search templates by application or task');v.addWidget(self.search)
        self.list=QListWidget();v.addWidget(self.list,1);self.detail=QLabel();self.detail.setWordWrap(True);v.addWidget(self.detail)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);v.addWidget(self.preview,1)
        row=QHBoxLayout();v.addLayout(row);row.addWidget(btn('Cancel',self.reject));self.use=btn('Insert template',self.choose);row.addWidget(self.use)
        self.search.textChanged.connect(self.filter);self.list.currentRowChanged.connect(self.select);self.filter('')
    def filter(self,text):
        self.list.clear();self.visible=[x for x in self.items if text.casefold() in ' '.join(x[:3]).casefold()]
        for cat,name,_,_ in self.visible:self.list.addItem(cat+' | '+name)
        self.list.setCurrentRow(0 if self.visible else -1);self.select(self.list.currentRow())
    def select(self,index):
        self.use.setEnabled(0<=index<len(self.visible))
        if not self.use.isEnabled():self.detail.clear();self.preview.clear();return
        _,_,note,steps=self.visible[index];self.detail.setText(note+' Draft only; review before publishing.')
        self.preview.setPlainText(json.dumps(steps,indent=2))
    def choose(self):
        i=self.list.currentRow()
        if 0<=i<len(self.visible):self.steps=copy.deepcopy(self.visible[i][3]);self.accept()
