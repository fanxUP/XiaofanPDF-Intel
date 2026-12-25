from languages import ui_text
"""Local vector markup. Coordinates are stored relative to the mark, in PDF points."""
import math
from dataclasses import replace
from engine import Mark, font
from design import *

TOOLS={}
def refresh_language():
    TOOLS.update({'highlight':ui_text('高亮'),'underline':ui_text('下划线'),'ink':ui_text('画笔'),'arrow':ui_text('箭头'),'rect':ui_text('矩形'),'oval':ui_text('椭圆'),'note':ui_text('便签')})
refresh_language()
COLORS=['#FFD339','#E34858','#3074DB','#129967','#7454D7','#202944']
def geometry(kind,points,size,color):
    points=points if kind=='ink' else [points[0],points[-1]]
    if kind=='underline':points[-1]=(points[-1][0],points[0][1])
    xs,ys=zip(*points)
    pad=size*.5+1 if kind!='highlight' else 0
    if kind=='arrow':pad=size*2+3
    x=min(xs)-pad;y=min(ys)-pad
    w=max(xs)-x+pad;h=max(ys)-y+pad
    if kind=='highlight' and h<6:y-=6-h*.5;h=12
    return Mark(kind,tuple((a-x,b-y) for a,b in points),x,y,w,h,size,color)

def head(x,y,a,b,s):
    angle=math.atan2(b-y,a-x);r=min(math.hypot(a-x,b-y)*.6,6+2*s)
    return [(a-r*math.cos(angle+t),b-r*math.sin(angle+t)) for t in (-.49,.49)]

def draw(c,m):
    c.setStrokeColor(m.color);c.setFillColor(m.color)
    c.setLineWidth(m.size);c.setLineJoin(1);c.setLineCap(1)
    if m.kind=='highlight':
        c.setFillAlpha(.4);c.setBlendMode('Multiply');c.rect(0,0,m.w,m.h,stroke=0,fill=1)
    elif m.kind=='note':
        c.setFillColor('#FFF5CA');c.setLineWidth(.65)
        c.roundRect(0,0,m.w,m.h,4,stroke=1,fill=1)
        c.setFillColor(m.color);c.rect(0,0,3,m.h,stroke=0,fill=1)
        c.setFillColor('#31303A');c.setFont(font(),m.size)
        for i,line in enumerate(m.value.split('\n')):c.drawString(9,m.h-6-m.size-i*1.35*m.size,line)
    else:
        pts=[(x,m.h-y) for x,y in m.value]
        x,y=pts[0];a,b=pts[-1]
        if m.kind in ('rect','oval'):
            if m.kind=='rect':c.rect(min(x,a),min(y,b),abs(x-a),abs(y-b))
            else:c.ellipse(min(x,a),min(y,b),max(x,a),max(y,b))
        else:
            path=c.beginPath();path.moveTo(x,y)
            for u,v in pts[1:]:path.lineTo(u,v)
            c.drawPath(path)
            if m.kind=='arrow':
                for u,v in head(x,y,a,b,m.size):c.line(a,b,u,v)

def note(w,color,old=None):
    from reportlab.pdfbase import pdfmetrics
    s,ok=QInputDialog.getMultiLineText(w,ui_text('文字便签'),ui_text('输入备注，可回车换行'),old.value if old else '')
    if not ok or not s.strip():return
    size=old.size if old else 12
    width=max(1,min(w.page().size()[0]-20,228));lines=[]
    for line in s.strip().split('\n'):
        row='';used=0
        for ch in line:
            add=pdfmetrics.stringWidth(ch,font(),size)
            if used+add>width:lines.append(row);row='';used=0
            row+=ch;used+=add
        lines.append(row)
    width=max(pdfmetrics.stringWidth(row,font(),size) for row in lines)+19
    height=len(lines)*size*1.35+10
    m=Mark('note','\n'.join(lines),0,0,width,height,size,color,old.angle if old else 0)
    if any(a>b for a,b in zip(m.box(),w.page().size())):
        QMessageBox.information(w,ui_text('便签过大'),ui_text('请缩短文字后再添加。'));return
    return m

def modify(w,m):
    if m.kind=='note':return note(w,m.color,m)
    d=QDialog(w);d.setProperty('helpTopic',5);d.setWindowTitle(ui_text('修改')+TOOLS[m.kind])
    layout=box(d,True,18,12)
    color=color_button(m.color);layout.addWidget(color)
    size=QSpinBox();size.setRange(1,12);size.setValue(m.size);size.setPrefix(ui_text('线宽   '));size.setSuffix(' pt')
    if m.kind!='highlight':layout.addWidget(size)
    layout.addWidget(button('',ui_text('确定'),d.accept,'primary'))
    if d.exec():return replace(m,color=color.value,size=size.value())

def color_button(initial):
    b=QPushButton(ui_text('颜色'));b.setMinimumWidth(58)
    def choose(value):
        b.value=value
        b.setStyleSheet('QPushButton{border:1px solid #dce0ec;border-bottom:4px solid '+value+';border-radius:6px;padding:4px 8px;}')
    def pick():
        c=QColorDialog.getColor(QColor(b.value),b,ui_text('批注颜色'))
        if c.isValid():choose(c.name())
    b.clicked.connect(pick);b.choose=choose;choose(initial)
    return b

class Review(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.path=[];self.kind='highlight';self.owner=None
        row=box(self,False,0,2);self.buttons={}
        for k,text in TOOLS.items():
            b=button('',text,lambda k=k:self.choose(k))
            b.setCheckable(True);row.addWidget(b);self.buttons[k]=b
        self.color=color_button(COLORS[0]);row.addWidget(self.color)
        self.size=QSpinBox();self.size.setRange(1,12);self.size.setSuffix(' pt');self.size.setValue(2)
        self.size.setToolTip(ui_text('线宽'));row.addWidget(self.size)
        row.addWidget(button('',ui_text('完成'),lambda:w.tool(''),'primary'))
        self.hide()
    def mode(self,on):
        self.path=[];self.owner=None;self.setVisible(on)
        if on:
            self.choose(self.kind)
    def choose(self,k):
        self.path=[];self.owner=None
        if self.kind!=k:self.color.choose(COLORS[0 if k in ('highlight','note') else 2 if k=='ink' else 1])
        self.kind=k
        for name,b in self.buttons.items():b.setChecked(name==k)
        self.size.setVisible(k not in ('highlight','note'))
        self.w.hint.setText(TOOLS[k]+'   ·   '+(ui_text('点击页面添加便签') if k=='note' else ui_text('在页面上按住鼠标拖动'))+ui_text('   ·   Ctrl + Z 撤销   ·   Esc 退出'))
    def commit(self,m):
        w=self.w;pg=w.page()
        w.commit([replace(pg,marks=pg.marks+(m,))]);w.tool('review');w.guide_event('review')
    def press(self,p,e):
        x,y=p.loc(e)
        if self.kind=='note':
            m=note(self.w,self.color.value)
            if m:self.commit(self.w.clamp(m,x,y))
            return
        self.owner=p;self.path=[(x,y),(x,y)]
    def move(self,p,e):
        if self.owner is not p or not self.path:return
        x,y=p.loc(e);a,b=self.w.page().size()
        point=(min(a,max(0,x)),min(b,max(0,y)))
        if self.kind=='ink':
            if math.dist(point,self.path[-1])>.45:self.path.append(point)
        else:self.path[-1]=point
        p.update()
    def release(self,p,e):
        if self.owner is not p or not self.path:return
        self.move(p,e)
        m=geometry(self.kind,self.path,self.size.value(),self.color.value)
        self.path=[];self.owner=None;p.update()
        if math.dist(m.value[0],m.value[-1])<2 and len(m.value)<4:return
        if self.kind in ('rect','oval') and min(m.w,m.h)<self.size.value()+3:return
        self.commit(m)
    def paint(self,p):
        if self.owner is not p or len(self.path)<2:return
        qp=QPainter(p);qp.setRenderHint(QPainter.Antialiasing);qp.scale(p.sx,p.sy)
        color=QColor(self.color.value);size=self.size.value()
        qp.setPen(QPen(color,size,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x,y=self.path[0];u,v=self.path[-1]
        rect=QRectF(QPointF(x,y),QPointF(u,v)).normalized()
        if self.kind=='highlight':
            m=geometry(self.kind,self.path,size,self.color.value);color.setAlpha(105)
            qp.fillRect(QRectF(m.x,m.y,m.w,m.h),color)
        elif self.kind=='rect':qp.drawRect(rect)
        elif self.kind=='oval':qp.drawEllipse(rect)
        elif self.kind=='ink':qp.drawPolyline(QPolygonF([QPointF(*xy) for xy in self.path]))
        else:
            qp.drawLine(QLineF(x,y,u,y if self.kind=='underline' else v))
            if self.kind=='arrow':
                for a,b in head(x,y,u,v,size):qp.drawLine(QLineF(u,v,a,b))
        qp.end()

