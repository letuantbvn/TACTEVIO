"""Local marketplace UI; package install and execution are separate consent steps."""
import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QComboBox,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QMessageBox,QFileDialog,QSplitter,QWidget)
import plugin_sdk as P

class Marketplace(QDialog):
    def __init__(self,parent,root,add_tile,icon_provider=lambda s:None,usage_provider=None,rebind=None):
        super().__init__(parent);self.setWindowTitle('Plugin Marketplace / 2.9');self.resize(1000,690)
        self.registry=P.Registry(root);self.usage_provider=usage_provider;self.rebind=rebind;self.add_tile=add_tile;self.icon_provider=icon_provider;self.builtins={p['id']:p for p in P.catalog()}
        v=QVBoxLayout(self);heading=QLabel('PLUGIN MARKETPLACE  /  LOCAL SDK V1');heading.setStyleSheet('font-size:22px;font-weight:700;color:#f1a85d');v.addWidget(heading)
        intro=QLabel('Declarative packages only. No automatic downloads or Python execution. New and updated packages start disabled.');intro.setWordWrap(True);v.addWidget(intro)
        filters=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search name, category, author, ID');filters.addWidget(self.search,2)
        self.filter=QComboBox();self.filter.addItems(['All packages','Installed','Catalog']);filters.addWidget(self.filter);v.addLayout(filters)
        split=QSplitter();self.list=QListWidget();split.addWidget(self.list)
        right=QWidget();r=QVBoxLayout(right);self.details=QPlainTextEdit();self.details.setReadOnly(True);r.addWidget(self.details,2)
        r.addWidget(QLabel('Actions / add to current draft profile'));self.actions=QListWidget();r.addWidget(self.actions,2);split.addWidget(right);split.setSizes([320,680]);v.addWidget(split,1)
        self.controls={}
        bar=QHBoxLayout()
        for title,cb in [('Install catalog',self.install_catalog),('Import package',self.import_package),('Export package',self.export_package),('Enable / disable',self.toggle),('Rollback',self.rollback),('Uninstall',self.remove),('Add action to draft',self.add)]:
            b=QPushButton(title);b.clicked.connect(cb);bar.addWidget(b);self.controls[title]=b
        v.addLayout(bar)
        tools=QHBoxLayout()
        for title,cb in [('Check draft & published tiles',self.show_usage),('Rebind selected draft tile',self.rebind_tile)]:
            b=QPushButton(title);b.clicked.connect(cb);tools.addWidget(b)
            b.setEnabled(usage_provider is not None if title.startswith('Check') else rebind is not None)
        v.addLayout(tools)
        self.note=QLabel('Permissions: Advanced + Input + Control for remote managed actions. Hotkeys act on the foreground app. Publish draft separately.');self.note.setWordWrap(True);v.addWidget(self.note)
        self.search.textChanged.connect(self.refresh);self.filter.currentTextChanged.connect(self.refresh);self.list.currentItemChanged.connect(self.detail);self.actions.currentItemChanged.connect(self.buttons);self.refresh()
    def guard(self,fn):
        try:fn()
        except Exception as e:QMessageBox.warning(self,'Marketplace',str(e)[:400])
    def selected(self):
        i=self.list.currentItem();return i.data(Qt.ItemDataRole.UserRole) if i else None
    def package(self):
        k=self.selected();return self.rows[k]['package'] if k in self.rows else self.builtins.get(k)
    def refresh(self,*args):
        k=self.selected();self.rows=self.registry.rows();self.list.blockSignals(True);self.list.clear();q=self.search.text().casefold().strip();mode=self.filter.currentText()
        for key in sorted(set(self.rows)|set(self.builtins)):
            record=self.rows.get(key);p=record['package'] if record else self.builtins[key]
            if mode=='Installed' and not record or mode=='Catalog' and key not in self.builtins:continue
            if q not in ' '.join([key,p['name'],p['author'],p['category']]).casefold():continue
            state='Enabled' if record and record['enabled'] else 'Disabled' if record else 'Catalog'
            item=QListWidgetItem(p['name']+'\n'+p['version']+' / '+state+' / '+p['category']);item.setData(Qt.ItemDataRole.UserRole,key)
            ico=self.icon_provider(p['actions'][0]['icon'])
            if ico is not None:item.setIcon(ico)
            self.list.addItem(item)
            if key==k:self.list.setCurrentItem(item)
        if self.list.currentRow()<0 and self.list.count():self.list.setCurrentRow(0)
        self.list.blockSignals(False);self.detail()
    def describe(self,p):
        return p['name']+'  '+p['version']+'\nAuthor (self-declared): '+p['author']+'\nCategory: '+p['category']+'\n'+p['description']+'\n\nSDK 1 / hotkey + delay only\nRequires device Control + Advanced + Input\nForeground keyboard actions; review every chord.\nSHA-256 (checksum, not signature): '+P.fingerprint(p)+'\n\n'+ '\n'.join(a['label']+': '+'; '.join(' + '.join(s['keys']) if s['type']=='hotkey' else str(s['ms'])+' ms' for s in a['steps']) for a in p['actions'])
    def detail(self,*args):
        p=self.package();k=self.selected();self.actions.clear()
        if not p:self.details.clear();self.buttons();return
        r=self.rows.get(k);text=self.describe(p)
        if r:text+='\n\nInstalled / '+('enabled' if r['enabled'] else 'disabled')+'\nRollback: '+(r['previous']['version'] if r['previous'] else 'none')
        if k in self.builtins and r and P.version(self.builtins[k]['version'])>P.version(p['version']):text+='\nCatalog update available.'
        self.details.setPlainText(text)
        for a in p['actions']:
            item=QListWidgetItem(a['label']);item.setData(Qt.ItemDataRole.UserRole,a['id']);ico=self.icon_provider(a['icon'])
            if ico is not None:item.setIcon(ico)
            self.actions.addItem(item)
        self.actions.setCurrentRow(0);self.buttons()
    def buttons(self,*args):
        k=self.selected();r=self.rows.get(k);p=self.package()
        self.controls['Install catalog'].setEnabled(k in self.builtins and (not r or P.version(self.builtins[k]['version'])>P.version(r['package']['version'])))
        self.controls['Export package'].setEnabled(p is not None)
        self.controls['Enable / disable'].setEnabled(bool(r));self.controls['Rollback'].setEnabled(bool(r and r['previous']))
        self.controls['Uninstall'].setEnabled(bool(r));self.controls['Add action to draft'].setEnabled(bool(r and r['enabled'] and self.actions.currentItem()))
    def approve(self,p):
        d=QDialog(self);d.setWindowTitle('Review package / install disabled');d.resize(660,500);v=QVBoxLayout(d);t=QPlainTextEdit(self.describe(p));t.setReadOnly(True);v.addWidget(t)
        b=QPushButton('Install disabled');b.clicked.connect(d.accept);v.addWidget(b);b=QPushButton('Cancel');b.clicked.connect(d.reject);v.addWidget(b)
        return d.exec()==QDialog.DialogCode.Accepted
    def install(self,p):
        if self.approve(p):self.registry.install(p);self.refresh()
    def install_catalog(self):self.guard(lambda:self.install(self.builtins[self.selected()]))
    def import_package(self):
        path,_=QFileDialog.getOpenFileName(self,'Import declarative plugin','','TACTEVIO plugin (*.sdplugin *.json)')
        if path:self.guard(lambda:self.install(P.read_package(path)))
    def export_package(self):
        p=self.package()
        if not p:return
        path,_=QFileDialog.getSaveFileName(self,'Export package',p['id']+'-'+p['version']+'.sdplugin','TACTEVIO plugin (*.sdplugin)')
        if path:self.guard(lambda:P.write_package(path,p))
    def toggle(self):
        def work():
            k=self.selected();r=self.rows[k];on=not r['enabled']
            if on and QMessageBox.question(self,'Enable keyboard actions?','Authorized paired devices with Control, Advanced and Input can trigger published plugin tiles. Enable this exact package version?')!=QMessageBox.StandardButton.Yes:return
            self.registry.enable(k,on,expected_digest=r['sha256']);self.refresh()
        self.guard(work)
    def rollback(self):
        def work():
            if QMessageBox.question(self,'Rollback','Restore previous package version, disabled? Tiles pinned to a different version must be rebound.')==QMessageBox.StandardButton.Yes:self.registry.rollback(self.selected());self.refresh()
        self.guard(work)
    def remove(self):
        def work():
            if QMessageBox.question(self,'Uninstall','Remove package? Existing tiles remain in profiles but fail safely until exact package is installed and enabled.')==QMessageBox.StandardButton.Yes:self.registry.remove(self.selected());self.refresh()
        self.guard(work)
    def show_usage(self):
        def work():
            report=self.usage_provider();d=QDialog(self);d.setWindowTitle('Plugin tile health');d.resize(760,480)
            v=QVBoxLayout(d);t=QPlainTextEdit();t.setReadOnly(True)
            t.setPlainText('\n'.join(f"{scope}: {r['profile']} / {r['tile']} / {r['plugin']} / {r['state']}" for scope,rows in report.items() for r in rows) or 'No managed tiles.')
            v.addWidget(t);b=QPushButton('Close');b.clicked.connect(d.accept);v.addWidget(b);d.exec()
        self.guard(work)
    def rebind_tile(self):
        self.guard(self.rebind)
    def add(self):
        def work():
            p=self.package();a=next(a for a in p['actions'] if a['id']==self.actions.currentItem().data(Qt.ItemDataRole.UserRole))
            self.registry.resolve(P.tile(p,a)['steps'][0]);self.add_tile(P.tile(p,a));self.note.setText('Action added to draft. Publish separately to sync Android.')
        self.guard(work)
