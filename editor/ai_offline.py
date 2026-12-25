"""Persistent local library index. One isolated CPU worker, atomic page checkpoints."""
import sys,time,re,hashlib,sqlite3
from pathlib import Path
from contextlib import closing
from collections import Counter
from design import *
from languages import ui_text as tr
import ai_memory as memory
import ai_storage as storage
import ai_groups as groups

def connect():
    db=memory.open_db()
    db.execute('PRAGMA busy_timeout=3500')
    db.execute('PRAGMA secure_delete=ON')
    db.execute('CREATE TABLE IF NOT EXISTS original_jobs(g TEXT PRIMARY KEY)')
    db.execute('CREATE TABLE IF NOT EXISTS offline_jobs(g TEXT PRIMARY KEY,paused INTEGER)')
    db.execute("CREATE TABLE IF NOT EXISTS pins(g TEXT,doc TEXT,err TEXT DEFAULT '',PRIMARY KEY(g,doc))")
    db.execute('CREATE INDEX IF NOT EXISTS pin_doc ON pins(doc)')
    db.execute('CREATE TABLE IF NOT EXISTS checkpoints(doc TEXT PRIMARY KEY,total INTEGER,n INTEGER,ready INTEGER,blank INTEGER)')
    return db

def forget(db,g,stop=False):
    docs=list(db.execute('SELECT doc FROM pins WHERE g=?',(g,)))
    db.execute('DELETE FROM pins WHERE g=?',(g,))
    if stop:
        db.execute('DELETE FROM original_jobs WHERE g=?',(g,))
        db.execute('DELETE FROM offline_jobs WHERE g=?',(g,))
    for (doc,) in docs:release(db,doc)

def release(db,doc):
    storage.drop_unused(db,doc)
    if not db.execute('SELECT 1 FROM pins WHERE doc=?',(doc,)).fetchone():
        db.execute('DELETE FROM checkpoints WHERE doc=?',(doc,))
        db.execute('DELETE FROM items WHERE k GLOB ?',(doc+':offline:*',))

def clear(db,doc=None,schema='main'):
    if not db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE name='pins'").fetchone():return
    if doc:
        db.execute(f'UPDATE {schema}.offline_jobs SET paused=1 WHERE g IN (SELECT g FROM {schema}.pins WHERE doc=?)',(doc,))
        db.execute(f'DELETE FROM {schema}.checkpoints WHERE doc=?',(doc,))
    else:
        if db.execute(f"SELECT 1 FROM {schema}.sqlite_master WHERE name='original_jobs'").fetchone():db.execute(f'DELETE FROM {schema}.original_jobs')
        for t in ('pins','offline_jobs','checkpoints'):db.execute(f'DELETE FROM {schema}.{t}')

def listing(g):
    with closing(groups.connect()) as db:
        row=db.execute('SELECT body FROM groups_ai WHERE g=?',(g,)).fetchone()
        if not row:return None
        folder=db.execute('SELECT body FROM folder_ai WHERE g=?',(g,)).fetchone()
        offline=set(groups.unpack(g,folder[0]).get('offline',[])) if folder else set()
        return groups.unpack(g,row[0])[1],offline

def reconcile(db,g,items,offline,retry=False):
    before=dict(db.execute('SELECT doc,err FROM pins WHERE g=?',(g,)))
    for doc in before.keys()-dict(items).keys():
        db.execute('DELETE FROM pins WHERE g=? AND doc=?',(g,doc))
        release(db,doc)
    for doc,path in items:
        error=before.get(doc,'')
        if retry or error=='offline':error=''
        if path in offline:error='offline'
        if before.get(doc)!=error:
            db.execute('INSERT OR REPLACE INTO pins VALUES(?,?,?)',(g,doc,error))

def stats(db,g):
    job=db.execute('SELECT paused FROM offline_jobs WHERE g=?',(g,)).fetchone()
    if not job:return
    rows=db.execute("""SELECT p.doc,p.err,coalesce(c.total,0),coalesce(c.n,0),coalesce(c.ready,0),coalesce(c.blank,0)
                       FROM pins p LEFT JOIN checkpoints c ON p.doc=c.doc WHERE p.g=?""",(g,)).fetchall()
    if storage.wanted(db,g):
        rows=[(*r,storage.has(db,r[0])) for r in rows]
    return job[0],rows

def complete(row):
    return row[4] and (len(row)==6 or row[6])

def terms(text):
    for token in re.findall(r'[a-z0-9_]+|[\u3400-\u9fff]+|[^\W\d_]+',text.casefold()):
        if '\u3400'<=token[0]<='\u9fff' and len(token)>1:
            for i in range(len(token)-1):yield token[i:i+2]
        else:yield token[:80]

def key(doc,i):
    return doc+':offline:'+str(i)

def put(db,doc,i,value):
    k=key(doc,i)
    db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?)',(k,int(time.time()),groups.pack(k,value)))

def get(db,doc,i):
    k=key(doc,i)
    row=db.execute('SELECT body FROM items WHERE k=?',(k,)).fetchone()
    if not row:raise ValueError('Missing offline page')
    return groups.unpack(k,row[0])

def shortlist(sources,query):
    # Only prefilter when every source has a complete index. Otherwise use normal retrieval.
    if len(sources)<=8 or not memory.DB.exists():return
    words=set(terms(query))
    if not words:return
    try:
        with closing(memory.open_db()) as db:
            scores={}
            for i,s in enumerate(sources,1):
                counts=get(db,s.doc,0)
                name=s.path.name.casefold()
                scores[i]=sum(min(8,len(w))**2*(counts.get(w,0)+5*(w in name)) for w in words)
            if any(scores.values()):return set(sorted(scores,key=scores.get,reverse=True)[:8])
    except Exception:return

def cached(store,doc,config,offline):
    import languages as lang
    db=store.db
    if db is None:return
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='checkpoints'").fetchone():return
    row=db.execute('SELECT total,n,ready FROM checkpoints WHERE doc=?',(doc,)).fetchone()
    if not row or not (row[2] or offline):return
    pages=[];notes=0
    for i in range(1,row[1]+1):
        try:text,page_key=get(db,doc,i)
        except Exception:
            if not offline:return
            continue
        note=store.get(memory.digest('vision1',page_key,config,lang.code))
        if note:text+='\n[图片摘要，可能不完整] '+note;notes+=1
        if text.strip():pages.append((i,text))
    if pages:return pages,notes,row[0]
    if row[2]:return [],0,row[0]

class Halt(Exception):pass

def guard(db,g,doc):
    if not db.execute("""SELECT 1 FROM pins JOIN offline_jobs USING(g)
        WHERE g=? AND doc=? AND paused=0 AND err=''""",(g,doc)).fetchone() or not memory.options()['enabled']:raise Halt()

def extract(page,store,k):
    import pymupdf as mu
    old=store.get(k)
    text=old[0] if old else page.get_text(sort=True).strip()
    if old and old[2] and text:return text
    # Recognize raster content even when a scan has a small native header.
    images=page.get_image_info()
    if not images and (text or not page.get_drawings()):return text
    area=page.rect.get_area()
    if text and not any(mu.Rect(im['bbox']).get_area()>area*.035 for im in images):return text
    from ocr_local import Frame
    frame=Frame(page,page.rect,True)
    seen=''.join(text.split()).casefold()
    pieces=[text] if text else []
    for span in sorted(frame.text,key=lambda s:(round(s['bbox'][1]/5),s['bbox'][0])):
        word=span['text'].strip()
        if word and ''.join(word.split()).casefold() not in seen:pieces.append(word)
    return '\n'.join(pieces)

def index_file(db,g,doc,path):
    import pymupdf as mu
    guard(db,g,doc)
    data=Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest()!=doc:raise ValueError('changed')
    with mu.open(stream=data,filetype='pdf') as pdf:
        if pdf.needs_pass:raise PermissionError('locked')
        if not len(pdf):raise ValueError('empty')
        with db:
            guard(db,g,doc)
            db.execute('INSERT OR IGNORE INTO checkpoints VALUES(?,?,0,0,0)',(doc,len(pdf)))
        n=db.execute('SELECT n FROM checkpoints WHERE doc=?',(doc,)).fetchone()[0]
        store=memory.Store(True,doc)
        counts=Counter()
        try:
            for i in range(1,len(pdf)+1):
                guard(db,g,doc)
                if i<=n:
                    text,_=get(db,doc,i)
                else:
                    k=memory.digest('page1',doc,i-1,0)
                    text=extract(pdf[i-1],store,k)
                    with db:
                        db.execute('BEGIN IMMEDIATE')
                        guard(db,g,doc)
                        put(db,doc,i,[text,k])
                        db.execute('UPDATE checkpoints SET n=?,blank=blank+? WHERE doc=?',(i,int(not text.strip()),doc))
                counts.update(terms(text))
            with db:
                db.execute('BEGIN IMMEDIATE')
                guard(db,g,doc)
                put(db,doc,0,{w:min(3,c) for w,c in counts.items()})
                db.execute('UPDATE checkpoints SET ready=1 WHERE doc=?',(doc,))
        finally:store.close()

def worker(g):
    import ai_library
    info=listing(g)
    if not info:return 0
    items,offline=info
    with closing(connect()) as db:
        # Complete searchable text before spending the remaining quota on originals.
        for originals in (False,True):
            if originals and not storage.wanted(db,g):break
            for doc,path in items:
                if path in offline:continue
                ready=db.execute('SELECT 1 FROM checkpoints WHERE doc=? AND ready=1',(doc,)).fetchone()
                if originals and (not ready or storage.has(db,doc)):continue
                if not originals and ready:continue
                try:
                    guard(db,g,doc)
                    if originals:storage.save_original(db,g,doc,path)
                    else:
                        index_file(db,g,doc,path)
                        ai_library.remember(doc,Path(path),True)
                except Halt:continue
                except Exception as e:
                    reason='locked' if str(e)=='locked' else 'failed'
                    if str(e)=='quota' or getattr(e,'sqlite_errorcode',None)==sqlite3.SQLITE_FULL:reason='quota'
                    with db:db.execute('UPDATE pins SET err=? WHERE g=? AND doc=?',(reason,g,doc))
    return 0


class Manager(QObject):
    changed=Signal(str)
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self.active=None;self.pending={};self.stopping=False
        self.proc=QProcess(self)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.error)
        self.proc.setStandardOutputFile(QProcess.nullDevice())
        self.proc.setStandardErrorFile(QProcess.nullDevice())
        self.tick=QTimer(self);self.tick.timeout.connect(self.pulse)
        w.folder_sync.changed.connect(self.sync)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        QTimer.singleShot(700,self,self.resume)

    def includes(self,g,doc):
        if not memory.DB.exists():return False
        with closing(connect()) as db:return bool(db.execute('SELECT 1 FROM pins WHERE g=? AND doc=?',(g,doc)).fetchone())

    def resume(self):
        if not memory.DB.exists():return
        try:
            with closing(connect()) as db:ids=list(db.execute('SELECT g FROM offline_jobs'))
            for (g,) in ids:
                info=listing(g)
                if not info:self.remove(g)
                elif not groups_folder(g):self.sync(g)
        except sqlite3.Error:pass

    def sync(self,g,retry=False):
        if self.stopping or not memory.DB.exists():return
        try:
            with closing(connect()) as db,db:
                job=db.execute('SELECT paused FROM offline_jobs WHERE g=?',(g,)).fetchone()
                if not job:return
                info=listing(g)
                if not info:forget(db,g,True);return
                reconcile(db,g,*info,retry=retry)
                paused,rows=stats(db,g)
            if not paused and any(not r[1] and not complete(r) for r in rows):self.pending[g]=True
            else:self.pending.pop(g,None)
            self.changed.emit(g)
            self.launch()
        except sqlite3.Error:QTimer.singleShot(1500,self,lambda:self.sync(g))

    def start(self,g,originals=None):
        if not memory.options()['enabled']:
            QMessageBox.information(self.w,tr('离线缓存'),tr('请先开启本机加密缓存'))
            return
        with closing(connect()) as db,db:
            db.execute('INSERT OR REPLACE INTO offline_jobs VALUES(?,0)',(g,))
            if originals is not None:storage.choose(db,g,originals)
        if groups_folder(g):
            def ready(result,error):
                if error or not result:self.pause(g)
                else:self.sync(g,True)
            self.w.folder_sync.request(g,callback=ready)
        else:self.sync(g,True)
        self.changed.emit(g)

    def pause(self,g):
        self.cancel(g)
        with closing(connect()) as db,db:db.execute('UPDATE offline_jobs SET paused=1 WHERE g=?',(g,))
        self.changed.emit(g)

    def remove(self,g):
        if not memory.DB.exists():return
        self.cancel(g)
        with closing(connect()) as db,db:forget(db,g,True)
        self.changed.emit(g)

    def cancel(self,g):
        self.pending.pop(g,None)
        if g==self.active:
            self.active=None
            self.tick.stop()
            self.proc.kill()
            self.proc.waitForFinished(3500)
            QTimer.singleShot(0,self,self.launch)

    def launch(self):
        if getattr(self,"transferring",False):return
        if self.active or self.stopping or self.proc.state()!=QProcess.NotRunning:return
        while self.pending:
            g=next(iter(self.pending));del self.pending[g]
            with closing(connect()) as db:job=stats(db,g)
            if not job or job[0] or not any(not r[1] and not complete(r) for r in job[1]):
                self.changed.emit(g)
                continue
            if not memory.options()['enabled']:self.pause(g);continue
            self.active=g
            args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
            self.proc.start(sys.executable,args+['--offline-worker',g])
            self.tick.start(300);self.changed.emit(g)
            return

    def pulse(self):
        if not self.active:return
        try:
            with closing(connect()) as db:job=db.execute('SELECT paused FROM offline_jobs WHERE g=?',(self.active,)).fetchone()
            if not job or job[0] or not memory.options()['enabled']:return self.pause(self.active)
            self.changed.emit(self.active)
        except sqlite3.Error:pass

    def error(self,e):
        if e==QProcess.FailedToStart:self.finished(-1)

    def finished(self,code,*args):
        g=self.active
        if not g:return
        self.active=None;self.tick.stop()
        if code:self.pause(g)
        self.changed.emit(g)
        QTimer.singleShot(0,self,self.launch)

    def shutdown(self):
        self.stopping=True
        if self.active:self.cancel(self.active)

def groups_folder(g):
    with closing(groups.connect()) as db:
        return db.execute('SELECT 1 FROM folder_ai WHERE g=?',(g,)).fetchone()

class Controls(QWidget):
    def __init__(self,panel):
        super().__init__()
        self.panel=panel;self.manager=panel.lib.w.offline
        self.manager.changed.connect(self.refresh)
        main=box(self,True,0,5)
        row=box()
        self.status=label('',12,'#555d80')
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.clear=button('','×',self.remove,'remove',tr('清除离线缓存'));self.clear.setFixedWidth(30)
        self.clear.setAccessibleName(tr('清除离线缓存'))
        self.choice=QCheckBox(tr('同时缓存 PDF 原件'))
        self.choice.setToolTip(tr('勾选后点击缓存按钮生效。取消勾选并更新将移除本组专用原件。'))
        self.last_group=None
        main.addWidget(self.choice)
        self.action=button('',tr('一键离线缓存'),self.click,'outline')
        row.addWidget(self.status,1);row.addWidget(self.action);row.addWidget(self.clear)
        main.addLayout(row)
        self.bar=QProgressBar();self.bar.setTextVisible(False);self.bar.setFixedHeight(6)
        self.bar.setStyleSheet('QProgressBar{background:#e3e5f3;border:0;border-radius:3px}QProgressBar::chunk{background:#6357ed;border-radius:3px}')
        main.addWidget(self.bar)

    def refresh(self,g=None):
        if g and g!=self.panel.g:return
        g=self.panel.g
        self.setVisible(bool(g))
        if not g:return
        job=None
        try:
            if memory.DB.exists():
                with closing(connect()) as db:job=stats(db,g);selected=storage.wanted(db,g)
        except sqlite3.Error:return
        if self.last_group!=g:
            self.choice.setChecked(bool(job and selected))
            self.last_group=g
        self.choice.setEnabled(True)
        self.bar.setVisible(bool(job));self.clear.setVisible(bool(job))
        self.action.setEnabled(True)
        self.pause_next=False
        self.action.setToolTip(tr('仅本机识别，不调用 AI。完成后自动更新。'))
        if not job:
            self.action.setText(tr('一键离线缓存'))
            self.status.setText(tr('仅本机识别，不调用 AI。完成后自动更新。'))
            self.status.setToolTip(self.status.text());return
        paused,rows=job
        total=len(rows);done=sum(int(complete(r)) for r in rows)
        pages=sum(r[3] for r in rows)
        blank=sum(r[5] for r in rows)
        failures={r[0]:r[1] for r in rows if r[1] and not complete(r)}
        partial=next((r for r in rows if r[2] and not r[4] and not r[1]),None)
        running=(g==self.manager.active or g in self.manager.pending) and done<total
        self.choice.setEnabled(not running)
        if total and done==total:status=tr('离线就绪')
        elif paused:status=tr('已暂停')
        elif running:status=tr('正在缓存') if g==self.manager.active else tr('排队中')
        elif 'quota' in failures.values():status=tr('空间不足')
        elif failures:status=tr('未完成')+' '+str(len(failures))
        elif not total:status=tr('等待文件')
        else:status=tr('离线就绪')
        detail=f'{status}  ·  PDF {done}/{total}  ·  '+tr('{0} 页').format(pages)
        if selected:
            detail=f"{status}  ·  "+tr('索引')+f" {sum(r[4] for r in rows)}/{total}  ·  "+tr('原件')+f" {sum(r[6] for r in rows)}/{total}"
        if partial:detail+=f'  ({partial[3]}/{partial[2]})'
        if blank:detail+='  ·  '+tr('无文字')+' '+str(blank)
        current=dict(self.panel.rows.get(g,('',[]))[1])
        reasons={'quota':tr('空间不足'),'offline':tr('离线'),'locked':tr('加密 PDF'),'failed':tr('读取失败')}
        tooltip=[detail]+[str(current.get(k,''))+' · '+reasons.get(v,v) for k,v in failures.items()]
        if partial:tooltip.append(str(current.get(partial[0],'')))
        self.status.setText(detail)
        self.status.setToolTip('\n'.join(tooltip))
        self.bar.setMaximum(max(1,1000*total))
        self.bar.setValue(done*1000+int(999*partial[3]/partial[2] if partial else 0))
        self.pause_next=running and not paused
        self.action.setText(tr('暂停') if self.pause_next else tr('继续') if paused else tr('重试') if failures else tr('更新缓存'))

    def click(self):
        try:
            if self.pause_next:self.manager.pause(self.panel.g)
            else:
                g=self.panel.g
                if not self.choice.isChecked() and memory.DB.exists():
                    with closing(connect()) as db:before=storage.wanted(db,g)
                    if before and QMessageBox.question(self,tr('缓存设置'),tr('移除本组专用缓存原件？保留文字索引和磁盘源文件。'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
                self.manager.start(g,self.choice.isChecked())
                if getattr(self.panel.lib,"tour",None):self.panel.lib.tour.progress.event_done("started")
        except Exception as e:QMessageBox.warning(self,tr('离线缓存'),str(e))

    def remove(self):
        if QMessageBox.question(self,tr('离线缓存'),tr('停止自动更新并清除本组离线缓存？原文件和对话将保留。'),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes:self.manager.remove(self.panel.g)
