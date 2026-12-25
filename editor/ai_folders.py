"""Folder membership is local. Workers only read files; commits run on the Qt thread."""
import os,stat,time,hashlib,threading,queue
from contextlib import closing
from pathlib import Path
from design import *
from languages import ui_text as tr
import ai_groups as groups
import ai_memory as memory
import languages as lang

def bindings(g=None):
    if not groups.ai_archive.DB.exists():return {}
    with closing(groups.connect()) as db:
        rows=db.execute('SELECT g,body FROM folder_ai'+(' WHERE g=?' if g else ''),(g,) if g else ())
        return {k:groups.unpack(k,data) for k,data in rows}

def save(db,g,state):
    db.execute('INSERT OR REPLACE INTO folder_ai VALUES(?,?)',(g,groups.pack(g,state)))

def roots(state):
    # Read 1.3.0 bindings without rewriting a user's database on startup.
    if 'roots' in state:return state['roots']
    return [[state['root'],state['recursive']]]

def configure(g,name,items,folders):
    paths=[Path(p) for p,_ in folders]
    if len(set(paths))!=len(paths):raise ValueError(tr('文件夹已添加'))
    with closing(groups.connect()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT OR IGNORE INTO groups_ai VALUES(?,?,?)',(g,time.time_ns(),groups.pack(g,[name,groups.entries(items)])))
        row=db.execute('SELECT body FROM folder_ai WHERE g=?',(g,)).fetchone()
        state=groups.unpack(g,row[0]) if row else dict(files={},extra=groups.entries(items),exclude=[])
        state['reports']={str(p):report(state,str(p),sub) for p,sub in folders if [str(p),sub] in roots(state)} if row else {}
        state.pop('root',None);state.pop('recursive',None)
        state.update(roots=[[str(p),bool(flag)] for p,flag in folders],updated=0)
        # Purge only paths outside the new scope, even if a remaining drive is offline.
        direct=set(paths)
        recursive={Path(p) for p,flag in folders if flag}
        def covered(p):
            return p.parent in direct or any(parent in recursive for parent in p.parents)
        kept={p:v for p,v in state['files'].items() if covered(Path(p))}
        current=apply_files(db,g,name,groups.entries(items),state,kept)
        if not folders:db.execute('DELETE FROM folder_ai WHERE g=?',(g,))
        return current

def attach(g,name,items,root,recursive):
    return configure(g,name,items,[(str(root),recursive)])

def manual(db,g,items):
    row=db.execute('SELECT body FROM folder_ai WHERE g=?',(g,)).fetchone()
    if not row:return
    state=groups.unpack(g,row[0])
    docs={key for key,_ in items}
    state['exclude']=[p for p,meta in state['files'].items() if meta[-1] not in docs]
    manual_paths={Path(p) for _,p in state['extra']}
    state['extra']=groups.entries([(key,p) for key,p in items if str(p) not in state['files'] or p in manual_paths])
    save(db,g,state)

def signature(st):
    return [st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino]

def walk(root,recursive,visited):
    key=Path(root)
    if (key,True) in visited or (key,recursive) in visited:return
    only_children=(key,False) in visited
    visited.add((key,recursive))
    with os.scandir(root) as it:
        for entry in sorted(it,key=lambda e:e.name.casefold()):
            heartbeat()
            if entry.is_symlink():continue
            st=entry.stat(follow_symlinks=False)
            if getattr(st,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:continue
            if stat.S_ISDIR(st.st_mode):
                if recursive:yield from walk(entry.path,True,visited)
            elif not only_children and stat.S_ISREG(st.st_mode) and entry.name.lower().endswith('.pdf'):
                yield entry.path,signature(os.stat(entry.path,follow_symlinks=False))

_progress=threading.local()

def heartbeat():
    beat=getattr(_progress,'beat',None)
    if beat is not None:
        if beat.is_set():raise TimeoutError()
        beat.progress=time.monotonic()

def fingerprint(path,sig):
    sha=hashlib.sha256()
    with open(path,'rb') as f:
        while chunk:=f.read(1024*1024):
            heartbeat()
            sha.update(chunk)
    if signature(os.stat(path))!=sig:raise OSError(tr('文件正在变化，请稍后同步'))
    return sha.hexdigest()

class Snapshot(dict):
    """Plain file mapping with independent root results for one sync generation."""
    def __init__(self):
        super().__init__()
        self.reports={}
        self.offline=set()

def covers(path,root,recursive):
    return path.parent==root or (recursive and root in path.parents)

def report(state,root,recursive):
    info=state.get('reports',{}).get(root)
    if info and info['recursive']==recursive:return info
    folder=Path(root)
    count=sum(covers(Path(p),folder,recursive) for p in state['files'])
    return dict(last=0,count=count,error='',recursive=recursive)

def summary(info):
    status=tr('离线') if info['error'] else tr('已同步') if info['last'] else tr('待同步')
    last=time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(info['last'])) if info['last'] else '—'
    return status,str(info['count']) if info['last'] or info['count'] else '—',last

# A stuck network share must not stall the other roots or spawn new workers on every tick.
IDLE_LIMIT=3.0
_running=set()
_guard=threading.Lock()

def scan(state,full=False):
    old=state['files']
    result=Snapshot()
    jobs=roots(state)
    done=queue.Queue()
    active={}
    completed={}
    hashes={}
    locks={}
    def read(root,recursive,beat):
        local={}
        _progress.beat=beat
        try:
            for p,sig in walk(root,recursive,set()):
                if beat.is_set():return
                beat.progress=time.monotonic()
                prev=old.get(p)
                if prev and sig==prev[:-1] and not full:key=prev[-1]
                else:
                    # Nested roots may discover the same path concurrently.
                    identity=(Path(p),tuple(sig))
                    with locks.setdefault(identity,threading.Lock()):
                        if identity not in hashes:hashes[identity]=fingerprint(p,sig)
                        key=hashes[identity]
                local[p]=sig+[key]
            os.stat(root)
            outcome=(root,local,'')
        except Exception as e:outcome=(root,None,str(e) or type(e).__name__)
        finally:
            with _guard:_running.discard(Path(root))
        done.put(outcome)

    todo=iter(jobs)
    while True:
        while len(active)<8:
            job=next(todo,None)
            if job is None:break
            root,recursive=job
            with _guard:
                if Path(root) in _running:
                    completed[root]=(None,tr('访问超时'))
                    continue
                _running.add(Path(root))
            beat=threading.Event()
            beat.progress=time.monotonic()
            active[root]=beat
            threading.Thread(target=read,args=(root,recursive,beat),daemon=True).start()
        if not active:break
        try:
            root,local,error=done.get(timeout=.1)
            if root in active:
                active.pop(root)
                completed[root]=(local,error)
        except queue.Empty:pass
        for root,beat in list(active.items()):
            if time.monotonic()-beat.progress>IDLE_LIMIT:
                beat.set()
                active.pop(root)
                completed[root]=(None,tr('访问超时'))

    online=[]
    failed=[]
    for root,recursive in jobs:
        local,error=completed[root]
        if error:
            failed.append((Path(root),recursive))
            result.reports[root]=dict(report(state,root,recursive),error=error)
        else:
            online.append((Path(root),recursive))
            result.update(local)
            result.reports[root]=dict(last=int(time.time()),count=len(local),error='',recursive=recursive)
    if failed:
        for p,meta in old.items():
            if p in result:continue
            path=Path(p)
            if any(covers(path,*r) for r in failed) and not any(covers(path,*r) for r in online):
                result[p]=meta
                result.offline.add(p)
    return result

def apply_files(db,g,name,past,state,files):
    excluded=set(state['exclude'])&files.keys()
    extra=[]
    for key,path in state['extra']:
        if path in files:key=files[path][-1]
        elif path in state['files'] and state['updated']:continue
        extra.append((key,path))
    offline=getattr(files,'offline',set(state.get('offline',[])) & files.keys())
    reports=getattr(files,'reports',state.get('reports',{}))
    candidates={}
    for p,meta in files.items():
        if p not in excluded:candidates.setdefault(meta[-1],p)
    # A reconnected local copy takes over from its imported placeholder.
    extra=[(k,p) for k,p in extra if not (k in candidates and Path(p).is_relative_to(memory.ROOT/'Imported'/g))]
    for k,p in extra:
        if p not in offline or k not in candidates:candidates[k]=p
    # Keep stable document numbers and paths while a matching copy still exists.
    items=[]
    for k,p in past:
        if k in candidates:
            fallback=candidates.pop(k)
            items.append((k,p if p in files and p not in offline and p not in excluded and files[p][-1]==k else fallback))
    items.extend(candidates.items())
    changed=files!=state['files'] or not state['updated'] or groups.paths(past)!=groups.paths(items)
    if changed or reports!=state.get('reports') or offline!=set(state.get('offline',[])):
        save(db,g,dict(state,files=files,extra=extra,exclude=sorted(excluded),updated=int(time.time()),
                       offline=sorted(offline),reports=reports))
    if changed:
        db.execute('UPDATE groups_ai SET t=?,body=? WHERE g=?',(time.time_ns(),groups.pack(g,[name,items]),g))
    return name,groups.paths(items)

def commit(g,state,files):
    with closing(groups.connect()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT a.body,f.body FROM groups_ai a JOIN folder_ai f ON f.g=a.g WHERE a.g=?',(g,)).fetchone()
        if not row or groups.unpack(g,row[1])!=state:return None
        name,past=groups.unpack(g,row[0])
        return apply_files(db,g,name,past,state,files)

class Sync(QObject):
    changed=Signal(str)
    started=Signal(str)
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self.active=None;self.pending={};self.status={};self.results=queue.SimpleQueue()
        self.tick=QTimer(self);self.tick.timeout.connect(self.poll)
        self.timer=QTimer(self);self.timer.timeout.connect(self.all);self.timer.start(30000)
        QTimer.singleShot(500,self,self.all)

    def all(self):
        if getattr(self,"transferring",False):return
        try:
            if not groups.ai_archive.DB.exists():return
            with closing(groups.connect()) as db:ids=[row[0] for row in db.execute('SELECT g FROM folder_ai')]
            for g in ids:
                if g!=self.active and g not in self.pending:self.request(g)
        except Exception:pass

    def request(self,g,full=False,callback=None):
        force,callbacks=self.pending.get(g,(False,[]))
        if callback:callbacks.append(callback)
        self.pending[g]=(force or full,callbacks)
        if not self.tick.isActive():self.tick.start(60)
        if not self.active:self.poll()

    def poll(self):
        if self.active:
            if self.results.empty():return
            g=self.active
            m=getattr(self.w,'multi',None)
            if m and m.gid==g and m.busy and not getattr(m,'waiting_sync',False):return
            if getattr(self,'editing',None)==g:return
            files,error=self.results.get()
            result=None
            try:
                if not error:
                    result=commit(g,self.state,files)
                    if result is None:error=tr('请重新同步')
                    elif m and m.gid==g and not m.busy and m.items()!=result[1]:m.set_group(*result)
            except Exception as e:error=str(e)
            self.status[g]=tr('同步失败，保留原清单')+' · '+error if error else tr('已同步')+'  '+time.strftime('%H:%M:%S')
            if result:
                missing=sum(bool(r['error']) for r in files.reports.values())
                if missing:self.status[g]=tr('同步失败，保留原清单') if missing==len(files.reports) else tr('离线')+f' {missing}/{len(files.reports)}'
            callbacks=self.callbacks
            self.active=None
            self.changed.emit(g)
            for cb in callbacks:cb(result,error)
            return
        if not self.pending:self.tick.stop();return
        g=next(iter(self.pending))
        full,self.callbacks=self.pending.pop(g)
        self.active=g
        self.status[g]=tr('正在同步…')
        self.started.emit(g)
        try:state=self.state=bindings(g)[g]
        except Exception as e:self.results.put((None,str(e)));return
        results=self.results
        def worker():
            try:results.put((scan(state,full),''))
            except Exception as e:results.put((None,str(e)))
        threading.Thread(target=worker,daemon=True).start()

class FolderDialog(QDialog):
    def __init__(self,parent,name,folders,existing,g=None):
        super().__init__(parent)
        self.setWindowTitle(tr('管理文件夹') if existing else tr('文件夹知识库'))
        self.g=g
        self.sync=parent.sync
        self.state=parent.bound.get(g,{})
        self.resize(915,475)
        main=box(self,True,20,12)
        main.addWidget(label(tr('文档组名称'),14,'#342d78',True))
        self.field=QLineEdit(name);self.field.setMaxLength(120);self.field.setReadOnly(existing)
        main.addWidget(self.field)
        row=box()
        self.count=label('',15,'#342d78',True)
        row.addWidget(self.count);row.addStretch()
        self.add_btn=button('','＋ '+tr('添加文件夹'),self.pick,'accent')
        row.addWidget(self.add_btn);main.addLayout(row)
        table=self.table=QTableWidget(0,6)
        table.setHorizontalHeaderLabels([tr('文件夹'),tr('包含子文件夹'),'',tr('同步状态'),'PDF',tr('上次成功同步')])
        header=table.horizontalHeader()
        header.moveSection(2,5)
        header.setSectionResizeMode(3,QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4,QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5,QHeaderView.ResizeToContents)
        table.verticalHeader().hide();table.verticalHeader().setDefaultSectionSize(54)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        table.setColumnWidth(2,55);table.setShowGrid(False)
        table.setWordWrap(False)
        table.setTextElideMode(Qt.ElideMiddle)
        main.addWidget(table,1)
        self.note=label('',12,'#59678a')
        self.note.setWordWrap(True);main.addWidget(self.note)
        row=box();row.addStretch();row.addWidget(button('',tr('取消'),self.reject))
        self.ok=button('',tr('保存并返回') if existing else tr('绑定文件夹'),self.accept,'primary')
        row.addWidget(self.ok);main.addLayout(row)
        self.allow_empty=existing and bool(folders)
        self.sync.changed.connect(self.refresh)
        self.sync.started.connect(self.refresh)
        self.field.textChanged.connect(self.update_ui)
        for path,sub in folders:self.add(path,sub)
        self.update_ui()
        if not existing:self.field.selectAll();self.field.setFocus()
        for b in self.findChildren(QPushButton):b.setAutoDefault(False)

    def refresh(self,g):
        if self.g!=g:return
        self.state=bindings(g).get(g,{})
        self.update_rows()

    def update_rows(self):
        t=self.table
        for i,(path,sub) in enumerate(self.folders()):
            info=self.state.get('reports',{}).get(path)
            status,count,last=summary(info) if info else (tr('待同步'),'—','—')
            if self.g and self.g==self.sync.active and self.state and [path,sub] in roots(self.state):
                status=tr('正在同步…')
            if info and info['recursive']!=sub:status,count,last=tr('待同步'),'—','—'
            for col,value in enumerate((status,count,last),3):
                item=QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignCenter)
                if col==3:
                    item.setForeground(QColor('#b55216' if status==tr('离线') else '#147660' if status==tr('已同步') else '#6256df'))
                if info and info['error']:item.setToolTip(info['error'])
                t.setItem(i,col,item)

    def update_ui(self):
        self.update_rows()
        n=self.table.rowCount()
        self.count.setText(tr('文件夹')+'   '+str(n))
        self.ok.setEnabled(bool(self.field.text().strip()) and (n>0 or self.allow_empty))
        if n:self.note.setText(tr('相同内容只分析一次。移除文件夹不会删除原文件。') if self.allow_empty else tr('每 30 秒在本机同步，提问时按需分析。不会修改原文件。'))
        else:self.note.setText(tr('移除全部文件夹后，仅保留手动添加的文件和历史对话。'))

    def pick(self):
        path=QFileDialog.getExistingDirectory(self,tr('添加文件夹'))
        if path:self.add(path,True)

    def add(self,path,sub):
        t=self.table
        for j in range(t.rowCount()):
            if Path(t.item(j,0).text())==Path(path):
                t.scrollToItem(t.item(j,0))
                self.note.setText(tr('文件夹已添加'))
                return
        i=t.rowCount();t.insertRow(i)
        item=QTableWidgetItem(path);item.setToolTip(path);t.setItem(i,0,item)
        check=QCheckBox();check.setChecked(sub);check.toggled.connect(self.update_ui);check.setAccessibleName(tr('包含子文件夹')+' '+path)
        wrap=QWidget();row=box(wrap);row.addWidget(check,0,Qt.AlignCenter)
        t.setCellWidget(i,1,wrap)
        def drop():
            t.removeRow(t.row(item));self.update_ui()
        remove=button('','×',drop,'remove',tr('移除文件夹'))
        remove.setAutoDefault(False);remove.setAccessibleName(tr('移除文件夹')+' '+path)
        t.setCellWidget(i,2,remove)
        t.scrollToItem(item);self.update_ui()

    def folders(self):
        t=self.table
        return [[t.item(j,0).text(),t.cellWidget(j,1).findChild(QCheckBox).isChecked()] for j in range(t.rowCount())]

def bind(panel,existing=False):
    g=panel.g if existing else groups.create_id()
    if g not in panel.bound and not groups.enabled():
        QMessageBox.information(panel,tr('文件夹知识库'),tr('请先开启“保存并恢复本机对话”'))
        return
    try:
        if g in panel.bound:
            folders=roots(panel.bound[g])
        else:
            path=(getattr(panel.lib,'lesson_folder',None) if not existing else None) or QFileDialog.getExistingDirectory(panel,tr('文件夹知识库'))
            if not path:return
            folders=[[path,True]]
        name,items=panel.rows[g][:2] if existing else (Path(path).name or path,[])
        if not existing and getattr(panel.lib,'lesson_folder',None):
            from lesson_text import words
            name=words()[5]+' · '+tr('文件夹知识库')
        dlg=FolderDialog(panel,name,folders,existing,g)
        if dlg.exec()==QDialog.Accepted:
            selected=dlg.folders()
            if existing:items=groups.read(g)[1]
            current=configure(g,dlg.field.text().strip(),items,selected)
            panel.g=g
            if panel.active():panel.active().set_group(*current)
            panel.search.clear();panel.lib.tabs.setCurrentWidget(panel)
            if selected:panel.sync.request(g)
            else:panel.sync.status.pop(g,None)
            panel.reload()
            if getattr(panel.lib,'tour',None):panel.lib.tour.progress.event_done('managed' if existing else 'bound')
        dlg.deleteLater()
    except Exception as e:QMessageBox.warning(panel,tr('文件夹知识库'),str(e))

def menu(panel):
    g=panel.g
    if not g:return
    if g not in panel.bound:return bind(panel,True)
    m=QMenu(panel)
    refresh=m.addAction(tr('立即同步'))
    detach=m.addAction(tr('解除绑定，保留组内文件'))
    choice=m.exec(panel.folder_btn.mapToGlobal(QPoint(0,panel.folder_btn.height())))
    if choice==refresh:panel.sync.request(g,True);panel.preview()
    if choice==detach:
        with closing(groups.connect()) as db,db:db.execute('DELETE FROM folder_ai WHERE g=?',(g,))
        panel.sync.status.pop(g,None);panel.reload()
    m.deleteLater()

def from_cache(doc,config,offline=False):
    # The index points to existing encrypted page records, not duplicate PDF text.
    store=memory.Store(True,doc)
    try:
        from ai_offline import cached
        pinned=cached(store,doc,config,offline)
        if pinned is not None:return pinned
        keys=store.get(memory.digest('folder-pages',doc))
        # Older single-document reads only stored page records, without a manifest.
        if not keys and offline and store.db is not None:
            count=store.db.execute('SELECT count(*) FROM items WHERE k GLOB ?',(doc+':*',)).fetchone()[0]
            keys=[memory.digest('page1',doc,i,0) for i in range(count)]
        if not keys:return
        pages=[];notes=0
        for i,key in enumerate(keys,1):
            if key is None:continue
            entry=store.get(key)
            if not entry and not offline:return
            text,region,_=entry or ('',None,False)
            if region or offline:
                note=store.get(memory.digest('vision1',key,config,lang.code))
                if note:text+='\n[图片摘要，可能不完整] '+note;notes+=1
            if text.strip():pages.append((i,text))
        if pages:return pages,notes,len(keys)
    finally:store.close()


def rank(sources,data,query):
    import re
    words=re.findall(r'[a-z0-9_]+|[\u3400-\u9fff]+',query.casefold())
    terms=set(words)
    for word in words:
        if not word.isascii():terms.update(word[i:i+2] for i in range(len(word)-1))
    def score(i):
        filename=sources[i-1].path.stem.casefold()
        text='\n'.join(s.casefold() for _,s in data[i-1])
        return sum(min(8,len(t))**2*(min(3,text.count(t))+5*(t in filename)) for t in terms)
    available=[i for i,pages in enumerate(data,1) if pages]
    return set(sorted(available,key=score,reverse=True)[:8])
