"""Fleet comparison and alert controls, using only bounded in-session samples."""
import json,time
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor,QPainter,QPen
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QListWidget,QListWidgetItem,QAbstractItemView,QPlainTextEdit,QPushButton,QCheckBox,QSpinBox,QDialog,QFormLayout,QDialogButtonBox,QFileDialog,QMessageBox,QTabWidget)
import fleet_health as H
COLORS=('#77cba0','#68bbda','#f1a85d','#a394eb')
class Comparison(QWidget):
    def __init__(self):
        super().__init__();self.series=[];self.metric_name='cpu';self.setMinimumHeight(200)
    def paintEvent(self,e):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.fillRect(self.rect(),QColor('#1d1f24'))
        left,top,right,bottom=58,28,self.width()-14,self.height()-24
        if right<=left or bottom<=top:return
        points=[v[self.metric_name] for _,samples in self.series for v in samples if v.get(self.metric_name) is not None]
        maximum=100 if self.metric_name in ('cpu','ram','gpu','disk') else max(1,max(points,default=1)*1.15)
        end=time.time();start=end-300
        for i in range(5):
            y=top+(bottom-top)*i/4;p.setPen(QColor('#363940'));p.drawLine(left,int(y),right,int(y));p.setPen(QColor('#9ca3af'));p.drawText(4,int(y)+4,f'{maximum*(4-i)/4:.1f}')
        for i,(name,rows) in enumerate(self.series):
            p.setPen(QPen(QColor(COLORS[i]),2));previous=None
            for r in rows:
                v=r.get(self.metric_name);t=r['at']
                if v is None or not start<=t<=end:previous=None;continue
                x=left+(right-left)*(t-start)/300;y=bottom-(bottom-top)*min(v,maximum)/maximum
                if previous and t-previous[2]<=15:p.drawLine(int(previous[0]),int(previous[1]),int(x),int(y))
                p.drawEllipse(int(x)-2,int(y)-2,4,4);previous=(x,y,t)
            p.drawText(left+i*max(65,(right-left)//4),16,name[:20])
        p.setPen(QColor('#9ca3af'));p.drawText(left,self.height()-5,'-5 min');p.drawText(right-35,self.height()-5,'Now')
class HealthPanel(QWidget):
    def __init__(self,root):
        super().__init__();self.path=Path(root)/'fleet_alerts.json';self.history=H.History(H.load(self.path));self.alias={};self.rows=[];self.ids=[];self.selection_initialized=False
        v=QVBoxLayout(self);top=QHBoxLayout()
        self.metric_name=QComboBox();self.metric_name.addItems(list(H.METRICS));self.metric_name.currentTextChanged.connect(self.render)
        top.addWidget(QLabel('Metric'));top.addWidget(self.metric_name)
        for title,callback in [('Alert thresholds',self.configure),('Export redacted JSON',self.export)]:
            b=QPushButton(title);b.clicked.connect(callback);top.addWidget(b)
        top.addStretch();v.addLayout(top)
        self.tabs=QTabWidget();v.addWidget(self.tabs)
        compare=QWidget();cl=QVBoxLayout(compare);self.devices=QListWidget();self.devices.setMaximumHeight(90);self.devices.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection);self.devices.itemSelectionChanged.connect(self.render);cl.addWidget(QLabel('Select up to four PCs (current session, five-minute window)'));cl.addWidget(self.devices);self.chart=Comparison();cl.addWidget(self.chart);self.tabs.addTab(compare,'Compare')
        health=QWidget();hl=QVBoxLayout(health);self.stats=QPlainTextEdit();self.stats.setReadOnly(True);hl.addWidget(self.stats);self.tabs.addTab(health,'Connection health')
        events=QWidget();el=QVBoxLayout(events);self.events=QPlainTextEdit();self.events.setReadOnly(True);el.addWidget(self.events);self.tabs.addTab(events,'Alerts / timeline')
        self.notice=QLabel('Alerts disabled');self.notice.setWordWrap(True);v.addWidget(self.notice)
    def update_rows(self,rows):
        self.rows=rows;self.alias={r['server_id']:r['alias'] for r in rows};self.history.update(rows)
        ids=list(self.alias)
        if ids!=self.ids or any(self.devices.item(i).text()!=self.alias[k] for i,k in enumerate(ids)):
            chosen={i.data(Qt.ItemDataRole.UserRole) for i in self.devices.selectedItems()}
            self.devices.blockSignals(True);self.devices.clear()
            for k in ids:
                item=QListWidgetItem(self.alias[k]);item.setData(Qt.ItemDataRole.UserRole,k);self.devices.addItem(item)
                item.setSelected(k in chosen or (not self.selection_initialized and len(ids[:4])>ids.index(k)))
            self.selection_initialized=True;self.ids=ids;self.devices.blockSignals(False)
        self.render()
    def render(self,*args):
        selected=self.devices.selectedItems()
        if len(selected)>4:
            self.devices.blockSignals(True)
            for item in selected[4:]:item.setSelected(False)
            self.devices.blockSignals(False);selected=selected[:4]
        self.chart.metric_name=self.metric_name.currentText();self.chart.series=[(i.text(),list(self.history.samples.get(i.data(Qt.ItemDataRole.UserRole),[]))) for i in selected];self.chart.update()
        stats=[]
        for r in self.rows:
            k=r['server_id'];s=self.history.stats(k)
            stats.append(f"{r['alias']}  |  {r['state']}  |  RTT avg {s['mean']} ms  |  jitter {s['jitter']} ms  |  reconnects {s['reconnects']}  |  n={s['samples']}")
        st='\n'.join(stats)
        if self.stats.toPlainText()!=st:self.stats.setPlainText(st)
        ev='\n'.join(f"{time.strftime('%H:%M:%S',time.localtime(e['at']))}  {self.alias.get(e['device'],'Removed PC')}  {e['kind']} / {e['detail']}" for e in reversed(self.history.events))
        if self.events.toPlainText()!=ev:self.events.setPlainText(ev)
        n=len(self.history.active);self.notice.setText(f'{n} active alerts | 2 consecutive polls | foreground only' if self.history.settings['enabled'] else 'Alerts disabled (enable in Alert thresholds)')
        self.notice.setStyleSheet('color:#f1a85d' if n else 'color:#9ca3af')
    def configure(self):
        d=QDialog(self);d.setWindowTitle('Fleet alert thresholds');f=QFormLayout(d);enabled=QCheckBox();enabled.setChecked(self.history.settings['enabled']);f.addRow('Enable foreground alerts',enabled);offline=QCheckBox();offline.setChecked(self.history.settings['offline']);f.addRow('Connection failure',offline);fields={}
        for k in H.DEFAULTS:
            b=QSpinBox();b.setRange(1,5000 if k=='rtt_ms' else 100);b.setValue(int(self.history.settings[k]));fields[k]=b;f.addRow(k,b)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);f.addRow(buttons)
        if d.exec():
            c=dict(enabled=enabled.isChecked(),offline=offline.isChecked(),**{k:b.value() for k,b in fields.items()})
            try:H.save(self.path,c);self.history.configure(c);self.render()
            except OSError:QMessageBox.warning(self,'Settings','Could not save thresholds.')
    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'Save redacted fleet report','fleet_diagnostics.json','JSON (*.json)')
        if path:
            try:Path(path).write_text(json.dumps(self.history.export(),indent=2,allow_nan=False),encoding='utf-8')
            except OSError:QMessageBox.warning(self,'Export','Could not write report.')
