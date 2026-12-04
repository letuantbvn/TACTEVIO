"""Structured workflow canvas: layout is presentation, never execution."""
from dataclasses import dataclass
from PySide6.QtCore import Qt,QPointF,QRectF,Signal
from PySide6.QtGui import QColor,QPen,QBrush,QPainter,QPainterPath,QFont
from PySide6.QtWidgets import QGraphicsView,QGraphicsScene,QGraphicsRectItem,QGraphicsPathItem,QGraphicsItem,QGraphicsSimpleTextItem
import math

W,H,GAP,ROW=200,64,60,112
COLORS={'start':'#8b95a7','end':'#8b95a7','if':'#f1a85d','loop':'#b29af2','then':'#63cba0','else':'#f08c8c','body':'#b29af2','join':'#8b95a7','action':'#8cb8f5'}
@dataclass(frozen=True)
class Node:
    key:tuple
    selection:object
    kind:str
    title:str
    subtitle:str
    x:float
    y:float
@dataclass(frozen=True)
class Link:
    source:tuple
    target:tuple
    kind:str='action'
    back:bool=False

def layout(steps,describe):
    """Arrange structured branches without modifying or evaluating their contents."""
    nodes={};links=[]
    def add(key,selection,kind,title,subtitle,x,y):
        nodes[key]=Node(key,selection,kind,title,subtitle,x-W/2,y);return key
    def link(a,b,kind='action',back=False):links.append(Link(a,b,kind,back))
    def width(seq):
        return max([W]+[width(n.get('then',[]))+GAP+width(n.get('else',[])) if n['type']=='if' else width(n.get('body',[])) if n['type']=='loop' else W for n in seq])
    def walk(seq,container,x,y,prev):
        for i,n in enumerate(seq):
            path=container+(i,);kind=n['type']
            desc=describe(n);parts=desc.split('|',1)
            subtitle=parts[1].strip() if len(parts)>1 else desc
            nk=add(path,path,kind if kind in ('if','loop') else 'action',kind.upper(),subtitle,x,y)
            link(prev,nk);y+=ROW;prev=nk
            if kind=='if':
                branches=[n.get('then',[]),n.get('else',[])];a,b=map(width,branches)
                ends=[]
                for branch,sub,cx in zip(('then','else'),branches,(x-(b+GAP)/2,x+(a+GAP)/2)):
                    bk=path+(branch,);add(bk,bk,branch,'TRUE' if branch=='then' else 'FALSE','Add actions here',cx,y)
                    link(nk,bk,branch);ends.append(walk(sub,bk,cx,y+ROW,bk))
                y=max(end[1] for end in ends)
                join=path+('@join',);add(join,None,'join','MERGE','Continue sequence',x,y)
                for (tail,_),branch in zip(ends,('then','else')):link(tail,join,branch)
                prev=join;y+=ROW
            elif kind=='loop':
                bk=path+('body',);add(bk,bk,'body','LOOP BODY','Add actions here',x,y);link(nk,bk,'body')
                tail,y=walk(n.get('body',[]),bk,x,y+ROW,bk)
                link(tail,nk,'body',True)
                join=path+('@join',);add(join,None,'join','DONE','Repeat complete',x,y);link(tail,join,'body')
                prev=join;y+=ROW
        return prev,y
    root=('@start',);add(root,(),'start','START','Workflow sequence',0,0)
    last,y=walk(steps,(),0,ROW,root)
    end=('@end',);add(end,None,'end','END','',0,y);link(last,end)
    return nodes,links

class NodeItem(QGraphicsRectItem):
    def __init__(self,spec,owner):
        super().__init__(0,0,W,H);self.spec=spec;self.owner=owner
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        if spec.selection is not None:self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setAcceptHoverEvents(True);self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(spec.title+' — '+spec.subtitle)
        self.setZValue(2);self.setPos(spec.x,spec.y)
    def paint(self,p,option,widget=None):
        color=QColor(COLORS[self.spec.kind]);rect=self.rect()
        p.setPen(QPen(QColor('#f1a85d') if self.isSelected() else QColor('#424650'),2 if self.isSelected() else 1))
        p.setBrush(QColor('#20232a'));p.drawRoundedRect(rect,8,8)
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(color);p.drawRoundedRect(QRectF(0,5,4,H-10),2,2)
        f=QFont('Inter',10);f.setBold(True);p.setFont(f);p.setPen(color)
        p.drawText(QRectF(14,8,W-28,22),Qt.AlignmentFlag.AlignVCenter,self.spec.title)
        f.setBold(False);f.setPointSize(9);p.setFont(f);p.setPen(QColor('#e2e5eb'))
        p.drawText(QRectF(14,32,W-28,22),Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(self.spec.subtitle,Qt.TextElideMode.ElideRight,W-28))
    def itemChange(self,change,value):
        result=super().itemChange(change,value)
        if change==QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and self.owner is not None:self.owner.update_edges(self.spec.key)
        return result
    def mouseDoubleClickEvent(self,event):
        if self.spec.selection is not None and self.spec.selection and isinstance(self.spec.selection[-1],int):
            self.owner.select_path(self.spec.selection);self.owner.pathSelected.emit(self.spec.selection);self.owner.configureRequested.emit();event.accept()
        else:super().mouseDoubleClickEvent(event)

class EdgeItem(QGraphicsPathItem):
    def __init__(self,link,source,target):
        super().__init__();self.link=link;self.source=source;self.target=target;self.setZValue(0)
        pen=QPen(QColor(COLORS[link.kind] if link.kind!='action' else '#7d8797'),2)
        if link.back:pen.setStyle(Qt.PenStyle.DashLine)
        self.setPen(pen);self.setToolTip('Repeat next iteration' if link.back else 'Execution direction');self.update_path()
    def update_path(self):
        a=self.source.sceneBoundingRect();b=self.target.sceneBoundingRect()
        if self.link.back:
            start=QPointF(a.right(),a.center().y());end=QPointF(b.right(),b.center().y());x=max(a.right(),b.right())+36
            path=QPainterPath(start);path.lineTo(x,start.y());path.lineTo(x,end.y());path.lineTo(end)
            dx,dy=-1,0
        else:
            start=QPointF(a.center().x(),a.bottom());end=QPointF(b.center().x(),b.top())
            dy=max(24,abs(end.y()-start.y())*.45)
            path=QPainterPath(start);path.cubicTo(start+QPointF(0,dy),end-QPointF(0,dy),end);dx,dy=0,1
        path.moveTo(end+QPointF(-dx*10-dy*5,-dy*10+dx*5));path.lineTo(end);path.lineTo(end+QPointF(-dx*10+dy*5,-dy*10-dx*5))
        self.setPath(path)

class WorkflowCanvas(QGraphicsView):
    pathSelected=Signal(object)
    configureRequested=Signal()
    zoomChanged=Signal(int)
    def __init__(self,parent=None):
        super().__init__(parent);self.graph=QGraphicsScene(self);self.setScene(self.graph)
        self.nodes={};self.edges=[];self.incident={};self._busy=False;self._pan=None;self._specs={};self._links=[]
        self.setBackgroundBrush(QColor('#111216'));self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMinimumWidth(320);self.graph.selectionChanged.connect(self.selection_changed)
    def drawBackground(self,p,rect):
        super().drawBackground(p,rect)
        spacing=24
        if self.transform().m11()<.35:return
        p.setPen(QPen(QColor('#252830'),0))
        left=math.floor(rect.left()/spacing)*spacing;top=math.floor(rect.top()/spacing)*spacing
        for x in range(left,int(rect.right())+1,spacing):p.drawLine(QPointF(x,rect.top()),QPointF(x,rect.bottom()))
        for y in range(top,int(rect.bottom())+1,spacing):p.drawLine(QPointF(rect.left(),y),QPointF(rect.right(),y))
    def rebuild(self,steps,describe):
        specs,links=layout(steps,describe)
        # Retain moved positions only when topology is unchanged. Path indexes are not persistent IDs.
        if specs==self._specs and links==self._links:return
        topology=lambda ns,ls:({k:(v.kind,v.selection) for k,v in ns.items()},ls)
        keep=topology(specs,links)==topology(self._specs,self._links)
        positions={k:QPointF(n.pos()) for k,n in self.nodes.items()} if keep else {}
        self._busy=True
        try:
            self.incident={};self.edges=[];self.nodes={};self.graph.clear()
            self._specs=specs;self._links=links
            for key,spec in specs.items():
                item=NodeItem(spec,self);self.graph.addItem(item);self.nodes[key]=item
                if key in positions:item.setPos(positions[key])
            for link in links:
                edge=EdgeItem(link,self.nodes[link.source],self.nodes[link.target]);self.graph.addItem(edge);self.edges.append(edge)
                for key in (link.source,link.target):self.incident.setdefault(key,[]).append(edge)
            self.update_bounds()
        finally:self._busy=False
        if not keep:self.fit_all()
    def update_bounds(self):
        self.graph.setSceneRect(self.graph.itemsBoundingRect().adjusted(-220,-180,220,180))
    def update_edges(self,key):
        for edge in self.incident.get(key,[]):edge.update_path()
    def select_path(self,path):
        self._busy=True
        try:
            self.graph.clearSelection()
            for n in self.nodes.values():
                if n.spec.selection is not None and n.spec.selection==path:n.setSelected(True);break
        finally:self._busy=False
    def selection_changed(self):
        if self._busy:return
        selected=self.graph.selectedItems()
        if selected and isinstance(selected[0],NodeItem):self.pathSelected.emit(selected[0].spec.selection)
    def auto_layout(self):
        for key,n in self.nodes.items():
            spec=self._specs[key];n.setPos(spec.x,spec.y)
        self.update_bounds();self.fit_all()
    def fit_all(self):
        if not self.nodes:return
        self.fitInView(self.graph.itemsBoundingRect().adjusted(-28,-28,28,28),Qt.AspectRatioMode.KeepAspectRatio)
        if self.transform().m11()>1.25:self.scale(1.25/self.transform().m11(),1.25/self.transform().m11())
        self.zoomChanged.emit(round(self.transform().m11()*100))
    def zoom(self,factor):
        current=self.transform().m11();target=max(.15,min(2.5,current*factor))
        self.scale(target/current,target/current);self.zoomChanged.emit(round(target*100))
    def wheelEvent(self,event):
        if event.angleDelta().y():self.zoom(1.15 if event.angleDelta().y()>0 else 1/1.15);event.accept()
        else:super().wheelEvent(event)
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.MiddleButton or (event.button()==Qt.MouseButton.LeftButton and not isinstance(self.itemAt(event.position().toPoint()),NodeItem)):
            self._pan=event.position();self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor);event.accept();return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self._pan is not None:
            delta=event.position()-self._pan;self._pan=event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-round(delta.x()));self.verticalScrollBar().setValue(self.verticalScrollBar().value()-round(delta.y()));event.accept();return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self._pan is not None:
            self._pan=None;self.viewport().unsetCursor();event.accept();return
        super().mouseReleaseEvent(event);self.update_bounds()
