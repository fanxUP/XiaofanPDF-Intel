"""Continuous document canvas. Only visible sheets keep their rendered bitmaps."""
from bisect import bisect_right
from design import *
from engine import render
from scan_edit import targets

class Canvas(QWidget):
    def __init__(self,w,cls):
        super().__init__()
        self.w=w;self.cls=cls;self.pages=[];self.papers={};self.tops=[];self.busy=False
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet('Canvas{background:#e6e9f1}')
        self.scroll=w.area.verticalScrollBar()
        self.scroll.setSingleStep(48)
        self.scroll.valueChanged.connect(self.scrolled)
        self.scrollTimer=QTimer(self);self.scrollTimer.setSingleShot(True)
        self.scrollTimer.timeout.connect(self.draw)
        self.z=1
    def at(self,y):
        return max(0,min(len(self.pages)-1,bisect_right(self.tops,y)-1))
    def reset(self,pages,z=None,jump=None):
        w=self.w;self.busy=True
        try:
            old=self.scroll.value()
            ratio=0
            if self.tops and w.idx<len(self.tops):ratio=(old-self.tops[w.idx])/self.z
            self.pages=pages
            if z is not None:self.z=z
            self.sizes=[];self.tops=[];y=19;wid=0
            for pg in pages:
                a,b=pg.size();s=min(self.z,6000/max(a,b))
                width=max(1,round(a*s));height=max(1,round(b*s))
                self.sizes.append((width,height,width/a,height/b))
                self.tops.append(y);y+=height+20;wid=max(width,wid)
            self.setFixedSize(wid+36,y)
            self.scroll.setSingleStep(50)
            if jump is not None:self.scroll.setValue(self.tops[jump]-19)
            elif z is not None:self.scroll.setValue(round(self.tops[w.idx]+ratio*self.z))
            self.draw()
        finally:self.busy=False
    def scrolled(self,v):
        if self.busy or self.w.preserve_view or not self.pages or not self.w.pages:return
        w=self.w;idx=self.at(v+w.area.viewport().height()*.42)
        if not w.inline and idx!=w.idx and idx<len(w.pages):
            self.activate(idx)
        elif w.inline:
            w.num.setText(str(idx+1))
            w.list.blockSignals(True);w.list.setCurrentRow(idx);w.list.blockSignals(False)
        self.scrollTimer.start(12)
    def activate(self,i):
        w=self.w
        if w.idx==i and w.paper is self.papers.get(i):return
        if not (0<=i<len(w.pages)):return
        if w.paper:w.paper.select(-1);w.paper.targets=[];w.paper.hover=None
        w.idx=i;w.paper=self.ensure(i)
        w.num.setText(str(i+1))
        w.list.blockSignals(True);w.list.setCurrentRow(i);w.list.blockSignals(False)
        if w.mode=='grid':w.gridtools.refresh()
        if w.mode=='original':w.paper.targets=targets(w.page())
        w.scanner.schedule()
        w.paper.update()
    def ensure(self,i):
        w=self.w
        if i not in self.papers:
            paper=self.cls(w);paper.setParent(self);paper.index=i
            paper.setStyleSheet('background:white');paper.key=None
            self.papers[i]=paper
        paper=self.papers[i]
        a,b,sx,sy=self.sizes[i];paper.sx=sx;paper.sy=sy
        paper.setGeometry((self.width()-a)//2,self.tops[i],a,b)
        page=self.pages[i]
        if paper.key is not page or paper.resolution!=a:
            im=render(page,sx*max(1.25,self.devicePixelRatioF()))
            pix=QPixmap.fromImage(im.toqimage());pix.setDevicePixelRatio(im.width/a)
            paper.setPixmap(pix);paper.key=page;paper.resolution=a
        paper.show()
        return paper
    def draw(self):
        if not self.pages or not self.w.pages:return
        w=self.w
        top=self.scroll.value();h=w.area.viewport().height()
        first=self.at(max(0,top-80));last=self.at(top+h+80)
        needed=set(range(first,last+1))|{w.idx}
        for i in tuple(self.papers):
            if i not in needed:
                paper=self.papers.pop(i);paper.hide();paper.deleteLater()
        for i in sorted(needed):
            if i<len(self.pages):self.ensure(i)
        if w.idx in self.papers:
            w.paper=self.papers[w.idx]
            if w.idx>=len(self.pages) and w.inline:
                # A continuation being edited can disappear after deletion.
                # Keep the input widget alive, outside the remaining sheets.
                w.paper.move(w.paper.x(),self.height()+10)
    def clear(self):
        self.scrollTimer.stop();self.pages=[];self.tops=[]
        for p in self.papers.values():p.hide();p.deleteLater()
        self.papers.clear()

