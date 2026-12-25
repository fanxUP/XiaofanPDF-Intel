"""A non-modal coach mark. All coordinates are host-local Qt logical pixels."""
from PySide6.QtCore import Qt, QTimer, QRect, QRectF, QPoint, QPointF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
    QToolButton, QVBoxLayout, QWidget, QTextBrowser, QSizePolicy, QLineEdit,
    QAbstractSpinBox, QComboBox, QTextEdit, QPlainTextEdit)
from shiboken6 import isValid
import languages as lang

TIPS={
 'zh':'拖动气泡|收起提示|展开提示',
 'en':'Drag the tip|Collapse tip|Expand tip',
 'ja':'吹き出しを移動|ヒントを折りたたむ|ヒントを展開',
 'ko':'말풍선 이동|도움말 접기|도움말 펼치기',
 'de':'Hinweis verschieben|Hinweis einklappen|Hinweis ausklappen',
 'fr':'Déplacer la bulle|Réduire la bulle|Développer la bulle',
 'it':'Trascina il suggerimento|Comprimi suggerimento|Espandi suggerimento',
 'pt':'Arrastar dica|Recolher dica|Expandir dica',
 'es':'Mover el globo|Contraer sugerencia|Expandir sugerencia',
 'ru':'Перетащить подсказку|Свернуть подсказку|Развернуть подсказку',
    'zh_TW': '拖動氣泡|收起提示|展開提示',
    'ar': 'اسحب النصيحة|طي النصيحة|توسيع النصيحة',
}

def clamp(v,lo,hi):
    return max(lo,min(v,hi))

def area(rect):
    return max(0,rect.width())*max(0,rect.height())

def visible_rect(host,widget):
    if not isinstance(widget,QWidget) or not isValid(widget) or not host.isAncestorOf(widget) or not widget.isVisibleTo(host):
        return QRect()
    # Clip descendants in scrolled viewports, including multi-page editors.
    rect=widget.rect()
    while widget is not host:
        rect.translate(widget.pos())
        widget=widget.parentWidget()
        rect=rect.intersected(widget.rect())
    return rect

class Shade(QWidget):
    def __init__(self,host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.state=None

    def paintEvent(self,event):
        if not self.state:return
        target,extra,bubble,failed,compact=self.state
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cut=QPainterPath()
        cut.addRoundedRect(QRectF(target),7,7)
        mask=QPainterPath()
        mask.addRect(QRectF(self.rect()))
        if not extra.isEmpty():
            protect=QPainterPath()
            protect.addRoundedRect(QRectF(extra),6,6)
            mask=mask.subtracted(protect)
        p.fillPath(mask.subtracted(cut),QColor(22,31,59,28 if compact else 65))
        accent=QColor('#e88128' if failed else '#7163fa')
        p.setPen(QPen(accent,2))
        p.drawPath(cut)
        p.setPen(Qt.NoPen)
        for n in range(6,0,-1):
            p.setBrush(QColor(20,24,65,5+n))
            p.drawRoundedRect(QRectF(bubble.adjusted(-n,2-n,n,2+n)),10+n,10+n)
        # Draw the pointer only if its base lines up with the highlighted object.
        if not target.isEmpty():
            x=clamp(target.center().x(),bubble.left()+18,bubble.right()-18)
            y=clamp(target.center().y(),bubble.top()+14,bubble.bottom()-14)
            for base,vector in [(QPoint(x,bubble.top()),QPoint(0,-1)),
                                (QPoint(x,bubble.bottom()),QPoint(0,1)),
                                (QPoint(bubble.left(),y),QPoint(-1,0)),
                                (QPoint(bubble.right(),y),QPoint(1,0))]:
                if target.adjusted(-4,-4,4,4).contains(base+vector*13):
                    tangent=QPoint(vector.y(),vector.x())*8
                    p.setBrush(accent)
                    p.drawPolygon(QPolygonF([QPointF(base-tangent),QPointF(base+vector*10),QPointF(base+tangent)]))
                    break
        p.end()

class Bubble(QFrame):
    def setup(self,title,words):
        self.tips=TIPS[lang.code].split('|')
        self.drag=None
        self.pin=None
        self.folded=False
        self.signature=None
        self.ring=None
        self.shade=Shade(self.host)
        self.setObjectName('coach')
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("""
          QFrame#coach{background:white;border:1px solid #a59bff;border-radius:11px}
          #coach QLabel{background:transparent;color:#342d72;font-weight:600;font-size:13px}
          #coach QLabel#count{background:#efedff;color:#5744cd;padding:3px 7px;border-radius:6px}
          #coach QTextBrowser{background:white;border:none;color:#292f57;font-size:13px}
          #coach QToolButton{background:#f2f1ff;border:none;border-radius:6px;color:#493aba;font-size:17px}
          #coach QToolButton#next{background:#6523cb;color:white}
          #coach QToolButton:hover{background:#dfdcff}
          #coach QToolButton#next:hover{background:#493ac7}
          #coach QToolButton:disabled{color:#b7b5cc;background:#f6f6fa}
        """)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(12,9,12,9)
        layout.setSpacing(6)
        line=QHBoxLayout()
        line.setSpacing(5)
        layout.addLayout(line)
        self.counter=QLabel()
        self.counter.setObjectName('count')
        line.addWidget(self.counter)
        self.title=title.strip()
        self.name=QLabel()
        self.name.setMinimumWidth(0)
        self.name.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.name.setToolTip(self.title+' · '+self.tips[0])
        line.addWidget(self.name,1)
        self.counter.setCursor(Qt.OpenHandCursor)
        self.name.setCursor(Qt.OpenHandCursor)
        self.buttons=[]
        for glyph,tip,fn in zip(('‹','›','×','−'),[*words[1:],self.tips[1]],
                                 (lambda:self.move(-1),lambda:self.move(1),self.stop,self.fold)):
            b=QToolButton()
            b.setFixedSize(26,26)
            b.setText(glyph);b.setToolTip(tip);b.setAccessibleName(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(fn)
            self.buttons.append(b)
        if hasattr(self.lesson,'remember'):
            from onboarding import words
            skip=self.buttons[2]
            skip.setText(words()[4]);skip.setToolTip(words()[4]);skip.setAccessibleName(words()[4])
            skip.setStyleSheet('QToolButton{font-size:12px;padding:0 4px}')
            skip.setFixedWidth(skip.fontMetrics().horizontalAdvance(words()[4])+20)
        self.buttons[1].setObjectName('next')
        for j in (0,1,3,2):line.addWidget(self.buttons[j])
        self.body=QTextBrowser()
        self.body.setTextInteractionFlags(Qt.NoTextInteraction)
        self.body.setFocusPolicy(Qt.NoFocus)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.body.document().setDocumentMargin(2)
        layout.addWidget(self.body)
        self.track=QTimer(self)
        self.track.setInterval(85)
        self.track.timeout.connect(self.place)
        self.track.start()

    def fold(self):
        self.folded=not self.folded
        self.body.setHidden(self.folded)
        b=self.buttons[3]
        b.setText('+' if self.folded else '−')
        b.setToolTip(self.tips[2 if self.folded else 1]);b.setAccessibleName(b.toolTip())
        self.place()

    def mousePressEvent(self,e):
        if e.button()==Qt.LeftButton:
            self.drag=e.globalPosition().toPoint()-self.pos()
            e.accept()

    def mouseMoveEvent(self,e):
        if self.drag is not None:
            self.pin=e.globalPosition().toPoint()-self.drag
            self.place()

    def mouseReleaseEvent(self,e):
        self.drag=None

    def locate(self,i):
        host,k=self.host,self.key
        if i>=len(self.items):return None
        path=self.items[i][0]
        if path.startswith('@'):
            return next((b for b in host.findChildren(QWidget) if b.property('helpTool')==path[1:]),None)
        if k=='split' and i==1:return (host.n,host.groups,host.mb,host.extract)[host.mode.currentIndex()]
        if k=='lock':return host.password_fields[i]
        if k=='photos':return (*host.photo_fields[:2],host.ok)[i]
        if k=='print' and i==1 and not host.range.isHidden():return host.range
        if k=='stamp' and i==1 and host.mode.currentIndex()==1 and not host.file:return host.image
        if k=='grid' and i in (2,3):return host.gridtools.layout().itemAt(0 if i==2 else 2).widget()
        if k=='demo' and i==1 and host.inline is None:return host.r if self.progress.undone else host.u
        if k in ('original','scan') and i==2 and host.inline is not None:return host.done_edit
        if k in ('office','ocr') and (path=='scope' and host.scope.isHidden() or k=='ocr' and i==2):
            return host.ok if host.mode.isHidden() else host.mode
        if k=='settings' and i==4 and host.msg.text()==lang.ui_text('连接成功，模型已响应。点“保存并返回”即可使用。'):return host.savebtn
        if k=='offline':
            if not host.groups.offline.isVisibleTo(host):return host.groups.table
            return (host.groups.table,host.groups.offline.action,host.groups.offline)[i]
        if k=='folder' and i==1 and not host.groups.manage_btn.isVisibleTo(host):
            return host.groups.folder_btn
        if k in ('backup','restore'):return host.groups.backup
        if k=='vision' and i==0:return host.ai.badge
        if path:
            obj=host
            for token in path.split('.'):obj=getattr(obj,token,None)
            return obj
        if k=='print':return host.preview
        if k in ('numbers','crop'):return host.ok
        if k=='folder':return host.groups.table
        if k=='multi':return host.groups.table if host.tabs.currentIndex() else host.table
        if k=='memory':return host.memory_enabled
        if k in ('demo','merge','open','compress','unlock'):return host.save_button
        if k in ('text','picture','pen','review'):return host.markbar if host.markbar.isVisibleTo(host) else host.area
        return getattr(host,'area',None)

    def editing_rect(self):
        h=self.host
        ed=getattr(h,'inline',None)
        if ed is None:return QRect()
        if ed.projection:
            pos=ed.caret_position()
            if pos:
                n,x,y,height=pos
                page=h.canvas.papers.get(n)
                if page:
                    start=page.mapTo(h,QPoint(round(x*page.sx),round(y*page.sy)))
                    return QRect(start.x()-125,start.y()-5,250,round(height*page.sy)+10).intersected(h.rect())
        return visible_rect(h,ed)

    def place(self):
        if not isValid(self.host) or self.progress.closed:return
        h=self.host
        bounds=h.rect()
        if bounds.width()<100 or bounds.height()<60:return
        self.ring=self.locate(self.index)
        anchor=visible_rect(h,self.ring)
        upcoming=visible_rect(h,self.locate(self.index+1))
        editing=self.editing_rect()
        focus=QApplication.focusWidget()
        if editing.isEmpty() and isinstance(focus,(QLineEdit,QComboBox,QAbstractSpinBox,QPlainTextEdit,QTextEdit)):
            editing=visible_rect(h,focus)
        paper=visible_rect(h,getattr(h,'paper',None))
        if self.key=='intro' and self.course=='basic' and self.index==0 and h.list.count()>1:
            item=h.list.visualItemRect(h.list.item(1))
            thumb=item.translated(h.list.viewport().mapTo(h,QPoint())).intersected(anchor)
            if thumb.height()>35:anchor=thumb
        if self.ring is not None and self.ring is getattr(h,'area',None):
            if not editing.isEmpty() and anchor.intersects(editing):anchor=editing
            elif not paper.isEmpty():anchor=paper
        if area(upcoming)>area(bounds)//3:upcoming=QRect()
        if anchor.isEmpty() and hasattr(h,'area'):anchor=visible_rect(h,h.area)
        if not anchor.isEmpty():anchor=anchor.adjusted(-3,-3,3,3).intersected(bounds.adjusted(1,1,-1,-1))
        state=(bounds,self.index,anchor,upcoming,editing,paper,self.pin,self.folded,self.progress.failed,self.body.document().revision())
        if state==self.signature:return
        self.signature=state
        w=min(372 if not self.folded else 260,bounds.width()-16)
        # On a narrow page the left gutter is usually wide enough for the hint.
        if not paper.isEmpty() and anchor.intersects(paper):
            gutter=max(anchor.left(),h.width()-anchor.right())-25
            if gutter>=295:w=min(w,gutter)
        self.name.setText(self.name.fontMetrics().elidedText(self.title,Qt.ElideRight,max(10,w-204-max(0,self.buttons[2].width()-26))))
        doc=self.body.document()
        doc.setTextWidth(w-48)
        body=min(max(28,round(doc.size().height())+18),max(36,min(137,h.height()//3)))
        # In short dialogs make the text scroll before sacrificing the input.
        # An explicit drag overrides positioning until the next step.
        if self.pin is None and not anchor.isEmpty():
            side=max(anchor.left(),bounds.width()-anchor.right())-24
            above=anchor.top()-23
            below=bounds.height()-anchor.bottom()-24
            if side<w:body=min(body,max(26,max(above,below)-52))
        self.body.setFixedHeight(body)
        height=46 if self.folded else 52+body
        def fit(x,y):
            return QRect(clamp(x,8,h.width()-w-8),clamp(y,8,h.height()-height-8),w,height)
        if self.pin is not None:
            chosen=fit(self.pin.x(),self.pin.y())
        else:
            r=anchor
            x,y=r.center().x()-w//2,r.center().y()-height//2
            options=[fit(x,r.bottom()+16),fit(x,r.top()-height-15),
                     fit(r.right()+16,y),fit(r.left()-w-15,y)]
            near=options.copy()
            for left in (8,h.width()-w-8):
                for top in (8,h.height()-height-8):
                    options.append(fit(left,top))
            # Favor the margins over PDF text. Ignore controls outside this window.
            controls=[]
            if paper.isEmpty():
                for widget in h.findChildren(QLineEdit):
                    r0=visible_rect(h,widget)
                    if not r0.isEmpty():controls.append(r0)
            # Prefer clear space; keep the current edit and the next control accessible.
            def cost(b):
                # A slight overlap with the gutter is preferable to a distant corner.
                gap=max(r.left()-b.right(),b.left()-r.right(),r.top()-b.bottom(),b.top()-r.bottom(),0)
                return (int(b.intersects(r))*100000000+int(b.intersects(editing))*10000000+
                        area(b.intersected(editing))*150+area(b.intersected(r))*60+
                        area(b.intersected(upcoming))*10+area(b.intersected(paper.adjusted(28,8,-28,-8)))+
                        sum(area(b.intersected(f)) for f in controls)*2+gap*4+(0 if b in near else 22000))
            chosen=min(options,key=cost)
        self.setGeometry(chosen)
        self.shade.setGeometry(bounds)
        self.shade.state=(anchor,editing,chosen,self.progress.failed,self.folded)
        self.shade.show();self.shade.raise_();self.raise_()
        self.shade.update()

    def dismiss(self):
        self.track.stop()
        self.shade.hide()
        self.shade.deleteLater()
        self.hide()
        self.deleteLater()

