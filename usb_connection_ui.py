"""Qt USB connection manager, with cable recovery only for the selected phone."""
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject,QTimer,QSettings,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import *
import usb_connection as U
import release_security as R
import phone_health as PH
import tempfile,shutil,hashlib,time
from pathlib import Path

class Session:
    def __init__(self):self.adb=None;self.serial=None;self.port=None;self.owned=False
    def enable(self,path,port,preferred=None):
        self.adb=U.ADB(path);self.serial=preferred or self.adb.wired();self.port=port
        self.owned=self.adb.ensure(self.serial,self.port)
        return self.serial
    def refresh(self):
        if not self.serial:raise RuntimeError('Enable USB again to select a phone')
        self.owned=self.adb.ensure(self.serial,self.port) or self.owned
        return self.serial
    def launch(self):
        return self.adb.launch(self.serial)
    def install(self,root):
        root=Path(root)
        manifest=next((p for p in (root/'Android'/'release_v402.json',root/'dist'/'release_v402.json') if p.is_file()),None)
        if manifest is None:raise RuntimeError('Signed 4.0.2 release APK not available')
        meta=R.verify(manifest,apk_only=True)
        if meta['version']!=R.VERSION:raise RuntimeError('APK version mismatch')
        row=meta['files']['android']
        with tempfile.TemporaryDirectory(prefix='StreamDeskAPK-') as folder:
            target=Path(folder)/row['name'];shutil.copyfile(manifest.parent/row['name'],target)
            if R.digest(target)!=row['sha256']:raise RuntimeError('Staged APK hash mismatch')
            return self.adb.install(self.serial,target)
    def disable(self):
        try:
            if self.owned and self.serial:self.adb.remove(self.serial,self.port)
        finally:self.adb=None;self.serial=None;self.port=None;self.owned=False

class Controller(QObject):
    def __init__(self,studio,root):
        super().__init__(studio);self.studio=studio;self.root=root;self.session=Session()
        self.settings=QSettings('StreamDesk','USB');self.pool=ThreadPoolExecutor(max_workers=1)
        self.path=U.find_adb(root,self.settings.value('adb',''));self.future=None;self.job=''
        self.active=False;self.ready=False;self.status='USB disabled';self.closed=False
        self.scope='desk39/'+hashlib.sha256(str(root).lower().encode()).hexdigest()[:16]+'/'
        self.saved=self.settings.value(self.scope+'serial','')
        self.auto=self.settings.value(self.scope+'auto',False,type=bool)
        self.auto_launch=self.settings.value(self.scope+'launch',False,type=bool)
        self.last_server=None;self.next_refresh=0;self.last_install='';self.restore_mode=False
        self.timer=QTimer(self);self.timer.timeout.connect(self.tick);self.timer.start(1500)
    def submit(self,job,fn,*args):
        self.job=job;self.future=self.pool.submit(fn,*args)
    def tick(self):
        if self.closed:return
        server=self.studio.server
        if server is not self.last_server:
            self.last_server=server
            if server and self.auto and self.path and U.serial_ok(self.saved) and not self.active and self.future is None:
                self.active=True;self.ready=False;self.restore_mode=True
                self.status='Waiting for saved USB phone';self.submit('enable',self.session.enable,self.path,server.port,self.saved)
        if self.future is not None:
            if not self.future.done():return
            job=self.job
            try:
                result=self.future.result()
                if job=='disable':self.status='USB disabled';self.ready=False
                elif job=='install':
                    self.last_install='APK installation confirmed by Android';self.status=self.last_install
                elif job=='launch':
                    self.status='App launch requested (unlock phone if needed)'
                elif self.active:
                    changed=not self.ready;self.status='USB tunnel ready / '+result;self.ready=True
                    self.saved=result;self.settings.setValue(self.scope+'serial',result)
                    if changed and self.auto_launch:
                        self.future=None;self.submit('launch',self.session.launch);return
            except Exception as e:
                if job in ('install','launch'):
                    self.status=str(e)
                    if job=='install':self.last_install='APK install failed or not confirmed: '+str(e)
                else:
                    self.ready=False;self.status=str(e)
                    if job=='enable' and not self.restore_mode:self.active=False
            self.future=None
        if not self.active:
            if self.session.adb is not None:self.submit('disable',self.session.disable)
        elif not self.studio.server:self.disable()
        elif self.future is None and time.monotonic()>=self.next_refresh:
            self.next_refresh=time.monotonic()+6;self.submit('refresh',self.session.refresh)
    def enable(self):
        if self.future is not None or self.active:return
        if not self.studio.server:self.studio.start()
        if not self.studio.server:return
        if not self.path:self.status='Select adb.exe from official Android Platform-Tools';return
        self.active=True;self.ready=False;self.restore_mode=False;self.status='Checking authorized USB phone...'
        self.submit('enable',self.session.enable,self.path,self.studio.server.port)
    def disable(self):
        self.active=False;self.ready=False;self.status='USB disabled'
        if self.future is None and self.session.adb is not None:self.submit('disable',self.session.disable)
    def close(self):
        self.closed=True;self.timer.stop();self.active=False
        self.pool.submit(self.session.disable)
        self.pool.shutdown(wait=True)
    def open(self):
        d=QDialog(self.studio);d.setWindowTitle('Smart USB / TACTEVIO 4.0.2');d.resize(560,610);v=QVBoxLayout(d)
        v.addWidget(QLabel('Connect one Android phone with a data cable. Enable USB debugging and approve this PC on the phone.'))
        path=QLabel();path.setWordWrap(True);v.addWidget(path)
        def choose():
            f,_=QFileDialog.getOpenFileName(d,'Choose official adb.exe','','adb.exe (adb.exe)')
            if f and not self.active and self.future is None:
                self.path=U.find_adb(self.root,f)
                if self.path:self.settings.setValue('adb',self.path)
        select=QPushButton('Locate adb.exe');select.clicked.connect(choose);v.addWidget(select)
        download=QPushButton('Download official Android Platform-Tools');download.clicked.connect(lambda:QDesktopServices.openUrl(QUrl('https://developer.android.com/tools/releases/platform-tools')));v.addWidget(download)
        state=QLabel();state.setWordWrap(True);v.addWidget(state)
        auto=QCheckBox('Restore selected USB phone when server starts');auto.setChecked(self.auto);v.addWidget(auto)
        launch=QCheckBox('Open TACTEVIO app on USB reconnect (unlock manually)');launch.setChecked(self.auto_launch);v.addWidget(launch)
        def preferences():
            self.auto=auto.isChecked();self.auto_launch=launch.isChecked()
            self.settings.setValue(self.scope+'auto',self.auto);self.settings.setValue(self.scope+'launch',self.auto_launch)
        auto.toggled.connect(preferences);launch.toggled.connect(preferences)
        on=QPushButton('Enable USB / Start server');on.clicked.connect(self.enable);v.addWidget(on)
        off=QPushButton('Disable USB');off.clicked.connect(self.disable);v.addWidget(off)
        pair=QPushButton('Pair new phone via USB');v.addWidget(pair)
        def pair_now():
            if self.ready and self.active:d.accept();self.studio.pair(usb=True)
        pair.clicked.connect(pair_now)
        install=QPushButton('Install / update signed TACTEVIO APK');v.addWidget(install)
        def install_now():
            if self.ready and self.active and self.future is None and QMessageBox.question(d,'Install APK','Install the verified 4.0.2 APK on the selected USB phone? Existing app data is retained; Android may require confirmation.')==QMessageBox.StandardButton.Yes:
                self.last_install='Installing APK...';self.status=self.last_install;self.submit('install',self.session.install,self.root)
        install.clicked.connect(install_now)
        open_app=QPushButton('Open TACTEVIO on selected phone');v.addWidget(open_app)
        def open_now():
            if self.ready and self.active and self.future is None:self.submit('launch',self.session.launch)
        open_app.clicked.connect(open_now)
        health=QLabel();health.setWordWrap(True);v.addWidget(health)
        note=QLabel('Already paired? Android → Devices → saved PC → USB. Wi-Fi/LAN remains available separately. Cable reconnect is retried for this same phone while Companion runs.');note.setWordWrap(True);v.addWidget(note)
        close=QPushButton('Close');close.clicked.connect(d.accept);v.addWidget(close)
        def refresh():
            path.setText(self.path or 'ADB not found — download/extract or locate adb.exe');state.setText(self.status)
            on.setEnabled(not self.active and self.future is None and bool(self.path));select.setEnabled(not self.active and self.future is None);off.setEnabled(self.active);pair.setEnabled(self.active and self.ready);install.setEnabled(self.active and self.ready and self.future is None);open_app.setEnabled(self.active and self.ready and self.future is None)
            try:
                import pro_server as S
                rows=PH.snapshot(S.get_devices())
                health.setText('Phone health (opt-in / live)\\n'+('\\n'.join('{}: {}% / {} / {} °C / {}'.format(r['name'],r['level'],'Charging' if r['charging'] else 'Battery',r['temperature'] if r['temperature'] is not None else '—',r['transport']) for r in rows) if rows else 'No recent battery report. Enable sharing on Android.')+'\\n'+self.last_install)
            except Exception:health.setText('Phone health unavailable')
        timer=QTimer(d);timer.timeout.connect(refresh);timer.start(350);refresh();d.exec()
