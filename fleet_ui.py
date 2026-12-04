"""Graphite fleet overview. All requests are read-only except explicit enrollment."""
import threading,time
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QInputDialog,QLineEdit,QMessageBox,QAbstractItemView
import fleet_core as F
from fleet_health_ui import HealthPanel
def percent(v):return '—' if v is None else f'{v:.1f}%'
def rate(v):return '—' if v is None else f'{v*8/1e6:.2f}'
class FleetDialog(QDialog):
    def __init__(self,parent,root,local_provider):
        super().__init__(parent);self.setWindowTitle('Multi-PC Operations Center');self.resize(1240,900)
        self.registry=F.Registry(root/'fleet_registry.json');self.agg=F.Aggregator(self.registry);self.local_provider=local_provider
        self.stop=threading.Event();self.enrollment=ThreadPoolExecutor(max_workers=1);self.job=None
        v=QVBoxLayout(self);title=QLabel('FLEET OVERVIEW  /  V2.8');title.setStyleSheet('font-size:21px;font-weight:700;color:#f1a85d');v.addWidget(title)
        self.summary=QLabel('Initializing…');v.addWidget(self.summary)
        self.table=QTableWidget(0,11);self.table.setHorizontalHeaderLabels(['PC','State','CPU','RAM','GPU','Disk','RX Mbps','TX Mbps','RTT ms','Last poll','Favorite'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Interactive);self.table.setColumnWidth(0,180);v.addWidget(self.table)
        bar=QHBoxLayout()
        for name,cb in [('Enroll PC',self.add),('Rename',self.rename),('Favorite',self.favorite),('Forget locally',self.remove),('Close',self.reject)]:
            b=QPushButton(name);b.clicked.connect(cb);bar.addWidget(b)
        v.addLayout(bar)
        self.health=HealthPanel(root);v.addWidget(self.health,2)
        self.note=QLabel('Read-only • up to 12 remote PCs • 4 concurrent polls • target approval required. Forgetting does not revoke the credential on the target PC.');self.note.setWordWrap(True);v.addWidget(self.note)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(500);self.refresh()
        self.finished.connect(self.cleanup)
    def selected(self):
        i=self.table.currentRow();item=self.table.item(i,0) if i>=0 else None
        return item.data(Qt.ItemDataRole.UserRole) if item else None
    def add(self):
        if self.job:return
        alias,ok=QInputDialog.getText(self,'Enroll PC','Display name')
        if not ok:return
        link,ok=QInputDialog.getText(self,'Secure enrollment','On target PC open Pair / QR. Paste modern link; approve ONLY fleet permission.',QLineEdit.EchoMode.Password)
        if not ok:return
        self.note.setText('Waiting for explicit approval on target PC (fleet permission only)…')
        self.job=self.enrollment.submit(F.enroll,link,alias,self.stop);self.alias=alias
    def rename(self):
        key=self.selected()
        if key not in self.registry.records:return
        name,ok=QInputDialog.getText(self,'Rename PC','Alias',text=self.registry.records[key]['alias'])
        if ok:self.registry.edit(key,alias=name)
    def favorite(self):
        key=self.selected()
        if key in self.registry.records:self.registry.edit(key,favorite=not self.registry.records[key]['favorite'])
    def remove(self):
        key=self.selected()
        if key in self.registry.records and QMessageBox.question(self,'Forget PC','Remove local credential? Revoke it separately on target PC.')==QMessageBox.StandardButton.Yes:self.registry.remove(key)
    def refresh(self):
        if self.job and self.job.done():
            try:
                row,token=self.job.result();self.registry.add(row,token,self.alias);self.note.setText('Enrollment verified. Read-only fleet polling active.')
            except Exception as e:self.note.setText('Enrollment failed: '+type(e).__name__+'. Check pairing approval and certificate.')
            self.job=None
        key=self.selected();rows=self.agg.tick()
        m=F.sanitize(self.local_provider());age=max(0,int(time.time()*1000-m['timestamp_ms'])) if m.get('timestamp_ms') else None
        state=F.sample_state(m,age)
        rows.insert(0,dict(server_id='local',alias='This PC',state='local / '+state,metrics=m if state=='live' else {},favorite=False))
        self.summary.setText(f'{len(rows)} PCs  |  {sum(r["state"]=="online" for r in rows)} remote online  |  1 local  |  {len(rows)-1} remote registered')
        self.health.update_rows(rows)
        self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            m=r.get('metrics',{}) if r['state']=='online' or r['server_id']=='local' else {}
            display=r['state']+(' / '+r['sample_state'] if r.get('sample_state') not in (None,'live') else '')
            values=[r['alias'],display,*[percent(m.get(k)) for k in ('cpu','ram','gpu','disk')],rate(m.get('network_rx_bps')),rate(m.get('network_tx_bps')),str(r.get('rtt_ms','—')),('—' if r.get('age_s') is None else f"{r['age_s']:.1f}s"),'Yes' if r['favorite'] else '—']
            for j,v in enumerate(values):
                item=QTableWidgetItem(str(v))
                if j==0:item.setData(Qt.ItemDataRole.UserRole,r['server_id'])
                self.table.setItem(i,j,item)
            if r['server_id']==key:self.table.selectRow(i)
    def cleanup(self,*args):
        self.timer.stop();self.stop.set();self.agg.close();self.enrollment.shutdown(wait=False,cancel_futures=True)
