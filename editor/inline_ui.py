from languages import ui_text
from design import *
from fontbar import change,Format,POINTS,ORIGINAL,OVERRIDE,overrides,qface
from itertools import groupby
from copy import copy
from dataclasses import replace
from flow import Paragraph
from paginate import Layout
from engine import render
from original import runs
from scan_edit import ScanLine,targets

def hit(targets,x,y):
    candidates=[]
    for r in targets:
        l,t,a,b=r.box
        if l-2<=x<=a+2 and t-2<=y<=b+2:
            candidates.append((max(l-x,x-a,0)+max(t-y,y-b,0),(a-l)*(b-t),r))
    if candidates:return min(candidates,key=lambda z:z[:2])[2]
    for r in targets:
        if getattr(r,'cell',None):
            l,t,a,b=r.cell
            if l<=x<=a and t<=y<=b:return r
    return None

def pixmap(page,paper):
    im=render(page,paper.sx*max(1.45,paper.devicePixelRatioF()))
    pix=QPixmap.fromImage(im.toqimage())
    pix.setDevicePixelRatio(im.width/paper.width())
    return pix

def face(name):
    for token,family in [('yahei','Microsoft YaHei'),('simsun','SimSun'),('simhei','SimHei'),('fangsong','FangSong'),('kaiti','KaiTi'),('times','Times New Roman'),('courier','Courier New'),('lucidaconsole','Lucida Console'),('consolas','Consolas'),('opensans','Open Sans'),('helvetica','Arial')]:
        if token in name.lower():return family
    return name.split('-')[0]

class Inline(QTextEdit):
    def __init__(self,win,par,x,y):
        super().__init__(win.paper)
        self.projection={};self.cached_fonts=();self.initial_fonts=()
        self.w=win;self.layout_engine=par if isinstance(par,ScanLine) else Layout(win.pages,win.idx,par);self.values=[par.page];self.replace_count=1;self.par=par;self.paper=win.paper
        self.check=QTimer(self);self.check.setSingleShot(True);self.check.timeout.connect(self.validate)
        self.basepage=win.canvas.pages[win.idx];self.value=par.page;self.error='';self.cached=par.text
        self.resume=None;self.initial=par.text
        self.base_pt=self.cached_pt=self.initial_pt=par.pt;self.base_step=par.step
        self.setAcceptRichText(False);self.setAcceptDrops(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setTabChangesFocus(False)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        if isinstance(par,ScanLine) and not par.flowing:self.setLineWrapMode(QTextEdit.NoWrap)
        self.setStyleSheet('QTextEdit{background:transparent;border:1px solid #7265f1;border-radius:3px;padding:0px;selection-background-color:#b7c7ff;selection-color:#202849}')
        self.viewport().setAutoFillBackground(False)
        self.document().setDocumentMargin(0)
        z=self.paper.sx
        self.setFixedWidth(min(self.paper.width(),max(34,round((par.right-par.left)*z)+4)))
        self.move(max(0,round(par.left*z)-1),max(0,round((par.top-.12*par.pt)*z)-1))
        self.setPlainText(par.text)
        cursor=QTextCursor(self.document())
        fmt=QTextBlockFormat()
        fmt.setLineHeight(par.step*z,QTextBlockFormat.FixedHeight.value)
        fmt.setTextIndent(par.indent*z)
        cursor.setBlockFormat(fmt)
        for r in par.parts:
            index=par.positions[r.start]
            cursor.setPosition(index)
            cursor.setPosition(index+len(r.text),QTextCursor.KeepAnchor)
            cf=QTextCharFormat()
            f=QFont(face(r.name));f.setPixelSize(max(5,round(r.pt*z)))
            f.setBold('bold' in r.name.lower() or getattr(r,'state',{}).get('Tr')==2);f.setItalic('italic' in r.name.lower() or r.matrix[2]>.1)
            cf.setProperty(ORIGINAL,r.name);cf.setFont(f);cf.setForeground(QColor(*r.color))
            if getattr(r,'live',False):
                from fontbar import catalog
                import re
                lookup={'kaiti':'楷体','fangsong':'仿宋','simsun':'宋体','simhei':'黑体','microsoftyahei':'微软雅黑','arialmt':'Arial','timesnewromanpsmt':'Times New Roman'}
                name=lookup.get(re.sub(r'-\d+$','',r.name.lower()),'')
                change(cf,Format(name if name in catalog() else '',r.pt,tuple(r.color[:3]),getattr(r,'heavy',None)),z)
            cursor.setCharFormat(cf)
            if not r.text:self.setCurrentCharFormat(cf)
        if any(getattr(r,'live',False) for r in par.parts):
            self.cached_fonts=self.initial_fonts=overrides(self)
            self.cached_pt=self.initial_pt=self.point_size()
        self.document().clearUndoRedoStacks()
        self.setCursorWidth(2)
        self.adjust()
        self.show()
        self.adjust()
        QTimer.singleShot(0,self,self.adjust)
        self.setFocus()
        self.setTextCursor(self.cursorForPosition(self.viewport().mapFrom(self.paper,QPoint(round(x*z),round(y*self.paper.sy)))))
        if hasattr(par,'fragment_offset'):
            current=self.textCursor()
            current.setPosition(min(len(par.text),par.fragment_offset+current.position()))
            self.setTextCursor(current)
            self.cached=None
            self.validate()
            visible=self.projection.get(win.idx)
            if visible:
                lo,hi,xs,_,_=min(visible,key=lambda row:abs(row[3]+row[4]*.5-y))
                current.setPosition(min(hi,lo+min(range(len(xs)),key=lambda j:abs(xs[j]-x))))
                self.setTextCursor(current)
        self.textChanged.connect(self.adjust)
        self.cursorPositionChanged.connect(self.follow)
        self.cursorPositionChanged.connect(win.fontbar.sync)
        self.currentCharFormatChanged.connect(win.fontbar.sync)
        self.undoAvailable.connect(lambda _:win.buttons())
        self.redoAvailable.connect(lambda _:win.buttons())
        self.w.hint.setText(self.info())
        self.follow()
        QApplication.instance().installEventFilter(self)
    def info(self):
        if hasattr(self.par,'cell'):return ui_text('单元格   ·   自动换行与跨页联动   ·   Ctrl + Enter 确认')
        if getattr(self.par,'flowing',False):return ui_text('扫描段落   ·   {0:g} pt   ·   自动换行与分页   ·   Esc 取消').format(self.par.pt)
        if isinstance(self.par,ScanLine):
            flag=ui_text('识别置信度较低，请核对') if self.par.primary.confidence<.85 else ui_text('按行原位修改')
            return ui_text('本地 OCR   ·   {0}   ·   {1:.1f} pt   ·   Enter 确认   ·   Esc 取消').format(flag,self.par.pt)
        return ui_text('{0}   {1:.1f} pt    ·    输入自动排版    ·    Ctrl + Z 撤销    ·    Esc 取消').format(self.par.primary.name[:23],self.par.pt)
    def set_projection(self):
        # Use the real PDF glyph advances to draw the caret across physical page boundaries.
        self.projection={}
        plan=self.layout_engine.plan
        if plan and (getattr(self.par,'flowing',False) or self.layout_engine.first or sum(any(b.fresh for b,y in entries) for entries in plan)>1):
            par=self.par;line=0
            for n,entries in enumerate(plan):
                for b,y in entries:
                    if not b.fresh:continue
                    lo,hi,indent=par.line_ranges[line];line+=1
                    xs=[par.left+indent]
                    for v in par.current_widths[lo:hi]:xs.append(xs[-1]+v)
                    self.projection.setdefault(self.w.idx-getattr(par,"grid_offset",0)+n,[]).append((lo,hi,xs,y,b.height))
        if self.projection:
            self.setMask(QRegion(-4,-4,1,1))
        else:self.clearMask()
    def caret_position(self):
        pos=self.textCursor().position();found=None
        for n,lines in self.projection.items():
            for lo,hi,xs,y,h in lines:
                if lo<=pos:found=n,xs[min(hi,pos)-lo],y,h
        return found
    def paint_on(self,paper):
        if paper.index not in self.projection:return
        c=self.textCursor();start,end=c.selectionStart(),c.selectionEnd()
        sx=paper.sx;sy=paper.sy
        painter=QPainter(paper)
        for lo,hi,xs,y,h in self.projection[paper.index]:
            x=xs[0]
            if min(hi,end)>max(lo,start):
                a=xs[max(lo,start)-lo];b=xs[min(hi,end)-lo]
                painter.fillRect(QRectF(a*sx,(y-1)*sy,(b-a)*sx,(h+2)*sy),QColor(80,99,220,75))
        pos=self.caret_position()
        if pos and pos[0]==paper.index:
            _,x,y,h=pos
            painter.fillRect(QRectF(x*sx,(y-1)*sy,2,(h+2)*sy),QColor('#5547ed'))
        painter.end()
    def project_click(self,obj,e):
        lines=self.projection.get(getattr(obj,'index',None))
        if not lines or not hasattr(obj,'sx'):return False
        x=e.position().x()/obj.sx;y=e.position().y()/obj.sy
        if hasattr(self.par,"cell") and not self.par.left-4<=x<=self.par.right+4:return False
        if y<lines[0][3]-4 or y>lines[-1][3]+lines[-1][4]+4:return False
        lo,hi,xs,_,_=min(lines,key=lambda row:abs(row[3]+row[4]*.5-y))
        offset=lo+min(range(len(xs)),key=lambda j:abs(xs[j]-x))
        c=self.textCursor()
        keep=e.modifiers() & Qt.ShiftModifier or e.type()==QEvent.MouseMove
        c.setPosition(min(offset,len(self.content())),QTextCursor.KeepAnchor if keep else QTextCursor.MoveAnchor)
        self.setTextCursor(c);self.setFocus();self.follow();return True
    def inputMethodQuery(self,query):
        if query==Qt.ImCursorRectangle and getattr(self,'projection',None):
            pos=self.caret_position()
            if pos and pos[0] in self.w.canvas.papers:
                n,x,y,h=pos;p=self.w.canvas.papers[n]
                pt=self.mapFromGlobal(p.mapToGlobal(QPoint(round(x*p.sx),round(y*p.sy))))
                return QRectF(pt.x(),pt.y(),2,h*p.sy)
        return super().inputMethodQuery(query)


    def follow(self):
        if self.w.inline is not self:return
        if self.projection:
            for p in self.w.canvas.papers.values():p.update()
            pos=self.caret_position()
            if pos:
                n,x,y,h=pos
                if n<len(self.w.canvas.tops):
                    self.w.area.ensureVisible(self.paper.x()+round(x*self.paper.sx),self.w.canvas.tops[n]+round(y*self.paper.sy),32,54)
            return
        rect=self.cursorRect()
        self.w.area.ensureVisible(self.paper.x()+self.x()+rect.x(),self.paper.y()+self.y()+rect.y(),35,35)
    def adjust(self):
        height=int(self.document().size().height()+4)
        self.setFixedHeight(max(16,min(self.paper.height()-self.y(),height)))
        if height>self.height()+2:self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        else:self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if self.isVisible():self.follow()
        if not self.check.isActive():self.check.start(115)
    def content(self):
        return self.toPlainText().replace('\t','    ').replace('\u2028','\n')
    def point_size(self):
        fmt=overrides(self)
        return max((f.pt if f and f.pt else self.base_pt for f in fmt),default=self.base_pt)
    def validate(self):
        self.check.stop()
        text=self.content()
        fonts=overrides(self)
        pt=self.point_size()
        if pt==self.cached_pt and text==self.cached and fonts==self.cached_fonts and not (self.resume is not None and self.value is self.par.page):return
        self.cached=text;self.cached_fonts=fonts;self.par.fonts=fonts
        self.cached_pt=self.par.pt=pt;self.par.step=self.base_step*pt/self.base_pt
        self.par.resize_ratio=pt/self.base_pt
        self.w.fontbar.sync()
        try:
            self.values,self.replace_count=self.layout_engine.build(text)
            if self.resume is not None:
                self.values=self.values+list(self.resume[self.replace_count:])
                self.replace_count=self.resume_count
                active=self.w.pages[self.w.idx:self.w.idx+self.resume_count]
                def decorated(pg,n):
                    current=active[min(n,len(active)-1)]
                    return replace(pg,stamp=current.stamp,folio=current.folio)
                self.values=[decorated(pg,n) for n,pg in enumerate(self.values)]
                if self.layout_engine.blank:self.layout_engine.blank=decorated(self.layout_engine.blank,0)
            self.value=self.values[0]
            blank=self.layout_engine.blank
            if getattr(self.par,'flowing',False) and not text:blank=None
            self.set_projection()
            i=self.w.idx-getattr(self.par,"grid_offset",0)
            pages=self.w.pages[:i]+self.values+self.w.pages[i+self.replace_count:]
            from pdfops import renumber
            self.w.preview(renumber(pages),None if self.projection or (getattr(self.par,'flowing',False) and not text) else (blank or self.basepage))
            self.follow()
            self.error=''
            delta=len(self.values)-self.replace_count
            msg=ui_text('排版后共 {0} 页   ·   实时排版   ·   Ctrl + Z 撤销').format(len(self.w.pages) + delta)
            scale=getattr(self.layout_engine,'compact',None)
            self.w.hint.setText((ui_text('已调整为 {0:g} pt').format(round(pt*scale,2))+' · '+ui_text('收起')) if scale else msg if blank else self.info())
        except Exception as ex:
            self.projection={};self.clearMask()
            self.error=str(ex)[:56]
            self.w.hint.setText(ui_text('暂不能应用   ·   ')+self.error)
        if self.error:self.w.guide_event('problem',self.error)
        elif text!=self.initial or fonts!=self.initial_fonts or pt!=self.initial_pt:self.w.guide_event('edited')
        else:self.w.guide_event('editing')
        self.viewport().setAutoFillBackground(bool(self.error))
        if self.error:
            pal=self.viewport().palette();pal.setColor(QPalette.Base,QColor('#fff7f7'));pal.setColor(QPalette.Window,QColor('#fff7f7'))
            self.viewport().setPalette(pal)
        self.setStyleSheet(self.styleSheet().replace('#7265f1','#de4853') if self.error else self.styleSheet().replace('#de4853','#7265f1'))
    def eventFilter(self,obj,e):
        if e.type() in (QEvent.MouseButtonPress,QEvent.MouseMove) and isinstance(obj,QWidget):
            tour=getattr(self.w,'tour',None)
            if tour is not None and (obj is tour or tour.isAncestorOf(obj)):return False
        if self.w.inline is self and self.projection and (e.type()==QEvent.MouseButtonPress or (e.type()==QEvent.MouseMove and e.buttons() & Qt.LeftButton)):
            if self.project_click(obj,e):return True
        if self.w.inline is self and e.type()==QEvent.MouseButtonPress and isinstance(obj,QWidget) and (obj is self.w or self.w.isAncestorOf(obj)) and self.w.isVisible():
            if obj is self.w.inspect_scan.mini or self.w.inspect_scan.mini.isAncestorOf(obj) or obj is self.w.inspect_scan or self.w.inspect_scan.isAncestorOf(obj):return False
            if obj is self.w.home_button or obj is self.w.ai_btn or obj is self.w.ai or self.w.ai.isAncestorOf(obj):return False
            if obj is self or self.isAncestorOf(obj) or isinstance(obj,QScrollBar):return False
            if obj in (self.w.cancel_edit,self.w.done_edit,self.w.u,self.w.r) or self.w.fontbar.isAncestorOf(obj) or obj is self.w.fontbar:return False
            is_paper=obj is self.paper
            return not self.w.finish() or (is_paper and e.button()!=Qt.LeftButton)
        return False
    def keyPressEvent(self,e):
        if e.matches(QKeySequence.Bold):self.w.fontbar.bold.click();return
        if e.modifiers()==Qt.ControlModifier and e.key() in (Qt.Key_P,Qt.Key_S,Qt.Key_O):
            cmd={Qt.Key_P:self.w.print_pages,Qt.Key_S:self.w.saveas,Qt.Key_O:self.w.open}[e.key()]
            if self.w.finish():cmd()
            return
        if e.key()==Qt.Key_Escape:self.w.finish(True);return
        if e.key() in (Qt.Key_Return,Qt.Key_Enter) and ((isinstance(self.par,ScanLine) and not self.par.flowing) or e.modifiers() & Qt.ControlModifier):self.w.finish();return
        if e.key()==Qt.Key_Tab:self.insertPlainText('    ');return
        super().keyPressEvent(e)
    def wheelEvent(self,e):
        if not self.projection and self.verticalScrollBar().maximum()>1:super().wheelEvent(e)
        else:e.ignore()

def begin(w,x,y):
    if w.inline is not None:return
    candidates=w.paper.targets or targets(w.page())
    r=hit(candidates,x,y)
    if not r:
        if not w.scanner.schedule((x,y)) and w.mode=='original':
            w.guide_event('miss')
            w.hint.setText(ui_text('请点击框内文字，未框选的区域未识别到文字。'))
        return
    page=w.page()
    resume=getattr(page.src,'continuation',None)
    if resume:
        prior,original,content,areas,spans=resume
        start=w.idx-page.index
        count=len(page.src.doc)
        if (page.index in areas and areas[page.index][0]-2<=y<=areas[page.index][1]+2 and
            original.left-2<=x<=original.right+2 and start>=0 and start+count<=len(w.pages) and
            all(q.src is page.src and q.index==i and not q.rot and q.marks==page.src.initial_marks[i] for i,q in enumerate(w.pages[start:start+count]))):
            a,b,line=areas[page.index]
            if hasattr(original,'cell'):
                entries=original.plan[page.index]
                line=min(entries,key=lambda pair:abs(pair[1]+pair[0].height*.5-y))[0].index
            else:line=min(len(spans)-1,line+max(0,round((y-a-original.pt*.4)/original.step)))
            lo,hi,_=spans[line]
            pos=lo+round((hi-lo)*min(1,max(0,(x-original.left)/(original.right-original.left))))
            if w.idx!=start:w.go(start)
            par=copy(original);par.fonts=()
        else:resume=None
    if not resume:
        if getattr(r,'scan',False):
            try:
                from scan_flow import create
                par=create(w.pages,w.idx,r)
            except Exception as ex:
                w.hint.setText(ui_text('无法还原本行背景   ·   ')+str(ex)[:40]);return
        else:par=Paragraph(w.page(),r,[a for a in candidates if not getattr(a,'scan',False)])
    blank=replace(par.write('',clear=True),stamp=w.page().stamp,folio=w.page().folio)
    if not par.simple and par.pt*w.paper.sx<12:
        w.zoom=min(3.0,max(12.5/par.pt,(w.area.viewport().width()-46)/w.page().size()[0]))
        w.showpage()
        w.area.ensureVisible(w.paper.x()+round(x*w.paper.sx),w.paper.y()+round(y*w.paper.sy),65,100)
    w.fit_timer.stop()
    w.canvas.pages=w.canvas.pages.copy()
    w.canvas.pages[w.idx]=blank
    w.canvas.ensure(w.idx)
    w.inline=Inline(w,par,x,y)
    w.guide_event("editing")
    if resume:
        ed=w.inline
        ed.resume=prior;ed.resume_count=count
        ed.layout_engine=par if isinstance(par,ScanLine) else Layout(prior,0,par)
        ed.selectAll();ed.insertPlainText(content)
        offset=0
        for name,group in groupby(page.src.font_choices):
            end=offset+len(list(group))
            if name:
                c=ed.textCursor();c.setPosition(offset);c.setPosition(end,QTextCursor.KeepAnchor)
                fmt=change(QTextCharFormat(),name,ed.paper.sx)
                c.mergeCharFormat(fmt)
            offset=end
        ed.document().clearUndoRedoStacks()
        ed.initial=content;ed.initial_fonts=overrides(ed)
        cursor=ed.textCursor();cursor.setPosition(min(pos,len(content)));ed.setTextCursor(cursor)
        ed.validate()
    w.editing(True)
    w.paper.update()

def finish(w,cancel=False):
    edit=w.inline
    if not edit:return True
    if not cancel:
        QApplication.inputMethod().commit()
        edit.validate()
        if edit.error:
            w.hint.setText(ui_text('暂不能应用   ·   ')+edit.error)
            w.guide_event('problem',edit.error)
            edit.setFocus();return False
    edit.check.stop();QApplication.instance().removeEventFilter(edit)
    w.inline=None;w.editing(False)
    edit.hide();edit.deleteLater()
    w.paper.setFocus()
    if not cancel and (edit.content()!=edit.initial or edit.cached_fonts!=edit.initial_fonts or edit.cached_pt!=edit.initial_pt):
        stay=w.mode=='original'
        left=w.area.horizontalScrollBar().value()
        idx=w.idx-getattr(edit.par,"grid_offset",0)
        pos=w.area.verticalScrollBar().value()
        w.preserve_view=True
        try:
            caret=edit.caret_position() if edit.projection and hasattr(edit.par,'grid_binding') else None
            active=caret[0] if caret else idx+edit.layout_engine.first
            w.record(w.pages[:idx]+edit.values+w.pages[idx+edit.replace_count:],active)
            w.area.verticalScrollBar().setValue(pos)
        finally:w.preserve_view=False
        w.guide_event('committed')
        if stay:w.tool('original')
        w.area.horizontalScrollBar().setValue(left)
        w.hint.setText(ui_text('排版完成，共 {0} 页   ·   Ctrl + Z 撤销').format(len(w.pages)) if edit.layout_engine.plan else ui_text('已修改   ·   ')+(edit.par.last_info or ui_text('已更新页面'))+ui_text('   ·   Ctrl + Z 撤销'))
    else:
        w.guide_event('cancelled')
        w.thumbpages=w.pages;w.thumbnails(w.pages)
        w.showpage()
        w.num.setText(str(w.idx+1))
        w.list.blockSignals(True);w.list.setCurrentRow(w.idx);w.list.blockSignals(False)
        w.hint.setText(ui_text('点击文字直接编辑   ·   Ctrl + P 打印'))
    return True


