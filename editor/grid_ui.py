from languages import ui_text
"""On-page table selection, structure commands and divider dragging."""
from design import *
from copy import deepcopy
from grid_edit import Region,compose,detect

class GridTools(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.regions=[];self.active=None
        self.drag=None;self.selection=None;self.page=None;self.anchor=None
        row=box(self,False,0,3)
        def menu(title,options):
            b=button('',title,lambda:None,'accent')
            m=QMenu(b)
            for text,op in options:m.addAction(text,lambda checked=False,key=op:self.command(key))
            b.setMenu(m);row.addWidget(b)
        menu(ui_text('行'),[(ui_text('在上方插入行'),'above'),(ui_text('在下方插入行'),'below'),(ui_text('删除选中行'),'delrow')])
        menu(ui_text('列'),[(ui_text('在左侧插入列'),'left'),(ui_text('在右侧插入列'),'right'),(ui_text('删除选中列'),'delcol')])
        row.addWidget(button('',ui_text('合并'),lambda:self.command('merge'),tip=ui_text('拖选相邻单元格后合并')))
        menu(ui_text('拆分'),[(ui_text('还原合并格'),'split'),(ui_text('拆为左右两列'),'splitx'),(ui_text('拆为上下两行'),'splity')])
        menu(ui_text('表头'),[(ui_text('跨页重复首行'),'head'),(ui_text('重复首行至选中行'),'heads'),(ui_text('取消重复'),'none')])
        row.addWidget(button('',ui_text('完成'),lambda:w.tool(''),'primary'))
        self.hide()
    def mode(self,on):
        w=self.w
        self.setVisible(on)
        self.drag=None;self.selection=None;self.active=None;self.anchor=None
        if on:self.refresh()
        else:self.regions=[];self.page=None
    def refresh(self):
        w=self.w
        self.page=w.page();self.active=None;self.selection=None;self.drag=None;self.regions=[]
        self.start=w.idx;self.count=1;self.prior=w.pages[w.idx:]
        state=getattr(self.page.src,'grid_state',None)
        if state:
            t,regions,prior,marks=state
            start=w.idx-self.page.index
            current=w.pages[start:start+len(regions)]
            if not any(hasattr(c,'content') for c in t.tiles) and start>=0 and len(current)==len(regions) and all(p.src is self.page.src and p.index==i and p.marks==marks[i] and not p.rot for i,p in enumerate(current)):
                region=regions[self.page.index]
                if region:
                    self.regions=[region];self.start=start;self.count=len(regions)
                    self.prior=list(prior)+w.pages[start+self.count:]
        self.bound=self.regions[0] if self.regions else None
        if not self.regions or getattr(self.page.src,'has_multiple_tables',False):
            try:
                from grid_link import maps,linked
                for t in maps(self.page):
                    if self.bound and self.bound.box.intersects(t.box):continue
                    self.regions.append(linked(w.pages,w.idx,t))
            except Exception as ex:
                w.hint.setText(ui_text('表格识别失败 · ')+str(ex)[:50]);return
        self.regions.extend([r.repeat for r in self.regions if r.repeat])
        w.hint.setText((ui_text('跨页联动   ·   ') if any(len(r.table.fragments)>1 or r.repeat or r.first for r in self.regions) else '')+ui_text('拖选单元格合并   ·   拖动格线调大小   ·   双击编辑文字') if self.regions else ui_text('未找到完整格线，请换到有边框的表格页。'))
        w.paper.update()
    def find(self,x,y,tol):
        for r in self.regions:
            a,b,u,v=r.box
            if a-tol<=x<=u+tol and b-tol<=y<=v+tol:return r
    def press(self,paper,e):
        if self.page is not self.w.page():self.refresh()
        x,y=paper.loc(e);tol=4/paper.sx
        r=self.find(x,y,tol)
        if not r:
            self.active=None;self.selection=None;paper.update();return
        edge=r.edge(x,y,tol)
        focus=r.cell(x,y)
        if not (e.modifiers() & Qt.ShiftModifier) or self.active is not r:self.anchor=focus
        if not self.bound or r.table is not self.bound.table:
            self.start=next((v.start for v in self.regions if v.table is r.table and hasattr(v,'start')),self.w.idx);self.prior=self.w.pages[self.start:]
        elif self.bound:
            state=self.page.src.grid_state
            self.start=self.w.idx-self.page.index
            self.prior=list(state[2])+self.w.pages[self.start+len(state[1]):]
        self.active=r;self.selection=r.table.expand(self.anchor,focus)
        self.drag=['resize',*edge,x,y,0] if edge else ['select']
        paper.update()
    def move(self,paper,e):
        if self.page is not self.w.page():return
        x,y=paper.loc(e)
        if self.drag:
            if self.drag[0]=='select':
                self.selection=self.active.table.expand(self.anchor,self.active.cell(x,y))
            else:
                _,axis,k,x0,y0,_=self.drag
                self.drag[-1]=(y-y0) if axis else (x-x0)
                size=self.active.table.sizes[axis][max(0,k-1)]
                self.w.hint.setText((ui_text('行高') if axis else ui_text('列宽'))+ui_text('  {0:.1f} pt   ·   松开鼠标应用').format(max(12, size + self.drag[-1])))
            paper.update();return
        r=self.find(x,y,4/paper.sx)
        edge=r.edge(x,y,4/paper.sx) if r else None
        paper.setCursor((Qt.SizeVerCursor if edge[0] else Qt.SizeHorCursor) if edge else Qt.CrossCursor if r else Qt.ArrowCursor)
    def release(self,paper,e):
        if not self.drag:return
        self.move(paper,e)
        action=self.drag;self.drag=None
        if action[0]=='select':self.w.guide_event('cells',self.selection)
        if action[0]=='resize' and abs(action[-1])>.6:self.command('resize',action)
        paper.update()
    def command(self,op,drag=None):
        w=self.w
        if not self.selection or self.page is not w.page():
            w.guide_event('griderror',ui_text('请先在页面上点选或拖选单元格。'))
            w.hint.setText(ui_text('请先在页面上点选或拖选单元格。'));return
        x,y,u,v=self.selection;t=deepcopy(self.active.table)
        try:
            if op in ('head','heads','none'):
                t.header={'head':1,'heads':v,'none':0}[op]
                if t.header>=len(t.sizes[1]):raise ValueError(ui_text('请在表头下方至少保留一行数据。'))
            elif op=='merge':t.merge(self.selection)
            elif op.startswith('split'):t.split(self.selection,{'splitx':0,'splity':1}.get(op))
            elif op=='resize':t.resize(drag[1],drag[2],drag[-1],self.page.size()[0]-1)
            elif op=='delrow':t.remove(1,y,v)
            elif op=='delcol':t.remove(0,x,u)
            elif op in ('above','below'):
                y=y if op=='above' else v;t.insert(1,y)
            elif op in ('left','right'):
                x=x if op=='left' else u;t.insert(0,x)
            else:return
            t.check()
            x=min(x,len(t.sizes[0])-1);y=min(y,len(t.sizes[1])-1)
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:pages,used=compose(self.prior,t)
            finally:QApplication.restoreOverrideCursor()
            pages[0].src.has_multiple_tables=len({id(r.table) for r in self.regions})>1
            state=pages[0].src.grid_state
            at=next(i for i,r in enumerate(state[1]) if r and r.first<=y<r.last)
            # Return any pages no longer consumed by the new layout.
            tail=self.prior[used:]
            new=w.pages[:self.start]+pages+list(tail)
            old=w.area.verticalScrollBar().value();left=w.area.horizontalScrollBar().value()
            keep=self.start+at==w.idx
            w.preserve_view=keep
            try:
                w.record(new,self.start+at)
                if keep:w.area.verticalScrollBar().setValue(old)
                w.area.horizontalScrollBar().setValue(left)
            finally:w.preserve_view=False
            w.tool('grid')
            self.active=state[1][at];self.anchor=(x,y);self.selection=t.expand(self.anchor,self.anchor)
            w.guide_event('gridop',op)
            w.paper.update()
            w.hint.setText(ui_text('{0} 行 × {1} 列   ·   共 {2} 页   ·   Ctrl + Z 撤销').format(len(t.sizes[1]),len(t.sizes[0]),len(new)))
        except Exception as ex:
            w.guide_event('griderror',str(ex))
            w.hint.setText(ui_text('暂未应用 · ')+str(ex)[:55])
    def paint(self,paper):
        painter=QPainter(paper)
        sx,sy=paper.sx,paper.sy
        def rect(r):return QRectF(r.x0*sx,r.y0*sy,r.width*sx,r.height*sy)
        for region in self.regions:
            painter.setPen(QPen(QColor(93,80,220,140),1))
            for cell in region.table.tiles:
                if region.first<=cell.y<region.last:painter.drawRect(rect(region.rect(cell.bounds())))
        if self.active and self.selection:
            r=self.active;sel=r.rect(self.selection)
            painter.setPen(QPen(QColor('#6054ee'),2));painter.setBrush(QColor(88,76,245,40))
            painter.drawRect(rect(sel))
            if self.drag and self.drag[0]=='resize':
                _,axis,k,_,_,delta=self.drag
                painter.setPen(QPen(QColor('#4338ca'),2,Qt.DashLine))
                if axis:
                    y=(r.ys[k-r.first]+delta)*sy
                    painter.drawLine(QLineF(r.box.x0*sx,y,r.box.x1*sx,y))
                else:
                    x=(r.xs[k]+delta)*sx
                    painter.drawLine(QLineF(x,r.box.y0*sy,x,r.box.y1*sy))
        painter.end()

