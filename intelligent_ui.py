"""Local Rule Studio; edits are drafts, applying disarms engine before explicit Start."""
import copy,datetime
from PySide6.QtWidgets import *
from PySide6.QtCore import Qt,QTimer
import intelligent_rules as R
import advanced_display as AD
import workspace_model as WM

def open_studio(parent,S):
    d=QDialog(parent);d.setWindowTitle('Intelligent Control Deck • Rule Studio');d.resize(1000,680)
    l=QVBoxLayout(d);l.addWidget(QLabel('WHEN condition stays true → THEN notify or change presentation. No automatic PC commands.'))
    try:rows=R.load(S.ROOT)
    except Exception as e:QMessageBox.warning(d,'Invalid rules','Existing rule file is invalid; not overwritten. '+str(e));return
    table=QTableWidget(0,7);table.setHorizontalHeaderLabels(['Enabled','Rule','Condition','Hold','Cooldown','Priority','Action / target']);table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);table.horizontalHeader().setStretchLastSection(True);l.addWidget(table,2)
    status=QLabel();status.setWordWrap(True);l.addWidget(status)
    def engine():return parent.server.rules if parent.server else None
    def refresh():
        table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            values=['Yes' if r['enabled'] else 'No',r['name'],f"{r['trigger']} {r['op']} {r['value']}",str(r['hold'])+'s',str(r['cooldown'])+'s',str(r['priority']),r['action']+' '+r['target']]
            for j,v in enumerate(values):table.setItem(i,j,QTableWidgetItem(v))
        table.resizeColumnsToContents()
    def edit(index):
        old=rows[index] if 0<=index<len(rows) else R.make('New rule','cpu',90)
        if index<0 and len(rows)>=32:return
        q=QDialog(d);q.setWindowTitle('Configure rule');form=QFormLayout(q)
        name=QLineEdit(old['name']);enabled=QCheckBox();enabled.setChecked(old['enabled']);trigger=QComboBox();trigger.addItems(R.TRIGGERS);trigger.setCurrentText(old['trigger']);op=QComboBox();op.addItems(['>=','<=']);op.setCurrentText(old['op'])
        value=QLineEdit(str(old['value']));action=QComboBox();action.addItems(R.ACTIONS);action.setCurrentText(old['action']);target=QComboBox();target.setEditable(False)
        hold=QSpinBox();hold.setRange(0,600);hold.setValue(old['hold']);cool=QSpinBox();cool.setRange(10,3600);cool.setValue(old['cooldown']);priority=QSpinBox();priority.setRange(0,100);priority.setValue(old['priority'])
        for label,w in [('Name',name),('Enabled',enabled),('Trigger',trigger),('Compare',op),('Value / executable',value),('Hold seconds',hold),('Cooldown seconds',cool),('Priority',priority),('Action',action),('Target',target)]:form.addRow(label,w)
        def targets(*_):
            target.clear();act=action.currentText()
            if act=='workspace':target.addItems([p['name'] for p in WM.upgrade(S.load())])
            elif act=='display':target.addItems([p['name'] for p in AD.load(S.ROOT)['pages']])
            if old['target']:target.setCurrentText(old['target'])
            target.setEnabled(act in ('workspace','display'))
        def trigger_changed(*_):
            t=trigger.currentText();op.setEnabled(t in R.METRICS);value.setEnabled(t!='obs_recording')
        action.currentTextChanged.connect(targets);trigger.currentTextChanged.connect(trigger_changed);targets();trigger_changed()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);form.addRow(buttons);buttons.rejected.connect(q.reject)
        def accept():
            try:
                t=trigger.currentText();v=float(value.text()) if t in R.METRICS else value.text() if t=='foreground' else True
                r=dict(old,name=name.text(),enabled=enabled.isChecked(),trigger=t,op=op.currentText(),value=v,hold=hold.value(),cooldown=cool.value(),priority=priority.value(),action=action.currentText(),target=target.currentText())
                r=R.validate([r])[0]
                if index<0:rows.append(r)
                else:rows[index]=r
                q.accept();refresh()
            except Exception as e:QMessageBox.warning(q,'Rule validation',str(e))
        buttons.accepted.connect(accept);q.exec()
    bar=QHBoxLayout();l.addLayout(bar)
    def button(label,fn):
        b=QPushButton(label);b.clicked.connect(fn);bar.addWidget(b);return b
    button('Add rule',lambda:edit(-1));button('Edit selected',lambda:edit(table.currentRow()) if table.currentRow()>=0 else None)
    def remove():
        i=table.currentRow()
        if i>=0 and QMessageBox.question(d,'Remove rule','Remove selected draft rule?')==QMessageBox.StandardButton.Yes:rows.pop(i);refresh()
    button('Remove',remove)
    def save():
        try:
            R.save(S.ROOT,rows)
            if engine():engine().configure(rows)
            status.setText('Saved. Engine disarmed; press Start rules to enable.');return True
        except Exception as e:QMessageBox.warning(d,'Save failed',str(e));return False
    button('Save rules',save)
    def start():
        e=engine()
        if not e:QMessageBox.information(d,'Start Companion','Start Companion server first.');return
        if QMessageBox.question(d,'Enable automation','Save these rules and enable notification/context automation for this server session?')==QMessageBox.StandardButton.Yes and save():e.arm(True)
    button('Start rules',start);button('Stop rules',lambda:engine().arm(False) if engine() else None)
    l.addWidget(QLabel('Notification Center / recent rule activations (in memory only)'))
    history=QListWidget();l.addWidget(history,1);bottom=QHBoxLayout();l.addLayout(bottom)
    clear=QPushButton('Clear notifications');clear.clicked.connect(lambda:engine().clear() if engine() else None);bottom.addWidget(clear)
    close=QPushButton('Close');close.clicked.connect(d.accept);bottom.addWidget(close)
    def update():
        e=engine();s=e.snapshot() if e else {'armed':False,'events':[],'context':{}}
        status.setText(('ARMED' if s['armed'] else 'DISARMED')+' • '+('Companion running' if e else 'Start Companion first')+' • Active: '+', '.join(s['context'])+' • Save/Start applies drafts')
        entries=[datetime.datetime.fromtimestamp(x['at']/1000).strftime('%H:%M:%S')+'  '+x['title']+'  / '+x['action'] for x in reversed(s['events'])]
        if entries!=[history.item(i).text() for i in range(history.count())]:history.clear();history.addItems(entries)
    timer=QTimer(d);timer.timeout.connect(update);timer.start(1000);refresh();update();d.exec()
