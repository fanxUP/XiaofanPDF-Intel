"""One native window and one tab strip. Editors are children of the stack."""
from pathlib import Path
import json
import math
import languages
from recent_files import History, position, seek
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtCore import QPointF
from PySide6.QtCore import QObject, Qt, QSignalBlocker
from PySide6.QtGui import QMouseEvent, QKeySequence, QShortcut, QIcon
from languages import ui_text
from design import icon
from PySide6.QtWidgets import QMenu, QToolButton, QTabBar, QMainWindow, QStackedWidget, QWidget, QVBoxLayout

class CloseButton(QToolButton):
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        hover=self.underMouse() or self.hasFocus() or self.isDown()
        if hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor('#d4c5fa' if self.isDown() else '#e4dbfa'))
            painter.drawRoundedRect(self.rect(),6,6)
        painter.translate(self.width()/2,self.height()/2)
        painter.setPen(QPen(QColor('#4b188e' if hover else '#655e75'),1.4,Qt.SolidLine,Qt.RoundCap))
        for dy in (-3.6,3.6):
            painter.drawLine(QPointF(-3.6,dy),QPointF(3.6,-dy))
        painter.end()

class TabBar(QTabBar):
    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            i=self.tabAt(event.position().toPoint())
            self.setMovable(i>=0 and not self.tabData(i))
            self.offset=event.position().x()-self.tabRect(i).left() if i>=0 else 0
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if (event.buttons() & Qt.LeftButton and self.isMovable() and self.tabData(0)
                and event.position().x()-self.offset < self.tabRect(0).right()+1):
            pos=event.position()
            pos.setX(self.tabRect(0).right()+1+self.offset)
            event=QMouseEvent(event.type(),pos,event.globalPosition(),event.button(),
                              event.buttons(),event.modifiers())
        super().mouseMoveEvent(event)

class Shell(QMainWindow):
    def dragged_files(self,e):
        from office_ui import KINDS
        urls=e.mimeData().urls()
        allowed={'.pdf','.jpg','.jpeg','.png','.bmp','.webp','.tiff','.tif'}|set(KINDS)
        if not urls or not all(u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in allowed for u in urls):return []
        return list(dict.fromkeys(u.toLocalFile() for u in urls))
    def dragEnterEvent(self,e):
        if self.dragged_files(e):e.acceptProposedAction()
        else:e.ignore()
    def dropEvent(self,e):
        from office_ui import KINDS
        paths=self.dragged_files(e)
        owner=self.pages.currentWidget()
        if not paths or not hasattr(owner,'finish') or not owner.finish():return e.ignore()
        e.acceptProposedAction()
        files=[p for p in paths if Path(p).suffix.lower() not in KINDS]
        if files:self.docs.open(owner,files)
        for path in paths:
            if path not in files:owner.open_files([path])

    closing=False

    def __init__(self,docs):
        super().__init__()
        self.docs=docs
        import startup_health as health
        self.setAcceptDrops(True)
        if health.SAFE:
            self.setStyleSheet('QMainWindow {border-top: 3px solid #7253db;}')
        self.resize(1160,800)
        panel=QWidget()
        self.setCentralWidget(panel)
        layout=QVBoxLayout(panel)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.tabs=TabBar()
        self.tabs.setMovable(True)
        self.tabs.tabMoved.connect(docs.moved)
        self.tabs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.customContextMenuRequested.connect(docs.menu)
        QShortcut(QKeySequence('Ctrl+Shift+T'),self,activated=docs.reopen)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideMiddle)
        self.tabs.setDrawBase(False)
        self.tabs.setStyleSheet('''
            QTabBar{background:#ecebf7}
            QTabBar::tab{background:#ecebf7;padding:5px 8px 5px 15px;
                margin:4px 2px 0 3px;min-width:80px;max-width:225px;
                border-top-left-radius:8px;border-top-right-radius:8px;color:#554e69}
            QTabBar::tab:!selected:hover{background:#f7f4ff}
            QTabBar::tab:selected{background:white;color:#6022c3}
        ''')
        self.tabs.currentChanged.connect(docs.select)
        self.tabs.tabCloseRequested.connect(docs.close_tab)
        self.pages=QStackedWidget()
        layout.addWidget(self.tabs)
        layout.addWidget(self.pages)
        for key,delta in [('Ctrl+Tab',1),('Ctrl+Shift+Tab',-1)]:
            QShortcut(QKeySequence(key),self,activated=lambda step=delta:docs.step(step))
        QShortcut(QKeySequence('Ctrl+W'),self,activated=lambda:self.pages.currentWidget().close())

    def closeEvent(self,event):
        active=self.pages.currentWidget()
        # Ask about every dirty document before destroying any of the editors.
        for w in list(self.docs.windows):
            if w.dirty or w.inline or w.draft:
                self.docs.activate(w)
                if not w.ok():
                    event.ignore()
                    return
        self.docs.save_session(active)
        self.closing=True
        for w in list(self.docs.windows):w.close()
        event.accept()

class Pending(QWidget):
    dirty=inline=draft=False
    pages=()
    def __init__(self,docs,path,page,zoom,y,x):
        super().__init__(docs.shell.pages)
        self.docs=docs
        self.path=path
        self.idx,self.zoom,self.y,self.x=page,zoom,y,x
        self.base_title=path.stem
        self.setAttribute(Qt.WA_DeleteOnClose)
    def closeEvent(self,event):
        self.docs.remove(self)
        event.accept()

class Documents(QObject):
    def __init__(self,app):
        super().__init__(app)
        self.app=app
        self.windows=[]
        self.home=None
        self.approved=set()
        self.closed=[]
        self.history=History()
        self.resume=languages.settings().value('startup/resume',False,type=bool)
        self.shell=Shell(self)

    def set_resume(self,index):
        self.resume=bool(index)
        settings=languages.settings()
        settings.setValue('startup/resume',self.resume)
        if not self.resume:settings.remove('startup/tabs')
        for w in self.windows:
            if not isinstance(w,Pending) and hasattr(w,"startup"):w.startup.setCurrentIndex(int(self.resume))

    def save_session(self,active):
        if not self.resume:return
        tabs=[]
        for w in self.windows:
            if isinstance(w,Pending):
                tabs.append(dict(path=str(w.path),active=False,page=w.idx,zoom=w.zoom,y=w.y,x=w.x))
                continue
            path=getattr(w,'reopen_path',None)
            if not w.pages or not path or Path(path).suffix.lower()!='.pdf':continue
            tabs.append(dict(path=str(path),active=w is active,**position(w)))
        state=dict(home=self.home is not None,home_active=self.home is active,tabs=tabs)
        settings=languages.settings()
        settings.setValue('startup/tabs',json.dumps(state,ensure_ascii=False))
        settings.sync()

    def restore(self,owner):
        if not self.resume:return False
        try:
            state=json.loads(languages.settings().value('startup/tabs','{}'))
        except (ValueError,TypeError):return False
        if not isinstance(state,dict) or not isinstance(state.get('tabs'),list):return False
        self.history.restoring=True
        try:return self._restore_tabs(owner,state)
        finally:self.history.restoring=False

    def _restore_tabs(self,owner,state):
        # Reuse the initial home editor. Never stat, resolve or parse a saved
        # path here: removable media and network drives can be unavailable.
        seen=set()
        for item in state['tabs']:
            try:
                path=Path(item['path'])
                page=int(item['page'])
                zoom,y,x=map(float,(item['zoom'],item['y'],item['x']))
                if not all(map(math.isfinite,(zoom,y,x))) or not 0<=zoom<=6000:continue
                if not path.is_absolute() or path.suffix.lower()!='.pdf' or path in seen:continue
            except (ValueError,TypeError,KeyError,OSError,OverflowError,RuntimeError):continue
            seen.add(path)
            pending=Pending(self,path,page,zoom,y,x)
            self.shell.pages.addWidget(pending)
            self.windows.append(pending)
        if not seen:return False
        self.home=owner
        self.activate(owner)
        return True

    @property
    def multi(self):
        return getattr(getattr(self.app,'mainWin',None),'multi',None)

    def register(self,w):
        self.windows.append(w)
        w.base_title=w.windowTitle()
        w.setAttribute(Qt.WA_DeleteOnClose)
        w.setParent(self.shell.pages,Qt.Widget)
        self.shell.pages.addWidget(w)
        self.shell.setWindowIcon(w.windowIcon())
        w.tabs=self.shell.tabs
        self.sync()

    def replace_home(self,owner):
        # Home always occupies visual slot zero.
        home=type(owner)()
        self.home=home
        stack=self.shell.pages
        stack.removeWidget(home)
        self.windows.remove(home)
        self.windows.insert(0,home)
        stack.insertWidget(0,home)
        self.sync()

    def show_home(self,owner):
        if self.home is None:self.replace_home(owner)
        self.activate(self.home)

    def add_tab(self,i):
        bar=self.shell.tabs
        bar.addTab('')
        # The extra width stays inside the tab, including at high DPI.
        pad=QWidget(bar)
        pad.setFixedSize(32,26)
        close=CloseButton(pad)
        close.setObjectName('tabClose')
        close.setFixedSize(22,22)
        close.move(1,4)
        close.setCursor(Qt.PointingHandCursor)
        close.setToolTip(ui_text('关闭'))
        close.setAccessibleName(ui_text('关闭'))
        def clicked():
            for index in range(bar.count()):
                if bar.tabButton(index,QTabBar.RightSide) is pad:
                    bar.tabCloseRequested.emit(index)
                    break
        close.clicked.connect(clicked)
        bar.setTabButton(i,QTabBar.RightSide,pad)

    def moved(self,src,dst):
        bar=self.shell.tabs
        if self.home is not None and min(src,dst)==0:
            with QSignalBlocker(bar):
                bar.moveTab(dst,src)
            return
        # The stack keeps widget ownership. Only windows tracks visual order.
        self.windows.insert(dst,self.windows.pop(src))

    def menu(self,pos):
        bar=self.shell.tabs
        i=bar.tabAt(pos)
        if i<0:return
        target=self.windows[i]
        menu=QMenu(bar)
        menu.setStyleSheet("""
            QMenu{background:white;color:#302944;border:1px solid #ded6ee;padding:5px}
            QMenu::item{padding:7px 22px 7px 12px;border-radius:5px}
            QMenu::item:selected{background:#eee8fc;color:#6022c3}
            QMenu::item:disabled{color:#aaa5b4}
            QMenu::separator{height:1px;background:#ecebf7;margin:4px}
        """)
        close=menu.addAction(ui_text('关闭标签页'))
        others=menu.addAction(ui_text('关闭其他标签页'))
        right=menu.addAction(ui_text('关闭右侧标签页'))
        others.setEnabled(any(w is not target and w is not self.home for w in self.windows))
        right.setEnabled(i+1<len(self.windows))
        menu.addSeparator()
        reopen=menu.addAction(ui_text('重新打开关闭的标签页')+'\tCtrl+Shift+T')
        reopen.setEnabled(bool(self.closed))
        action=menu.exec(bar.mapToGlobal(pos))
        menu.deleteLater()
        if target not in self.windows:return
        if action is close:self.close_tab(self.windows.index(target))
        elif action is reopen:self.reopen()
        elif action in (others,right):self.close_group(target,action is right)

    def close_group(self,target,right):
        start=self.windows.index(target)+1 if right else 0
        group=[w for w in self.windows[start:] if w is not target and w is not self.home]
        for w in group:
            if w.dirty or w.inline or w.draft:
                self.activate(w)
                if not w.ok():return
        if isinstance(target,Pending):
            if self.activate(target) is None:return
        else:self.activate(target)
        self.approved.update(group)
        try:
            for w in reversed(group):w.close()
        finally:
            self.approved.clear()

    def reopen(self):
        if not self.closed:return
        path,index,page,zoom=self.closed.pop()
        owner=self.shell.pages.currentWidget()
        if path is None:
            self.show_home(owner)
            return
        before=list(self.windows)
        if not self.open(owner,[path]):
            self.sync()
            return
        w=self.shell.pages.currentWidget()
        if w in before:return
        index=max(int(self.home is not None),min(index,len(self.windows)-1))
        self.shell.tabs.moveTab(self.windows.index(w),index)
        w.zoom=zoom
        w.go(page)

    def select(self,i):
        if 0<=i<len(self.windows):self.activate(self.windows[i])

    def close_tab(self,i):
        if 0<=i<len(self.windows):
            w=self.windows[i]
            if not isinstance(w,Pending):self.activate(w)
            w.close()

    def step(self,delta):
        if self.windows:self.select((self.windows.index(self.shell.pages.currentWidget())+delta)%len(self.windows))

    def activate(self,w):
        if isinstance(w,Pending):
            slot=self.windows.index(w)
            target=type(self.app.mainWin)()
            self.windows.pop()
            self.windows[slot]=target
            self.shell.pages.removeWidget(w)
            w.deleteLater()
            self.activate(target)
            restoring=self.history.restoring
            self.history.restoring=True
            try:
                if target.load([w.path],reading=True):
                    seek(target,w.idx,w.zoom,w.y,w.x)
                    return target
            finally:self.history.restoring=restoring
            if self.home is None:
                self.home=target
                self.windows.remove(target)
                self.windows.insert(0,target)
                self.sync()
                return None
            self.activate(self.home)
            self.approved.add(target)
            try:target.close()
            finally:self.approved.discard(target)
            return None
        previous=self.shell.pages.currentWidget()
        if previous is not None and previous is not w:self.history.update(previous)
        self.app.mainWin=w
        self.shell.pages.setCurrentWidget(w)
        self.sync()
        if self.shell.isMinimized():self.shell.showNormal()
        if not self.shell.isVisible():self.shell.show()
        self.shell.raise_()
        self.shell.activateWindow()

    def remove(self,w):
        if w not in self.windows:return
        self.history.update(w)
        index=self.windows.index(w)
        path=w.path if isinstance(w,Pending) else getattr(w,"reopen_path",None)
        if not self.shell.closing and (w is self.home or (path and Path(path).suffix.lower()=='.pdf')):
            self.closed.append((path,index,w.idx,w.zoom))
            del self.closed[:-20]
        if w is self.home:self.home=None
        active=self.shell.pages.currentWidget()
        self.windows.remove(w)
        self.shell.pages.removeWidget(w)
        if self.shell.closing:return
        if not self.windows:
            self.shell.close()
        else:self.activate(active if active in self.windows else self.windows[min(index,len(self.windows)-1)])

    def sync(self):
        bar=self.shell.tabs
        with QSignalBlocker(bar):
            while bar.count()>len(self.windows):bar.removeTab(bar.count()-1)
            for i,v in enumerate(self.windows):
                v.peers=self.windows
                name=('● ' if v.dirty else '')+v.filename if v.pages else v.base_title
                if v is self.home or (not v.pages and not isinstance(v,Pending)):name='首页' if ui_text('返回首页')=='返回首页' else ui_text('返回首页')
                if i==bar.count():self.add_tab(i)
                if bar.tabData(i)!=(v is self.home) or not v.pages or not bar.tabIcon(i).isNull():
                    bar.setTabData(i,v is self.home)
                    bar.setTabIcon(i,icon('home','#692bc2') if (v is self.home or (not v.pages and not isinstance(v,Pending))) else QIcon())
                bar.setTabText(i,name.replace('&','&&'))
                bar.setTabToolTip(i,str(getattr(v,"reopen_path",None) or v.pages[0].src.path or v.filename) if v.pages else str(v.path) if isinstance(v,Pending) else name)
                if self.shell.pages.currentWidget() is v:
                    bar.setCurrentIndex(i)
                    self.shell.setWindowTitle(name+'  —  '+v.base_title if v.pages else v.base_title)
            bar.setVisible(True)

    def open(self,owner,paths,approved=None):
        success=False
        for path in paths:
            key=Path(path).resolve()
            found=next((v for v in self.windows if v.pages and getattr(v,"reopen_path",None)==key),None)
            pending=next((v for v in self.windows if isinstance(v,Pending) and v.path==key),None)
            if pending:
                if self.activate(pending):success=True
                continue
            if found:
                self.activate(found)
                if not self.history.restoring:self.history.opened(found)
                success=True
                continue
            target=owner if not owner.pages and owner is not self.home else type(owner)(document_only=True)
            self.activate(target)
            target._shown_reader=False
            if target.load([path],reading=True,approved=approved):success=True
            else:
                if target._shown_reader:success=True
                if target is not owner:target.close()
        return success

