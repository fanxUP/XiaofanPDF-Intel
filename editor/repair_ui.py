"""Watermark removal dialog. Changes enter the existing document history as a single edit."""
import sys,json,tempfile,os,shutil
from repair_core import available

import threading
from pathlib import Path
from dataclasses import replace
from design import *
import toolbox as tb
import languages
from ui_polish import word,ask
from engine import export,Source,render

def tr(c,e):
    return languages.ui_text(c) if languages.code=='zh' or c in languages.catalog else e

def large_dialog(d):
    d.setWindowFlag(Qt.WindowMaximizeButtonHint,True)
    d.setSizeGripEnabled(True)
    screen=d.screen().availableGeometry()
    d.resize(int(screen.width()*.90),int(screen.height()*.86))

def preview_pix(pg,target=1500):
    im=render(pg,target/max(pg.size()))
    return QPixmap.fromImage(QImage(im.tobytes(),im.width,im.height,im.width*3,QImage.Format_RGB888).copy())

class Canvas(QWidget):
    changed=Signal()
    sampled=Signal(object)
    painted=Signal()
    zoomed=Signal(int)
    def __init__(self):
        super().__init__()
        self.setMinimumSize(300,320)
        self.setCursor(Qt.ArrowCursor)
        self.strokes=[]
        self.active=None
        self.before=self.after=None
        self.kind=1
        self.setMouseTracking(True)
        self.hover=None
        self.width_px=24
        self.compare=False
        self.factor=1.
        self.offset=QPointF()
        self.pan=self.hand=self.source_page=None
        self.detail=QTimer(self)
        self.detail.setSingleShot(True)
        self.detail.timeout.connect(self.sharpen)
    def show_page(self,page,reset=False):
        self.source_page=page
        if reset:
            self.factor=1.
            self.offset=QPointF()
        self.before=preview_pix(page)
        self.detail.start(120)
        self.update()
        self.zoomed.emit(round(100*self.factor))

    def sharpen(self):
        if not self.source_page or not self.isVisible():return
        r=self.frame()
        target=min(3800,round(max(r.width(),r.height())*self.devicePixelRatioF()))
        if target<=max(self.before.width(),self.before.height())*1.1:return
        try:self.before=preview_pix(self.source_page,target)
        except Exception:return
        self.update()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.before:self.detail.start(150)

    def frame(self):
        base=self.before.size().scaled(QSize(max(1,self.width()-16),max(1,self.height()-16)),Qt.KeepAspectRatio)
        w,h=max(1,round(base.width()*self.factor)),max(1,round(base.height()*self.factor))
        def shift(d,delta):
            limit=max(0,delta/2)+(min(self.factor-1,1)*min(w,h)*.32 if self.factor>1 else 0)
            return min(limit,max(-limit,d))
        self.offset=QPointF(shift(self.offset.x(),w-self.width()+16),shift(self.offset.y(),h-self.height()+16))
        return QRect(round((self.width()-w)/2+self.offset.x()),round((self.height()-h)/2+self.offset.y()),w,h)

    def zoom(self,m,at=None):
        if not self.before or self.active or self.pan is not None or not self.isEnabled():return
        anchor=at if at is not None else QPointF(self.rect().center())
        r=self.frame()
        old=self.factor
        self.factor=max(.25,min(8.,old*m)) if m else 1.
        center=QPointF(self.width()/2,self.height()/2)
        self.offset=(anchor-center)-(anchor-QPointF(r.x()+r.width()/2,r.y()+r.height()/2))*(self.factor/old) if m else QPointF()
        self.frame()
        self.detail.start(160)
        self.zoomed.emit(round(self.factor*100))
        self.sync_cursor()
        self.update()

    def wheelEvent(self,e):
        amount=e.angleDelta().y() or e.pixelDelta().y()
        if amount:self.zoom(1.2**max(-3,min(3,amount/120)),e.position())
        e.accept()

    def toolbar(self,dialog):
        layout=box()
        layout.addStretch()
        for txt,m in [('−',1/1.25),('100%',0),('+',1.25)]:
            b=QPushButton(txt)
            b.setAutoDefault(False)
            b.setFixedSize(76 if not m else 36,32)
            b.setStyleSheet('QPushButton{background:white;color:#5926bb;border:1px solid #ddd9ee;border-radius:6px;padding:1px} QPushButton:hover{background:#efe9ff}')
            b.clicked.connect(lambda checked=False,m=m:self.zoom(m))
            layout.addWidget(b)
            if not m:
                self.zoomed.connect(lambda n,b=b:b.setText(str(n)+'%'))
                b.setToolTip(tr('适合窗口','Fit page')+'  Ctrl+0')
        fit=button('',tr('适合窗口','Fit page'),lambda:self.zoom(0),'outline')
        fit.setAutoDefault(False)
        layout.addWidget(fit)
        self.hand=QPushButton('✋')
        self.hand.setAutoDefault(False)
        self.hand.setCheckable(True)
        self.hand.setFixedSize(40,32)
        self.hand.setStyleSheet('QPushButton{border:1px solid #ddd9ee;background:white;border-radius:6px;padding:0} QPushButton:checked{color:white;background:#723adc}')
        self.hand.setToolTip(tr('拖动查看 · 也可按住鼠标中键或右键','Pan · middle or right drag'))
        self.hand.toggled.connect(lambda _:self.sync_cursor())
        layout.addWidget(self.hand)
        layout.addStretch()
        for key,m in [('Ctrl++',1.25),('Ctrl+=',1.25),('Ctrl+-',.8),('Ctrl+0',0)]:
            QShortcut(QKeySequence(key),dialog,activated=lambda m=m:self.zoom(m))
        return layout

    def point(self,e):
        r=self.frame()
        return [max(0.,min(1.,(e.position().x()-r.x())/r.width())),max(0.,min(1.,(e.position().y()-r.y())/r.height()))]
    def sync_cursor(self):
        inside=self.before and self.hover is not None and self.frame().contains(self.hover.toPoint())
        shape=Qt.ArrowCursor
        if self.pan is not None:shape=Qt.ClosedHandCursor
        elif self.hand and self.hand.isChecked():shape=Qt.OpenHandCursor
        elif inside and not self.compare and self.kind>=0:
            shape=Qt.BlankCursor if self.kind==1 else Qt.CrossCursor
        if self.cursor().shape()!=shape:self.setCursor(shape)
    def enterEvent(self,e):
        self.hover=QPointF(self.mapFromGlobal(QCursor.pos()))
        self.sync_cursor()
        self.update()
    def mousePressEvent(self,e):
        self.hover=e.position()
        self.sync_cursor()
        if self.active:return
        if e.button() in (Qt.MiddleButton,Qt.RightButton) or (self.hand and self.hand.isChecked() and e.button()==Qt.LeftButton):
            self.pan=(e.button(),e.position(),QPointF(self.offset))
            self.sync_cursor()
            return
        if self.compare or not self.before or self.kind<0 or e.button()!=Qt.LeftButton or not self.frame().contains(e.position().toPoint()):return
        x,y=self.point(e)
        if self.kind==3:
            self.sampled.emit(self.before.toImage().pixelColor(int(x*(self.before.width()-1)),int(y*(self.before.height()-1))))
            return
        self.changed.emit()
        r=self.frame()
        self.active=(self.kind,self.width_px/min(r.width(),r.height()),[[x,y]])
        self.update()
    def mouseMoveEvent(self,e):
        self.hover=e.position()
        self.sync_cursor()
        self.update()
        if self.pan is not None:
            key,start,offset=self.pan
            if e.buttons()&key:self.offset=offset+e.position()-start
            else:self.pan=None
            self.sync_cursor()
            self.update()
            return
        if not self.active:return
        if not e.buttons()&Qt.LeftButton:
            self.active=None
        elif self.active[0]==0:self.active[2][1:]=[self.point(e)]
        else:self.active[2].append(self.point(e))
        self.update()
    def mouseReleaseEvent(self,e):
        if self.pan is not None and e.button()==self.pan[0]:
            self.pan=None
            self.sync_cursor()
            self.update()
            return
        if not self.active or e.button()!=Qt.LeftButton:return
        k,w,pts=self.active
        self.active=None
        pts.append(self.point(e))
        if k!=2 or len(pts)>2:self.strokes.append((k,w,pts))
        self.changed.emit()
        self.update()
        if self.strokes:self.painted.emit()
    def leaveEvent(self,e):
        self.hover=None
        self.sync_cursor()
        self.update()
    def paintEvent(self,e):
        if not self.before:return
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#e9ecf5'))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r=self.frame()
        p.drawPixmap(r,self.before if self.compare or not self.after else self.after)
        if self.compare or self.after or self.kind<0:return
        p.setClipRect(r)
        p.setRenderHint(QPainter.Antialiasing)
        if self.kind==1 and self.hover is not None and self.pan is None and not (self.hand and self.hand.isChecked()):
            p.setBrush(QColor(116,69,224,38))
            for color,weight in [('#ffffff',3),('#6630cc',1.5)]:
                p.setPen(QPen(QColor(color),weight))
                p.drawEllipse(QPointF(self.hover),self.width_px/2.,self.width_px/2.)
        for k,w,points in self.strokes+([self.active] if self.active else []):
            pts=[QPointF(r.x()+x*r.width(),r.y()+y*r.height()) for x,y in points]
            p.setBrush(QColor(116,69,224,65))
            p.setPen(QPen(QColor('#7445e0'),1.5))
            if k==0:p.drawRect(QRectF(pts[0],pts[-1]).normalized())
            elif k==2:p.drawPolygon(QPolygonF(pts))
            else:
                p.setPen(QPen(QColor(116,69,224,115),w*min(r.width(),r.height()),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
                if len(pts)==1:p.drawPoint(pts[0])
                else:p.drawPolyline(QPolygonF(pts))

class Cleanup(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.pages=w.pages.copy()
        self.history=[]
        self.proc=None
        self.tmp=None
        self.mi_ready=available()
        self.finished.connect(self.stop)
        self.setWindowTitle(tb.TITLES['cleanup'])
        large_dialog(self)
        self.color=None
        outer=box(self,True,16,10)
        body=box()
        outer.addLayout(body,1)
        left=box(None,True)
        body.addLayout(left,1)
        self.view=Canvas()
        left.addLayout(self.view.toolbar(self))
        left.addWidget(self.view,1)
        nav=box()
        left.addLayout(nav)
        self.page=tb.spin(1,len(w.pages),w.idx+1)
        nav.addWidget(self.page)
        nav.addWidget(QLabel('/ '+str(len(w.pages))))
        nav.addStretch()
        compare=button('',tr('按住看原图','Hold for original'),lambda:None,'outline')
        compare.pressed.connect(lambda:self.compare(True))
        compare.released.connect(lambda:self.compare(False))
        nav.addWidget(compare)
        side=QWidget()
        side.setFixedWidth(274)
        controls=box(side,True,8,9)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(side)
        scroll.setFixedWidth(298)
        scroll.setFrameShape(QFrame.NoFrame)
        body.addWidget(scroll)
        controls.addWidget(label(tr('擦除','Erase'),20,'#292f49',True))
        self.mode=tb.choose([word(0),tr('扫描件净化','Clean scan'),tr('小污点修补','Spot repair')]+([word(12)] if self.mi_ready else []))
        self.mode.setCurrentIndex(3 if self.mi_ready else 2)
        controls.addWidget(self.mode)
        self.mode.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.mode.setMinimumContentsLength(10)
        self.mode.setStyleSheet('QComboBox{color:#562cb9;font-weight:600;background:#f4f0ff;border:1px solid #d8cbff;border-radius:7px;padding:8px}')
        self.nativeButton=button('stamp',word(0),lambda:self.mode.setCurrentIndex(0),'outline')
        self.nativeButton.setToolTip(word(5))
        self.nativeButton.setStyleSheet('QPushButton{padding:8px 3px;background:white;color:#5c35bc;border:1px solid #dcd2f7;font-size:13px}QPushButton:hover{background:#f4efff}')
        controls.addWidget(self.nativeButton)
        self.tip=tb.note('')
        controls.addWidget(self.tip)
        self.tools=QWidget()
        controls.addWidget(self.tools)
        panel=box(self.tools,True,0,8)
        self.shape=tb.choose([tr('框选','Rectangle'),tr('画笔','Brush'),tr('套索','Lasso')])
        self.shape.setCurrentIndex(1)
        panel.addWidget(self.shape)
        self.brush=tb.spin(2,160,22,' px')
        self.slider=QSlider(Qt.Horizontal)
        self.slider.setRange(2,160)
        self.slider.setValue(22)
        self.slider.valueChanged.connect(self.brush.setValue)
        self.brush.valueChanged.connect(self.slider.setValue)
        size=box()
        panel.addLayout(size)
        size.addWidget(self.slider,1)
        size.addWidget(self.brush)
        self.undoButton=button('',tr('撤销上一步','Undo')+'   Ctrl+Z',self.undo_edit,'outline')
        controls.addWidget(self.undoButton)
        self.undoButton.setToolTip('Ctrl+Z')
        QApplication.instance().installEventFilter(self)
        self.strategy=tb.choose([word(11),tr('智能修复','Smart repair')])
        self.strategy.setCurrentIndex(0)
        controls.addWidget(self.strategy)
        self.strategy.setToolTip(tr('智能修复优先还原半透明水印，无法判断时自动使用 AI。','Smart repair automatically uses AI if inverse blending is uncertain.'))
        self.cpu=QCheckBox(tr('仅使用 CPU','CPU only'))
        self.cpu.setChecked(True);self.cpu.setEnabled(False)
        self.cpu.setToolTip(tr('默认自动测试 DirectML，失败时使用 CPU。','DirectML is tested automatically with CPU fallback.'))
        self.cpu.setVisible(sys.maxsize>2**32)
        controls.addWidget(self.cpu)
        self.cpu.toggled.connect(lambda _: self.stop())
        self.more=QCheckBox(tr('高级选项与批量处理','Advanced and batch'))
        controls.addWidget(self.more)
        extra=QWidget()
        controls.addWidget(extra)
        group=box(extra,True,0,6)

        self.inverse=QCheckBox(tr('仅反推半透明水印','Translucent only'))
        group.addWidget(self.inverse)
        self.inverse.setToolTip(tr('无法识别透明度时保留原图，不使用 AI。','Leave uncertain areas unchanged. Never use AI.'))
        self.inverse.toggled.connect(self.update_strategy)
        self.more.toggled.connect(lambda opened: None if opened else self.inverse.setChecked(False))
        self.scope=tb.Scope(w,True)
        group.addWidget(self.scope)
        group.addWidget(button('grid',tr('选择页面','Select pages'),self.pick_pages,'outline'))
        self.advanced=QCheckBox(tr('包含半透明对象（谨慎使用）','Include translucent objects'))
        group.addWidget(self.advanced)
        self.level=tb.spin(1,100,50)
        self.level.setPrefix(tr('净化强度  ','Strength  '))
        group.addWidget(self.level)
        extra.hide()
        self.more.toggled.connect(extra.setVisible)
        self.action=button('',tr('开始处理','Process'),lambda:self.run(True),'accent')
        controls.addWidget(self.action)
        self.status=tb.note('')
        controls.addWidget(self.status)
        controls.addStretch()
        controls.addWidget(tb.note(tr('仅处理获授权内容。请核对文字和数字，修复不能用于保密遮盖。','Use authorized content only. Check text and numbers. Not for redaction.')))
        self.ok=button('',tr('完成','Done'),self.finish,'primary')
        controls.addWidget(self.ok)
        for b in self.findChildren(QPushButton):b.setAutoDefault(False)
        self.view.painted.connect(self.stroke)
        self.page.valueChanged.connect(self.load)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.shape.currentIndexChanged.connect(self.reset)
        self.view.changed.connect(self.reset)
        self.scope.currentTextChanged.connect(self.reset)
        self.brush.valueChanged.connect(self.reset)
        self.level.valueChanged.connect(self.reset)
        self.advanced.toggled.connect(self.reset)
        self.busy=False
        self.load()
        self.mode_changed()
    def showEvent(self,event):
        super().showEvent(event)
        self.start_worker()
    def selected(self):
        return [self.page.value()-1] if self.scope.currentText()==languages.ui_text('当前页') else self.scope.ids()
    def pick_pages(self):
        try:initial=self.selected()
        except ValueError:initial=[]
        ids=tb.choose_pages(self,self.w.pages,initial,None)
        if ids:
            self.scope.setEditText(tb.compact(ids))
            if self.page.value()-1 not in ids:self.page.setValue(ids[0]+1)
    def compare(self,v):
        page=self.page.value()-1
        self.view.show_page(self.w.pages[page] if v else self.pages[page])
        self.view.compare=v
        self.view.sync_cursor()
        self.view.update()
    def load(self):
        self.view.active=None
        self.view.strokes.clear()
        page=self.page.value()-1
        self.view.show_page(self.pages[page],page!=getattr(self,'view_page',None))
        self.view_page=page
        self.reset()
    def clear(self):
        self.color=None
        self.view.strokes.clear()
        self.reset()
    def start_worker(self):
        if not self.proc or self.proc.state()==QProcess.NotRunning:
            self.stop()
            self.tmp=tempfile.TemporaryDirectory(prefix='XFBrush-',ignore_cleanup_errors=True)
            base=Path(self.tmp.name)
            (base/'parent').write_text(str(os.getpid()))
            if self.mi_ready:(base/'warm').touch()
            if self.cpu.isChecked():(base/"cpu").touch()
            self.proc=QProcess(self)
            args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
            self.proc.start(sys.executable,args+['--repair-worker',str(base)])
    def eventFilter(self,obj,event):
        if event.type() in (QEvent.ShortcutOverride,QEvent.KeyPress) and isinstance(obj,QWidget) and obj.window() is self and event.key()==Qt.Key_Z and event.modifiers()==Qt.ControlModifier:
            event.accept()
            if event.type()==QEvent.KeyPress and not event.isAutoRepeat():self.undo_edit()
            return True
        return super().eventFilter(obj,event)
    def stop(self,*args):
        QApplication.instance().removeEventFilter(self) if args else None
        if self.proc:
            (Path(self.tmp.name)/'quit').touch()
            if not self.proc.waitForFinished(350):
                self.proc.kill()
                self.proc.waitForFinished(1000)
            self.proc=None
            self.tmp.cleanup()
    def undo_edit(self):
        if self.busy or not self.history:return
        self.pages,i=self.history.pop()
        self.page.setValue(i+1)
        self.load()
    def finish(self):
        if self.busy:return
        if self.pages!=self.w.pages:self.w.record(self.pages,self.page.value()-1)
        self.accept()
    def reject(self):
        if self.busy:return
        if self.pages!=self.w.pages and not ask(self):return
        super().reject()
    def stroke(self):
        if self.mode.currentIndex()>=2 and self.scope.currentText()==languages.ui_text('当前页'):
            self.run(True)
    def pick(self,color):pass
    def mi_mode(self):
        if self.inverse.isChecked():return 1
        return 2 if self.strategy.currentIndex()==0 else 0
    def update_strategy(self,*args):
        self.strategy.setEnabled(not self.busy and not self.inverse.isChecked())
        self.cpu.setVisible(self.mode.currentIndex()==3 and sys.maxsize>2**32 and not self.inverse.isChecked())
        self.reset()
    def mode_changed(self):
        m=self.mode.currentIndex()
        if m!=3:self.inverse.setChecked(False)
        self.inverse.setVisible(m==3)
        self.strategy.setVisible(m==3)
        self.cpu.setVisible(m==3 and sys.maxsize>2**32)
        self.nativeButton.setVisible(m!=0)
        self.mode.setToolTip(self.mode.currentText())
        self.action.setText(word(7) if m==0 else word(9))
        self.advanced.setVisible(m==0)
        self.tools.setVisible(m!=0)
        self.level.setVisible(m==1)
        self.tip.setText([
            word(5),
            tr('适合白纸浅印，可涂抹限定范围。','Clean faint marks on white paper.'),
            tr('涂抹小污点，松手修补。当前为普通修补，不含大模型。','Paint small spots. Basic repair without LaMa.'),
            tr('沿水印涂抹，松手自动修复。','Paint over the mark. Release to repair.')][m])
        self.clear()
    def reset(self):
        self.view.after=None
        self.view.kind=self.shape.currentIndex() if self.mode.currentIndex() else -1
        self.view.width_px=self.brush.value()
        self.view.sync_cursor()
        self.brush.setVisible(self.view.kind==1)
        self.slider.setVisible(self.view.kind==1)
        self.undoButton.setEnabled(bool(self.history))
        self.action.setVisible(self.mode.currentIndex()<2 or self.scope.currentText()!=languages.ui_text('当前页'))
        self.status.setText('')
        self.view.update()
    def run(self,apply):
        if self.busy:return
        self.busy=True
        self.strategy.setEnabled(False)
        self.inverse.setEnabled(False)
        self.mode.setEnabled(False);self.nativeButton.setEnabled(False)
        self.more.setEnabled(False)
        self.cpu.setEnabled(False)
        self.view.setEnabled(False)
        try:self.process(apply)
        except Exception as e:
            self.clear()
            QMessageBox.warning(self,self.windowTitle(),str(e))
        finally:
            self.strategy.setEnabled(not self.inverse.isChecked())
            self.inverse.setEnabled(True)
            self.mode.setEnabled(True);self.nativeButton.setEnabled(True)
            self.more.setEnabled(True)
            self.cpu.setEnabled(True)
            self.view.setEnabled(True)
            self.view.hover=QPointF(self.view.mapFromGlobal(QCursor.pos()))
            self.view.sync_cursor()
            self.view.update()
            self.busy=False
    def process(self,apply):
        mode=self.mode.currentIndex()
        i=self.page.value()-1
        if mode>=2 and not self.view.strokes:
            self.status.setText(tr('请先框选或涂抹。','Select or paint an area first.'))
            return
        ids=self.selected() if apply else [i]
        if i not in ids:
            self.status.setText(tr('请先预览所选页面之一。','Preview a selected page first.'))
            return
        if len(ids)>1 and not ask(self,len(ids)):return
        opts=dict(mode=mode,mi_mode=self.mi_mode(),strokes=self.view.strokes,cpu=True,level=self.level.value(),protect=mode==1,color=self.color.getRgb()[:3] if self.color else None,transparent=self.advanced.isChecked(),count=len(ids))
        pages=self.pages.copy()
        opts.update(ns=False,radius=3)
        bar=QProgressDialog(tr('正在处理','Processing'),tr('取消','Cancel'),0,len(ids)+1,self)
        bar.setWindowModality(Qt.WindowModal)
        bar.setMinimumDuration(550)
        bar.setValue(0)
        notices={}
        try:
            self.start_worker()
            base=Path(self.tmp.name)
            root=base/'job'
            if root.exists():shutil.rmtree(root)
            root.mkdir()
            (base/'done').unlink(missing_ok=True)
            for j,idx in enumerate(ids):
                pg=pages[idx]
                if mode==0 and pg.stamp:pages[idx]=replace(pg,stamp=None)
                (root/f'{j}.pdf').write_bytes(export([replace(pg,marks=(),stamp=None,folio=None)]))
            (root/'job.json').write_text(json.dumps(opts),encoding='utf8')
            (base/'go').touch()
            timer=QElapsedTimer()
            timer.start()
            previous=0
            while not (base/'done').exists():
                self.proc.waitForFinished(25)
                QApplication.processEvents()
                try:n=int((root/'progress').read_text())
                except (OSError,ValueError):n=previous
                if n!=previous:
                    previous=n
                    timer.restart()
                    bar.setValue(n)
                if bar.wasCanceled():
                    self.stop()
                    self.clear()
                    return
                if timer.elapsed()>90000 or self.proc.state()==QProcess.NotRunning:
                    self.stop()
                    raise ValueError(tr('修复进程退出或超时，请缩小范围。','Repair stopped. Try a smaller area.'))
            if (root/'error.txt').exists():
                err=(root/'error.txt').read_text('utf8').strip().splitlines()[-1]
                self.stop()
                raise ValueError(err)
            if (root/'result.json').exists():
                total,engine,notices=json.loads((root/'result.json').read_text('utf8'))
                for j,idx in enumerate(ids):
                    f=root/f'{j}.out'
                    if f.exists():
                        src=Source(data=f.read_bytes())
                        pages[idx]=replace(pages[idx],src=src,index=0,rot=0)
                    QApplication.processEvents()
                    if bar.wasCanceled():return
        finally:bar.close()
        count=sum(pages[j]!=self.pages[j] for j in ids)
        if count:
            self.history=(self.history+[(self.pages,i)])[-20:]
            self.pages=pages
            self.load()
            self.status.setText((engine.split(' · ')[-1]+'  ' if engine.endswith(('CPU','GPU')) else '')+tr('已修复 · Ctrl+Z 撤销','Repaired · Ctrl+Z undo'))
        else:
            self.clear()
            self.status.setText(word(6) if mode==0 else tr('没有检测到变化。','No change.'))
        if notices:
            lines=[self.status.text()] if count else []
            if notices.get('fallback'):
                lines.append(tr('已自动使用 AI，请核对细节。','Used AI automatically. Check details.'))
            if notices.get('uncertain'):
                lines.append(tr('未识别出透明度，已保留原图。取消勾选后可用AI 修复。','Opacity uncertain. Original kept. Uncheck to use AI.'))
            if notices.get('full'):
                lines.append(tr('请缩小选区，留出周围背景。','Select a smaller area with surrounding context.'))
            self.status.setText('\n'.join(lines))
