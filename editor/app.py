import sys,os
from pathlib import Path
os.umask(0o077)
sys.dont_write_bytecode=True
_runtime=Path(__file__).resolve().parents[1]/'python/bin/python3'
if _runtime.exists():sys.executable=str(_runtime)
if '--self-test' in sys.argv or '--verify-install' in sys.argv or '--mac-check' in sys.argv:
    import tempfile
    _test_profile=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    os.environ['LOCALAPPDATA']=_test_profile.name
sys.path.insert(0,str(Path(__file__).resolve().parent))
if '_test_profile' not in globals():os.environ['LOCALAPPDATA']=str(Path.home()/'Library/Application Support')
os.environ['XF_MI_CPU']='1'
if '--self-test' in sys.argv or '--verify-install' in sys.argv:os.environ['QT_QPA_PLATFORM']='offscreen'
if len(sys.argv)>1 and sys.argv[1].startswith('-psn_'):sys.argv.pop(1)
import sys
import startup_health as health
if __name__=='__main__' and not (sys.argv[1:2] and sys.argv[1] in ('--self-test','--verify-install','--qt-link-test','--repair-worker','--recent-features','--compress-worker','--history-worker','--office-worker','--offline-worker')):
    health.begin('1.9.0')
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--repair-worker':
    import os
    from pathlib import Path
    if (Path(sys.argv[2])/'cpu').exists():
        os.environ['XF_MI_CPU']='1'
    elif sys.maxsize>2**32 and getattr(sys,'frozen',False):
        runtime=Path(sys._MEIPASS)/'mi-dml'
        # Use only the Windows system component. Never search PATH for DirectML.
        def system_dml():
            import ctypes as c
            k=c.WinDLL('kernel32',winmode=0x800)
            buf=c.create_unicode_buffer(32768)
            if not 0<k.GetSystemDirectoryW(buf,len(buf))<len(buf):
                return None
            path=Path(buf.value)/'DirectML.dll'
            lib=c.WinDLL(str(path),winmode=0x800)
            if not 0<k.GetModuleFileNameW(c.c_void_p(lib._handle),buf,len(buf))<len(buf):
                return None
            if Path(buf.value)!=path or not hasattr(lib,'DMLCreateDevice1'):
                return None
            return lib
        try:
            dml=system_dml() if not os.getenv('XF_MI_CPU') else None
        except (OSError,AttributeError):
            dml=None
        if dml and (runtime/'onnxruntime'/'capi'/'onnxruntime_pybind11_state.pyd').is_file():
            sys.path.insert(0,str(runtime))
            try:
                import onnxruntime
            except Exception:
                for key in list(sys.modules):
                    if key=='onnxruntime' or key.startswith('onnxruntime.'):sys.modules.pop(key,None)
            finally:sys.path.remove(str(runtime))
    from repair_core import worker
    sys.exit(worker(sys.argv[2]))
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--recent-features':
    from recent_similarity import worker
    worker(sys.argv[2])
    sys.exit(0)
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--compress-worker':
    from compression import worker
    sys.exit(worker(sys.argv[2]))
if __name__=='__main__' and sys.argv[1:] in (['--self-test'],['--verify-install']):
    import os,tempfile
    _profile=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    os.environ['LOCALAPPDATA']=_profile.name

import languages as lang
from languages import ui_text
import sys
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--office-worker':
    from office_worker import work
    sys.exit(work(sys.argv[2]))
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--offline-worker':
    from ai_offline import worker
    sys.exit(worker(sys.argv[2]))
if __name__=='__main__' and len(sys.argv)==3 and sys.argv[1]=='--history-worker':
    from ai_versions import worker
    sys.exit(worker(sys.argv[2]))
_interactive=__name__=='__main__' and sys.argv[1:2] not in (['--self-test'],['--verify-install'],['--qt-link-test'])
if _interactive:
    from design import QApplication,QLabel,Qt
    from PySide6.QtCore import QEvent,QTimer
    class MacApplication(QApplication):
        def event(self,e):
            if e.type()==QEvent.FileOpen and e.file():
                if getattr(self,'mainWin',None):
                    f=e.file()
                    QTimer.singleShot(0,lambda:self.mainWin.open_files([f]))
                else:sys.argv.append(e.file())
                return True
            return super().event(e)
    a=MacApplication(sys.argv)
    a.setApplicationName('Xiaofan PDF Editor')
    lang.install(a)
    from PySide6.QtGui import QIcon
    a.setWindowIcon(QIcon(str(Path(__file__).with_name('logo.ico'))))
    health.note('session')
    from single_instance import EditorSession
    replay=sys.argv[1:]==['--welcome']
    if replay:sys.argv.pop()
    session=EditorSession(a)
    if not session.enter(sys.argv[1:]):
        health.note('secondary')
        sys.exit(0)

    if not os.getenv('QT_QPA_PLATFORM') and '--mac-check' not in sys.argv:
        splash=QLabel(ui_text('小范 PDF 编辑器')+'   1.9.0   ·   '+('正在启动…' if lang.code=='zh' else '正在啟動…' if lang.code=='zh_TW' else 'Starting…'))
        splash.setWindowFlags(Qt.SplashScreen|Qt.FramelessWindowHint)
        splash.setStyleSheet('background:#5b2bc8;color:white;font-size:16px;padding:22px 36px')
        splash.adjustSize()
        splash.move(a.primaryScreen().availableGeometry().center()-splash.rect().center())
        splash.show()
    a.processEvents()
health.note('modules')
import toolbox as tbx
import office_ui,review
from office_ui import Convert
from dialogs import *
from continuous import Canvas
from review import Review,TOOLS,modify as modify_review
import output_paths
if _interactive:a.processEvents()
from find_pdf import Finder
import ai_library
from review_pdf import save_reviews,restore_reviews
from scan_edit import ScanManager,targets
from fontbar import FontBar
from inline_ui import begin,finish,hit,runs
import sys,traceback

def refresh_language():
    global NAME,FILTER
    NAME=ui_text('小范 PDF 编辑器')
    FILTER=ui_text('PDF 和图片 (*.pdf *.png *.jpg *.jpeg *.bmp *.webp)')

refresh_language()
class PreviewDelegate(QStyledItemDelegate):
    def paint(self,p,opt,index):
        p.save();p.setRenderHint(QPainter.Antialiasing)
        r=opt.rect.adjusted(12,3,-12,-3)
        active=bool(opt.state & QStyle.State_Selected)
        p.setPen(QPen(QColor('#786df3'),1.6) if active else Qt.NoPen)
        p.setBrush(QColor('#f0efff' if active else '#f7f8fb'))
        p.drawRoundedRect(r,8,8)
        ico=index.data(Qt.DecorationRole)
        if ico:ico.paint(p,r.adjusted(6,6,-6,-24),Qt.AlignCenter)
        p.setPen(QColor('#544bdb' if active else '#737c92'))
        p.drawText(r.adjusted(0,0,0,-4),Qt.AlignBottom|Qt.AlignHCenter,index.data())
        p.restore()

class Reader(QScrollArea):
    def wheelEvent(self,e):
        win=self.editor
        d=e.angleDelta().y()
        if win.inline:
            super().wheelEvent(e);return
        if d and e.modifiers() & Qt.ControlModifier:
            win.scale(1.15 if d>0 else 1/1.15);e.accept()
        else:super().wheelEvent(e)

class Paper(QLabel):
    def __init__(self,win):
        super().__init__();self.win=win;self.drag=None;self.sel=-1;self.osel=-1;self.setMouseTracking(True);self.hover=None;self.targets=[]
    def loc(self,e):
        return e.position().x()/self.sx,e.position().y()/self.sy
    def select(self,i):
        self.sel=i;self.osel=-1;self.drag=None;self.update()
        self.win.markbar.setVisible(i>=0)
        self.win.context.setVisible(bool(i>=0 or self.win.inline or self.win.mode in ('grid','review')))
    def select_object(self,i):
        self.sel=-1;self.osel=i;self.drag=None;self.update()
        self.win.markbar.setVisible(False)
        self.win.context.setVisible(False)
    def mousePressEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        w=self.win
        if w.inline:return
        if self.index>=len(w.pages):return
        w.canvas.activate(self.index)
        x,y=self.loc(e)
        if w.mode in ('','review') and e.button()==Qt.LeftButton:
            from review import TOOLS
            for i,m in reversed(list(enumerate(w.page().marks))):
                if w.mode and m.kind not in TOOLS:continue
                pad=3 if m.kind in TOOLS else 0
                if QRectF(m.x,m.y,*m.box()).adjusted(-pad,-pad,pad,pad).contains(x,y):
                    self.select(i);self.drag=(x-m.x,y-m.y);self.temp=m;return
        if not w.mode:
            # Existing page images (for example a scanned seal) are page
            # content rather than overlay marks.  They are selectable in the
            # normal selection mode as well.
            for i,o in reversed(list(enumerate(getattr(w.page(),'objects',())))):
                if QRectF(o.x,o.y,*o.box()).contains(x,y):
                    self.select_object(i);self.drag=(x-o.x,y-o.y);self.temp=o
                    w.hint.setText(ui_text('已选中图片 · 按住拖动移动 · Esc 取消'))
                    return
        if w.mode=='review':return w.review.press(self,e)
        if w.mode=='grid':return w.gridtools.press(self,e)
        if w.mode=='original':
            self.change_original(x,y);return
        if w.mode:
            w.insert(x,y);return
        self.select(-1)
        self.change_original(x,y)
    def change_original(self,x,y):
        w=self.win
        begin(w,x,y)
    def mouseMoveEvent(self,e):
        if e.type()==QEvent.MouseMove and not e.buttons() & Qt.LeftButton:
            if self.drag:
                self.drag=None
                self.update()
            if self.win.mode=='review' and self.win.review.owner is self:
                self.win.review.owner=None
                self.win.review.path=[]
                self.update()
            if self.win.mode=='grid' and self.win.gridtools.drag:
                self.win.gridtools.drag=None
                self.update()
        if self.win.mode=='review' and not self.drag:return self.win.review.move(self,e)
        if self.win.mode=='grid':return self.win.gridtools.move(self,e)
        if self.win.mode=='original' and not self.win.inline:
            self.hover=hit(self.targets,*self.loc(e))
            self.setCursor(Qt.IBeamCursor if self.hover else Qt.ArrowCursor)
            self.update();return
        if self.drag:
            x,y=self.loc(e)
            self.temp=self.win.clamp(self.temp,x-self.drag[0],y-self.drag[1])
            self.update()
    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        if self.win.mode=='review' and not self.drag:return self.win.review.release(self,e)
        if self.win.mode=='grid':return self.win.gridtools.release(self,e)
        if self.drag:
            self.mouseMoveEvent(e)
            self.drag=None
            current=(self.win.page().objects[self.osel] if self.osel>=0
                     else self.win.page().marks[self.sel] if self.sel>=0 else None)
            if current is not None and self.temp!=current:
                review=self.win.mode=='review'
                self.win.change(self.temp)
                if review:self.win.tool('review')
    def mouseDoubleClickEvent(self,e):
        if self.win.mode=='grid':
            self.win.tool('original');self.change_original(*self.loc(e));return
        if self.osel>=0:return
        if self.sel>=0:
            self.drag=None;self.win.modify()
        elif not self.win.mode:self.change_original(*self.loc(e))
    def paintEvent(self,e):
        super().paintEvent(e)
        if self.win.inline:
            self.win.inline.paint_on(self)
            return
        self.win.finder.paint(self)
        if self.win.paper is not self:return
        if self.win.mode=='review' and not self.drag:return self.win.review.paint(self)
        if self.win.mode=='grid':return self.win.gridtools.paint(self)
        if self.win.mode=='original':
            painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
            for item in self.targets:
                x,y,r,b=item.box
                rect=QRectF(x*self.sx-2,y*self.sy-2,(r-x)*self.sx+4,(b-y)*self.sy+4)
                active=item is self.hover
                painter.setPen(QPen(QColor('#6457ee' if active else '#bdb6ff'),1))
                painter.setBrush(QColor(97,84,236,30 if active else 5))
                painter.drawRoundedRect(rect,3,3)
            painter.end()
        if self.win.pages and 0<=self.sel<len(self.win.page().marks):
            m=self.temp if self.drag else self.win.page().marks[self.sel]
            p=QPainter(self);p.setPen(QPen(QColor('#5f56ed'),1.5,Qt.DashLine))
            w,h=m.box();p.drawRect(QRectF(m.x*self.sx,m.y*self.sy,w*self.sx,h*self.sy))
        if self.win.pages and 0<=self.osel<len(getattr(self.win.page(),'objects',())):
            m=self.temp if self.drag else self.win.page().objects[self.osel]
            p=QPainter(self);p.setPen(QPen(QColor('#5f56ed'),1.5,Qt.DashLine))
            w,h=m.box();p.drawRect(QRectF(m.x*self.sx,m.y*self.sy,w*self.sx,h*self.sy))

class Window(QMainWindow):
    def __init__(self,light=False,document_only=False):
        super().__init__();self.resize(1160,800);self.setMinimumSize(980,650)
        self.setWindowTitle(NAME+'   1.9.0 OSS - '+QApplication.applicationDisplayName());self.setWindowIcon(QIcon(svg(logo,64,v=48)));self.setAcceptDrops(True)
        self.draft=None
        self.inline=None;self.password='';self.pages=[];self.idx=0;self.dirty=False;self.zoom=0;self.mode=''
        self.stack=QStackedWidget();self.setCentralWidget(self.stack)
        from ai_folders import Sync
        from ai_offline import Manager
        from ai_versions import Scheduler
        from documents_ui import Documents
        app=QApplication.instance()
        if not hasattr(app,'documents'):
            app.documents=Documents(app)
            app.documents.folder_sync=Sync(app.documents)
            app.documents.offline=Manager(app.documents)
            app.documents.backups=Scheduler(app.documents)
        self.documents=app.documents
        self.folder_sync=self.documents.folder_sync
        self.offline=self.documents.offline
        self.backups=self.documents.backups
        self.scanner=ScanManager(self);self._editor_waiting=light
        # A new PDF tab shares the shell home. Keep stack indices stable.
        if document_only:
            from feedback_ui import feedback_button
            from support_ui import support_button
            placeholder=QWidget()
            self.stack.addWidget(placeholder)
            self.feedback_button=feedback_button(self)
            self.support_button=support_button(self)
            for action in (self.feedback_button,self.support_button):
                action.setParent(placeholder)
                action.hide()
        else:self.home_ui()
        if not light:self.editor_ui()
        self.timer=QTimer(self);self.timer.timeout.connect(self.thumb)
        self.fit_timer=QTimer(self);self.fit_timer.setSingleShot(True);self.fit_timer.timeout.connect(self.showpage)
        for key,fn in [('Ctrl+F',lambda:self.finder.show_find()),('F3',lambda:self.finder.jump(1)),('Shift+F3',lambda:self.finder.jump(-1)),('Ctrl+P',self.print_pages),('Ctrl+O',self.open),('Ctrl+S',self.saveas),('Ctrl+Z',self.undo),('Ctrl+Y',lambda:self.undo(True)),('Delete',self.remove_mark),('Escape',lambda:self.tool('')),('PgUp',lambda:self.go(self.idx-1)),('PgDown',lambda:self.go(self.idx+1))]:
            QShortcut(QKeySequence(key),self,activated=lambda k=key,f=fn:self.shortcut(k,f))
        from manual_context import DialogHelp, editor_topic
        if not hasattr(self.documents,'dialog_help'):
            self.documents.dialog_help=DialogHelp(self.documents)
            app.installEventFilter(self.documents.dialog_help)
        self.dialog_help=self.documents.dialog_help
        QShortcut(QKeySequence('F1'),self,activated=lambda:self.show_help(editor_topic(self)))
        self.documents.register(self)
    def show_help(self,topic=0,owner=None):
        owner = owner or self
        try:
            if getattr(owner,'guide',None) is None:
                from manual_view import Guide
                owner.guide=Guide(owner,self)
                if owner is not self:
                    owner.guide.setWindowModality(Qt.WindowModal)
                    owner.finished.connect(owner.guide.close)
                if self.testAttribute(Qt.WA_DontShowOnScreen):
                    owner.guide.setAttribute(Qt.WA_DontShowOnScreen)
            guide=owner.guide
            guide.open_topic(topic)
            if guide.isMinimized():guide.showNormal()
            guide.show();guide.raise_();guide.activateWindow()
        except Exception:
            self.warn(ui_text('无法打开使用手册，请重新安装软件。'))
    def shortcut(self,k,f):
        self.ensure_editor()
        if self.command.hasFocus() and k in ('Ctrl+Z','Ctrl+Y','Delete','Escape'):
            {'Ctrl+Z':self.command.undo,'Ctrl+Y':self.command.redo,'Delete':self.command.del_,'Escape':self.command.clear}[k]();return
        if self.inspect_scan.field.hasFocus() and k=='Delete':
            self.inspect_scan.field.textCursor().deleteChar();return
        if self.ai.vision.picker:
            if k=="Escape":self.ai.vision.cancel()
            return
        if self.ai.input.hasFocus():
            ed=self.ai.input
            if k=='Escape':self.ai.toggle();return
            if k=='Ctrl+Z':ed.undo();return
            if k=='Ctrl+Y':ed.redo();return
            if k=='Delete':
                c=ed.textCursor();c.deleteChar();return
        if not self.finder.isHidden():
            if k=='Escape':self.finder.dismiss();return
            if self.finder.field.hasFocus() and k in ('Ctrl+Z','Ctrl+Y','Delete'):
                field=self.finder.field
                {'Ctrl+Z':field.undo,'Ctrl+Y':field.redo,'Delete':field.del_}[k]();return
        if self.inline:
            if k=='Escape':self.finish(True);return
            if k=='Ctrl+Z':self.inline.undo();return
            if k=='Ctrl+Y':self.inline.redo();return
            if k=='Delete':
                c=self.inline.textCursor();c.deleteChar();return
            if not self.finish():return
        f()
    def finish(self,cancel=False):return finish(self,cancel)
    def guide_event(self,event,detail=''):
        if self.draft:self.draft.later()
        if getattr(self,'tour',None):self.tour.progress.event_done(event,detail)
    def guided(self,dialog):
        tour=getattr(self,'pending_tour',None)
        if tour:
            self.pending_tour=None
            tour.attach(dialog)
        return dialog
    def print_pages(self):
        from printing import PrintPanel
        if self.pages and self.finish():self.guided(PrintPanel(self)).exec()
    def switch_language(self):
        refresh_language();tbx.refresh_language();office_ui.refresh_language();review.refresh_language()
        app=QApplication.instance()
        if self is self.documents.home:
            self.documents.replace_home(self)
            new=self.documents.home
        else:new=Window()
        self.documents.activate(new)
        app.mainWin=new
        if self.testAttribute(Qt.WA_DontShowOnScreen):new.setAttribute(Qt.WA_DontShowOnScreen)
        previous=getattr(self,'guide',None)
        if previous is not None and previous.isVisible():
            new.show_help()
            if getattr(new,'guide',None) is not None:
                new.guide.restoreGeometry(previous.saveGeometry())
                new.guide.zoom=previous.zoom
                new.guide.go(previous.index)
        self.close();self.deleteLater()
    def brand(self,l):
        img=QLabel();img.setPixmap(svg(logo,34,v=48));l.addWidget(img)
        l.addWidget(label(NAME,18,'#252947',True))
    def home_ui(self):
        import ribbon_ui
        ribbon_ui.home(self)
    def ensure_editor(self):
        if self._editor_waiting:
            self._editor_waiting=False
            self.editor_ui()
    def editor_ui(self):
        editpage=QWidget();self.stack.addWidget(editpage)
        main=box(editpage,True,0,0)
        import ribbon_ui as ui
        top=bar(main,'background:white;border-bottom:1px solid #ecebf2',margin=(6,1,6,1),gap=2)
        self.home_button=button('home','',self.back,tip=ui_text('返回首页'))
        top.addWidget(self.home_button)
        self.title=label('',12,'#525774')
        from ai_ui import Assistant
        self.ai=Assistant(self)
        self.ai_btn=button('ai',ui_text('AI 助手'),self.ai.toggle,'accent',ui_text('问答、摘要与选区改写  Ctrl + J'))
        QShortcut(QKeySequence('Ctrl+J'),editpage,activated=self.ai.toggle)
        self.finder=Finder(self)
        top.addWidget(button('folder','',self.open,tip=ui_text('打开')))
        top.addWidget(button('printer','',self.print_pages,tip=ui_text('打印')))
        self.exp=button('export',ui_text('导出 ▾'),self.menu)
        self.save_button=button('save',ui_text('另存为'),self.saveas,'primary','Ctrl + S')
        self.u=button('undo','',self.undo,tip=ui_text('撤销  Ctrl + Z'))
        self.r=button('redo','',lambda:self.undo(True),tip=ui_text('重做  Ctrl + Y'))
        top.addWidget(self.u);top.addWidget(self.r)
        ui.ribbon(self,main,top)
        self.context=ui.Strip(45);main.addWidget(self.context);tb=self.context.row
        from grid_ui import GridTools
        self.gridtools=GridTools(self);tb.addWidget(self.gridtools)
        self.review=Review(self);tb.addWidget(self.review)
        main.addWidget(self.finder)
        self.editbar=QWidget();eb=box(self.editbar)
        self.fontbar=FontBar(self);eb.addWidget(self.fontbar)
        self.cancel_edit=button('',ui_text('取消'),lambda:self.finish(True))
        self.done_edit=button('',ui_text('收起'),self.finish,'primary',ui_text('排版已实时生效，点击退出编辑'))
        eb.addWidget(self.cancel_edit);eb.addWidget(self.done_edit)
        tb.addWidget(self.editbar);self.editbar.hide()
        self.markbar=QWidget();mb=box(self.markbar)
        mb.addWidget(button('',ui_text('修改'),self.modify,'accent'));mb.addWidget(button('',ui_text('移除'),self.remove_mark,'accent'))
        tb.addWidget(self.markbar);tb.addStretch()
        mid=box(None,False,0,0);main.addLayout(mid,1)
        side=bar(mid,'background:white',True,(0,10,0,8))
        self.side=side.parentWidget();self.side.setFixedWidth(186)
        self.total=label('',14,'#39405a',True);side.addWidget(self.total)
        self.list=QListWidget();self.list.setIconSize(QSize(113,141));self.list.setItemDelegate(PreviewDelegate(self.list))
        self.list.setDragDropOverwriteMode(False)
        self.list.setDragDropMode(QAbstractItemView.InternalMove);self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.go);self.list.model().rowsMoved.connect(self.moved)
        side.addWidget(self.list,1)
        actions=box(None,False,0,4)
        for k,tip,fn in [('rotate',ui_text('顺时针旋转'),lambda:self.commit([self.page().turn()])),('blank',ui_text('在当前页后插入空白页'),self.blank),('copy',ui_text('复制本页'),lambda:self.commit([self.page(),self.page()],1)),('trash',ui_text('删除当前页'),self.delete)]:
            actions.addWidget(button(k,'',fn,tip=tip))
        side.addLayout(actions)
        self.area=Reader();self.area.setLayoutDirection(Qt.LeftToRight);self.area.editor=self;self.area.setAlignment(Qt.AlignCenter);self.paper=Paper(self)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.canvas=Canvas(self,Paper)
        self.preserve_view=False
        self.area.setWidget(self.canvas);mid.addWidget(self.area,1);self.inspect_scan=ui.Inspect(self);mid.addWidget(self.inspect_scan);mid.addWidget(self.ai)
        rail=bar(mid,'background:white;border-left:1px solid #dfe1ec',True,(5,8,5,8),8)
        for key in ['ai','find','ocr','cleanup','all','help']:
            ic,title,fn=self.commands[key]
            rail.addWidget(button(ic,'',fn,'accent' if key=='ai' else '',title))
        rail.addStretch()
        bottom=bar(main,'background:white;border-top:1px solid #e6e7ef',margin=(12,3,12,3))
        bottom.addWidget(button('left','',lambda:self.go(self.idx-1)))
        self.num=QLineEdit();self.num.setFixedWidth(54);self.num.setAlignment(Qt.AlignCenter)
        self.num.returnPressed.connect(lambda:self.go(int(self.num.text())-1 if self.num.text().isdigit() else self.idx))
        bottom.addWidget(self.num);self.count=label('',13);bottom.addWidget(self.count)
        bottom.addWidget(button('right','',lambda:self.go(self.idx+1)))
        self.course_action=button('','PDF',lambda:None,'primary')
        self.course_action.hide();bottom.addWidget(self.course_action)
        bottom.addWidget(button('panel','',self.commands['side'][2],tip=ui.t(19)))
        self.title.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);bottom.addWidget(self.title,1)
        self.hint=ui.Status();self.hint.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);bottom.addWidget(self.hint,3)
        bottom.addWidget(button('minus','',lambda:self.scale(.8),tip=ui_text('缩小')))
        self.percent=label('100%',13);self.percent.setAlignment(Qt.AlignCenter);self.percent.setFixedWidth(55);bottom.addWidget(self.percent)
        bottom.addWidget(button('plus','',lambda:self.scale(1.25),tip=ui_text('放大')))
        bottom.addWidget(button('fit','',lambda:self.scale(0),tip=ui_text('适合整页')))
        bottom.addWidget(button('',ui_text('适合宽度'),self.fit_width,tip=ui_text('按窗口宽度阅读')))
        self.tool('')

    def tool(self,key):
        self.scanner.pending=None
        self.paper.targets=targets(self.page()) if key=='original' else []
        self.paper.hover=None
        self.mode=key
        self.paper.select(-1)
        self.gridtools.mode(key=="grid")
        self.review.mode(key=="review")
        if key and not self.finder.isHidden():self.finder.dismiss()
        for k,b in self.mirrors:b.setChecked(k==key)
        self.context.setVisible(bool(self.inline or key in ('grid','review') or not self.markbar.isHidden()))
        self.paper.setCursor(Qt.CrossCursor if key else Qt.ArrowCursor)
        self.hint.setText(ui_text('在纸张上点击放置位置   ·   Esc 取消') if key else ui_text('拖动缩略图排序   ·   单击原文即可编辑   ·   Ctrl + P 打印'))
        if key=='grid':
            self.hint.setText((ui_text('跨页联动   ·   ') if any(len(r.table.fragments)>1 or r.first or r.repeat for r in self.gridtools.regions) else '')+ui_text('拖选单元格合并   ·   拖动格线调大小   ·   双击编辑文字') if self.gridtools.regions else ui_text('未找到完整格线，请换到有边框的表格页。'))
        if key=='review':self.review.choose(self.review.kind)
        if key=='pen':self.hint.setText(ui_text('点击签名位置，再选择“导入签名图片”或手写签名   ·   Esc 取消'))
        if key=='original':
            self.paper.setCursor(Qt.ArrowCursor)
            self.hint.setText(ui_text('点击有边框的原文进行修改   ·   Esc 退出') if self.paper.targets else ui_text('此页暂未识别到可编辑文字。'))
            self.scanner.schedule()
    def ok(self):
        if not self.finish():return False
        if self.draft:
            if self.draft.flush():
                if not getattr(self,'resetting',False):return True
            else:self.warn(self.hint.text())
        if not self.dirty:return True
        result=QMessageBox.question(self,ui_text('尚未保存'),ui_text('要先把修改另存为 PDF 吗？'),QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        return result==QMessageBox.Discard or (result==QMessageBox.Save and self.saveas())
    def closeEvent(self,e):
        if not self.documents.shell.closing and self not in self.documents.approved and not self.ok():e.ignore()
        else:
            if not self._editor_waiting and self.ai.dialog:self.ai.dialog.reject()
            if getattr(self,'multi',None):self.multi.close()
            if self.draft:self.draft.detach()
            self.documents.remove(self)
            if not self._editor_waiting:self.ai.clear();self.finder.dismiss()
            self.scanner.stop()
    def back(self):
        if self.draft:self.draft.flush()
        self.documents.show_home(self)
    def dragEnterEvent(self,e):
        self.documents.shell.dragEnterEvent(e)
    def dropEvent(self,e):
        self.documents.shell.dropEvent(e)
    def open(self,append=False,merge=False):
        if getattr(self,'choosing_file',False):return
        self.choosing_file=True
        try:
            title=ui_text('追加文件') if append else ui_text('打开文件')
            if merge or append:
                from file_queue import collect
                paths=collect(self,tbx.TITLES['merge'] if merge else title,FILTER)
                return self.load(paths,append) if paths else False
            paths,chosen=QFileDialog.getOpenFileNames(self,title,'',FILTER+';;'+office_ui.OFFICE_FILTER)
            if not paths:return
            # Only the explicit Office filter may start conversion from the file picker.
            if chosen==office_ui.OFFICE_FILTER and any(Path(p).suffix.lower() in office_ui.KINDS for p in paths):
                return self.open_files(paths,append)
            if not merge and all(Path(p).suffix.casefold()=='.pdf' for p in paths):
                return self.open_files(paths,append)
            return self.load(paths,append)
        finally:self.choosing_file=False
    def home_office(self):
        self.ensure_editor()
        if self.stack.currentIndex()==0 and not getattr(self,'choosing_file',False):
            self.office()
    def open_files(self,paths,append=False):
        if not paths:return False
        if all(Path(p).suffix.casefold()=='.pdf' for p in paths):
            if not append:return self.documents.open(self,paths)
            return self.load(paths,True)
        offices=[p for p in paths if Path(p).suffix.lower() in office_ui.KINDS]
        if not offices:return self.load(paths,append)
        if len(paths)!=1:return self.warn(ui_text('Office 互转每次处理一份文件，请单独打开。'))
        self.office(office_ui.KINDS[Path(paths[0]).suffix.lower()],paths[0])
    def ocr(self):
        if not self.finish():return
        dialog=self.guided(Convert(self,ocr_entry=True))
        dialog.exec();dialog.deleteLater()
    def office(self,kind='word',source=None):
        if not self.finish():return
        dialog=self.guided(Convert(self,kind,source))
        dialog.exec();dialog.deleteLater()
    def open_hub(self):
        self.ensure_editor()
        if not self.finish():return
        hub=self.guided(tbx.Hub(self))
        if hub.exec():
            if getattr(hub,'tour_action',None):hub.tour_action()
            else:self.launch_tool(hub.key)
        hub.deleteLater()
    def launch_tool(self,k):
        self.ensure_editor()
        if not self.finish():return
        native=k=='native'
        if native:k='cleanup'
        try:
            if k=='ocr':return self.ocr()
            if k=='office':return self.office()
            if k=='merge':return self.open(bool(self.pages),merge=True)
            if k=='photos':return tbx.image_import(self)
            if not self.pages:
                from file_queue import collect
                paths=collect(self,tbx.TITLES[k]) if k in ('pages','raster','split','images','numbers','stamp','crop','cleanup') else QFileDialog.getOpenFileNames(self,tbx.TITLES[k],'','PDF (*.pdf)')[0]
                if not paths or not self.load(paths):return
            if k=='compress':return self.compress()
            if k=='lock':return self.saveas(password=tbx.new_password(self),suffix=ui_text('_加密'))
            if k=='unlock':
                if not self.password:return QMessageBox.information(self,ui_text('解密副本'),ui_text('当前文档没有打开密码。'))
                return self.saveas(password='',suffix=ui_text('_解密'))
            if k=='cleanup':
                from repair_ui import Cleanup
                d=Cleanup(self)
                if native:d.mode.setCurrentIndex(0)
            elif k=='pages':d=tbx.PageManager(self)
            elif k in ('stamp','crop','numbers'):d=tbx.StyleTool(self,k)
            else:d=tbx.OutputDialog(self,k)
            self.guided(d).exec();d.deleteLater()
        except tbx.Cancelled:return
        except Exception as e:self.warn(e)
    def load(self,paths,append=False,demo_mode=False,photo_options=None,expected=None,cached_pdf=None,practice_data=None,reading=False,approved=None):
        self.ensure_editor()
        if not self.finish() or (not append and not self.ok()):return False
        try:
            secrets={self.password} if append and self.password else set()
            if photo_options:
                pages=list(tbx.photos(paths,*photo_options));sources=[p.src for p in pages]
            else:
                sources=[Source(data=practice_data or demo())] if demo_mode else []
                for path in paths:
                    if cached_pdf is not None:
                        src=Source(data=cached_pdf)
                        src.path=Path(path)
                        key=None
                    elif approved is not None:
                        assert len(paths)==1 and reading
                        src,key=approved
                    else:src,key=tbx.prompt_source(self,path,reading=reading)
                    sources.append(src)
                    if key:secrets.add(key)
                pages=[p for src in sources for p in restore_reviews(src)]
                from image_objects import attach_objects
                pages=attach_objects(pages)
            if expected and (len(sources)!=1 or sources[0].content_hash!=expected):
                self.warn(ui_text('文件内容不匹配，请重新关联原 PDF。'))
                return False
            preview=render(pages[0],.4)
            self.password=tbx.new_password(self,ui_text('多个密码不同，请设置合并后的打开密码')) if len(secrets)>1 else next(iter(secrets),'')
        except tbx.Restricted as locked:
            from protected_reader import Reader
            try:
                viewer=Reader(self.documents,path,locked)
                viewer.show()
                viewer.raise_()
                viewer.activateWindow()
                self._shown_reader=True
            except Exception as ex:self.warn(ex)
            return False
        except tbx.Cancelled:return False
        except Exception as ex:self.warn(ex);return False
        if self.draft:
            if append:
                if not self.draft.flush():return False
                if getattr(self,'tour',None):self.tour.stop()
            self.draft.detach()
        from ai_memory import digest
        hashes=[src.content_hash for src in sources]
        identity=None if demo_mode else (hashes[0] if len(hashes)==1 else digest('bundle',hashes))
        if append and self.pages:
            self.ai.bind_document(digest('append',self.ai.document,identity))
            self.ai.library_path=None
            self.inputs.update(s.path for s in sources)
            self.record(self.pages+pages,len(self.pages))
        else:
            self.ai.bind_document(identity)
            self.ai.library_path=sources[0].path if identity and len(sources)==1 else None
            ai_library.remember(identity,self.ai.library_path)
            self.inputs={s.path for s in sources}
            self.reopen_path=self.ai.library_path if cached_pdf is None and not practice_data else None
            self.file_identity=getattr(sources[0],"file_identity",None) if self.reopen_path else None
            self.filename=ui_text('示例文档') if demo_mode else Path(paths[0]).stem
            self.hist=[];self.future=[];self.zoom=0;self.pages=pages;self.idx=0
            self.dirty=len(sources)>1 or (not demo_mode and Path(paths[0]).suffix.lower()!='.pdf')
            if getattr(self,'tour',None):self.tour.stop()
            self.stack.setCurrentIndex(1);self.refresh();QTimer.singleShot(35,self.showpage)
            self.documents.history.opened(self,preview)
            # A tutorial, merge or import can load directly into the home editor.
            if self is self.documents.home:self.documents.replace_home(self)
        return True
    def page(self):return self.pages[self.idx]
    def record(self,pages,index,keep_search=False):
        self.hist=(self.hist+[(self.pages,self.idx)])[-60:];self.future=[]
        self.pages=tbx.renumber(pages);self.idx=index;self.dirty=True;self.refresh(keep_search)
    def commit(self,items,offset=0):
        i=self.idx
        pos=self.area.verticalScrollBar().value()
        self.record(self.pages[:i]+items+self.pages[i+1:],i+offset)
        if len(items)==1:self.area.verticalScrollBar().setValue(pos)
    def undo(self,redo=False):
        if self.inline:
            if redo:self.inline.redo()
            else:self.inline.undo()
            self.inline.setFocus();return
        if not self.pages:return
        a,b=(self.future,self.hist) if redo else (self.hist,self.future)
        if a:
            b.append((self.pages,self.idx));self.pages,self.idx=a.pop();self.dirty=True;self.refresh()
            self.guide_event("redo" if redo else "undo")
    def moved(self,p,start,end,q,dest):
        pages=self.pages.copy();i=dest-int(dest>start)
        pages.insert(i,pages.pop(start))
        def reorder():
            self.record(pages,i)
            self.guide_event('reordered')
        QTimer.singleShot(0,reorder)
    def refresh(self,keep_search=False):
        self.ai.reset_view()
        if not keep_search:self.finder.dismiss()
        self.thumbpages=self.pages
        self.tool('');self.u.setEnabled(bool(self.hist));self.r.setEnabled(bool(self.future))
        self.documents.sync()
        self.title.setText(('●  ' if self.dirty else '')+QFontMetrics(self.title.font()).elidedText((ui_text('已加密  ·  ') if self.password else '')+self.filename,Qt.ElideMiddle,164))
        self.total.setText(ui_text('     页面    {0}').format(len(self.pages)));self.count.setText('/  '+str(len(self.pages)))
        self.list.blockSignals(True);self.list.clear()
        for i in range(len(self.pages)):
            item=QListWidgetItem(str(i+1));item.setSizeHint(QSize(145,178));item.setTextAlignment(Qt.AlignCenter);self.list.addItem(item)
        self.list.blockSignals(False)
        self.todo=list(range(len(self.pages)-1,-1,-1));self.timer.start(12)
        self.go(self.idx)
    def showEvent(self,event):
        super().showEvent(event)
        if getattr(self.scanner,'deferred',False):
            self.scanner.deferred=False
            self.scanner.schedule()
        if getattr(self,'todo',None) and not self.timer.isActive():self.timer.start(12)
    def thumb(self):
        if not self.isVisible():
            self.timer.stop()
            return
        if not self.todo:self.timer.stop();return
        i=self.todo.pop()
        if i>=len(self.thumbpages):return
        p=self.thumbpages[i];w,h=p.size()
        try:
            img=render(p,min(109/w,137/h)*1.5)
            pix=QPixmap.fromImage(img.toqimage());pix.setDevicePixelRatio(1.5)
            painter=QPainter(pix);painter.setPen(QColor('#d3d7e4'));painter.drawRect(QRectF(0,0,img.width/1.5-1,img.height/1.5-1));painter.end()
            self.list.item(i).setIcon(QIcon(pix))
        except Exception: self.list.item(i).setText(ui_text('{0}  预览失败').format(i + 1))
    def go(self,i):
        if not self.pages:return
        if self.inline and not self.finish():return
        self.idx=max(0,min(len(self.pages)-1,i))
        self.list.blockSignals(True);self.list.setCurrentRow(self.idx);self.list.blockSignals(False)
        if self.idx in self.todo:self.todo.remove(self.idx);self.todo.append(self.idx)
        self.num.setText(str(self.idx+1));self.tool('');self.showpage(None if self.preserve_view else self.idx)
        if self.draft:self.draft.later()
        if self.idx==1:self.guide_event('page2')

    def resizeEvent(self,e):
        super().resizeEvent(e)
        if self.pages and not self.zoom:self.fit_timer.start(100)
    def fit_width(self):
        if self.pages:
            self.zoom=max(.05,(self.area.viewport().width()-46)/self.page().size()[0])
            self.showpage()
    def scale(self,factor):
        if self.pages:
            self.zoom=min(6,max(.08,self.paper.sx*factor)) if factor else 0
            self.showpage()
    def showpage(self,jump=None):
        if not self.pages or self.inline:return
        pg=self.page();w,h=pg.size();vp=self.area.viewport()
        z=self.zoom or max(.01,min((vp.width()-48)/w,(vp.height()-42)/h))
        z=min(z,6000/max(w,h))
        self.canvas.reset(self.pages,z,jump)
        self.scanner.schedule()
        self.percent.setText(f'{z*75:.0f}%')
    def editing(self,active):
        self.inspect_scan.bind(self.inline if active else None)
        self.context.setVisible(active or self.mode in ('grid','review') or not self.markbar.isHidden())
        self.editbar.setVisible(active)
        self.list.setDragEnabled(not active)
        if active:self.finder.dismiss();self.fontbar.sync()
        self.buttons()
    def buttons(self):
        ed=self.inline
        self.u.setEnabled(ed.document().isUndoAvailable() if ed else bool(self.hist))
        self.r.setEnabled(ed.document().isRedoAvailable() if ed else bool(self.future))
    def preview(self,pages,blank=None):
        shown=pages.copy()
        if blank is not None:shown[self.idx]=blank
        self.thumbpages=pages
        self.thumbnails(pages)
        self.canvas.reset(shown)
    def thumbnails(self,pages):
        n=len(pages)
        self.total.setText(ui_text('     页面    {0}').format(n));self.count.setText('/  '+str(n))
        self.list.blockSignals(True)
        while self.list.count()>n:self.list.takeItem(self.list.count()-1)
        for i in range(self.list.count(),n):
            item=QListWidgetItem(str(i+1));item.setSizeHint(QSize(145,178));item.setTextAlignment(Qt.AlignCenter);self.list.addItem(item)
        self.list.blockSignals(False)
        self.todo=list(range(n-1,-1,-1))
        if self.idx in self.todo:self.todo.remove(self.idx);self.todo.append(self.idx)
        self.timer.start(22)
    def clamp(self,m,x,y):
        w,h=self.page().size();mw,mh=m.box()
        if mw>w or mh>h:
            if m.kind=='text':raise ValueError(ui_text('文字超过页面大小，请缩小字号或手动换行。'))
            s=min(w/mw,h/mh);m=replace(m,w=m.w*s,h=m.h*s);mw,mh=m.box()
        return replace(m,x=max(0,min(x,w-mw)),y=max(0,min(y,h-mh)))
    def insert(self,x,y):
        k=self.mode;self.tool('')
        m=edit(self,k)
        if m:
            pg=self.page();self.commit([replace(pg,marks=pg.marks+(self.clamp(m,x,y),))])
            self.paper.select(len(pg.marks))
            self.guide_event(k)
    def modify(self):
        if self.paper.sel<0:return
        m=self.page().marks[self.paper.sel];new=modify_review(self,m) if m.kind in TOOLS else edit(self,m.kind,m)
        if new:self.change(self.clamp(replace(new,angle=m.angle),m.x,m.y))
    def change(self,m):
        pg=self.page()
        if self.paper.osel>=0 and self.paper.sel<0:
            i=self.paper.osel;objects=list(pg.objects)
            if m:objects[i]=m
            else:objects.pop(i)
            self.commit([replace(pg,objects=tuple(objects))])
            if m:self.paper.select_object(i);self.guide_event("adjust")
            return
        i=self.paper.sel;marks=list(pg.marks)
        if m:marks[i]=m
        else:marks.pop(i)
        self.commit([replace(pg,marks=tuple(marks))])
        if m:self.paper.select(i);self.guide_event("adjust")
    def remove_mark(self):
        if self.pages and self.paper.sel>=0:self.change(None)
    def numbers(self):
        from reportlab.pdfbase import pdfmetrics
        n=len(self.pages);pages=[]
        for i,p in enumerate(self.pages):
            w,h=p.size()
            t=f'{i+1} / {n}';tw=pdfmetrics.stringWidth(t,font(),11)
            if tw>w or h<35:raise ValueError(ui_text('页面尺寸过小。'))
            m=Mark('text',t,(w-tw)/2,h-29,tw,15,11,'#20243b')
            pages.append(replace(p,marks=p.marks+(m,)))
        self.record(pages,self.idx)
        self.hint.setText(ui_text('已在每页底部添加页码，调整顺序后请重新核对。'))
    def blank(self):
        w,h=self.page().size()
        self.commit([self.page(),Source(data=make_pdf(w,h,lambda c:c.showPage())).pages()[0]],1)
    def delete(self):
        if len(self.pages)==1:self.warn(ui_text('至少保留一页。'));return
        self.commit([],0 if self.idx<len(self.pages)-1 else -1)
    def menu(self):
        menu=QMenu(self)
        menu.addAction(ui_text('OCR 识别…'),self.ocr)
        for key,title in [('word',ui_text('Word 文档')),('excel',ui_text('Excel 工作簿')),('ppt',ui_text('PPT 演示文稿'))]:
            menu.addAction(ui_text('转为 ')+title+'…',lambda checked=False,k=key:self.office(k))
        menu.addSeparator()
        for name,f in [(tbx.labels()[0]+'…',self.compress),(ui_text('提取指定页为 PDF…'),self.extract),(ui_text('高级拆分…'),lambda:self.launch_tool('split')),(ui_text('PDF 转图片')+'…',lambda:self.launch_tool('raster')),(ui_text('提取内嵌图片…'),lambda:self.launch_tool('images'))]:
            menu.addAction(name,f)
        menu.exec(self.exp.mapToGlobal(QPoint(0,self.exp.height())))
    def compress(self):
        from compression import choose_copy
        if not self.finish() or not self.pages:return False
        source=self.pages[0].src
        pristine=(not self.dirty and not self.hist and not self.password and
                  self.pages==source.pages() and not source.reader.is_encrypted)
        raw=source.reader.stream.getvalue() if pristine else save_reviews(self.pages)
        result=choose_copy(self,raw)
        if not result:return False
        path,data=result
        if Path(path).resolve() in self.inputs:raise ValueError(ui_text('请使用新的文件名。'))
        save(path,data)
        self.hint.setText(ui_text('压缩副本   {0:.1f} KB → {1:.1f} KB').format(len(raw)/1024,len(data)/1024))
        return True
    def extract(self):
        if not self.finish() or not self.pages:return
        ids=tbx.choose_pages(self,self.pages,[self.idx])
        if ids:self.saveas([self.pages[i] for i in ids])
    def saveas(self,subset=None,password=None,suffix=None):
        import pypdfium2 as pdf
        if not self.finish():return False
        if not self.pages:return False
        path=output_paths.save_file(self,ui_text('另存为'),self.filename+(suffix or (ui_text('_提取') if subset else ui_text('_编辑')))+'.pdf','PDF (*.pdf)')[0]
        if not path:return False
        path=Path(path).resolve()
        if path in self.inputs:self.warn(ui_text('为保护原件，请使用新的文件名。'));return False
        try:
            data=save_reviews(subset or self.pages)
            with pdf.PdfDocument(data) as check:
                if len(check)!=len(subset or self.pages): raise ValueError(ui_text('导出页数校验失败'))
            output=tbx.protect(data,self.password if password is None else password)
            save(path,output)
        except Exception as ex:self.warn(ex);return False
        if not subset and password is None:
            from hashlib import sha256
            self.file_identity=(sha256(output).hexdigest(),len(output))
            self.reopen_path=path;self.documents.history.opened(self);self.dirty=False;self.documents.sync();self.title.setText(self.title.text().removeprefix('●  '))
            self.guide_event('saved')
        self.hint.setText(ui_text('已保存至 ')+QFontMetrics(self.hint.font()).elidedText(str(path),Qt.ElideMiddle,590))
        return True
    def batch(self,png):
        path=output_paths.directory(self,ui_text('选择保存位置，将新建子文件夹'))
        if not path:return
        base=Path(path)/(self.filename+(ui_text('_图片') if png else ui_text('_拆分')));dest=base
        n=1
        while dest.exists():
            dest=base.with_name(base.name+f'_{n}');n+=1
        dest.mkdir()
        progress=QProgressDialog(ui_text('正在导出…'),ui_text('停止'),0,len(self.pages),self);progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        try:
            for i,p in enumerate(self.pages):
                progress.setValue(i);QApplication.processEvents()
                if progress.wasCanceled():break
                if png:render(p,2).save(dest/f'{i+1:04}.png')
                else:save(dest/f'{i+1:04}.pdf',tbx.protect(export([p]),self.password))
        finally:progress.close()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(dest)))
    def warn(self,ex):QMessageBox.warning(self,NAME,str(ex)[:450])

def start():
    a=QApplication.instance() or QApplication(sys.argv)
    from ui_polish import MESSAGE_STYLE
    a.setStyle('Fusion')
    if lang.code in ('zh','zh_TW'):
        # Use the same font for early text measurement and the styled UI.
        font=a.font()
        font.setFamily('PingFang SC')
        font.setPixelSize(14)
        a.setFont(font)
    a.setStyleSheet(style+MESSAGE_STYLE)
    if not hasattr(a,"qt_language"):lang.install(a)
    return a
if __name__=='__main__':

    health.note('qt')
    a=start()
    if sys.argv[1:]==['--verify-install']:
        # Verify the installed Qt platform, translations, icon renderer and PDF engine
        # without opening a session, starting workers or accessing real recent files.
        import pymupdf
        with pymupdf.open() as test:
            test.new_page(width=120,height=80)
            if not test[0].get_pixmap().samples:sys.exit(2)
        sample=QWidget()
        row=box(sample)
        badge=QLabel()
        badge.setPixmap(svg(logo,34,v=48))
        row.addWidget(badge)
        row.addWidget(label(NAME,18,'#252947',True))
        sys.exit(1 if badge.pixmap().isNull() or sample.grab().isNull() else 0)
    if len(sys.argv)==3 and sys.argv[1]=='--qt-link-test':
        import ctypes
        from pathlib import Path
        from PySide6.QtCore import qVersion
        from PySide6.QtWidgets import QLabel
        from PySide6.QtSvg import QSvgRenderer
        label=QLabel('Qt')
        ok=qVersion()==sys.argv[2] and not label.grab().isNull()
        ok=ok and QSvgRenderer(b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>').isValid()
        from PySide6.QtCore import QLibraryInfo
        lib=Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.LibrariesPath)).resolve()
        dyld=ctypes.CDLL(None)
        dyld._dyld_get_image_name.restype=ctypes.c_char_p
        images={Path(os.fsdecode(dyld._dyld_get_image_name(i))).resolve() for i in range(dyld._dyld_image_count())}
        for name in ('QtCore','QtWidgets','QtGui','QtSvg'):
            target=(lib/(name+'.framework')/'Versions'/'A'/name).resolve()
            ok=ok and target in images and target.is_relative_to(Path(sys.prefix).resolve())
            print(name,target,target in images,flush=True)
        sys.exit(0 if ok else 1)
    if sys.argv[1:]==['--self-test']:
        from smoke import check
        sys.exit(check(a,Window))
    a.processEvents()

    health.note('window')
    win=a.mainWin=Window(light=len(sys.argv)==1 and not replay)
    def error(t,v,tb):
        health.note('runtime',health.classify(v)[0])
        traceback.print_exception(t,v,tb)
        a.mainWin.warn(v)

    health.note('home')
    if sys.argv[1:]==['--mac-check']:
        win.documents.shell.setAttribute(Qt.WA_DontShowOnScreen)
        win.documents.activate(win)
        import engine
        p=Path(os.environ['LOCALAPPDATA'])/'sample.pdf'
        p.write_bytes(engine.demo())
        assert win.open_files([p]) and a.mainWin.pages
        a.processEvents()
        assert not win.documents.shell.grab().isNull()
        print('Mac window OK',a.platformName(),len(a.mainWin.pages),flush=True)
        sys.exit(0)
    win.documents.activate(win)

    if 'splash' in globals():splash.close()
    health.note('restore')
    restored=not health.SAFE and not replay and win.documents.restore(win)
    if len(sys.argv)>1:a.mainWin.open_files(sys.argv[1:])
    elif health.SAFE:
        win.startup.setEnabled(False)
        win.startup.setToolTip('Safe mode · 临时配置 / Temporary settings')
    elif not restored:
        from onboarding import offer
        offer(win,force=replay)
    sys.excepthook=error
    health.note('ready')
    result=a.exec()
    health.note('exit')
    sys.exit(result)
