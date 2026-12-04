"""Local PC consent and explicit Quick Share exchange. Never polls the clipboard."""
from PySide6.QtWidgets import *
from PySide6.QtCore import QTimer
import productivity as P
def open_center(parent,server):
    d=QDialog(parent);d.setWindowTitle('Daily Productivity / Quick Share & App Dock');d.resize(580,520)
    l=QVBoxLayout(d);l.addWidget(QLabel('Enable access only for a trusted paired phone. Text is held in memory for 5 minutes.'))
    combo=QComboBox();l.addWidget(combo)
    for key,row in server.get_devices().items():combo.addItem(row.get('name','Phone')+' / '+key[:6],key)
    share=QCheckBox('Allow Quick Share for this phone');dock=QCheckBox('Allow Smart App Dock for this phone');l.addWidget(share);l.addWidget(dock)
    apply=QPushButton('Apply permissions for this PC session');l.addWidget(apply)
    l.addWidget(QLabel('Send text to phone (paste or type explicitly)'));out=QPlainTextEdit();l.addWidget(out)
    send=QPushButton('Send to selected phone');l.addWidget(send)
    l.addWidget(QLabel('Received from phone (Refresh to read)'));incoming=QPlainTextEdit();incoming.setReadOnly(True);l.addWidget(incoming)
    status=QLabel('No text loaded');status.setWordWrap(True);l.addWidget(status)
    row=QHBoxLayout();l.addLayout(row)
    refresh=QPushButton('Refresh inbox');copy=QPushButton('Copy received text');clear=QPushButton('Clear inbox');row.addWidget(refresh);row.addWidget(copy);row.addWidget(clear)
    current={'id':None,'key':None}
    def selected():
        key=combo.currentData()
        return key if key in server.get_devices() else None
    def update(*_):
        key=selected();share.setChecked(P.enabled(key,'share'));dock.setChecked(P.enabled(key,'dock'));incoming.clear();out.clear();current.update(id=None,key=None)
        status.setText('Select a paired phone' if not key else 'Permissions are opt-in, cleared when Companion exits.')
    def save():
        key=selected()
        if key:P.configure(key,share.isChecked(),dock.isChecked());status.setText('Permissions applied')
        else:status.setText('No paired phone')
    def transmit():
        key=selected()
        if not key:return
        try:P.put(key,'to_phone',out.toPlainText());out.clear();status.setText('Text available for the phone to retrieve for 5 minutes')
        except Exception:status.setText('Enable Quick Share and enter 1–2000 characters')
    def read():
        key=selected();r=P.peek(key,'to_pc') if key else None
        incoming.setPlainText(r['text'] if r else '');current.update(id=r['id'] if r else None,key=key);status.setText('Message loaded' if r else 'No recent message')
    def copy_text():
        key=selected();r=P.peek(key,'to_pc') if key else None
        if r and current['key']==key and r['id']==current['id']:QApplication.clipboard().setText(r['text']);status.setText('Copied by request')
        else:incoming.clear();status.setText('Refresh inbox first')
    def erase():
        if selected()==current['key'] and current['id']:P.clear(current['key'],'to_pc',current['id'])
        read()
    combo.currentIndexChanged.connect(update);apply.clicked.connect(save);send.clicked.connect(transmit);refresh.clicked.connect(read);copy.clicked.connect(copy_text);clear.clicked.connect(erase)
    close=QPushButton('Close');close.clicked.connect(d.accept);l.addWidget(close)
    def expire():
        P.prune(server.get_devices())
        if current['id']:
            r=P.peek(current['key'],'to_pc')
            if not r or r['id']!=current['id']:incoming.clear();current.update(id=None,key=None);status.setText('Message expired or replaced')
    timer=QTimer(d);timer.timeout.connect(expire);timer.start(1000);update();d.exec()
