"""V3.5 visual structured workflow editor. Draft only; never executes nodes."""
import copy
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,
    QLineEdit,QComboBox,QSpinBox,QTreeWidget,QTreeWidgetItem,QPushButton,
    QSplitter,QWidget,QPlainTextEdit,QMessageBox,QTabWidget)
import json
import workflow_engine as W
import studio_ux as UX
from workflow_canvas import WorkflowCanvas
from workflow_tools import DebugDialog,TemplatesDialog

BRANCHES={'if':('then','else'),'loop':('body',)}
ROLE=Qt.ItemDataRole.UserRole
def resolve(steps,path):
    value=steps
    for part in path:value=value.get(part,[]) if isinstance(value,dict) and part in ('then','else','body') else value[part]
    return value
def describe(node):
    kind=node.get('type')
    if kind=='if':return 'IF  |  '+node.get('condition','').replace('_',' ')+'  ·  '+node.get('process','')
    if kind=='loop':return 'REPEAT  |  '+str(node.get('count',1))+' times'
    return UX.describe(node)

class GraphModel:
    def __init__(self,steps):
        W.validate(steps);self.steps=copy.deepcopy(steps)
    def transact(self,fn):
        candidate=copy.deepcopy(self.steps);fn(candidate)
        W.validate(candidate);self.steps=candidate
    def insert(self,container,index,node):
        def change(s):
            seq=resolve(s,container[:-1]).setdefault(container[-1],[]) if container and isinstance(container[-1],str) else resolve(s,container)
            seq.insert(index,copy.deepcopy(node))
        self.transact(change)
    def replace(self,path,node):
        def change(s):resolve(s,path[:-1])[path[-1]]=copy.deepcopy(node)
        self.transact(change)
    def remove(self,path):
        self.transact(lambda s:resolve(s,path[:-1]).pop(path[-1]))
    def move(self,path,delta):
        target=path[-1]+delta
        def change(s):
            seq=resolve(s,path[:-1]);i=path[-1]
            if not 0<=target<len(seq):raise ValueError('Already at the end of this branch')
            seq[i],seq[target]=seq[target],seq[i]
        self.transact(change)
        return path[:-1]+(target,)
    def duplicate(self,path):
        self.insert(path[:-1],path[-1]+1,resolve(self.steps,path))
        return path[:-1]+(path[-1]+1,)

def btn(text,fn):
    b=QPushButton(text);b.clicked.connect(fn);return b
class ControlDialog(QDialog):
    def __init__(self,parent,node):
        super().__init__(parent);self.original=copy.deepcopy(node);self.result_node=None
        self.setWindowTitle('Configure condition' if node['type']=='if' else 'Configure repeat')
        v=QVBoxLayout(self);form=QFormLayout();v.addLayout(form)
        if node['type']=='if':
            self.condition=QComboBox();self.condition.addItems(['foreground','process_running']);self.condition.setCurrentText(node['condition'])
            self.process=QLineEdit(node['process']);self.process.setPlaceholderText('Example: notepad.exe')
            form.addRow('Condition',self.condition);form.addRow('Windows process',self.process)
        else:
            self.count=QSpinBox();self.count.setRange(1,5);self.count.setValue(node['count']);form.addRow('Repeat count',self.count)
        self.error=QLabel('Only configures the draft. No actions run.');self.error.setWordWrap(True);v.addWidget(self.error)
        row=QHBoxLayout();row.addWidget(btn('Cancel',self.reject));row.addWidget(btn('Save',self.save));v.addLayout(row)
    def save(self):
        n=copy.deepcopy(self.original)
        if n['type']=='if':
            name=self.process.text().strip()
            if not name or len(name)>260 or any(c in name for c in ('/','\\','\x00','\n','\r')):
                self.error.setText('Enter a process name, not a file path.');return
            n.update(condition=self.condition.currentText(),process=name)
        else:n['count']=self.count.value()
        try:W.validate([n]);self.result_node=n;self.accept()
        except Exception as e:self.error.setText(str(e))

class VisualWorkflowDialog(QDialog):
    def __init__(self,parent,steps):
        super().__init__(parent);self.model=GraphModel(steps)
        self.setWindowTitle('Visual Workflow · V3.5');self.resize(1180,760);self.setMinimumSize(760,500)
        v=QVBoxLayout(self)
        title=QLabel('Visual Workflow');title.setStyleSheet('font-size:20px;font-weight:700');v.addWidget(title)
        intro=QLabel('Select a branch to add inside it, or a node to add after it. Drag cards to arrange the canvas; the workflow order stays unchanged.');intro.setWordWrap(True);v.addWidget(intro)
        row=QHBoxLayout();v.addLayout(row)
        self.add_action=btn('+ Action',lambda:self.add('action'));self.add_if=btn('+ IF / ELSE',lambda:self.add('if'));self.add_loop=btn('+ Repeat',lambda:self.add('loop'))
        for b in (self.add_action,self.add_if,self.add_loop):row.addWidget(b)
        row.addStretch();row.addWidget(btn('Templates',self.templates));row.addWidget(btn('Debugger',self.debugger));self.budget=QLabel();row.addWidget(self.budget)
        split=QSplitter();v.addWidget(split,1)
        self.tabs=QTabWidget();split.addWidget(self.tabs)
        canvas_page=QWidget();cv=QVBoxLayout(canvas_page);cv.setContentsMargins(3,4,3,3)
        tools=QHBoxLayout();cv.addLayout(tools)
        self.canvas=WorkflowCanvas();self.zoom_label=QLabel('100%')
        for name,cb in [('−',lambda:self.canvas.zoom(1/1.2)),('+',lambda:self.canvas.zoom(1.2)),('Fit',self.canvas.fit_all),('Auto layout',self.canvas.auto_layout)]:tools.addWidget(btn(name,cb))
        tools.addWidget(self.zoom_label);tools.addStretch()
        cv.addWidget(self.canvas,1)
        hint=QLabel('Wheel: zoom  ·  Drag empty space / middle mouse: pan  ·  Double-click node: configure');hint.setWordWrap(True);cv.addWidget(hint)
        self.tabs.addTab(canvas_page,'Node canvas')
        self.tree=QTreeWidget();self.tree.setHeaderLabels(['Execution flow','Type']);self.tree.setColumnWidth(0,350);self.tree.setAlternatingRowColors(True);self.tree.setIndentation(24);self.tabs.addTab(self.tree,'Outline')
        self.canvas.zoomChanged.connect(lambda percent:self.zoom_label.setText(f'{percent}%'))
        self.canvas.pathSelected.connect(self.select_canvas_path);self.canvas.configureRequested.connect(self.edit)
        self.tabs.currentChanged.connect(lambda i: self.canvas.fit_all() if i==0 else None)
        panel=QWidget();r=QVBoxLayout(panel);split.addWidget(panel);split.setSizes([850,300]);split.setStretchFactor(0,1);split.setStretchFactor(1,0)
        self.detail=QLabel('Select a node');self.detail.setWordWrap(True);r.addWidget(self.detail)
        self.params=QPlainTextEdit();self.params.setReadOnly(True);r.addWidget(self.params,1)
        self.edit_btn=btn('Configure node',self.edit);self.duplicate_btn=btn('Duplicate node',self.duplicate);self.remove_btn=btn('Remove node',self.remove)
        for b in (self.edit_btn,self.duplicate_btn,self.remove_btn):r.addWidget(b)
        order=QHBoxLayout();self.up_btn=btn('Move up',lambda:self.move(-1));self.down_btn=btn('Move down',lambda:self.move(1));order.addWidget(self.up_btn);order.addWidget(self.down_btn);r.addLayout(order)
        self.message=QLabel('Draft only · Publish from Deck Studio when ready.');self.message.setWordWrap(True);v.addWidget(self.message)
        footer=QHBoxLayout();v.addLayout(footer);footer.addStretch();footer.addWidget(btn('Cancel',self.reject));save=btn('Save workflow',self.save);save.setObjectName('primary');footer.addWidget(save)
        self.tree.currentItemChanged.connect(lambda *_:self.selection());self.tree.itemDoubleClicked.connect(lambda *_:self.edit())
        self.refresh();QTimer.singleShot(0,self.canvas.fit_all)
    @property
    def steps(self):return copy.deepcopy(self.model.steps)
    def current_path(self):
        item=self.tree.currentItem()
        return tuple(item.data(0,ROLE) or ()) if item else ()
    def refresh(self,selected=()):
        self.tree.blockSignals(True);self.tree.clear();items={}
        def item(parent,text,kind,path):
            i=QTreeWidgetItem(parent,[text,kind]);i.setData(0,ROLE,list(path));items[path]=i;return i
        start=item(self.tree,'START','Sequence',())
        def walk(parent,seq,container):
            for i,n in enumerate(seq):
                path=container+(i,);kind=n['type']
                ni=item(parent,f'{i+1:02d}  {describe(n)}',kind.upper(),path)
                for branch in BRANCHES.get(kind,()):
                    bi=item(ni,{'then':'TRUE  →  Then','else':'FALSE  →  Else','body':'LOOP  →  Body'}[branch],'Branch',path+(branch,))
                    walk(bi,n.get(branch,[]),path+(branch,))
        walk(start,self.model.steps,())
        end=QTreeWidgetItem(self.tree,['END','']);end.setFlags(Qt.ItemFlag.NoItemFlags)
        self._tree_items=items
        self.tree.expandAll();self.tree.setCurrentItem(items.get(selected,start));self.tree.blockSignals(False)
        self.canvas.rebuild(self.model.steps,describe)
        self.budget.setText(f'Worst-case steps: {W.validate(self.model.steps)} / {W.MAX_STEPS}');self.selection()
    def select_canvas_path(self,path):
        item=self._tree_items.get(tuple(path))
        if item is not None:self.tree.setCurrentItem(item);self.selection()
    def selection(self):
        path=self.current_path();self.canvas.select_path(path);is_node=bool(path) and isinstance(path[-1],int)
        for b in (self.edit_btn,self.duplicate_btn,self.remove_btn,self.up_btn,self.down_btn):b.setEnabled(is_node)
        if not is_node:
            self.detail.setText('Branch / sequence · add nodes here');self.params.clear();return
        node=resolve(self.model.steps,path);kind=node['type'];self.detail.setText(describe(node))
        self.params.setPlainText(json.dumps({k:v for k,v in node.items() if k not in BRANCHES.get(kind,())},ensure_ascii=False,indent=2))
        self.edit_btn.setEnabled(kind in BRANCHES or UX.editable(node))
        seq=resolve(self.model.steps,path[:-1]);self.up_btn.setEnabled(path[-1]>0);self.down_btn.setEnabled(path[-1]<len(seq)-1)
        if not self.edit_btn.isEnabled():self.detail.setText(describe(node)+'\nAdvanced action preserved. Use raw JSON for parameters.')
    def attempt(self,fn):
        try:
            path=fn();self.refresh(path);self.message.setText('Valid workflow · changes remain in draft.')
        except Exception as e:self.message.setText(str(e))
    def add(self,kind):
        path=self.current_path()
        if path and isinstance(path[-1],int):container=path[:-1];index=path[-1]+1
        else:container=path;index=len(resolve(self.model.steps,container))
        if kind=='action':d=UX.StepDialog(self)
        elif kind=='if':d=ControlDialog(self,{'type':'if','condition':'foreground','process':'notepad.exe','then':[],'else':[]})
        else:d=ControlDialog(self,{'type':'loop','count':2,'body':[]})
        if d.exec():
            def insert():self.model.insert(container,index,d.result_node);return container+(index,)
            self.attempt(insert)
    def debugger(self):
        try:DebugDialog(self,self.model.steps).exec()
        except Exception as e:self.message.setText(str(e))
    def templates(self):
        d=TemplatesDialog(self)
        if not d.exec():return
        path=self.current_path()
        if path and isinstance(path[-1],int):container=path[:-1];index=path[-1]+1
        else:container=path;index=len(resolve(self.model.steps,container))
        def insert():
            def change(steps):
                seq=resolve(steps,container[:-1]).setdefault(container[-1],[]) if container and isinstance(container[-1],str) else resolve(steps,container)
                seq[index:index]=copy.deepcopy(d.steps)
            self.model.transact(change);return container+(index,)
        self.attempt(insert)
    def edit(self):
        path=self.current_path()
        if not path or not isinstance(path[-1],int):return
        n=resolve(self.model.steps,path)
        if n['type'] in BRANCHES:d=ControlDialog(self,n)
        elif UX.editable(n):d=UX.StepDialog(self,n)
        else:return
        if d.exec():
            def replace():self.model.replace(path,d.result_node);return path
            self.attempt(replace)
    def duplicate(self):
        path=self.current_path()
        if path and isinstance(path[-1],int):self.attempt(lambda:self.model.duplicate(path))
    def remove(self):
        path=self.current_path()
        if not path or not isinstance(path[-1],int):return
        if QMessageBox.question(self,'Remove node','Remove this node and its nested branches?')!=QMessageBox.StandardButton.Yes:return
        def remove():self.model.remove(path);return path[:-1]
        self.attempt(remove)
    def move(self,delta):
        path=self.current_path()
        if path and isinstance(path[-1],int):self.attempt(lambda:self.model.move(path,delta))
    def save(self):
        try:W.validate(self.model.steps);self.accept()
        except Exception as e:self.message.setText(str(e))
