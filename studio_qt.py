"""Qt Deck Studio. Drafts never execute or publish actions automatically."""
import copy,json,sys,base64,datetime,uuid,time
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QMimeData,QSize,QByteArray,QSignalBlocker
from PySide6.QtGui import QIcon,QPixmap,QDrag,QFontDatabase,QFont,QKeySequence,QShortcut,QColor,QAction
from PySide6.QtWidgets import *
import pro_server as S
import studio_model as M
import dynamic_widgets as DW
import control_engine as CE
import workspace_model as WM
import studio_ux as UX
import visual_workflow as VW
import workflow_engine as W
import profile_packs as PP
import integration_registry as IR
import local_bridge as LB
import office_native as ON
import telemetry as TM
import dashboard_ui as DU
import desk_display_ui as DDU
import advanced_display_ui as ADU
import productivity_ui as PRU
import productivity as PR
import intelligent_ui as RULE_UI
import usb_connection_ui as USB
import dashboard_metrics as DM
import fleet_ui as FU
import marketplace_ui as MP
import release_security as RS
from functools import lru_cache
from PySide6.QtCore import QLockFile,QUrl
from PySide6.QtGui import QDesktopServices
ASSETS=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))/'assets'
ICON_NAMES=sorted(p.stem for p in (ASSETS/'icons').glob('*.png'))
DRAFT=S.ROOT/'studio_draft.json';HISTORY=S.ROOT/'history'
CSS="""QWidget{background:#111216;color:#f4f5f7;font-size:13px} QFrame#panel{background:#1d1f24;border:1px solid #363940;border-radius:8px} QPushButton,QToolButton,QComboBox,QLineEdit,QSpinBox,QPlainTextEdit,QListWidget{background:#1d1f24;border:1px solid #363940;border-radius:6px;padding:7px} QPushButton:hover,QToolButton:hover{border-color:#f1a85d} QPushButton#primary{background:#f1a85d;color:#111216;font-weight:600} QListWidget::item{padding:6px} QListWidget::item:selected{background:#493b29;color:#f1a85d} QLabel#muted{color:#9ca3af} QScrollArea{border:0} QSplitter::handle{background:#363940;width:3px} QMenu{background:#1d1f24} QMenu::item:selected{background:#493b29} QToolTip{color:#fff;background:#25272d;border:1px solid #666} QPushButton:disabled,QToolButton:disabled,QLineEdit:disabled{color:#737984;border-color:#282a30} QPushButton:focus,QToolButton:focus,QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus{border-color:#f1a85d} QGroupBox{border:1px solid #363940;border-radius:6px;margin-top:12px;padding-top:8px} QGroupBox::title{subcontrol-origin:margin;left:8px;padding:0 3px} QToolButton[popupMode='2']{padding-right:16px} QScrollArea>QWidget>QWidget{background:#111216}"""
@lru_cache(maxsize=512)
def icon(name):
    return QIcon(str(ASSETS/'icons'/((name if name in ICON_NAMES else 'apps-outline')+'.png')))
def button(label,cb,ico=None,primary=False):
    w=QPushButton(label);w.clicked.connect(cb)
    if ico:w.setIcon(icon(ico))
    if primary:w.setObjectName('primary')
    return w
def menu_button(parent,text,items):
    w=QToolButton(parent);w.setText(text);w.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    w.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup);menu=QMenu(w);w.setMenu(menu)
    for name,cb in items:menu.addAction(name,cb)
    return w,menu

def disclosure(parent,text,content,opened=False):
    toggle=QToolButton(parent);toggle.setText(text);toggle.setCheckable(True)
    toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
    def update(on):
        toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        content.setVisible(on)
    toggle.toggled.connect(update);toggle.setChecked(opened);update(opened)
    return toggle

def label(text,muted=False):
    w=QLabel(text)
    if muted:w.setObjectName('muted')
    return w
def font_setup(app):
    families=[]
    for style in ('Regular','SemiBold','Bold'):
        n=QFontDatabase.addApplicationFont(str(ASSETS/f'Inter-{style}.ttf'))
        families+=QFontDatabase.applicationFontFamilies(n)
    if not families:raise RuntimeError('Inter font not loaded')
    app.setFont(QFont('Inter',10));app.setStyleSheet(CSS);app.setWindowIcon(QIcon(str(ASSETS/'app.ico')))
    return families
class Library(QListWidget):
    def __init__(self):
        super().__init__();self.setDragEnabled(True)
        for i,b in enumerate(M.LIBRARY):
            item=QListWidgetItem(icon(b['icon']),b['label']);item.setData(Qt.ItemDataRole.UserRole,i);self.addItem(item)
    def startDrag(self,actions):
        item=self.currentItem()
        if not item:return
        mime=QMimeData();mime.setData('application/x-deck-library',str(item.data(Qt.ItemDataRole.UserRole)).encode())
        drag=QDrag(self);drag.setMimeData(mime);drag.exec(Qt.DropAction.CopyAction)
class Tile(QToolButton):
    def __init__(self,b,owner,x,y,preview=False):
        super().__init__();self.b=b;self.owner=owner;self.x=x;self.y=y;self.preview=preview;self.start=None
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon);self.setText((b['label'].upper()+'\n'+str(b.get('widget',{}).get('type','LIVE')).upper()+' / '+str(b.get('widget',{}).get('metric','local')).replace('_',' ').upper()) if b and b.get('kind')=='dynamic' else (b['label'].upper() if b else 'ADD WIDGET'));self.setToolTip(b['label'] if b else 'Click to choose a widget, or drag an action here');self.setIcon(icon(b.get('icon','apps-outline') if b else 'add-outline'))
        if b and b.get('image'):
            pix=QPixmap()
            if pix.loadFromData(base64.b64decode(b['image'])):self.setIcon(QIcon(pix))
        self.setIconSize(QSize(25,25) if preview else QSize(36,36));self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding);self.setMinimumHeight(60 if preview else 84)
        if not preview:
            if b:self.clicked.connect(lambda:owner.select_button(b['id']))
            else:self.clicked.connect(lambda:owner.add_widget_dialog(self.x,self.y))
            self.setAcceptDrops(True)
        t=M.theme(owner.page());selected=b and owner.selected==b['id'] and not preview
        self.setStyleSheet("QToolButton{background:%s;border:2px solid %s;border-bottom:3px solid %s;border-radius:9px;color:%s;font-weight:600} QToolButton:hover{border-color:%s}"%(t['surface'],t['accent'] if selected else t['border'],b.get('color',t['accent']) if b else t['border'],t['text'],t['accent']))
    def mouseDoubleClickEvent(self,e):
        if self.b and not self.preview and self.b.get('kind')=='folder':self.owner.open_folder(self.b['id']);e.accept();return
        super().mouseDoubleClickEvent(e)
    def contextMenuEvent(self,e):
        if not self.preview:self.owner.tile_menu(self,e.globalPos());e.accept()
        else:super().contextMenuEvent(e)
    def mousePressEvent(self,e):
        self.start=e.position().toPoint();super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self.b and not self.preview and self.start and (e.position().toPoint()-self.start).manhattanLength()>10 and e.buttons()&Qt.MouseButton.LeftButton:
            mime=QMimeData();mime.setData('application/x-deck-tile',self.b['id'].encode());d=QDrag(self);d.setMimeData(mime);d.exec(Qt.DropAction.MoveAction);self.start=None
        else:super().mouseMoveEvent(e)
    def dragEnterEvent(self,e):
        if e.mimeData().hasFormat('application/x-deck-library') or e.mimeData().hasFormat('application/x-deck-tile'):e.acceptProposedAction()
    def dropEvent(self,e):
        try:
            m=e.mimeData()
            if m.hasFormat('application/x-deck-library'):
                self.owner.add_template(int(bytes(m.data('application/x-deck-library'))),self.x,self.y)
            else:self.owner.move_tile(bytes(m.data('application/x-deck-tile')).decode(),self.x,self.y)
            e.acceptProposedAction()
        except Exception as ex:self.owner.error(ex)

class AddWidgetDialog(QDialog):
    """Guided action picker for adding a ready-made or custom widget."""
    def __init__(self,parent,templates,icon_fn,workspace):
        super().__init__(parent);self.templates=templates;self.template_index=None;self.custom_template=None
        self.setWindowTitle('Add widget / '+workspace);self.resize(570,510);self.setMinimumSize(480,420)
        v=QVBoxLayout(self);v.addWidget(label('Choose a ready-made action or create your own button.',True))
        self.group=QComboBox();self.group.addItems(UX.CATEGORIES);v.addWidget(self.group)
        self.search=QLineEdit();self.search.setPlaceholderText('Search actions: volume, media, hotkey, monitor…');v.addWidget(self.search)
        self.list=QListWidget();self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);v.addWidget(self.list,1)
        for i,b in enumerate(templates):
            kind=b.get('kind','button').title()
            tags=' '.join(str(step.get('type',''))+' '+' '.join(step.get('keys',[])) for step in b.get('steps',[]))
            item=QListWidgetItem(icon_fn(b.get('icon','apps-outline')), b['label']+'   /   '+kind+'   /   '+tags)
            item.setData(Qt.ItemDataRole.UserRole,i);self.list.addItem(item)
        self.details=QLabel('Select an action to see what it does.');self.details.setWordWrap(True);self.details.setObjectName('muted');v.addWidget(self.details)
        self.search.textChanged.connect(self.filter_items);self.group.currentTextChanged.connect(lambda _:self.filter_items(self.search.text()));self.list.currentRowChanged.connect(self.describe)
        self.list.itemDoubleClicked.connect(lambda _item:self.accept_selected())
        bar=QHBoxLayout();v.addLayout(bar)
        self.add_btn=button('Add to workspace',self.accept_selected,'add-outline',True)
        self.custom_btn=button('Create custom button',self.accept_custom,'edit-outline')
        bar.addWidget(self.add_btn);bar.addWidget(self.custom_btn);bar.addWidget(button('Cancel',self.reject))
        self.add_btn.setDefault(True)
        if self.list.count():self.list.setCurrentRow(0)
    def filter_items(self,text):
        query=text.strip().casefold()
        for i in range(self.list.count()):
            item=self.list.item(i);item.setHidden(not UX.matches(self.templates[item.data(Qt.ItemDataRole.UserRole)],query,self.group.currentText()))
        visible=next((i for i in range(self.list.count()) if not self.list.item(i).isHidden()),-1)
        self.list.setCurrentRow(visible);self.describe(visible)
    def describe(self,row):
        if row<0 or self.list.item(row).isHidden():
            self.details.setText('No matching action. Try a shorter search or create a custom button.')
            self.add_btn.setEnabled(False);return
        b=self.templates[self.list.item(row).data(Qt.ItemDataRole.UserRole)]
        steps=b.get('steps',[]);summary='No workflow yet — configure it after adding.'
        if steps:
            first=steps[0];kind=first.get('type','action')
            if kind=='hotkey':summary='Sends '+ ' + '.join(first.get('keys',[]))
            elif kind=='app':summary='Launches '+str((first.get('args') or ['an application'])[0])
            elif kind=='url':summary='Opens '+str(first.get('url','a website'))
            else:summary='Starts a '+kind+' workflow'
            if len(steps)>1:summary+=f" · {len(steps)} workflow steps"
        elif b.get('kind')=='dynamic':
            cfg=b.get('widget',{});source=cfg.get('metric','local clock')
            summary='Live '+str(cfg.get('type','metric'))+' / '+str(source).replace('_',' ')+' / display only.'
        elif b.get('kind') in ('slider','knob','monitor','audio'):
            summary='Control / telemetry widget · configure its target in Properties.'
        self.details.setText(f"{b['label']}  ·  {b.get('kind','button').title()}\n{summary}")
        self.add_btn.setEnabled(True)
    def accept_selected(self):
        item=self.list.currentItem()
        if item and not item.isHidden():
            self.template_index=item.data(Qt.ItemDataRole.UserRole);self.accept()
    def accept_custom(self):
        self.custom_template=M.button('New button','apps-outline',[])
        self.accept()
class WorkspaceOrderDialog(QDialog):
    """Manual workspace ordering with drag/drop and accessible move buttons."""
    def __init__(self,parent,pages):
        super().__init__(parent);self.setWindowTitle('Arrange workspaces');self.resize(430,460)
        v=QVBoxLayout(self);hint=QLabel('Drag items into the order you want, or select one and use the arrow buttons. Publish the draft to sync this order to Android.')
        hint.setWordWrap(True);hint.setObjectName('muted');v.addWidget(hint)
        self.list=QListWidget();self.list.setDragEnabled(True);self.list.setAcceptDrops(True)
        self.list.setDropIndicatorShown(True);self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setDefaultDropAction(Qt.DropAction.MoveAction)
        for i,page in enumerate(pages):
            item=QListWidgetItem(page['name']);item.setData(Qt.ItemDataRole.UserRole,i);self.list.addItem(item)
        v.addWidget(self.list,1)
        row=QHBoxLayout();v.addLayout(row)
        self.up=button('Move up',lambda:self.shift(-1),'arrow-up-outline')
        self.down=button('Move down',lambda:self.shift(1),'arrow-down-outline')
        row.addWidget(self.up);row.addWidget(self.down);row.addStretch()
        self.list.currentRowChanged.connect(self.update_buttons);self.list.model().rowsMoved.connect(lambda *_:self.update_buttons(self.list.currentRow()))
        self.update_buttons(-1)
        actions=QHBoxLayout();v.addLayout(actions);actions.addStretch()
        actions.addWidget(button('Cancel',self.reject));actions.addWidget(button('Apply order',self.accept,'check-outline',True))
    @property
    def order(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]
    def update_buttons(self,*_):
        row=self.list.currentRow();self.up.setEnabled(row>0);self.down.setEnabled(0<=row<self.list.count()-1)
    def shift(self,delta):
        row=self.list.currentRow();target=row+delta
        if row<0 or not 0<=target<self.list.count():return
        item=self.list.takeItem(row);self.list.insertItem(target,item);self.list.setCurrentRow(target)

class Studio(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('TACTEVIO 4.0.2 — Deck Studio');self.resize(1350,850)
        self.pages=WM.upgrade(S.load());self.idx=0;self.page_id=WM.root_id(self.pages[0]);self.selected=None;self.undo_stack=[];self.redo_stack=[];self.clip=None;self.server=None;self.published=WM.upgrade(copy.deepcopy(S.load()));self.loading=False
        self.recovery_pending=False
        self.usb=USB.Controller(self,S.ROOT)
        if DRAFT.exists():
            try:
                saved=json.loads(DRAFT.read_text('utf-8-sig'))
                if saved.get('base')==self.published:
                    self.pages=copy.deepcopy(S.validate(saved['pages']))
                    wid=saved.get('workspace_id')
                    self.idx=next((i for i,w in enumerate(self.pages) if w.get('id')==wid),0)
                    candidate=saved.get('page_id')
                    self.page_id=str(candidate) if candidate and WM.get_page(self.pages[self.idx],candidate) is not None else WM.root_id(self.pages[self.idx])
                else:self.recovery_pending=True
            except Exception:self.recovery_pending=True
        self.statusBar().showMessage('Draft recovered / Publish when ready' if self.pages!=self.published else 'Draft editor • Publish to synchronize Android')
        main=QWidget();self.setCentralWidget(main);outer=QVBoxLayout(main);outer.setContentsMargins(10,8,10,8);outer.setSpacing(8)
        top=QHBoxLayout();outer.addLayout(top);title=label('Deck Studio');title.setStyleSheet('font-size:20px;font-weight:700');top.addWidget(title);top.addStretch()
        self.server_status=label('Server stopped',True);top.addWidget(self.server_status)
        self.start_btn=button('Start',self.start,'play-outline');self.stop_btn=button('Stop',self.stop,'pause-outline')
        top.addWidget(self.start_btn);top.addWidget(self.stop_btn);self.stop_btn.setEnabled(False)
        top.addWidget(button('Pair / QR',self.pair,'key-outline'))
        connection,_=menu_button(self,'Devices', [('Manage devices',self.devices),('Connection center',self.connection_center)])
        top.addWidget(connection);top.addWidget(button('Publish',self.publish,'save-outline',True))
        split=QSplitter();outer.addWidget(split,1)
        left=QWidget();left.setMinimumWidth(205);l=QVBoxLayout(left);l.setContentsMargins(4,4,4,4);l.setSpacing(6)
        l.addWidget(label('WORKSPACE',True));workspace_row=QHBoxLayout()
        self.profiles=QComboBox();self.profiles.currentIndexChanged.connect(self.switch);self.profiles.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.profiles.setMinimumContentsLength(8);workspace_row.addWidget(self.profiles,1)
        workspace_menu,_=menu_button(left,'Manage',[('New workspace',self.new_profile),('Workspace settings',self.profile_settings),('Arrange workspaces',self.reorder_workspaces),('Import workspace',self.import_profile),('Export workspace',self.export_profile),('Add starter profiles',self.add_profiles),('Application packs',self.integration_center),('History / draft',self.history),('Delete workspace',self.delete_profile)])
        workspace_row.addWidget(workspace_menu);l.addLayout(workspace_row)
        l.addWidget(label('PAGES & FOLDERS',True))
        self.page_select=QComboBox();self.page_select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.page_select.setMinimumContentsLength(8);self.page_select.currentIndexChanged.connect(self.switch_page);l.addWidget(self.page_select)
        page_row=QHBoxLayout();self.new_page_btn=button('Page',self.new_page,'file-plus-outline');self.new_folder_btn=button('Folder',self.new_folder,'folder-plus-outline')
        self.new_page_btn.setToolTip('New page');self.new_folder_btn.setToolTip('New folder')
        page_row.addWidget(self.new_page_btn);page_row.addWidget(self.new_folder_btn)
        page_more,page_menu=menu_button(left,'More',[])
        self.page_settings_btn=page_menu.addAction('Page settings',self.page_settings)
        self.duplicate_page_btn=page_menu.addAction('Duplicate page',self.duplicate_page)
        self.arrange_pages_btn=page_menu.addAction('Arrange pages',self.reorder_pages)
        self.back_page_btn=page_menu.addAction('Back to parent',self.back_page)
        page_menu.addSeparator();self.delete_page_btn=page_menu.addAction('Delete page',self.delete_page)
        page_row.addWidget(page_more);l.addLayout(page_row);l.addSpacing(8)
        l.addWidget(label('ACTION LIBRARY',True));self.library_group=QComboBox();self.library_group.addItems(UX.CATEGORIES);l.addWidget(self.library_group)
        self.library_search=QLineEdit();self.library_search.setPlaceholderText('Search actions or shortcuts');l.addWidget(self.library_search);self.library=Library()
        self.library_add=button('Add selected action',self.add_selected_library_action,'add-outline');self.library_add.setEnabled(False);l.addWidget(self.library_add);l.addWidget(self.library,1)
        self.library_search.textChanged.connect(self.filter_library);self.library_group.currentTextChanged.connect(self.filter_library)
        self.library.currentRowChanged.connect(self.library_selection);self.library.itemDoubleClicked.connect(lambda item:self.safe(lambda:self.add_template(item.data(Qt.ItemDataRole.UserRole))))
        split.addWidget(left)
        mid=QWidget();v=QVBoxLayout(mid);v.setContentsMargins(6,4,6,4);v.setSpacing(6);self.heading=label('');self.heading.setWordWrap(True);self.heading.setStyleSheet('font-size:17px;font-weight:600');v.addWidget(self.heading);bar=QHBoxLayout();v.addLayout(bar)
        bar.addWidget(button('Add widget',self.add_widget_dialog,'add-outline',True))
        for n,cb,i in [('Undo',self.undo,'reply-outline'),('Redo',self.redo,'forward-outline')]:bar.addWidget(button(n,cb,i))
        bar.addStretch();edit_menu,_=menu_button(mid,'Edit',[('Copy widget',self.copy),('Paste widget',self.paste),('Theme',self.theme_editor)])
        bar.addWidget(edit_menu)
        scroll=QScrollArea();scroll.setWidgetResizable(True);self.canvas=QWidget();self.grid=QGridLayout(self.canvas);self.grid.setSpacing(8);scroll.setWidget(self.canvas);v.addWidget(scroll,3)
        preview_panel=QWidget();preview_layout=QVBoxLayout(preview_panel);preview_layout.setContentsMargins(0,0,0,0)
        prevbar=QHBoxLayout();prevbar.addWidget(label('Draft layout',True));prevbar.addStretch();self.orientation=QComboBox();self.orientation.addItems(['Portrait','Landscape']);self.orientation.currentIndexChanged.connect(self.render_preview);prevbar.addWidget(self.orientation);preview_layout.addLayout(prevbar)
        self.preview=QWidget();self.preview_grid=QGridLayout(self.preview);preview_scroll=QScrollArea();preview_scroll.setWidgetResizable(True);preview_scroll.setWidget(self.preview);preview_scroll.setMaximumHeight(220);preview_layout.addWidget(preview_scroll)
        self.preview_toggle=disclosure(mid,'Android preview',preview_panel);v.addWidget(self.preview_toggle);v.addWidget(preview_panel)
        self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.document().setMaximumBlockCount(500);self.log.setMaximumHeight(100)
        self.log_toggle=disclosure(mid,'Activity log',self.log);v.addWidget(self.log_toggle);v.addWidget(self.log)
        split.addWidget(mid)
        inspector=QWidget();inspector.setMinimumWidth(260);shell=QVBoxLayout(inspector);shell.setContentsMargins(4,4,4,4);shell.setSpacing(6);shell.addWidget(label('PROPERTY INSPECTOR',True))
        self.inspector_hint=QLabel('Select a widget to edit it, or use Add widget to create one.');self.inspector_hint.setWordWrap(True);self.inspector_hint.setObjectName('muted');shell.addWidget(self.inspector_hint)
        right=QWidget();r=QVBoxLayout(right);r.setContentsMargins(0,0,4,0);r.setSpacing(8);r.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.inspector_scroll=QScrollArea();self.inspector_scroll.setWidgetResizable(True);self.inspector_scroll.setWidget(right);shell.addWidget(self.inspector_scroll,1)
        self.fields={};basic=QGroupBox('Appearance');basic_form=QFormLayout(basic);basic_form.setContentsMargins(8,10,8,8);basic_form.setSpacing(6)
        for k in ('label','icon','color'):
            f=QLineEdit();f.setPlaceholderText({'label':'Button name','icon':'Basil icon name','color':'#F1A85D'}[k]);self.fields[k]=f
        basic_form.addRow('Label',self.fields['label'])
        icon_row=QHBoxLayout();icon_row.addWidget(self.fields['icon'],1)
        self.icon_menu_btn,icon_menu=menu_button(basic,'Icon',[])
        self.pick_icon_btn=icon_menu.addAction('Choose Basil icon',self.pick_icon)
        self.upload_btn=icon_menu.addAction('Upload custom icon',self.upload)
        self.clear_icon_btn=icon_menu.addAction('Remove custom icon / use Basil',self.clear_image)
        icon_row.addWidget(self.icon_menu_btn);basic_form.addRow('Icon',icon_row)
        color_row=QHBoxLayout();color_row.addWidget(self.fields['color'],1);self.color_btn=button('Pick',self.pick_color,'palette-outline');self.color_btn.setToolTip('Choose color');color_row.addWidget(self.color_btn);basic_form.addRow('Color',color_row)
        r.addWidget(basic)
        self.action_summary=QLabel('');self.action_summary.setWordWrap(True);self.action_summary.setObjectName('muted');r.addWidget(self.action_summary)
        self.workflow_btn=button('Visual workflow / Multi Action',self.visual_workflow,'lightning-outline');r.addWidget(self.workflow_btn)
        for k in ('label','icon','color'):self.fields[k].editingFinished.connect(lambda key=k:self.basic_edit(key))
        self.advanced_panel=QWidget();advanced_layout=QVBoxLayout(self.advanced_panel);advanced_form=QFormLayout();self.advanced_form=advanced_form;advanced_layout.addLayout(advanced_form)
        for k in ('kind','target','metric','hold','double','x','y','w','h'):
            if k in ('x','y','w','h'):
                f=QSpinBox();f.setRange(0 if k in ('x','y') else 1,10)
            elif k=='kind':
                f=QComboBox();f.addItems(['button','slider','knob','folder','monitor','audio','integration','dynamic','touchpad'])
            else:f=QLineEdit()
            self.fields[k]=f;advanced_form.addRow(k.capitalize(),f)
        advanced_layout.addWidget(label('Advanced macro JSON (optional)',True));self.steps=QPlainTextEdit();self.steps.setPlaceholderText('[ ]  •  Use Workflow editor for guided steps');self.steps.setMaximumHeight(120);advanced_layout.addWidget(self.steps)
        self.dynamic_box=QGroupBox('DYNAMIC WIDGET / LIVE DATA')
        self.dynamic_form=QFormLayout(self.dynamic_box)
        self.dynamic_type=QComboBox();self.dynamic_type.addItems(DW.TYPES);self.dynamic_form.addRow('Visualisation',self.dynamic_type)
        self.dynamic_metric=QComboBox();self.dynamic_form.addRow('Data source',self.dynamic_metric)
        self.dynamic_unit=QLineEdit();self.dynamic_unit.setMaxLength(12);self.dynamic_form.addRow('Unit',self.dynamic_unit)
        def number_field(low,high,decimals=1,step=1):
            f=QDoubleSpinBox();f.setRange(low,high);f.setDecimals(decimals);f.setSingleStep(step);return f
        self.dynamic_min=number_field(-1000000000000,1000000000000);self.dynamic_form.addRow('Scale minimum',self.dynamic_min)
        self.dynamic_max=number_field(-1000000000000,1000000000000);self.dynamic_form.addRow('Scale maximum',self.dynamic_max)
        self.dynamic_warning=number_field(-1000000000000,1000000000000);self.dynamic_form.addRow('Warning threshold',self.dynamic_warning)
        self.dynamic_critical=number_field(-1000000000000,1000000000000);self.dynamic_form.addRow('Critical threshold',self.dynamic_critical)
        self.dynamic_precision=QSpinBox();self.dynamic_precision.setRange(0,2);self.dynamic_form.addRow('Decimal places',self.dynamic_precision)
        self.dynamic_history=QSpinBox();self.dynamic_history.setRange(5,120);self.dynamic_history.setSuffix(' samples');self.dynamic_form.addRow('Chart history',self.dynamic_history)
        self.dynamic_refresh=QSpinBox();self.dynamic_refresh.setRange(500,10000);self.dynamic_refresh.setSingleStep(500);self.dynamic_refresh.setSuffix(' ms');self.dynamic_form.addRow('Refresh interval',self.dynamic_refresh)
        self.dynamic_template=QLineEdit();self.dynamic_template.setPlaceholderText('{value} {unit}');self.dynamic_form.addRow('Text template',self.dynamic_template)
        self.dynamic_time_format=QComboBox();self.dynamic_time_format.addItems(['24h','12h']);self.dynamic_form.addRow('Clock format',self.dynamic_time_format)
        advanced_layout.addWidget(self.dynamic_box);self.dynamic_box.hide()
        self.control_box=QGroupBox('ADVANCED DIAL / TOUCH ENGINE')
        self.control_form=QFormLayout(self.control_box)
        self.dial_mode=QComboBox();self.dial_mode.addItems(list(CE.DIAL_MODES));self.control_form.addRow('Dial gesture',self.dial_mode)
        def control_number(low,high,decimals=2,step=0.1):
            f=QDoubleSpinBox();f.setRange(low,high);f.setDecimals(decimals);f.setSingleStep(step);return f
        self.dial_sensitivity=control_number(0.1,5.0);self.control_form.addRow('Sensitivity',self.dial_sensitivity)
        self.dial_fine=control_number(0.01,1.0,2,0.05);self.control_form.addRow('Fine / two-finger',self.dial_fine)
        self.dial_coarse=control_number(1.0,8.0,2,0.25);self.control_form.addRow('Coarse multiplier',self.dial_coarse)
        self.dial_step=QSpinBox();self.dial_step.setRange(1,10);self.control_form.addRow('Detent step',self.dial_step)
        self.dial_acceleration=QCheckBox('Speed-based acceleration');self.control_form.addRow(self.dial_acceleration)
        self.dial_haptics=QCheckBox('Haptic detents');self.control_form.addRow(self.dial_haptics)
        self.dial_reset=QCheckBox('Double-tap resets to 50');self.control_form.addRow(self.dial_reset)
        self.touch_sensitivity=control_number(0.25,5.0,2,0.1);self.control_form.addRow('Pointer sensitivity',self.touch_sensitivity)
        self.touch_scroll=control_number(0.25,4.0,2,0.1);self.control_form.addRow('Scroll sensitivity',self.touch_scroll)
        self.touch_tap=QCheckBox('Tap to left-click');self.control_form.addRow(self.touch_tap)
        self.touch_long=QCheckBox('Long-press to right-click');self.control_form.addRow(self.touch_long)
        self.touch_two=QCheckBox('Two-finger scrolling');self.control_form.addRow(self.touch_two)
        self.touch_three=QCheckBox('Three-finger page swipe');self.control_form.addRow(self.touch_three)
        self.touch_haptics=QCheckBox('Touch haptic feedback');self.control_form.addRow(self.touch_haptics)
        advanced_layout.addWidget(self.control_box);self.control_box.hide()
        self.dynamic_type.currentTextChanged.connect(self.dynamic_type_changed)
        self.dynamic_metric.currentIndexChanged.connect(self.dynamic_metric_changed)
        self.fields['kind'].currentTextChanged.connect(self.kind_visibility)
        self.advanced_toggle=disclosure(right,'Advanced settings',self.advanced_panel);r.addWidget(self.advanced_toggle);r.addWidget(self.advanced_panel)
        self.legacy_workflow_btn=button('Advanced workflow / JSON editor',self.advanced_workflow,'lightning-outline');advanced_layout.addWidget(self.legacy_workflow_btn)
        self.quick_workflow_btn=button('Quick action editor',self.workflow);advanced_layout.addWidget(self.quick_workflow_btn)
        self.inspector_footer=QWidget();footer=QHBoxLayout(self.inspector_footer);footer.setContentsMargins(0,0,0,0)
        self.apply_btn=button('Apply properties',self.apply,'check-outline',True);self.delete_btn=button('Delete',self.confirm_delete,'trash-outline');self.delete_btn.setToolTip('Delete widget')
        footer.addWidget(self.apply_btn,1);footer.addWidget(self.delete_btn);shell.addWidget(self.inspector_footer)
        split.addWidget(inspector);split.setChildrenCollapsible(False);split.setStretchFactor(0,0);split.setStretchFactor(1,1);split.setStretchFactor(2,0);split.setSizes([250,750,320])
        for seq,cb in [('Ctrl+Z',self.undo),('Ctrl+Y',self.redo),('Ctrl+Shift+C',self.copy),('Ctrl+Shift+V',self.paste),('Ctrl+S',self.save_draft)]:QShortcut(QKeySequence(seq),self,activated=cb)
        self.autosave=QTimer(self);self.autosave.setSingleShot(True);self.autosave.timeout.connect(self.save_draft)
        self.poll=QTimer(self);self.poll.timeout.connect(self.drain);self.poll.start(500)
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(icon('apps-outline'),self);menu=QMenu();menu.addAction('Show Deck Studio',self.showNormal);menu.addAction('Quit',self.close);self.tray.setContextMenu(menu);self.tray.activated.connect(lambda reason:self.showNormal());self.tray.show()
            self.menuBar().addAction('Minimize to tray',self.hide)
        operations=self.menuBar().addMenu('Operations');operations.addAction('Professional dashboard',self.dashboard);operations.addAction('Display Studio Pro',lambda:ADU.Designer(self,S.ROOT,S.get_devices()).exec());operations.addAction('Desk Display Designer (legacy)',lambda:DDU.Designer(self,S.ROOT).exec());operations.addAction('Multi-PC operations center',self.fleet);operations.addAction('Connection center',self.connection_center);operations.addAction('USB Connection',self.usb.open);operations.addAction('Daily Productivity',lambda:PRU.open_center(self,S));operations.addAction('Intelligent Control Deck / Rule Studio',lambda:RULE_UI.open_studio(self,S))
        extensions=self.menuBar().addMenu('Extensions');extensions.addAction('Integration center',self.integration_center);extensions.addAction('Plugin marketplace',self.marketplace)
        settings=self.menuBar().addMenu('Settings');settings.addAction('Update center',self.update_center);settings.addAction('Start with Windows…',self.startup)
        help_menu=self.menuBar().addMenu('Help');help_menu.addAction('About / licenses',lambda:QMessageBox.information(self,'Licenses','Basil by Craftwork (CC BY 4.0); Inter (SIL OFL 1.1). See assets/NOTICE.txt.'))
        self.render()
    def update_center(self):
        d=QDialog(self);d.setWindowTitle('TACTEVIO Update Center / 4.0.2');d.resize(660,340);v=QVBoxLayout(d)
        v.addWidget(label('INSTALLED VERSION  /  '+RS.VERSION,True))
        t=QPlainTextEdit('Offline signed release channel. Select a release manifest and its matching APK/EXE. No automatic download or execution. Publisher release signature is not Windows Authenticode.');t.setReadOnly(True);v.addWidget(t)
        folder=[None]
        def verify():
            path,_=QFileDialog.getOpenFileName(d,'Select signed release manifest','','Release manifest (*.json)')
            if not path:return
            folder[0]=None
            try:
                m=RS.verify(Path(path));state='Newer release' if RS.version(m['version'])>RS.version(RS.VERSION) else 'Current version' if m['version']==RS.VERSION else 'Older release (not an update)'
                t.setPlainText(state+' / '+m['version']+'\nSignature and both file hashes verified.\nClose Companion before running the installer from the verified distribution. Install manually; no background update.')
                if RS.version(m['version'])>=RS.version(RS.VERSION):folder[0]=Path(path).parent
            except Exception:t.setPlainText('Verification failed. Do not install this package.')
        v.addWidget(button('Verify local release',verify,'shield-outline'))
        v.addWidget(button('Open verified release folder',lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder[0]))) if folder[0] else None,'folder-outline'))
        v.addWidget(button('Close',d.accept));d.exec()
    def integration_center(self):
        d=QDialog(self);d.setWindowTitle('Application Integration Center / 4.0.2');d.resize(800,650);v=QVBoxLayout(d)
        v.addWidget(label('APPLICATION PACKS / 11 APPS',True))
        v.addWidget(label('Select packs to add to draft. Existing names and edits are preserved. Publish separately.'))
        packs=PP.pack_templates();lst=QListWidget();v.addWidget(lst,2)
        for p in packs:
            item=QListWidgetItem(icon(PP.APPS[p['pack_app']][2]),p['name']+'  •  '+str(len(p['buttons']))+' actions')
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable);item.setCheckState(Qt.CheckState.Unchecked if p['name'] in {x['name'] for x in self.pages} else Qt.CheckState.Checked);lst.addItem(item)
        def add_packs():
            chosen=[p for i,p in enumerate(packs) if lst.item(i).checkState()==Qt.CheckState.Checked]
            try:
                self.commit(lambda:setattr(self,'pages',PP.merge(self.pages,chosen)));self.statusBar().showMessage('Application packs added to draft. Publish when ready.');d.accept()
            except Exception as e:self.error(e)
        v.addWidget(button('Add selected packs to draft',add_packs,'add-outline',True))
        v.addWidget(label('OBS NATIVE ADAPTER / LOCAL AUTHENTICATION',True))
        form=QFormLayout();port=QSpinBox();port.setRange(1,65535);port.setValue(4455)
        password=QLineEdit();password.setEchoMode(QLineEdit.EchoMode.Password);password.setPlaceholderText('OBS WebSocket password (memory only)')
        output=QCheckBox('Allow remote stream / recording / replay controls for this session');output.setChecked(False)
        meters=QCheckBox('Enable OBS audio peak meter events (opt-in)');meters.setChecked(False)
        form.addRow('Loopback port',port);form.addRow('Password',password);form.addRow(output);form.addRow(meters);v.addLayout(form)
        def configure():
            if not self.server:return self.error('Start PC Companion server first')
            if output.isChecked() and QMessageBox.question(d,'Enable output controls?','Authorized devices can start/stop streaming, recording and replay until disconnected. Enable?')!=QMessageBox.StandardButton.Yes:return
            try:IR.OBS.configure(port.value(),password.text(),output.isChecked(),meters.isChecked());password.clear()
            except Exception as e:self.error(e)
        bar=QHBoxLayout();bar.addWidget(button('Connect OBS',configure,'play-outline'));bar.addWidget(button('Disconnect OBS',IR.OBS.stop,'pause-outline'));v.addLayout(bar)
        v.addWidget(label('LOCAL BRIDGES / COM & DEVELOPER PLUGINS',True))
        bridge_app=QComboBox();bridge_app.addItems(list(LB.SCHEMAS));v.addWidget(bridge_app)
        def arm_bridge():
            if not self.server:return self.error('Start PC Companion server first')
            name=bridge_app.currentText()
            if QMessageBox.question(d,'Arm local bridge?','Allow authorized TACTEVIO devices to invoke the limited '+name+' actions while this bridge is armed? Re-arming disconnects the previous instance.')!=QMessageBox.StandardButton.Yes:return
            try:
                if name in ON.PROG:
                    ON.WORKERS.arm(name);self.statusBar().showMessage('COM bridge armed; open target application and document');return
                secret=LB.HUB.arm(name)
                q=QDialog(d);q.setWindowTitle('Local bridge setup / '+name);f=QVBoxLayout(q);f.addWidget(label('Paste the code into the local host plugin. Do not share it.'))
                value=QLineEdit(secret);value.setReadOnly(True);f.addWidget(value);f.addWidget(button('Copy setup code',lambda:QApplication.clipboard().setText(secret),'copy-outline'));f.addWidget(button('Close',q.accept));q.exec()
            except Exception as e:self.error(e)
        bridgebar=QHBoxLayout();bridgebar.addWidget(button('Arm selected bridge',arm_bridge,'key-outline'));bridgebar.addWidget(button('Disarm selected',lambda:ON.WORKERS.stop(bridge_app.currentText()) if bridge_app.currentText() in ON.PROG else LB.HUB.disarm(bridge_app.currentText()),'pause-outline'));v.addLayout(bridgebar)
        state=QPlainTextEdit();state.setReadOnly(True);v.addWidget(state,1)
        def refresh():
            obs=IR.OBS.snapshot();running=[x['name']+' : '+('running' if x['running'] else 'not detected')+' / '+x['mode'] for x in IR.app_states()]
            state.setPlainText('\n'.join(running)+'\n\nOBS: '+json.dumps(obs,ensure_ascii=False,indent=2)+'\n\nLocal bridges: '+json.dumps(LB.HUB.snapshot(),ensure_ascii=False,indent=2)+'\n\nSCS telemetry: '+json.dumps(TM.snapshot(),ensure_ascii=False,indent=2))
        timer=QTimer(d);timer.timeout.connect(refresh);timer.start(2000);refresh();d.exec()
    def marketplace(self):
        def add_tile(tile):
            def work():self.selected=M.add(self.page(),tile)['id']
            self.commit(work)
        import plugin_sdk as PL
        registry=PL.Registry(S.ROOT)
        def health():return {'Draft':PL.usage(self.pages,registry),'Published':PL.usage(S.load(),registry)}
        def rebind():
            b=self.current()
            if not b:raise ValueError('Select a plugin tile in Deck Studio first')
            new=PL.rebind_button(b,registry)
            if new==b['steps'][0]:raise ValueError('Tile already matches installed version')
            if QMessageBox.question(self,'Rebind plugin tile?','Replace the selected draft tile action with the installed version? Label, icon and position stay unchanged. Publish separately.')!=QMessageBox.StandardButton.Yes:return
            registry.resolve(new)
            self.commit(lambda:b.update(steps=[new]))
        try:MP.Marketplace(self,S.ROOT,add_tile,icon,health,rebind).exec()
        except Exception as e:self.error(e)
    def fleet(self):
        try:FU.FleetDialog(self,S.ROOT,DM.snapshot).exec()
        except Exception as e:self.error(type(e).__name__)
    def dashboard(self):
        DU.DashboardDialog(self).exec()
    def connection_center(self):
        d=QDialog(self);d.setWindowTitle('Smart Connection Center');d.resize(650,460);v=QVBoxLayout(d);view=QPlainTextEdit();view.setReadOnly(True);v.addWidget(view)
        def refresh():
            try:
                import smart_connection as SC
                from cryptography import x509
                cert=x509.load_pem_x509_certificate(S.CERT.read_bytes()) if S.CERT.exists() else None
                rows=self.server.gate.rows() if self.server else []
                view.setPlainText('Server: '+('Running' if self.server else 'Stopped')+'\\nLAN IPv4: '+', '.join(a for a,_ in SC.interfaces())+'\\nPort: 8765 / UDP 8767 / mDNS\\nTLS expiry: '+(str(cert.not_valid_after_utc) if cert else 'Not initialized')+'\\nPaired devices: '+str(len(S.get_devices()))+'\\nActive sessions: '+str(len(rows))+'\\n\\nHistory (redacted):\\n'+(json.dumps(list(self.server.gate.audit)[-25:],indent=2) if self.server else 'Start server to view live history'))
            except Exception as ex:view.setPlainText('Diagnostics unavailable: '+type(ex).__name__)
        def export():
            path,_=QFileDialog.getSaveFileName(d,'Export redacted diagnostics','','JSON (*.json)')
            if path:S.atomic(Path(path),{'version':'4.0.2','server_running':bool(self.server),'paired_count':len(S.get_devices()),'active_sessions':len(self.server.gate.rows()) if self.server else 0,'history':list(self.server.gate.audit) if self.server else []})
        v.addWidget(button('Refresh',refresh,'refresh-outline'));v.addWidget(button('Devices',self.devices,'desktop-outline'));v.addWidget(button('Export redacted report',export,'file-download-outline'));t=QTimer(d);t.timeout.connect(refresh);t.start(1500);refresh();d.exec()
    def startup(self):
        import os
        folder=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs/Startup';target=folder/'StreamDesk.cmd'
        if target.exists():
            if QMessageBox.question(self,'Startup','Remove TACTEVIO from Windows startup?')==QMessageBox.StandardButton.Yes:target.unlink()
        elif QMessageBox.question(self,'Startup','Launch editor at sign-in? Server will remain stopped.')==QMessageBox.StandardButton.Yes:
            exe=Path(sys.executable) if getattr(sys,'frozen',False) else S.ROOT/'Start_PC.bat'
            folder.mkdir(parents=True,exist_ok=True);target.write_text('@echo off\\nstart "" "'+str(exe)+'"\\n',encoding='utf-8')
    def workspace(self):return self.pages[self.idx]
    def page(self):
        p=WM.get_page(self.workspace(),self.page_id)
        if p is None:self.page_id=WM.root_id(self.workspace());p=self.workspace()
        return p
    def current(self):return next((b for b in self.page()['buttons'] if b['id']==self.selected),None)
    def error(self,e):self.statusBar().showMessage(str(e),7000);QMessageBox.warning(self,'Deck Studio',str(e))
    def safe(self,fn):
        try:fn()
        except Exception as e:self.error(e)
    def commit(self,fn):
        old=copy.deepcopy(self.pages);idx=self.idx;selected=self.selected
        try:fn();WM.upgrade(self.pages);S.validate(self.pages);M.validate(self.pages)
        except Exception:self.pages=old;self.idx=idx;self.selected=selected;raise
        self.undo_stack.append(old);self.undo_stack=self.undo_stack[-50:];self.redo_stack.clear();self.changed()
    def changed(self):
        self.idx=min(self.idx,len(self.pages)-1);self.render();self.autosave.start(700);self.statusBar().showMessage('Draft changed • Publish to sync')
    def save_draft(self):
        try:
            if self.recovery_pending and DRAFT.exists():
                recovery=DRAFT.parent/'draft_recovery';recovery.mkdir(exist_ok=True)
                import shutil
                shutil.copy2(DRAFT,recovery/(datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'))
                self.recovery_pending=False
            S.atomic(DRAFT,{'base':self.published,'pages':self.pages,'workspace_id':self.workspace().get('id'),'page_id':self.page_id})
        except Exception as e:self.statusBar().showMessage('Draft save failed: '+str(e))
    def undo(self):
        if self.undo_stack:self.redo_stack.append(copy.deepcopy(self.pages));self.pages=self.undo_stack.pop();self.changed()
    def redo(self):
        if self.redo_stack:self.undo_stack.append(copy.deepcopy(self.pages));self.pages=self.redo_stack.pop();self.changed()
    def copy(self):
        if self.current():self.clip=copy.deepcopy(self.current());self.statusBar().showMessage('Widget copied')
    def paste(self):
        if self.clip:self.safe(lambda:self.commit(lambda:M.add(self.page(),self.clip)))
    def add_template(self,i,x=None,y=None):
        template=copy.deepcopy(i if isinstance(i,dict) else M.LIBRARY[i])
        fallback=[False]
        def work():
            try:added=M.add(self.page(),template,x,y)
            except ValueError:
                if x is None or y is None:raise
                added=M.add(self.page(),template)
                fallback[0]=True
            self.selected=added['id']
        self.commit(work)
        if fallback[0]:self.statusBar().showMessage('Widget placed in the next available slot.',5000)
        return self.current()
    def add_widget_dialog(self,x=None,y=None):
        if isinstance(x,bool):x=None
        d=AddWidgetDialog(self,M.LIBRARY,icon,self.page()['name'])
        if d.exec():
            template=d.custom_template if d.custom_template is not None else d.template_index
            if template is not None:self.safe(lambda:self.add_template(template,x,y))
    def add_selected_library_action(self):
        item=self.library.currentItem()
        if item and not item.isHidden():self.safe(lambda:self.add_template(item.data(Qt.ItemDataRole.UserRole)))
    def library_selection(self,*_):
        item=self.library.currentItem();self.library_add.setEnabled(bool(item and not item.isHidden()))
    def filter_library(self,*_):
        for i in range(self.library.count()):
            item=self.library.item(i);item.setHidden(not UX.matches(M.LIBRARY[item.data(Qt.ItemDataRole.UserRole)],self.library_search.text(),self.library_group.currentText()))
        if self.library.currentItem() and self.library.currentItem().isHidden():self.library.setCurrentRow(-1)
        self.library_selection()
    def duplicate_widget(self):
        if self.current():self.safe(lambda:self.add_template(copy.deepcopy(self.current())))
    def tile_menu(self,tile,pos):
        menu=QMenu(self)
        if tile.b:
            options=[('Visual workflow',self.visual_workflow),('Copy widget',self.copy),('Duplicate widget',self.duplicate_widget),('Delete widget',self.confirm_delete)]
        else:options=[('Add widget here',lambda:self.add_widget_dialog(tile.x,tile.y)),('Paste widget here',lambda:self.safe(lambda:self.add_template(self.clip,tile.x,tile.y)))]
        actions={}
        for name,cb in options:
            action=menu.addAction(name);actions[action]=cb
            if name.startswith('Paste'):action.setEnabled(bool(self.clip))
        chosen=menu.exec(pos)
        if chosen in actions:
            if tile.b:self.select_button(tile.b['id'])
            actions[chosen]()
    def confirm_delete(self):
        if self.current() and QMessageBox.question(self,'Delete widget','Remove this widget from the draft?')==QMessageBox.StandardButton.Yes:self.delete()
    def move_tile(self,id,x,y):self.commit(lambda:M.move(self.page(),id,x,y))
    def select_button(self,id):self.selected=id;self.fill();self.render_canvas()
    def switch(self,index):
        if self.loading or index<0:return
        self.idx=index;self.page_id=WM.root_id(self.workspace());self.selected=None;self.render()
        if hasattr(self,'autosave'):self.autosave.start(250)
    def switch_page(self,index):
        if self.loading or index<0:return
        pid=self.page_select.itemData(index)
        if pid and pid!=self.page_id:self.page_id=str(pid);self.selected=None;self.render();self.autosave.start(250)
    def new_page(self):
        name,ok=QInputDialog.getText(self,'New page','Page name')
        if not ok:return
        def work():
            p=WM.new_page(self.workspace(),name.strip())
            self.page_id=p['id'];self.selected=None
        self.safe(lambda:self.commit(work))
    def new_folder(self):
        name,ok=QInputDialog.getText(self,'New folder','Folder name')
        if not ok:return
        def work():
            _,p=WM.add_folder(self.workspace(),self.page(),name.strip())
            self.page_id=p['id'];self.selected=None
        self.safe(lambda:self.commit(work))
    def open_folder(self,button_id):
        b=next((b for b in self.page()['buttons'] if b['id']==button_id and b.get('kind')=='folder'),None)
        if not b:return
        target=b.get('target_page_id')
        if target and WM.get_page(self.workspace(),target):
            self.page_id=target;self.selected=None;self.render();self.autosave.start(250);return
        legacy=b.get('target','')
        for i,w in enumerate(self.pages):
            if w['name']==legacy:self.idx=i;self.page_id=WM.root_id(w);self.selected=None;self.render();return
        self.statusBar().showMessage('This folder has no linked page. Use New folder to create one.',5000)
    def back_page(self):
        parent=WM.parent_page(self.workspace(),self.page())
        if parent is not None:self.page_id=WM.page_id(self.workspace(),parent);self.selected=None;self.render();self.autosave.start(250)
    def page_settings(self):
        page=self.page();workspace=self.workspace();root=page is workspace
        d=QDialog(self);d.setWindowTitle('Workspace page settings' if root else 'Page settings');f=QFormLayout(d)
        name=QLineEdit(workspace['name'] if root else page['name']);rows=QSpinBox();rows.setRange(1,10);rows.setValue(int(page.get('rows',4)))
        cols=QSpinBox();cols.setRange(1,8);cols.setValue(int(page.get('cols',3)))
        f.addRow('Workspace name' if root else 'Page name',name);f.addRow('Grid rows',rows);f.addRow('Grid columns',cols);f.addRow(button('Apply',d.accept,'check-outline',True))
        if d.exec():
            def work():
                if root:WM.rename_workspace(self.pages,workspace,name.text())
                else:WM.rename_page(workspace,page,name.text())
                page.update(rows=rows.value(),cols=cols.value())
            self.safe(lambda:self.commit(work))
    def duplicate_page(self):
        def work():
            p=WM.duplicate_page(self.workspace(),self.page());self.page_id=p['id'];self.selected=None
        self.safe(lambda:self.commit(work))
    def delete_page(self):
        if self.page() is self.workspace():return self.statusBar().showMessage('The workspace home page cannot be deleted.')
        if QMessageBox.question(self,'Delete page','Delete this page, its nested folders and their contents?')!=QMessageBox.StandardButton.Yes:return
        def work():
            parent=WM.delete_page(self.workspace(),self.page_id)
            self.page_id=WM.page_id(self.workspace(),parent);self.selected=None
        self.safe(lambda:self.commit(work))
    def reorder_pages(self):
        children=list(self.workspace()['subpages'])
        if len(children)<2:return self.statusBar().showMessage('Add another page before arranging page order.')
        d=WorkspaceOrderDialog(self,children);d.setWindowTitle('Arrange pages')
        if d.exec():
            order=d.order
            self.safe(lambda:self.commit(lambda:self.workspace().update(subpages=[children[i] for i in order])))

    def apply_workspace_order(self,order):
        if sorted(order)!=list(range(len(self.pages))):raise ValueError('Invalid workspace order')
        if order==list(range(len(self.pages))):return
        current=self.page()
        def work():
            self.pages=[self.pages[i] for i in order]
            self.idx=next(i for i,p in enumerate(self.pages) if p is current)
        self.commit(work)
    def reorder_workspaces(self):
        if len(self.pages)<2:return self.statusBar().showMessage('Add another workspace before arranging the order.')
        d=WorkspaceOrderDialog(self,self.pages)
        if d.exec():self.safe(lambda:self.apply_workspace_order(d.order))
    def render(self):
        self.loading=True
        self.profiles.clear();self.profiles.addItems([p['name'] for p in self.pages]);self.profiles.setCurrentIndex(self.idx)
        if WM.get_page(self.workspace(),self.page_id) is None:self.page_id=WM.root_id(self.workspace())
        self.page_select.clear()
        for p in WM.all_pages(self.workspace()):self.page_select.addItem(WM.path(self.workspace(),p),WM.page_id(self.workspace(),p))
        self.page_select.setCurrentIndex(WM.page_index(self.workspace(),self.page_id))
        self.loading=False
        self.heading.setText(WM.path(self.workspace(),self.page())+'   /   '+str(len(self.page()['buttons']))+' widgets')
        self.back_page_btn.setEnabled(self.page().get('parent_folder_id') is not None)
        self.delete_page_btn.setEnabled(self.page() is not self.workspace())
        self.render_canvas();self.render_preview();self.fill()
    def render_grid(self,grid,preview=False):
        while grid.count():
            it=grid.takeAt(0)
            if it.widget():it.widget().hide();it.widget().deleteLater()
        cols,rows,items=M.slots(self.page());used=set()
        for b,x,y,w,h in items:
            used|={(i,j) for i in range(x,x+w) for j in range(y,y+h)};grid.addWidget(Tile(b,self,x,y,preview),y,x,h,w)
        for y in range(rows):
            for x in range(cols):
                if (x,y) not in used:grid.addWidget(Tile(None,self,x,y,preview),y,x)
        for i in range(10):grid.setColumnStretch(i,1 if i<cols else 0);grid.setRowStretch(i,1 if i<rows else 0)
    def render_canvas(self):self.canvas.setStyleSheet('background:'+M.theme(self.page())['background']);self.render_grid(self.grid)
    def render_preview(self,*args):
        self.preview.setMaximumWidth(580 if self.orientation.currentIndex() else 310);self.preview.setStyleSheet('background:'+M.theme(self.page())['background']);self.render_grid(self.preview_grid,True)
    def fill(self):
        b=self.current();self.inspector_hint.setVisible(not bool(b));self.inspector_scroll.setVisible(bool(b));self.inspector_footer.setVisible(bool(b))
        if b:
            for item,x,y,w,h in M.slots(self.page())[2]:
                if item is b:positions=dict(x=x,y=y,w=w,h=h);break
        else:positions={}
        for k,f in self.fields.items():
            f.setEnabled(bool(b));value=(positions.get(k,0) if k in ('x','y','w','h') else (b or {}).get(k,'button' if k=='kind' else ''))
            if isinstance(f,QSpinBox):f.setValue(int(value))
            elif isinstance(f,QComboBox):f.setCurrentText(str(value))
            else:f.setText(str(value))
        self.steps.setPlainText(json.dumps(b.get('steps',[]) if b else [],ensure_ascii=False,indent=2))
        cfg=DW.validate((b or {}).get('widget',DW.make('metric','cpu'))) if b and b.get('kind')=='dynamic' else DW.make('metric','cpu')
        self.dynamic_type.setCurrentText(cfg['type']);self.dynamic_type_changed()
        if cfg.get('metric') is not None:
            mi=self.dynamic_metric.findData(cfg['metric'])
            if mi>=0:self.dynamic_metric.setCurrentIndex(mi)
        self.dynamic_unit.setText(cfg.get('unit',''))
        for field,key in ((self.dynamic_min,'min'),(self.dynamic_max,'max'),(self.dynamic_warning,'warning'),(self.dynamic_critical,'critical')):
            if key in cfg and cfg[key] is not None:field.setValue(float(cfg[key]))
        self.dynamic_precision.setValue(cfg.get('precision',1));self.dynamic_history.setValue(cfg.get('history',60))
        self.dynamic_refresh.setValue(cfg.get('refresh_ms',1000));self.dynamic_template.setText(cfg.get('template','{value} {unit}'))
        self.dynamic_time_format.setCurrentText(cfg.get('time_format','24h'))
        dial=CE.validate_dial((b or {}).get('dial')) if b and b.get('kind')=='knob' else CE.validate_dial()
        self.dial_mode.setCurrentText(dial['mode']);self.dial_sensitivity.setValue(dial['sensitivity']);self.dial_fine.setValue(dial['fine_sensitivity']);self.dial_coarse.setValue(dial['coarse_sensitivity']);self.dial_step.setValue(dial['step'])
        self.dial_acceleration.setChecked(dial['acceleration']);self.dial_haptics.setChecked(dial['haptics']);self.dial_reset.setChecked(dial['double_tap_reset'])
        touch=CE.validate_touch((b or {}).get('touch')) if b and b.get('kind')=='touchpad' else CE.validate_touch()
        self.touch_sensitivity.setValue(touch['sensitivity']);self.touch_scroll.setValue(touch['scroll_sensitivity']);self.touch_tap.setChecked(touch['tap_to_click']);self.touch_long.setChecked(touch['long_press_right']);self.touch_two.setChecked(touch['two_finger_scroll']);self.touch_three.setChecked(touch['three_finger_page_swipe']);self.touch_haptics.setChecked(touch['haptics'])
        for w in (self.advanced_toggle,self.pick_icon_btn,self.upload_btn,self.clear_icon_btn,self.workflow_btn,self.legacy_workflow_btn,self.quick_workflow_btn,self.color_btn,self.apply_btn,self.delete_btn):w.setEnabled(bool(b))
        self.icon_menu_btn.setEnabled(bool(b));self.clear_icon_btn.setEnabled(bool(b and b.get('image')))
        self.action_summary.setText(('Actions: '+str(len(b.get('steps',[])))+'\n'+'\n'.join(UX.describe(a) for a in b.get('steps',[])[:3])) if b else '')
        self.kind_visibility()
        if not b:self.advanced_toggle.setChecked(False);self.advanced_panel.hide()
    def dynamic_metric_changed(self,*_):
        metric=self.dynamic_metric.currentData()
        if metric in DW.METRICS:
            meta=DW.METRICS[metric]
            self.dynamic_unit.setText(meta['unit']);self.dynamic_min.setValue(meta['min']);self.dynamic_max.setValue(meta['max'])
            self.dynamic_warning.setValue(meta['warning'] if meta['warning'] is not None else 0)
            self.dynamic_critical.setValue(meta['critical'] if meta['critical'] is not None else 0)
            self.dynamic_precision.setValue(meta['precision'])
        elif metric in DW.STATUS_METRICS:self.dynamic_unit.setText('')
    def dynamic_type_changed(self,*_):
        kind=self.dynamic_type.currentText()
        options=DW.metric_options(kind);current=self.dynamic_metric.currentData()
        self.dynamic_metric.blockSignals(True);self.dynamic_metric.clear()
        for key in options:
            meta=DW.METRICS.get(key,DW.STATUS_METRICS.get(key,{}))
            self.dynamic_metric.addItem(meta.get('label',key.replace('_',' ').title())+'  /  '+key,key)
        if current in options:self.dynamic_metric.setCurrentIndex(options.index(current))
        self.dynamic_metric.blockSignals(False)
        metric=self.dynamic_metric.currentData();numeric=metric in DW.METRICS
        self.dynamic_metric.setEnabled(kind!='clock')
        self.dynamic_metric_changed()
        self.dynamic_form.setRowVisible(self.dynamic_unit,kind!='clock' and metric not in DW.STATUS_METRICS)
        for field in (self.dynamic_min,self.dynamic_max):self.dynamic_form.setRowVisible(field,numeric)
        has_thresholds=numeric and DW.METRICS[metric]['warning'] is not None
        for field in (self.dynamic_warning,self.dynamic_critical):self.dynamic_form.setRowVisible(field,has_thresholds and kind in ('metric','progress','gauge','sparkline','text'))
        self.dynamic_form.setRowVisible(self.dynamic_precision,numeric)
        self.dynamic_form.setRowVisible(self.dynamic_history,kind=='sparkline')
        self.dynamic_form.setRowVisible(self.dynamic_template,kind=='text')
        self.dynamic_form.setRowVisible(self.dynamic_time_format,kind=='clock')
    def kind_visibility(self,*_):
        k=self.fields['kind'].currentText()
        self.advanced_form.setRowVisible(self.fields['target'],k in ('slider','knob','folder','integration'))
        self.advanced_form.setRowVisible(self.fields['metric'],k=='monitor')
        for name in ('hold','double'):self.advanced_form.setRowVisible(self.fields[name],k=='button')
        self.dynamic_box.setVisible(k=='dynamic')
        self.control_box.setVisible(k in ('knob','touchpad'))
        for field in (self.dial_mode,self.dial_sensitivity,self.dial_fine,self.dial_coarse,self.dial_step,self.dial_acceleration,self.dial_haptics,self.dial_reset):self.control_form.setRowVisible(field,k=='knob')
        for field in (self.touch_sensitivity,self.touch_scroll,self.touch_tap,self.touch_long,self.touch_two,self.touch_three,self.touch_haptics):self.control_form.setRowVisible(field,k=='touchpad')
    def basic_edit(self,key):
        b=self.current()
        if not b or self.loading:return
        value=self.fields[key].text().strip()
        if value==b.get(key,''):return
        if key=='color' and (len(value)!=7 or not value.startswith('#') or not QColor(value).isValid()):self.statusBar().showMessage('Use a #RRGGBB color',5000);return
        if key=='label' and not 1<=len(value)<=80:self.statusBar().showMessage('Label must be 1?80 characters',5000);return
        if key=='icon' and value not in ICON_NAMES:self.statusBar().showMessage('Choose a Basil icon',5000);return
        self.apply()
    def pick_color(self):
        if not self.current():return
        chosen=QColorDialog.getColor(QColor(self.fields['color'].text()),self,'Widget color')
        if chosen.isValid():self.fields['color'].setText(chosen.name().upper());self.basic_edit('color')
    def apply(self):
        if not self.current():return
        def work():
            M.normalize(self.page());b=self.current()
            for k,f in self.fields.items():b[k]=f.value() if isinstance(f,QSpinBox) else f.currentText() if isinstance(f,QComboBox) else f.text()
            b['steps']=json.loads(self.steps.toPlainText());M.slots(self.page())
            if b.get('kind')=='dynamic':
                kind=self.dynamic_type.currentText();metric=self.dynamic_metric.currentData()
                options={'refresh_ms':self.dynamic_refresh.value()}
                if kind=='clock':options['time_format']=self.dynamic_time_format.currentText()
                else:
                    options.update(unit=self.dynamic_unit.text(),history=self.dynamic_history.value(),precision=self.dynamic_precision.value())
                    if metric in DW.METRICS:
                        options.update(min=self.dynamic_min.value(),max=self.dynamic_max.value())
                        if DW.METRICS[metric]['warning'] is not None:options.update(warning=self.dynamic_warning.value(),critical=self.dynamic_critical.value())
                    if kind=='text':options['template']=self.dynamic_template.text()
                b['widget']=DW.make(kind,metric,**options)
                if b['steps']:raise ValueError('Dynamic widgets display data only. Add a separate button for actions.')
            else:b.pop('widget',None)
            if b.get('kind')=='knob':
                b['dial']=CE.validate_dial({'mode':self.dial_mode.currentText(),'sensitivity':self.dial_sensitivity.value(),'fine_sensitivity':self.dial_fine.value(),'coarse_sensitivity':self.dial_coarse.value(),'step':self.dial_step.value(),'acceleration':self.dial_acceleration.isChecked(),'haptics':self.dial_haptics.isChecked(),'double_tap_reset':self.dial_reset.isChecked()})
                b.pop('touch',None)
            elif b.get('kind')=='touchpad':
                b['touch']=CE.validate_touch({'sensitivity':self.touch_sensitivity.value(),'scroll_sensitivity':self.touch_scroll.value(),'tap_to_click':self.touch_tap.isChecked(),'long_press_right':self.touch_long.isChecked(),'two_finger_scroll':self.touch_two.isChecked(),'three_finger_page_swipe':self.touch_three.isChecked(),'haptics':self.touch_haptics.isChecked()})
                b.pop('dial',None)
            else:b.pop('dial',None);b.pop('touch',None)
            CE.validate_button(b)
            if not QColor(b['color']).isValid() or len(b['color'])!=7 or not b['color'].startswith('#'):raise ValueError('Use #RRGGBB color')
            if not 1<=len(b['label'].strip())<=80:raise ValueError('Label must be 1?80 characters')
        self.safe(lambda:self.commit(work))
    def visual_workflow(self):
        if not self.current():return
        try:
            steps=json.loads(self.steps.toPlainText());d=VW.VisualWorkflowDialog(self,steps)
        except Exception as e:return self.error(e)
        if d.exec():
            self.steps.setPlainText(json.dumps(d.steps,ensure_ascii=False,indent=2));self.apply()
    def workflow(self):
        if not self.current():return
        try:steps=json.loads(self.steps.toPlainText());W.validate(steps)
        except Exception as e:return self.error(e)
        d=UX.WorkflowDialog(self,steps)
        if d.exec():self.steps.setPlainText(json.dumps(d.steps,indent=2));self.apply()
    def advanced_workflow(self):
        if not self.current():return
        try:steps=json.loads(self.steps.toPlainText())
        except Exception as e:return self.error(e)
        d=QDialog(self);d.setWindowTitle('Workflow • ordered nodes');d.resize(620,560);v=QVBoxLayout(d);v.addWidget(label('START  →  ordered nodes  →  END',True));lst=QListWidget();v.addWidget(lst)
        def refresh():
            lst.clear()
            for i,s in enumerate(steps):lst.addItem(QListWidgetItem(icon('lightning-outline'),f"{i+1:02d}  {s['type'].upper()}   ↓"))
        def edit(index=None):
            base=steps[index] if index is not None else {'type':'delay','ms':150}
            text,ok=QInputDialog.getMultiLineText(d,'Node parameters','JSON: hotkey, delay, app, url, volume, if, loop, etc.',json.dumps(base,indent=2))
            if ok:
                try:
                    node=json.loads(text);temp=copy.deepcopy(steps)
                    if index is None:temp.append(node)
                    else:temp[index]=node
                    W.validate(temp);steps[:]=temp;refresh()
                except Exception as e:QMessageBox.warning(d,'Invalid node',str(e))
        def remove():
            i=lst.currentRow()
            if i>=0:steps.pop(i);refresh()
        def shift(delta):
            i=lst.currentRow();j=i+delta
            if 0<=i<len(steps) and 0<=j<len(steps):steps[i],steps[j]=steps[j],steps[i];refresh();lst.setCurrentRow(j)
        bar=QHBoxLayout();v.addLayout(bar)
        for n,fn in [('Add',lambda:edit()),('Edit',lambda:edit(lst.currentRow()) if lst.currentRow()>=0 else None),('Remove',remove),('Up',lambda:shift(-1)),('Down',lambda:shift(1))]:bar.addWidget(button(n,fn))
        def append_sample(node):
            try:W.validate(steps+[node]);steps.append(node);refresh()
            except Exception as e:QMessageBox.warning(d,'Limit',str(e))
        v.addWidget(button('IF foreground template',lambda:append_sample({'type':'if','condition':'foreground','process':'notepad.exe','then':[{'type':'hotkey','keys':['CTRL','S']}],'else':[]})))
        v.addWidget(button('Loop template',lambda:append_sample({'type':'loop','count':2,'body':[{'type':'delay','ms':150}]})))
        v.addWidget(button('Apply to inspector',d.accept,primary=True));refresh()
        if d.exec():self.steps.setPlainText(json.dumps(steps,indent=2))
    def delete(self):
        if self.current():self.safe(lambda:self.commit(lambda:self.page()['buttons'].remove(self.current())))
    def pick_icon(self):
        if not self.current():return
        d=QDialog(self);d.setWindowTitle('Basil icon library');d.resize(640,500);v=QVBoxLayout(d);q=QLineEdit();q.setPlaceholderText('Search 496 icons');v.addWidget(q);lst=QListWidget();lst.setViewMode(QListView.ViewMode.IconMode);lst.setIconSize(QSize(40,40));lst.setGridSize(QSize(120,72));v.addWidget(lst)
        for n in ICON_NAMES:lst.addItem(QListWidgetItem(icon(n),n))
        q.textChanged.connect(lambda t:[lst.item(i).setHidden(t.lower() not in lst.item(i).text()) for i in range(lst.count())]);lst.itemDoubleClicked.connect(lambda i:d.accept());v.addWidget(button('Select icon',d.accept))
        if d.exec() and lst.currentItem():
            n=lst.currentItem().text()
            def work():self.current().update(icon=n);self.current().pop('image',None)
            self.safe(lambda:self.commit(work))
    def upload(self):
        if not self.current():return
        f,_=QFileDialog.getOpenFileName(self,'Custom icon','','Images (*.png *.jpg *.jpeg *.webp)')
        if f:
            from PIL import Image
            import io
            im=Image.open(f).convert('RGBA');im.thumbnail((128,128));buf=io.BytesIO();im.save(buf,format='PNG');self.safe(lambda:self.commit(lambda:self.current().update(image=base64.b64encode(buf.getvalue()).decode())))
    def clear_image(self):
        if self.current() and 'image' in self.current():self.commit(lambda:self.current().pop('image'))
    def theme_editor(self):
        d=QDialog(self);d.setWindowTitle('Profile design tokens');f=QFormLayout(d);fields={}
        for k,v in M.theme(self.page()).items():
            w=QLineEdit(v);fields[k]=w;f.addRow(k,w)
        f.addRow(button('Apply theme',d.accept))
        if d.exec():
            t={k:w.text() for k,w in fields.items()}
            if M.theme({'theme':t})!=t:return self.error('Use #RRGGBB colors')
            self.commit(lambda:self.page().update(theme=t))
    def new_profile(self):
        n,ok=QInputDialog.getText(self,'New workspace','Workspace name')
        if ok and n:
            def work():
                w={'id':uuid.uuid4().hex,'name':n.strip(),'rows':4,'cols':3,'buttons':[],'subpages':[]}
                self.pages.append(w);self.idx=len(self.pages)-1;self.page_id=w['id'];self.selected=None
            self.safe(lambda:self.commit(work))
    def profile_settings(self):
        w=self.workspace();d=QDialog(self);d.setWindowTitle('Workspace settings');f=QFormLayout(d)
        n=QLineEdit(w['name']);a=QLineEdit(w.get('app',''))
        f.addRow('Workspace name',n);f.addRow('Application process',a);f.addRow(button('Apply',d.accept,'check-outline',True))
        if d.exec():
            def work():WM.rename_workspace(self.pages,w,n.text());w['app']=a.text().strip()
            self.safe(lambda:self.commit(work))
    def delete_profile(self):
        if len(self.pages)>1 and QMessageBox.question(self,'Delete workspace','Delete this workspace and all its pages/folders from the draft?')==QMessageBox.StandardButton.Yes:
            def work():
                self.pages.pop(self.idx);self.idx=min(self.idx,len(self.pages)-1);self.page_id=WM.root_id(self.workspace());self.selected=None
            self.commit(work)
    def add_profiles(self):
        self.safe(lambda:self.commit(lambda:self.pages.extend(p for p in M.templates() if p['name'] not in [x['name'] for x in self.pages])))
    def import_profile(self):
        p,_=QFileDialog.getOpenFileName(self,'Import deck','','JSON (*.json)')
        if p:self.safe(lambda:self.commit(lambda:setattr(self,'pages',S.validate(json.loads(Path(p).read_text('utf-8-sig'))))))
    def export_profile(self):
        p,_=QFileDialog.getSaveFileName(self,'Export deck','','JSON (*.json)')
        if p:self.safe(lambda:S.atomic(Path(p),self.pages))
    def publish(self):
        try:
            if WM.upgrade(S.load())!=self.published:raise ValueError('Published deck changed in another process. Restart editor before publishing.')
            WM.upgrade(self.pages);S.validate(self.pages);M.validate(self.pages);HISTORY.mkdir(exist_ok=True)
            S.atomic(HISTORY/(datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'),S.load());S.save(self.pages);self.published=copy.deepcopy(self.pages);self.save_draft();self.statusBar().showMessage('Published • Android will synchronize')
        except Exception as e:self.error(e)
    def history(self):
        entries=sorted(HISTORY.glob('*.json'),reverse=True) if HISTORY.exists() else []
        recovered=sorted((DRAFT.parent/'draft_recovery').glob('*.json'),reverse=True)
        recovery_map={'Recovered draft / '+x.name:x for x in recovered}
        choices=(['Autosaved draft'] if DRAFT.exists() else [])+list(recovery_map)+[p.name for p in entries]
        if not choices:return self.statusBar().showMessage('No saved history')
        c,ok=QInputDialog.getItem(self,'Restore as draft','Version',choices,0,False)
        if ok:
            p=json.loads((DRAFT if c=='Autosaved draft' else recovery_map.get(c,HISTORY/c)).read_text('utf-8-sig'));p=p['pages'] if c=='Autosaved draft' or c in recovery_map else p
            self.safe(lambda:self.commit(lambda:setattr(self,'pages',p)))
    def start(self):
        if not self.server:
            try:self.server=S.Server();self.server.start();self.server_status.setText('Server running');self.start_btn.setEnabled(False);self.stop_btn.setEnabled(True);self.statusBar().showMessage('Secure server: '+', '.join(S.ips()))
            except Exception as e:self.error(e)
    def stop(self):
        PR.reset();self.usb.disable()
        IR.OBS.stop();ON.WORKERS.stop_all();LB.HUB.stop()
        if self.server:self.server.stop();self.server=None
        self.server_status.setText('Server stopped');self.start_btn.setEnabled(True);self.stop_btn.setEnabled(False);self.statusBar().showMessage('Server stopped')
    def pair(self,usb=False):
        if not self.server:return self.error('Start server first')
        if usb:
            if not self.usb.ready:return self.error('Enable USB connection first')
            ip='127.0.0.1';port=18765;modern=True
        else:
            ips=S.ips()
            if not ips:return self.error('No IPv4')
            ip,ok=QInputDialog.getItem(self,'Pair device','PC IPv4',ips,0,False)
            if not ok:return
            mode,ok=QInputDialog.getItem(self,'Pairing protocol','Choose version',['V2.4 (PC approval required)','Legacy V2.2 (one-time QR only)'],0,False)
            if not ok:return
            modern=mode.startswith('V2.4');port=self.server.port
        server=self.server
        code=S.enable_pair(modern)
        data='streamdesk://'+ip+':'+str(port)+'/'+('v3/'+server.gate.id+'/' if modern else '')+server.fingerprint+'/'+code
        import qrcode,io
        im=qrcode.make(data);buf=io.BytesIO();im.save(buf,format='PNG');pix=QPixmap();pix.loadFromData(buf.getvalue())
        d=QDialog(self);d.setWindowTitle('Pair / QR — 5 minutes');v=QVBoxLayout(d);w=QLabel();w.setPixmap(pix.scaled(320,320,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.FastTransformation));v.addWidget(w);e=QLineEdit(data);e.setReadOnly(True);v.addWidget(e);v.addWidget(button('Copy pairing link',lambda:QApplication.clipboard().setText(data),'copy-outline'))
        def saveqr():
            p,_=QFileDialog.getSaveFileName(d,'Save QR','','PNG (*.png)')
            if p:im.save(p)
        v.addWidget(button('Save QR image',saveqr,'save-outline'))
        if modern:
            v.addWidget(label('Scan on Android, then approve this request on PC.',True));lst=QListWidget();v.addWidget(lst)
            def refresh():
                prev=lst.currentItem().data(Qt.ItemDataRole.UserRole) if lst.currentItem() else None;lst.clear()
                for ticket,name in server.gate.requests():
                    item=QListWidgetItem(name);item.setData(Qt.ItemDataRole.UserRole,ticket);lst.addItem(item)
                    if prev==ticket:lst.setCurrentItem(item)
                if lst.count() and lst.currentRow()<0:lst.setCurrentRow(0)
            checks={}
            for perm in ('deck','control','input','audio','advanced','fleet'):
                c=QCheckBox(perm);c.setChecked(perm not in ('advanced','fleet'));checks[perm]=c;v.addWidget(c)
            def decide(yes):
                item=lst.currentItem()
                if not item:return
                ticket=item.data(Qt.ItemDataRole.UserRole)
                with server.gate.lock:
                    if ticket not in dict(server.gate.requests()):return
                    try:
                        token=S.issue_device(item.text(),[p for p,w in checks.items() if w.isChecked()]) if yes else None
                        if not server.gate.decide(ticket,token) and token:
                            import hashlib
                            with S.LOCK:
                                dev=S.get_devices();dev.pop(hashlib.sha256(token.encode()).hexdigest(),None);S.atomic(S.DEVICES,dev)
                    except Exception as ex:self.error(ex)
                refresh()
            v.addWidget(button('Approve selected',lambda:decide(True),'check-outline',True));v.addWidget(button('Deny selected',lambda:decide(False),'trash-outline'))
            timer=QTimer(d);timer.timeout.connect(refresh);timer.start(500);refresh()
        d.exec()
        # Closing pairing UI invalidates unused QR and denies all outstanding requests.
        with S.LOCK:S.PAIR.update(code='',until=0)
        if modern:
            for ticket,_ in server.gate.requests():server.gate.decide(ticket)
    def devices(self):
        d=QDialog(self);d.setWindowTitle('Paired devices');v=QVBoxLayout(d);lst=QListWidget();v.addWidget(lst);data=S.get_devices()
        for k,x in data.items():
            online=bool(self.server and any(r['key']==k for r in self.server.gate.rows()));item=QListWidgetItem(('Online  |  ' if online else 'Offline  |  ')+x['name']);item.setData(Qt.ItemDataRole.UserRole,k);lst.addItem(item)
        def revoke():
            i=lst.currentItem()
            if i:
                with S.LOCK:
                    data=S.get_devices();data.pop(i.data(Qt.ItemDataRole.UserRole),None);S.atomic(S.DEVICES,data)
                if self.server:self.server.gate.disconnect(i.data(Qt.ItemDataRole.UserRole));self.server.gate.event('device_revoked')
                lst.takeItem(lst.row(i))
        def perms():
            i=lst.currentItem()
            if not i:return
            k=i.data(Qt.ItemDataRole.UserRole);cur=S.get_devices().get(k,{}).get('permissions',['deck','control','input','audio'])
            dlg=QDialog(d);dlg.setWindowTitle('Device permissions');f=QVBoxLayout(dlg);checks={}
            for name in ('deck','control','input','audio','advanced','fleet'):
                q=QCheckBox(name);q.setChecked(name in cur);checks[name]=q;f.addWidget(q)
            f.addWidget(label('Application permissions (native state / scoped actions)',True))
            rec=S.get_devices().get(k,{});acl=rec.get('integration_acl')
            if not isinstance(acl,dict):acl={'view':list(PP.APPS),'control':list(PP.APPS)} if acl is None else {}
            grid=QGridLayout();grid.addWidget(label('Application'),0,0);grid.addWidget(label('View'),0,1);grid.addWidget(label('Control'),0,2);ac={}
            for row,(app,meta) in enumerate(PP.APPS.items(),1):
                grid.addWidget(label(meta[0]),row,0);pair=[]
                for col,scope in enumerate(('view','control'),1):
                    cb=QCheckBox();cb.setChecked(app in acl.get(scope,[]));grid.addWidget(cb,row,col);pair.append(cb)
                ac[app]=pair
            f.addLayout(grid)
            f.addWidget(label('Generic Windows keyboard and mouse retain their separate input permission.',True))
            f.addWidget(button('Apply',dlg.accept))
            if dlg.exec():
                with S.LOCK:
                    all=S.get_devices()
                    if k in all:
                        all[k]['permissions']=[n for n,w in checks.items() if w.isChecked()];all[k]['permissions_v24']=True
                        all[k]['integration_acl']={scope:[app for app,pair in ac.items() if pair[i].isChecked()] for i,scope in enumerate(('view','control'))};S.atomic(S.DEVICES,all)
                if self.server:self.server.gate.disconnect(k);self.server.gate.event('permissions_changed')
        def disconnect():
            i=lst.currentItem()
            if i and self.server:self.server.gate.disconnect(i.data(Qt.ItemDataRole.UserRole));QMessageBox.information(d,'Session','Session closed. A still-authorized phone may reconnect.')
        def rename():
            i=lst.currentItem()
            if not i:return
            n,ok=QInputDialog.getText(d,'Rename device','Name')
            if ok and n:
                with S.LOCK:
                    dev=S.get_devices();k=i.data(Qt.ItemDataRole.UserRole)
                    if k in dev:dev[k]['name']=n[:80];S.atomic(S.DEVICES,dev);i.setText(n[:80])
        v.addWidget(button('Disconnect session',disconnect,'pause-outline'));v.addWidget(button('Rename device',rename,'edit-outline'))
        v.addWidget(button('Permissions',perms,'shield-outline'));v.addWidget(button('Revoke selected',revoke,'trash-outline'));d.exec()
    def drain(self):
        now=time.monotonic()
        if now-getattr(self,"last_productivity_prune",0)>=5:
            self.last_productivity_prune=now;PR.prune(S.get_devices())
        for _ in range(64):
            try:self.log.appendPlainText(S.LOG.get_nowait())
            except S.queue.Empty:break
    def closeEvent(self,e):
        if '--smoke' not in sys.argv:self.save_draft()
        self.stop();self.usb.close();DM.shutdown()
        if self.tray:self.tray.hide()
        e.accept()
def main():
    app=QApplication(sys.argv);app.setApplicationDisplayName('TACTEVIO');families=font_setup(app)
    lock=None
    if '--smoke' not in sys.argv:
        lock=QLockFile(str(S.ROOT/'companion.lock'))
        if not lock.tryLock(100):QMessageBox.warning(None,'TACTEVIO','Companion already running for this data folder.');return
    w=Studio()
    if '--smoke' in sys.argv:
        import tempfile
        (S.ROOT/'dist').mkdir(exist_ok=True)
        w.show();app.processEvents();w.grab().save(str(S.ROOT/'dist'/'studio_preview.png'))
        with tempfile.TemporaryDirectory() as folder:
            d=MP.Marketplace(w,Path(folder),lambda tile:None,icon)
            d.show();app.processEvents()
            assert d.list.count()==3
            d.grab().save(str(S.ROOT/'dist'/'marketplace_preview_v29.png'));d.close()
        S.atomic(S.ROOT/'dist'/'studio_smoke.json',{'ok':True,'font':families,'icons':len(ICON_NAMES),'profiles':len(w.pages),'marketplace_catalog':3});return
    w.show();sys.exit(app.exec())
if __name__=='__main__':main()
