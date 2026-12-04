"""Editable row-based Desk Display layout, independent of control deck."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import *
import desk_display as D

ROLE=Qt.ItemDataRole.UserRole
class Designer(QDialog):
    def __init__(self,parent,root):
        super().__init__(parent);self.root=root;self.data=D.load(root);self.index=0
        self.setWindowTitle('Desk Display Pro / Designer');self.resize(850,550)
        outer=QVBoxLayout(self);bar=QHBoxLayout();outer.addLayout(bar)
        self.pages=QComboBox();bar.addWidget(self.pages,1)
        for label,fn in [('New',self.add_page),('Rename',self.rename),('Delete',self.delete_page),('Reset',self.reset)]:
            b=QPushButton(label);b.clicked.connect(fn);bar.addWidget(b)
        self.share=QCheckBox('Share Windows Now Playing with paired Audio-enabled devices');self.share.setChecked(self.data['media_enabled']);outer.addWidget(self.share)
        outer.addWidget(QLabel('Drag widgets within or between rows. Empty rows are omitted. Select a widget to resize or recolor.'))
        self.rows=[]
        for i in range(3):
            row=QListWidget();row.setFlow(QListView.Flow.LeftToRight);row.setWrapping(False);row.setMinimumHeight(88)
            row.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop);row.setDefaultDropAction(Qt.DropAction.MoveAction);row.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            outer.addWidget(QLabel('ROW '+str(i+1)));outer.addWidget(row,1);self.rows.append(row)
            row.itemClicked.connect(lambda item,r=row:self.select(r,item))
        edit=QHBoxLayout();outer.addLayout(edit);self.kind=QComboBox();self.kind.addItems(D.KINDS);edit.addWidget(self.kind)
        self.target=QComboBox();self.target.addItems(['Row 1','Row 2','Row 3']);edit.addWidget(self.target)
        for label,fn in [('Add widget',self.add_widget),('Remove',self.remove_widget),('Color',self.color)]:
            b=QPushButton(label);b.clicked.connect(fn);edit.addWidget(b)
        edit.addWidget(QLabel('Width'));self.width=QSpinBox();self.width.setRange(1,4);edit.addWidget(self.width);self.width.valueChanged.connect(self.resize_widget)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);outer.addWidget(self.buttons);self.buttons.accepted.connect(self.publish);self.buttons.rejected.connect(self.reject)
        self.pages.currentIndexChanged.connect(self.switch);self.refresh()
    def item(self,w):
        it=QListWidgetItem();self.style(it,w);return it
    def style(self,it,w):
        it.setData(ROLE,w);it.setText(w['kind'].upper()+'  ×'+str(w['weight']));it.setForeground(QColor(w['color']))
        from PySide6.QtCore import QSize
        it.setSizeHint(QSize(85*w['weight'],64))
    def refresh(self):
        self.pages.blockSignals(True);self.pages.clear();self.pages.addItems([p['name'] for p in self.data['pages']]);self.pages.setCurrentIndex(self.index);self.pages.blockSignals(False);self.load_page()
    def load_page(self):
        for row in self.rows:row.clear()
        for row,items in zip(self.rows,self.data['pages'][self.index]['rows']):
            for w in items:row.addItem(self.item(w))
    def capture(self):
        rows=[[r.item(i).data(ROLE) for i in range(r.count())] for r in self.rows if r.count()]
        if not rows or any(len(r)>4 for r in rows):raise ValueError('Each page needs 1–4 widgets per nonempty row')
        self.data['pages'][self.index]['rows']=rows
    def safe_capture(self):
        try:self.capture();return True
        except ValueError as e:QMessageBox.warning(self,'Invalid layout',str(e));return False
    def switch(self,i):
        if i<0 or i==self.index:return
        if not self.safe_capture():
            self.pages.blockSignals(True);self.pages.setCurrentIndex(self.index);self.pages.blockSignals(False);return
        self.index=i;self.load_page()
    def add_page(self):
        if len(self.data['pages'])>=8 or not self.safe_capture():return
        name,ok=QInputDialog.getText(self,'New page','Page name')
        if ok and name.strip():self.data['pages'].append({'name':name.strip()[:40],'rows':[[D.widget('clock')],[D.widget('cpu'),D.widget('ram')]]});self.index=len(self.data['pages'])-1;self.refresh()
    def rename(self):
        if not self.safe_capture():return
        name,ok=QInputDialog.getText(self,'Rename page','Name',text=self.data['pages'][self.index]['name'])
        if ok and name.strip():self.data['pages'][self.index]['name']=name.strip()[:40];self.refresh()
    def delete_page(self):
        if len(self.data['pages'])<=1:return
        if QMessageBox.question(self,'Delete page','Delete this dashboard page?')==QMessageBox.StandardButton.Yes:
            self.data['pages'].pop(self.index);self.index=max(0,self.index-1);self.refresh()
    def reset(self):
        if QMessageBox.question(self,'Reset','Restore default dashboard?')==QMessageBox.StandardButton.Yes:self.data=D.default();self.index=0;self.share.setChecked(self.data['media_enabled']);self.refresh()
    def select(self,row,item):
        for r in self.rows:
            if r is not row:r.clearSelection()
        self.width.blockSignals(True);self.width.setValue(item.data(ROLE)['weight']);self.width.blockSignals(False)
    def selected(self):
        for r in self.rows:
            if r.selectedItems():return r,r.selectedItems()[0]
        return None,None
    def add_widget(self):
        r=self.rows[self.target.currentIndex()]
        if r.count()>=4:return
        it=self.item(D.widget(self.kind.currentText()));r.addItem(it);r.setCurrentItem(it);self.select(r,it)
    def remove_widget(self):
        r,it=self.selected()
        if it:r.takeItem(r.row(it))
    def resize_widget(self,w):
        r,it=self.selected()
        if it:d=it.data(ROLE);d['weight']=w;self.style(it,d)
    def color(self):
        r,it=self.selected()
        if it:
            d=it.data(ROLE);c=QColorDialog.getColor(QColor(d['color']),self)
            if c.isValid():d['color']=c.name();self.style(it,d)
    def publish(self):
        try:self.capture();self.data['media_enabled']=self.share.isChecked();D.save(self.root,self.data);self.accept()
        except Exception as e:QMessageBox.warning(self,'Cannot publish',str(e))
