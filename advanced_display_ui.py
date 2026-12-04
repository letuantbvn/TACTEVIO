"""Advanced Display Studio: freeform normalized canvas with inspector."""
import copy,json,time
import display_preview as P
from PySide6.QtCore import Qt,QRectF,QPointF,QTimer
from PySide6.QtGui import QColor,QBrush,QPen,QFont,QFontMetrics,QTransform
from PySide6.QtWidgets import *
import advanced_display as D

class Tile(QGraphicsRectItem):
    def __init__(self,studio,data):
        super().__init__();self.studio=studio;self.data=data;self.resize_drag=False
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable|QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setPos(data['x'],data['y']);self.preview_index=0;self.preview_at=time.monotonic();self.refresh()
    def refresh(self):
        d=self.data;self.setRect(0,0,d['w'],d['h']);self.setBrush(QBrush(QColor(d['background'])));self.setPen(QPen(QColor(d['color']),2))
        self.setOpacity(d['opacity']/100)
    def paint(self,p,option,widget=None):
        d=self.data;p.setPen(QPen(QColor(d['color']),3 if self.isSelected() else 1));p.setBrush(QBrush(QColor(d['background'])));p.drawRoundedRect(self.rect(),d['radius'],d['radius'])
        stack=d.get('stack',[]);kind=stack[self.preview_index%len(stack)] if stack else d['kind']
        p.save();p.setClipRect(self.rect())
        # Use equal physical scaling for text while the normalized canvas retains its aspect ratio.
        ratio=self.studio.view.ratio;p.scale(1/ratio,1)
        r=QRectF(0,0,d['w']*ratio,d['h']).adjusted(14,9,-14,-9)
        p.setFont(QFont('Segoe UI',max(10,int(15*d['font']/100))));p.setPen(QColor(d['color']))
        label=kind.upper()+('  •  '+str(self.preview_index%len(stack)+1)+'/'+str(len(stack)) if stack else '')
        p.drawText(r,Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft,QFontMetrics(p.font()).elidedText(label,Qt.TextElideMode.ElideRight,max(0,int(r.width()))))
        if self.studio.live.isChecked():
            value,detail=P.values(kind,self.studio.sample)
            p.setPen(QColor('#f4f5f7'));p.setFont(QFont('Segoe UI',max(12,int(30*d['font']/100))))
            p.drawText(r.adjusted(0,31,0,0),Qt.AlignmentFlag.AlignVCenter|Qt.AlignmentFlag.AlignLeft,QFontMetrics(p.font()).elidedText(str(value),Qt.TextElideMode.ElideRight,max(0,int(r.width()))))
            p.setPen(QColor('#9ca3af'));p.setFont(QFont('Segoe UI',max(10,int(12*d['font']/100))))
            p.drawText(r,Qt.AlignmentFlag.AlignBottom|Qt.AlignmentFlag.AlignLeft,QFontMetrics(p.font()).elidedText(str(detail),Qt.TextElideMode.ElideRight,max(0,int(r.width()))))
        elif stack:
            p.setPen(QColor('#9ca3af'));p.drawText(r.adjusted(0,35,0,0),Qt.AlignmentFlag.AlignTop|Qt.TextFlag.TextWordWrap,' / '.join(stack))
        p.restore();p.setBrush(QColor(d['color']));p.drawRect(self.rect().right()-18,self.rect().bottom()-18,16,16)
    def itemChange(self,change,value):
        if change==QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            return QPointF(max(0,min(1000-self.data['w'],round(value.x()))),max(0,min(1000-self.data['h'],round(value.y()))))
        if change==QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.data['x']=round(value.x());self.data['y']=round(value.y());self.studio.sync()
        return super().itemChange(change,value)
    def mousePressEvent(self,e):
        self.resize_drag=e.pos().x()>self.rect().right()-25 and e.pos().y()>self.rect().bottom()-25
        if self.resize_drag:self.setSelected(True);e.accept()
        else:super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.resize_drag:
            self.data['w']=max(100,min(1000-self.data['x'],round(e.pos().x())));self.data['h']=max(150,min(1000-self.data['y'],round(e.pos().y())));self.refresh();self.studio.sync()
        else:super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if self.resize_drag:self.resize_drag=False;e.accept()
        else:super().mouseReleaseEvent(e)

class Canvas(QGraphicsView):
    ratio=16/9
    def fit(self):
        size=self.viewport().size();scale=max(.001,min((size.width()-8)/(1000*self.ratio),(size.height()-8)/1000))
        self.setTransform(QTransform().scale(scale*self.ratio,scale));self.centerOn(500,500)
    def resizeEvent(self,e):
        super().resizeEvent(e);self.fit()

class Designer(QDialog):
    def __init__(self,parent,root,devices):
        super().__init__(parent);self.root=root;self.devices=devices;self.data=D.load(root);self.index=0;self.busy=False
        self.setWindowTitle('Display Studio Pro 4.0.2');self.resize(1250,780);self.sample={}
        outer=QVBoxLayout(self);bar=QHBoxLayout();outer.addLayout(bar);self.pages=QComboBox();bar.addWidget(self.pages,1)
        for n,fn in [('New / Template',self.new),('Rename',self.rename),('Delete page',self.delete),('Import',self.import_file),('Export',self.export_file),('Device profiles',self.profiles),('Weather / OLED',self.settings)]:
            b=QPushButton(n);b.clicked.connect(fn);bar.addWidget(b)
        tools=QHBoxLayout();outer.addLayout(tools);tools.addWidget(QLabel('Edit layout:'))
        self.variant=QComboBox();self.variant.addItems(['Landscape','Portrait']);tools.addWidget(self.variant)
        tools.addWidget(QLabel('Device orientation:'));self.orientation=QComboBox();self.orientation.addItems(['Landscape','Portrait','Auto']);self.orientation.setCurrentText(self.data.get('orientation','landscape').title());tools.addWidget(self.orientation)
        copy_layout=QPushButton('Copy other orientation');copy_layout.clicked.connect(self.copy_orientation);tools.addWidget(copy_layout)
        self.live=QCheckBox('Real Live Preview');tools.addWidget(self.live);self.live_status=QLabel('Draft only');tools.addWidget(self.live_status,1)
        split=QSplitter();outer.addWidget(split,1);left=QWidget();ll=QVBoxLayout(left);ll.addWidget(QLabel('WIDGETS'))
        for k in D.KINDS:
            b=QPushButton('+ '+k.title());b.clicked.connect(lambda _,k=k:self.add(k));ll.addWidget(b)
        b=QPushButton('+ Smart Stack');b.clicked.connect(lambda:self.stack_editor());ll.addWidget(b);ll.addStretch();library=QScrollArea();library.setWidgetResizable(True);library.setWidget(left);library.setMinimumWidth(155);split.addWidget(library)
        self.scene=QGraphicsScene(0,0,1000,1000,self);self.scene.setBackgroundBrush(QColor('#0b0d11'));self.view=Canvas(self.scene);self.view.setMinimumSize(600,300);split.addWidget(self.view)
        right=QWidget();form=QFormLayout(right);self.match=QLineEdit();self.match.setPlaceholderText('Exact workspace name');form.addRow('Auto-switch',self.match);self.match.textChanged.connect(self.set_match)
        self.fields={}
        for k,lo,hi in [('x',0,900),('y',0,850),('w',100,1000),('h',150,1000),('opacity',10,100),('radius',0,32),('font',60,150)]:
            s=QSpinBox();s.setRange(lo,hi);s.valueChanged.connect(lambda v,k=k:self.change(k,v));form.addRow(k.title(),s);self.fields[k]=s
        for k in ('color','background'):
            b=QPushButton(k.title());b.clicked.connect(lambda _,k=k:self.pick(k));form.addRow(b)
        b=QPushButton('Edit stack / convert');b.clicked.connect(lambda:self.stack_editor(self.selected()));form.addRow(b)
        b=QPushButton('Preview next stack item');b.clicked.connect(self.next_stack);form.addRow(b)
        b=QPushButton('Remove widget');b.clicked.connect(self.remove);form.addRow(b);split.addWidget(right);split.setStretchFactor(1,1)
        outer.addWidget(QLabel('Drag to move. Drag lower-right handle to resize. Overlaps are allowed; later widgets appear on top.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);outer.addWidget(buttons);buttons.accepted.connect(self.publish);buttons.rejected.connect(self.reject)
        self.scene.selectionChanged.connect(self.sync);self.pages.currentIndexChanged.connect(self.switch)
        self.variant.currentIndexChanged.connect(lambda _:self.render());self.orientation.currentTextChanged.connect(lambda v:self.data.update(orientation=v.lower()))
        self.live.toggled.connect(self.refresh_live);self.preview_timer=QTimer(self);self.preview_timer.setInterval(1000);self.preview_timer.timeout.connect(self.refresh_live);self.preview_timer.start()
        self.finished.connect(self.finish_preview);self.reload()
    def finish_preview(self,*_):
        self.preview_timer.stop();self.scene.selectionChanged.disconnect(self.sync)
    def page(self):return self.data['pages'][self.index]
    def widgets(self):
        p=self.page()
        return p['portrait_widgets'] if self.variant.currentIndex()==1 else p['widgets']
    def copy_orientation(self):
        if QMessageBox.question(self,'Copy layout','Replace the current orientation with a copy of the other orientation?')!=QMessageBox.StandardButton.Yes:return
        p=self.page()
        if self.variant.currentIndex()==1:p['portrait_widgets']=D.portrait_layout(p['widgets'])
        else:p['widgets']=copy.deepcopy(p['portrait_widgets'])
        self.render()
    def refresh_live(self,*_):
        if not self.live.isChecked():
            self.live_status.setText('Draft only / not published');self.sample={};self.scene.update();return
        try:
            kinds={k for t in self.widgets() for k in t.get('stack',[t['kind']])}
            self.sample=P.sample(self.data,self.devices,kinds)
            self.live_status.setText('LIVE • local data / unpublished' if self.sample['monitor'] else 'LIVE • metrics unavailable / unpublished')
        except Exception:
            self.sample={};self.live_status.setText('LIVE • data unavailable')
        now=time.monotonic()
        for t in self.scene.items():
            if isinstance(t,Tile) and t.data.get('stack') and t.data.get('interval',0) and now-t.preview_at>=t.data['interval'] and not t.resize_drag and self.scene.mouseGrabberItem() is None:
                t.preview_index=(t.preview_index+1)%len(t.data['stack']);t.preview_at=now
        self.scene.update()
    def next_stack(self):
        t=self.selected()
        if t and t.data.get('stack'):
            t.preview_index=(t.preview_index+1)%len(t.data['stack']);t.preview_at=time.monotonic();t.update()
    def stack_editor(self,t=None):
        if t is None and len(self.widgets())>=16:return
        dlg=QDialog(self);dlg.setWindowTitle('Smart Stack • 2–6 widgets');layout=QVBoxLayout(dlg)
        layout.addWidget(QLabel('Select 2–6 unique widgets. Drag rows to reorder. The first item is shown initially.'))
        listing=QListWidget();listing.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove);layout.addWidget(listing)
        chosen=t.data.get('stack',[t.data['kind']]) if t else ['cpu','gpu','ram','network']
        for k in chosen+[k for k in D.KINDS if k not in chosen]:
            it=QListWidgetItem(k);it.setFlags(it.flags()|Qt.ItemFlag.ItemIsUserCheckable|Qt.ItemFlag.ItemIsDragEnabled);it.setCheckState(Qt.CheckState.Checked if k in chosen else Qt.CheckState.Unchecked);listing.addItem(it)
        interval=QComboBox();interval.addItem('Manual only',0)
        for n in (10,15,20,30,45,60):interval.addItem(str(n)+' seconds',n)
        interval.setCurrentIndex(max(0,interval.findData(t.data.get('interval',0) if t else 15)));layout.addWidget(interval)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);layout.addWidget(buttons);buttons.rejected.connect(dlg.reject)
        def apply():
            selected=[listing.item(i).text() for i in range(listing.count()) if listing.item(i).checkState()==Qt.CheckState.Checked]
            if not 2<=len(selected)<=6:QMessageBox.warning(dlg,'Smart Stack','Select 2–6 widgets');return
            d=t.data if t else D.tile(selected[0],100,100,600,450)
            d.update(kind=selected[0],stack=selected,interval=interval.currentData())
            if t is None:self.widgets().append(d)
            dlg.accept();self.render()
        buttons.accepted.connect(apply);dlg.exec()
    def selected(self):
        return next((i for i in self.scene.selectedItems() if isinstance(i,Tile)),None)
    def reload(self):
        self.busy=True;self.pages.clear();self.pages.addItems([p['name'] for p in self.data['pages']]);self.pages.setCurrentIndex(self.index);self.busy=False;self.render()
    def render(self):
        self.busy=True;self.scene.clear();self.match.setText(self.page()['match'])
        self.view.ratio=9/16 if self.variant.currentIndex()==1 else 16/9;self.view.fit()
        for i,d in enumerate(self.widgets()):
            t=Tile(self,d);t.setZValue(i);self.scene.addItem(t)
        self.busy=False;self.sync();self.refresh_live()
    def switch(self,i):
        if not self.busy and i>=0:self.index=i;self.render()
    def set_match(self,v):
        if not self.busy:self.page()['match']=v[:80]
    def sync(self):
        if self.busy:return
        t=self.selected();self.busy=True
        for k,s in self.fields.items():
            s.setEnabled(t is not None)
            if t:s.setValue(t.data[k])
        self.busy=False
    def change(self,k,v):
        if self.busy:return
        t=self.selected()
        if not t:return
        d=t.data
        if k=='x':v=min(v,1000-d['w'])
        if k=='y':v=min(v,1000-d['h'])
        if k=='w':v=min(v,1000-d['x'])
        if k=='h':v=min(v,1000-d['y'])
        d[k]=v;t.setPos(d['x'],d['y']);t.refresh();self.sync()
    def pick(self,k):
        t=self.selected()
        if t:
            c=QColorDialog.getColor(QColor(t.data[k]),self)
            if c.isValid():t.data[k]=c.name();t.refresh()
    def add(self,k):
        if len(self.widgets())>=16:return
        d=D.tile(k,100,100,400,400);self.widgets().append(d);t=Tile(self,d);t.setZValue(len(self.widgets()));self.scene.addItem(t);self.scene.clearSelection();t.setSelected(True)
    def remove(self):
        t=self.selected()
        if t and len(self.widgets())>1:self.widgets().remove(t.data);self.scene.removeItem(t)
    def new(self):
        if len(self.data['pages'])>=8:return
        n,ok=QInputDialog.getItem(self,'Template','Select',['Overview','Monitor','Music','Productivity'],0,False)
        if not ok:return
        p=D.template(n);p['portrait_widgets']=D.portrait_layout(p['widgets']);p['name'],ok=QInputDialog.getText(self,'New page','Unique name',text=p['name']+' '+str(len(self.data['pages'])+1))
        if ok and p['name'].strip():self.data['pages'].append(p);self.index=len(self.data['pages'])-1;self.reload()
    def rename(self):
        old=self.page()['name'];n,ok=QInputDialog.getText(self,'Rename','Name',text=old)
        if ok and n.strip():
            self.page()['name']=n.strip()[:40]
            for key,values in self.data['profiles'].items():self.data['profiles'][key]=[self.page()['name'] if x==old else x for x in values]
            self.reload()
    def delete(self):
        if len(self.data['pages'])>1 and QMessageBox.question(self,'Delete','Delete this page?')==QMessageBox.StandardButton.Yes:
            old=self.page()['name'];self.data['pages'].pop(self.index);self.data['profiles']={k:[n for n in v if n!=old] for k,v in self.data['profiles'].items()};self.index=max(0,self.index-1);self.reload()
    def import_file(self):
        p,_=QFileDialog.getOpenFileName(self,'Import layout','','JSON (*.json)')
        if not p:return
        try:
            from pathlib import Path
            f=Path(p)
            if f.stat().st_size>262144:raise ValueError('File too large')
            raw=json.loads(f.read_text('utf-8'));cfg=D.validate(raw) if raw.get('schema')==37 else D.validate(D.migrate(D.legacy.validate(raw)))
            # Import layouts only, not device identifiers or network settings.
            self.data['pages']=cfg['pages'];self.data['profiles']={};self.index=0;self.reload()
        except Exception as e:QMessageBox.warning(self,'Import failed',str(e))
    def export_file(self):
        p,_=QFileDialog.getSaveFileName(self,'Export layout','display.json','JSON (*.json)')
        if not p:return
        try:
            from pathlib import Path
            cfg=D.validate(self.data);cfg['profiles']={};cfg['weather']={'enabled':False,'label':'','lat':0,'lon':0};Path(p).write_text(json.dumps(cfg,indent=2),'utf-8')
        except Exception as e:QMessageBox.warning(self,'Export failed',str(e))
    def profiles(self):
        dlg=QDialog(self);dlg.setWindowTitle('Per-device display pages');l=QVBoxLayout(dlg);combo=QComboBox();l.addWidget(combo)
        for k,v in self.devices.items():combo.addItem(v.get('name','Device')+' / '+k[:6],k)
        listing=QListWidget();l.addWidget(listing)
        def refresh():
            listing.clear();chosen=self.data['profiles'].get(combo.currentData(),[])
            for p in self.data['pages']:
                it=QListWidgetItem(p['name']);it.setFlags(it.flags()|Qt.ItemFlag.ItemIsUserCheckable);it.setCheckState(Qt.CheckState.Checked if p['name'] in chosen else Qt.CheckState.Unchecked);listing.addItem(it)
        combo.currentIndexChanged.connect(refresh);refresh()
        b=QPushButton('Apply to selected device (none = all)');l.addWidget(b)
        def apply():
            key=combo.currentData()
            if key:self.data['profiles'][key]=[listing.item(i).text() for i in range(listing.count()) if listing.item(i).checkState()==Qt.CheckState.Checked]
            dlg.accept()
        b.clicked.connect(apply);dlg.exec()
    def settings(self):
        dlg=QDialog(self);dlg.setWindowTitle('Weather and OLED');f=QFormLayout(dlg);cfg=self.data['weather'];share=QCheckBox();share.setChecked(self.data['media_enabled']);f.addRow('Share media',share)
        weather=QCheckBox('Allow PC to send configured coordinates to Open-Meteo');weather.setChecked(cfg['enabled']);f.addRow(weather);label=QLineEdit(cfg['label']);f.addRow('Location label',label)
        lat=QDoubleSpinBox();lat.setRange(-90,90);lat.setDecimals(3);lat.setValue(cfg['lat']);f.addRow('Latitude',lat);lon=QDoubleSpinBox();lon.setRange(-180,180);lon.setDecimals(3);lon.setValue(cfg['lon']);f.addRow('Longitude',lon)
        oled=QCheckBox();oled.setChecked(self.data['oled']);f.addRow('OLED dim + pixel shift',oled);delay=QSpinBox();delay.setRange(30,1800);delay.setValue(self.data['dim_seconds']);f.addRow('Idle seconds',delay)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);f.addRow(buttons);buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject)
        if dlg.exec():self.data.update(media_enabled=share.isChecked(),oled=oled.isChecked(),dim_seconds=delay.value(),weather=dict(enabled=weather.isChecked(),label=label.text()[:60],lat=lat.value(),lon=lon.value()))
    def publish(self):
        try:D.save(self.root,self.data);self.accept()
        except Exception as e:QMessageBox.warning(self,'Invalid layout',str(e))
