"""Local PDF reading history. Only explicit opens create entries."""
import json
import stat
from queue import SimpleQueue
from threading import Thread, Event
import unicodedata
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import Qt, QByteArray, QUrl, QTimer
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtWidgets import QFileDialog, QApplication, QMenu, QLineEdit, QWidget, QScrollArea, QPushButton, QLabel, QGridLayout, QSizePolicy
import languages
import recent_relink
from relink_journal import Journal
from languages import ui_text
from design import box, label, icon, button


def file_state(path):
    try:
        return 'ok' if stat.S_ISREG(path.stat().st_mode) else 'missing'
    except FileNotFoundError:
        # A disconnected share may also report "not found".
        try:
            if stat.S_ISDIR(path.parent.stat().st_mode):return 'missing'
        except OSError:pass
    except OSError:pass
    return 'offline'


def probe(queue,requests):
    # Never touch a Qt widget from an I/O worker.
    upgrade={}
    for path,token in requests:
        state=file_state(path)
        fingerprint=None
        if state=='ok' and (not token[2] or token[3]):
            try:
                digest,snapshot=recent_relink.identity(path)
                fingerprint=(digest,snapshot[0])
                if token[3] and token[2] in (None,digest):
                    upgrade[path]=(token,state,fingerprint)
                    continue
            except OSError:pass
        queue.put((path,token,state,fingerprint,None))
    try:
        for path,data in recent_relink.similarity.extract(list(upgrade),Event()):
            token,state,fingerprint=upgrade.pop(path)
            data.pop('cover',None)
            queue.put((path,token,state,fingerprint,data))
    except (OSError,RuntimeError,ValueError):pass
    finally:
        for path,(token,state,fingerprint) in upgrade.items():
            queue.put((path,token,state,fingerprint,None))


def position(w):
    c=w.canvas
    y=(c.scroll.value()-c.tops[w.idx])/c.z if w.idx<len(c.tops) else 0
    return dict(page=w.idx,zoom=w.zoom,y=y,x=w.area.horizontalScrollBar().value())


def seek(w,page,zoom,y,x):
    w.zoom=zoom
    w.go(max(0,min(page,len(w.pages)-1)))
    canvas=w.canvas
    canvas.scroll.setValue(round(canvas.tops[w.idx]+max(-100000,min(100000,y))*canvas.z))
    w.area.horizontalScrollBar().setValue(round(max(0,min(100000,x))))


class History:
    def __init__(self):
        self.cfg=languages.settings()
        self.journal=Journal(self.cfg)
        self.entries={}
        self.restoring=False
        self.replacing=None
        try:
            data=json.loads(self.cfg.value('recent/list','[]'))
            if not isinstance(data,list):return
            for r in data:
                path=Path(r['path'])
                if not path.is_absolute() or path.suffix.lower()!='.pdf':continue
                if not isinstance(r['id'],str) or len(r['id'])!=32 or not r['id'].isalnum():continue
                if not all(isinstance(r[k],(float,int)) and abs(r[k])<=1e9 for k in ('page','zoom','x','y')):continue
                if isinstance(r['page'],int) and 0<=r['zoom']<=6000:self.entries[path]=r
        except (ValueError,KeyError,TypeError):pass

    def commit(self):
        if self.entries:self.cfg.setValue('recent/list',json.dumps(list(self.entries.values()),ensure_ascii=False))
        else:self.cfg.remove('recent')
        self.cfg.sync()

    def forget(self,path):
        self.forget_many([path])

    def forget_many(self,paths):
        for path in paths:
            item=self.entries.pop(path,None)
            if item:self.cfg.remove('recent/thumb/'+item['id'])
        self.commit()

    def update(self,w):
        path=getattr(w,'reopen_path',None)
        r=self.entries.get(path)
        if r and w.pages and not self.restoring:
            r.update(position(w))
            self.commit()

    def opened(self,w,preview=None):
        path=getattr(w,'reopen_path',None)
        if not path or Path(path).suffix.lower()!='.pdf':return
        path=Path(path)
        if self.restoring and path not in self.entries:return
        if not self.restoring:
            old=self.entries.pop(path,{})
            self.entries[path]=dict(path=str(path),id=old.get('id') or uuid4().hex,
                                    pinned=old.get('pinned',False),opened_at=__import__("time").time(),**position(w))
        if getattr(w,'file_identity',None):
            digest,size=w.file_identity
            self.entries[path].update(sha256=digest,bytes=size)
        data=recent_relink.similarity.features(path,False) if not w.password else {'locked':True}
        self.entries[path].update(data)
        key='recent/thumb/'+self.entries[path]['id']
        self.cfg.remove(key)
        if not w.password:
            try:
                if preview is None:
                    from engine import render
                    preview=render(w.pages[0],.3)
                preview.thumbnail((100,128))
                out=BytesIO()
                preview.save(out,'JPEG',quality=82)
                self.cfg.setValue(key,QByteArray(out.getvalue()))
            except Exception:pass  # A missing preview must never block opening or saving.
        regular=[p for p,r in self.entries.items() if not r.get('pinned') and p!=self.replacing]
        for p in regular[:-30]:self.forget(p)
        self.commit()


class FileTitle(QLabel):
    def __init__(self,name):
        super().__init__()
        self.name=name
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.setStyleSheet('background:transparent;color:#302643;font-size:14px;font-weight:600')
    def resizeEvent(self,event):
        self.setText(self.fontMetrics().elidedText(self.name,Qt.ElideMiddle,self.width()))
        super().resizeEvent(event)


class Recent(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.history=owner.documents.history
        self.states={}
        self.pending={}
        self.cleaning={}
        self.results=SimpleQueue()
        self.poll=QTimer(self)
        self.poll.setInterval(120)
        self.poll.timeout.connect(self.receive)
        self.monitor=QTimer(self)
        self.monitor.setInterval(12000)
        self.monitor.timeout.connect(self.check_files)
        layout=box(self,True,0,6)
        head=box()
        head.addWidget(label(ui_text('最近打开'),17,'#293149',True))
        head.addStretch()
        self.search=QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText(ui_text('搜索文件名'))
        self.search.setAccessibleName(self.search.placeholderText())
        self.search.setMinimumWidth(110)
        self.search.setMaximumWidth(230)
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(self.open_first)
        head.addWidget(self.search,1)
        self.relink=button('',ui_text('批量重新关联'),lambda:recent_relink.start(self),'accent')
        head.addWidget(self.relink)
        self.history_button=button('history',ui_text('关联历史'),self.show_history,'accent')
        head.addWidget(self.history_button)
        self.undo_link=button('undo','',lambda:recent_relink.undo(self),'accent',ui_text('撤销最近一批关联'))
        self.undo_link.setAccessibleName(self.undo_link.toolTip())
        head.addWidget(self.undo_link)
        self.cleanup=button('',ui_text('清理失效'),self.clean_missing,'accent')
        self.cleanup.setStyleSheet("QPushButton:disabled{color:#aaa6bb}")
        self.cleanup.setToolTip(ui_text('仅清理当前列表中已失效且未固定的记录'))
        head.addWidget(self.cleanup)
        self.clear=button('',ui_text('清空记录'),self.clear_all,'accent')
        head.addWidget(self.clear)
        from ribbon_ui import Strip
        strip=Strip(56)
        strip.setObjectName('recentHeader')
        strip.setAttribute(Qt.WA_StyledBackground)
        strip.setStyleSheet('QWidget#recentHeader{background:white;border:1px solid #e6e5f1;border-radius:10px}')
        strip.layout().setContentsMargins(14,5,12,5)
        strip.row.addLayout(head);layout.addWidget(strip)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet('QScrollArea{background:transparent;border:none}')
        self.scroll.setMinimumHeight(78)

        layout.addWidget(self.scroll,1)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        available=self.height()-self.clear.sizeHint().height()-6
        rows=max(1,min(3,(available+9)//87))
        self.scroll.setMaximumHeight(16777215)

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh()
        self.check_files()
        self.monitor.start()

    def hideEvent(self,event):
        self.monitor.stop()
        super().hideEvent(event)

    def check_files(self):
        groups={}
        for path,item in self.history.entries.items():
            if path in self.pending:continue
            token=(item['id'],uuid4().hex,item.get('sha256'),not any(k in item for k in ('pages','locked','checked')))
            self.pending[path]=token
            groups.setdefault(path.anchor,[]).append((path,token))
        for requests in groups.values():
            Thread(target=probe,args=(self.results,requests),daemon=True).start()
        if self.pending:self.poll.start()

    def receive(self):
        changed=False
        remove=[]
        while not self.results.empty():
            path,token,state,fingerprint,data=self.results.get()
            if token!=self.pending.get(path):continue
            self.pending.pop(path)
            clean=self.cleaning.pop(path,None)==token
            item=self.history.entries.get(path)
            if not item or item['id']!=token[0]:continue
            if token[3] and fingerprint and item.get('sha256')==token[2]:
                item.update(data or {'checked':True})
                self.history.commit()
            if fingerprint and not item.get('sha256'):
                item.update(sha256=fingerprint[0],bytes=fingerprint[1])
                self.history.commit()
            if clean and state=='missing' and not item.get('pinned'):
                remove.append(path)
            if self.states.get(path,'ok')!=state:changed=True
            self.states[path]=state
        if not self.pending:self.poll.stop()
        if remove:self.history.forget_many(remove)
        if (remove or changed) and self.isVisible():
            value=self.scroll.verticalScrollBar().value()
            self.refresh()
            self.scroll.verticalScrollBar().setValue(value)

    def clean_missing(self):
        targets=[p for p,r in self.matching() if self.states.get(p)=='missing' and not r.get('pinned')]
        if not targets:return
        for path in targets:self.pending.pop(path,None)
        self.check_files()
        for path in targets:self.cleaning[path]=self.pending[path]

    def matching(self):
        def fold(text):
            return unicodedata.normalize('NFKC',text).casefold()
        words=fold(self.search.text()).split()
        pairs=reversed(self.history.entries.items())
        return sorted(((p,r) for p,r in pairs if (not getattr(self,"pinned_only",False) or r.get("pinned")) and all(k in fold(p.name) for k in words)),
                      key=lambda pair:not pair[1].get('pinned'))

    def show_history(self):
        from relink_history_ui import HistoryDialog
        try:dialog=HistoryDialog(self)
        except Exception:
            self.owner.warn(ui_text('无法读取关联历史'))
            return
        dialog.exec()
        dialog.deleteLater()

    def open_first(self):
        items=self.matching()
        if items and self.search.text().strip():
            path,item=items[0]
            self.read(path,item.copy())

    def refresh(self):
        panel=QWidget()
        grid=QGridLayout(panel)
        grid.setContentsMargins(0,0,4,0)
        grid.setSpacing(2)
        grid.setAlignment(Qt.AlignTop)
        grid.setColumnStretch(0,1)
        grid.setColumnStretch(1,1)
        items=self.matching()
        filtered=bool(self.search.text().strip())
        self.clear.setText(ui_text('清除匹配记录') if filtered else ui_text('清空记录'))
        self.clear.setToolTip(ui_text('保留固定文件，不删除原文件'))
        try:can_undo=self.history.journal.latest() is not None
        except Exception:can_undo=False
        self.undo_link.setVisible(can_undo)
        self.relink.setEnabled(bool(self.history.entries))
        self.cleanup.setEnabled(any(self.states.get(p)=='missing' and not r.get('pinned') for p,r in items))
        self.clear.setEnabled(any(not r.get('pinned') for _,r in items))
        if not items:
            empty=label(ui_text('没有匹配的文件') if filtered else ui_text('打开 PDF 后，最近阅读的文件会显示在这里。'),13,'#79708f')
            empty.setAlignment(Qt.AlignCenter)
            empty.setFixedHeight(72)
            grid.addWidget(empty,0,0,1,2)
        for i,(path,item) in enumerate(items):
            grid.addWidget(self.card(path,item),i,0,1,2)
        self.scroll.setWidget(panel)
        panel.setAutoFillBackground(False)

    def card(self,path,item):
        card=QPushButton()
        card.setObjectName('recentCard')
        card.setToolTip(str(path))
        card.setAccessibleName(path.name)
        card.setCursor(Qt.PointingHandCursor)
        card.setFixedHeight(78)
        card.setStyleSheet('QPushButton#recentCard{background:white;border:1px solid #e4dfef;border-radius:5px;padding:0} QPushButton#recentCard:hover{border-color:#9863e9;background:#fcfaff}')
        row=box(card,False,(12,7,9,7),7)
        cover=QLabel()
        cover.setFixedSize(46,62)
        cover.setAlignment(Qt.AlignCenter)
        cover.setStyleSheet('background:#f5f2fa;border:1px solid #ede9f4;border-radius:4px')
        pix=QPixmap()
        data=self.history.cfg.value('recent/thumb/'+item['id'])
        if isinstance(data,QByteArray) and pix.loadFromData(data,'JPEG'):
            pix.setDevicePixelRatio(2)
            cover.setPixmap(pix.scaled(86,116,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        else:cover.setText('PDF')
        row.addWidget(cover)
        text=box(None,True,(4,7,4,7),3)
        name=FileTitle(path.name)
        state=self.states.get(path,'ok')
        progress=ui_text('上次读到第 {n} 页').format(n=item['page']+1)
        if state!='ok':
            status=ui_text('文件未找到') if state=='missing' else ui_text('暂时无法访问')
            page=label(status+'  ·  '+progress if languages.code=='zh' else status,12,'#ad5e20')
            page.setToolTip(progress)
            page.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        else:page=label(progress,12,'#746592')
        for child in (cover,name,page):child.setAttribute(Qt.WA_TransparentForMouseEvents)
        text.addWidget(name)
        folder=FileTitle(str(path.parent));folder.setAttribute(Qt.WA_TransparentForMouseEvents)
        folder.setStyleSheet("color:#808699;font-size:12px");text.addWidget(folder)
        row.addLayout(text,2)
        page.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);row.addWidget(page,1)
        from datetime import datetime
        try:stamp=datetime.fromtimestamp(item['opened_at']).strftime('%Y-%m-%d  %H:%M')
        except Exception:stamp='—'
        clock=label(stamp,12,'#757d91');clock.setAttribute(Qt.WA_TransparentForMouseEvents)
        clock.setToolTip(stamp);clock.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);row.addWidget(clock,1)
        if state!='ok':
            locate=button('',ui_text('重新定位'),lambda:self.locate(path),'accent')
            locate.setStyleSheet('padding:5px;color:#6527ba;font-size:13px;background:#f3edff')
            row.addWidget(locate)
        pinned=item.get('pinned',False)
        pin=button('pin','',lambda:self.toggle(item),'',ui_text('取消固定') if pinned else ui_text('固定到顶部'))
        if pinned:
            pin.setIcon(icon('pin','#6721c9'))
            pin.setStyleSheet('background:#efe7ff')
        remove=button('trash','',lambda:self.remove(path),'',ui_text('移除记录'))
        for b in (pin,remove):
            b.setAccessibleName(b.toolTip())
            b.setFixedSize(30,30)
            row.addWidget(b)
        card.setContextMenuPolicy(Qt.CustomContextMenu)
        card.customContextMenuRequested.connect(lambda pos:self.context(card,pos,path))
        card.clicked.connect(lambda:self.read(path,item.copy()))
        return card

    def context(self,card,pos,path):
        menu=QMenu(self)
        menu.setStyleSheet('QMenu{background:white;border:1px solid #e4dfef;padding:5px} QMenu::item{padding:8px 20px 8px 8px;border-radius:5px} QMenu::item:selected{background:#efe7ff;color:#5620b2}')
        folder=menu.addAction(icon('folder'),ui_text('打开文件所在的文件夹'))
        copy=menu.addAction(icon('copy'),ui_text('复制文件路径'))
        locate=menu.addAction(ui_text('重新定位'))
        selected=menu.exec(card.mapToGlobal(pos))
        menu.deleteLater()
        if selected is locate:self.locate(path)
        elif selected is copy:
            QApplication.clipboard().setText(str(path))
        elif selected is folder:
            if not path.parent.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent))):
                self.owner.warn(ui_text('文件夹不存在或无法打开。'))

    def toggle(self,item):
        item['pinned']=not item.get('pinned')
        self.history.commit()
        self.refresh()

    def remove(self,path):
        self.history.forget(path)
        self.refresh()

    def clear_all(self):
        self.history.forget_many(p for p,r in self.matching() if not r.get('pinned'))
        self.refresh()

    def locate(self,path):
        old=self.history.entries.get(path)
        if not old:return
        start='' if self.states.get(path)=='offline' else str(path.parent)
        name,_=QFileDialog.getOpenFileName(self,ui_text('选择移动或重命名后的 PDF'),start,'PDF (*.pdf)')
        if not name:return
        new=Path(name)
        if new.suffix.lower()!='.pdf' or not new.is_file():
            self.owner.warn(ui_text('请选择 PDF 文件。'))
            return
        new=new.resolve()
        docs=self.owner.documents
        saved=old.copy()
        # Leave the original record intact until the new PDF has opened successfully.
        existing=next((w for w in docs.windows if getattr(w,'reopen_path',None)==new),None)
        if existing:
            docs.activate(existing)
        else:
            self.history.replacing=path
            try:
                if not docs.open(self.owner,[new]):return
            finally:self.history.replacing=None
        w=docs.shell.pages.currentWidget()
        entry=self.history.entries.get(new)
        if not entry:return
        entry['pinned']=bool(entry.get('pinned') or saved.get('pinned'))
        if not w.inline:seek(w,saved['page'],saved['zoom'],saved['y'],saved['x'])
        if new!=path:self.history.forget(path)
        docs.closed=[(new if old==path else old,i,n,z) for old,i,n,z in docs.closed]
        self.states.pop(path,None)
        self.states[new]='ok'
        self.cleaning.pop(path,None)
        self.cleaning.pop(new,None)
        self.pending.pop(path,None)
        self.pending.pop(new,None)
        self.history.update(w)
        self.search.clear()

    def read(self,path,item):
        if self.states.get(path) in ('offline','missing'):
            self.locate(path)
            return
        docs=self.owner.documents
        for w in docs.windows:
            if getattr(w,'reopen_path',None)==path and w.pages:
                docs.activate(w)
                self.history.entries[path]=self.history.entries.pop(path)
                self.history.update(w)
                return
        if not path.is_file():
            self.states[path]=file_state(path)
            self.refresh()
            self.locate(path)
            return
        if docs.open(self.owner,[path]):
            w=docs.shell.pages.currentWidget()
            seek(w,item['page'],item['zoom'],item['y'],item['x'])
            self.history.update(w)
