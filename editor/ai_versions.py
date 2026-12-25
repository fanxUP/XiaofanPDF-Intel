"""Encrypted version repository. Immutable blocks, transactional snapshots and retention."""
import os,sys,time,sqlite3,hashlib,json,hmac,re
from contextlib import closing,contextmanager
from pathlib import Path
import ai_backup as bk
import ai_groups as groups
import ai_memory as mem
import ai_folders as folders
from languages import ui_text as tr
from design import *

def plans():
    if not groups.ai_archive.DB.exists():return {}
    with closing(groups.connect()) as db:
        return {g:groups.unpack(g,body) for g,body in db.execute('SELECT g,body FROM backup_plans')}

def save(g,p):
    with closing(groups.connect()) as db,db:
        db.execute('INSERT OR REPLACE INTO backup_plans VALUES(?,?)',(g,groups.pack(g,p)))

def filename(g,p):
    return Path(p['directory'])/('Xiaofan-'+g+'.xfhistory')

class Vault:
    def __init__(self,db,password,g=None):
        self.db=db
        db.execute('PRAGMA trusted_schema=OFF')
        fresh=not db.execute('SELECT 1 FROM sqlite_master').fetchone()
        if fresh:
            bk.ensure(g)
            db.execute('PRAGMA auto_vacuum=FULL')
        if g:db.execute('BEGIN IMMEDIATE')
        else:db.execute('BEGIN')
        if fresh:
            db.execute('CREATE TABLE metadata(salt BLOB,owner BLOB)')
            db.execute('CREATE TABLE blocks(k TEXT PRIMARY KEY,data BLOB NOT NULL)')
            db.execute('CREATE TABLE snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT,data BLOB NOT NULL)')
            salt=os.urandom(16)
        else:
            salt,owner=db.execute('SELECT salt,owner FROM metadata').fetchone()
            bk.ensure(len(salt)==16)
        keys=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000,64)
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.aes=AESGCM(keys[:32]);self.mac=keys[32:]
        if fresh:db.execute('INSERT INTO metadata VALUES(?,?)',(salt,self.seal('xfhistory-1',g.encode())))
        else:
            source=self.open('xfhistory-1',owner).decode()
            bk.ensure(not g or g==source)
        self.ids=[]
        self.added=0

    def seal(self,key,data):
        nonce=os.urandom(12)
        return nonce+self.aes.encrypt(nonce,data,key.encode())

    def open(self,key,data):
        return self.aes.decrypt(data[:12],data[12:],key.encode())

    def write(self,value):
        raw=value if isinstance(value,bytes) else bk.encode(value)
        bk.ensure(len(raw)<=bk.MAX)
        k=hmac.digest(self.mac,raw,'sha256').hex()
        if not self.db.execute('SELECT 1 FROM blocks WHERE k=?',(k,)).fetchone():
            blob=self.seal(k,raw)
            self.db.execute('INSERT INTO blocks VALUES(?,?)',(k,blob))
            self.added+=len(blob)
        self.ids.append(k)

    def manifest(self,n):
        row=self.db.execute('SELECT data FROM snapshots WHERE id=?',(n,)).fetchone()
        bk.ensure(row)
        return json.loads(self.open('snapshot/'+str(n),row[0]))

    def versions(self):
        return [row[0] for row in self.db.execute('SELECT id FROM snapshots ORDER BY id DESC')]

    def read(self,binary=False):
        return self.block(next(self.records),binary)

    def path_id(self,path):
        return hmac.digest(self.mac,os.path.normcase(str(path)).encode(),'sha256').hex()

    def block(self,key,binary=False):
        row=self.db.execute('SELECT data FROM blocks WHERE k=?',(key,)).fetchone()
        bk.ensure(row)
        raw=self.open(key,row[0])
        return raw if binary else json.loads(raw)

    def prune(self,keep):
        versions=self.versions()
        if len(versions)<=keep:return
        used=set()
        for n in versions[:keep]:used.update(self.manifest(n)['ids'])
        existing={row[0] for row in self.db.execute('SELECT k FROM blocks')}
        bk.ensure(used<=existing)
        self.db.executemany('DELETE FROM snapshots WHERE id=?',[(n,) for n in versions[keep:]])
        self.db.executemany('DELETE FROM blocks WHERE k=?',((k,) for k in existing-used))

@contextmanager
def vault(path,password,g=None):
    uri=Path(path).absolute().as_uri()+('?mode=rwc' if g else '?mode=ro')
    with closing(sqlite3.connect(uri,uri=True,timeout=3)) as db,db:
        yield Vault(db,password,g)

def snapshot(g,p,progress=lambda *args:None):
    name,items,turns=groups.read(g)
    if not items:raise ValueError(tr('组内文件不足'))
    keep=int(p['keep'])
    bk.ensure(1<=keep<=365)
    with vault(filename(g,p),p['password'],g) as out,closing(bk.pin.connect()) as db:
        versions=out.versions()
        prev=out.manifest(versions[0]) if versions else {}
        parts={}
        out.write([name,bk.portable(items)])
        for i,(doc,path) in enumerate(items):
            def tick():progress(i,len(items),path.name)
            tick()
            start=len(out.ids)
            ready=bool(db.execute('SELECT 1 FROM checkpoints WHERE doc=? AND ready=1',(doc,)).fetchone())
            saved=prev.get('parts',{}).get(doc)
            # A matching SHA-256 means both the original and its complete OCR can be reused.
            if saved:
                a,b,ready=saved
                out.ids.extend(prev['ids'][a:b])
            else:
                try:bk.core(out,db,doc,path,tick)
                except bk.Cancelled:raise
                except Exception as e:raise ValueError(path.name+' · '+str(e)) from e
            parts[doc]=[start,len(out.ids),ready]
            bk.extras(out,db,doc,tick)
        for _,q,a,refs,files in turns:out.write([q,a,sorted(refs),bk.portable(files)])
        out.write(None);out.write('END')
        # A damaged repository must not advance or rotate if any reused block is missing.
        for k in set(out.ids):
            bk.ensure(out.db.execute('SELECT 1 FROM blocks WHERE k=?',(k,)).fetchone())
        changed=prev.get('ids')!=out.ids
        if changed:
            manifest=dict(ids=out.ids,parts=parts,locations={doc:out.path_id(path) for doc,path in items},name=name,created=time.time(),docs=len(items),turns=len(turns),added=out.added)
            n=out.db.execute("INSERT INTO snapshots(data) VALUES(x'')").lastrowid
            out.db.execute('UPDATE snapshots SET data=? WHERE id=?',(out.seal('snapshot/'+str(n),bk.encode(manifest)),n))
        out.prune(keep)
        return changed,out.added

def recover(path,n,password,progress=lambda *args:None,selection=None):
    with vault(path,password) as repo:
        if selection is not None:
            from ai_preview import Catalog
            return Catalog(repo,n).restore(selection,progress)
        repo.records=iter(repo.manifest(n)['ids'])
        return bk.restore_stream(repo,lambda:next(repo.records,None) is None,progress)

def listing(path,password):
    with vault(path,password) as repo:
        result=[]
        for n in repo.versions():
            data=repo.manifest(n)
            result.append((n,data['created'],data['name'],data['docs'],data['turns'],data['added']))
        return result

def due(p,now):
    return p['enabled'] and now>=p['next'] and now>=p.get('retry',0)

def message(e):
    from cryptography.exceptions import InvalidTag
    if isinstance(e,InvalidTag):return tr('密码错误或备份包已损坏')
    return str(e) or type(e).__name__

def execute(g,force=False,scan=False):
    p=plans().get(g)
    if not p or not force and not due(p,time.time()):return 0
    try:
        if not mem.options()['enabled']:raise ValueError(tr('请先开启本机加密缓存'))
        if scan:
            state=folders.bindings(g).get(g)
            if state and folders.commit(g,state,folders.scan(state)) is None:raise ValueError(tr('请重新同步'))
        changed,added=snapshot(g,p)
        now=time.time()
        p.update(last=now,error='',retry=0,added=added,changed=changed)
        if now>=p['next']:
            period=p['hours']*3600
            p['next']+=period*(1+int((now-p['next'])//period))
        code=0
    except Exception as e:
        p.update(error=message(e)[:400],retry=time.time()+600)
        code=1
    # Respect settings changes and deletions made during a long-running job.
    with closing(groups.connect()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT body FROM backup_plans WHERE g=?',(g,)).fetchone()
        if row and groups.unpack(g,row[0])['revision']==p['revision']:
            db.execute('UPDATE backup_plans SET body=? WHERE g=?',(groups.pack(g,p),g))
    return code

def command():
    return [] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]

def task(g,p,preview=False):
    if p.get('background'):raise ValueError('macOS')

def worker(arg):
    import mac_support
    mode,_,g=arg.partition(':')
    if not re.fullmatch('[0-9a-f]{32}',g):return 2
    if mode=='background':
        p=plans().get(g)
        if not p or not p.get('background'):return 0
        editor=mac_support.lock('Local\\XiaofanPDF-OSS-Scheduler')
        if not editor:return 0
    mutex=mac_support.lock('Local\\XiaofanPDF-OSS-History-'+g)
    if not mutex:return 0
    return execute(g,mode=='now',mode=='background')

class Scheduler(QObject):
    updated=Signal()
    def __init__(self,w):
        super().__init__(w)
        import mac_support
        self.mutex=mac_support.lock('Local\\XiaofanPDF-OSS-Scheduler')
        self.w=w
        self.active=None
        self.failure={}
        self.proc=QProcess(self)
        self.proc.setStandardOutputFile(QProcess.nullDevice())
        self.proc.setStandardErrorFile(QProcess.nullDevice())
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.failed)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.check)
        self.timer.start(60000)
        QTimer.singleShot(3500,self,self.check)
        QApplication.instance().aboutToQuit.connect(self.stop)

    def check(self):
        if self.active or getattr(self.w.offline,'transferring',False):return
        try:
            for g,p in plans().items():
                if due(p,time.time()) and time.time()>self.failure.get(g,(0,''))[0]:
                    self.start(g);return
        except Exception:pass

    def start(self,g,force=False):
        if self.active or getattr(self.w.offline,'transferring',False):return False
        self.active=g
        self.failure.pop(g,None)
        self.updated.emit()
        def ready(result,error):
            if self.active!=g:return
            if error:
                self.failure[g]=(time.time()+600,str(error))
                self.finished(1);return
            self.proc.start(sys.executable,command()+['--history-worker',('now:' if force else 'auto:')+g])
        if folders.bindings(g):self.w.folder_sync.request(g,callback=ready)
        else:ready(True,None)
        return True

    def failed(self,err):
        if err==QProcess.FailedToStart:self.finished(-1)

    def finished(self,code,*args):
        g=self.active
        self.active=None
        if not g:return
        if code and g not in self.failure:
            self.failure[g]=(time.time()+600,tr('备份失败'))
        self.updated.emit()
        QTimer.singleShot(300,self,self.check)

    def stop(self):
        self.timer.stop()
        self.active=None
        if self.proc.state()!=QProcess.NotRunning:
            self.proc.kill();self.proc.waitForFinished(3000)

def stamp(t):
    return time.strftime('%Y-%m-%d %H:%M:%S',time.localtime(t)) if t else '—'

def configure(panel):
    g=panel.g
    scheduler=panel.lib.w.backups
    p=plans().get(g,{})
    d=QDialog(panel);d.setProperty('helpTopic',17)
    title=tr('定时与增量备份')
    d.setWindowTitle(title);d.resize(568,395)
    main=box(d,True,20,12)
    heading=label('',17,'#383269',True);heading.setTextFormat(Qt.PlainText)
    heading.setText(heading.fontMetrics().elidedText(panel.rows[g][0],Qt.ElideMiddle,480))
    main.addWidget(heading)
    enable=QCheckBox(tr('启用自动备份'));enable.setChecked(p.get('enabled',False))
    main.addWidget(enable)
    row=box()
    directory=QLineEdit(p.get('directory',''));directory.setReadOnly(True)
    directory.setPlaceholderText(tr('备份目录'))
    def browse():
        folder=QFileDialog.getExistingDirectory(d,tr('备份目录'),directory.text())
        if folder:directory.setText(folder);directory.setToolTip(folder)
    row.addWidget(directory,1);row.addWidget(button('',tr('选择'),browse,'outline'));main.addLayout(row)
    row=box()
    row.addWidget(label(tr('备份周期')))
    count=QSpinBox();count.setRange(1,365)
    unit=QComboBox()
    for text,h in [('小时',1),('天',24),('周',168)]:unit.addItem(tr(text),h)
    hours=p.get('hours',24)
    unit.setCurrentIndex(2 if hours%168==0 else 1 if hours%24==0 else 0)
    count.setValue(hours//unit.currentData())
    row.addWidget(count);row.addWidget(unit);row.addStretch()
    row.addWidget(label(tr('保留版本数')))
    keep=QSpinBox();keep.setRange(1,365);keep.setValue(p.get('keep',10));row.addWidget(keep)
    main.addLayout(row)
    background=QCheckBox(tr('关闭编辑器后继续备份（Windows 计划任务，需登录）'))
    background.setChecked(False);background.hide()
    enable.toggled.connect(background.setEnabled);background.setEnabled(enable.isChecked())
    main.addWidget(background)
    note=label(tr('首次启用立即备份。无变化不新增版本，超出数量自动清理最旧版本。'),12,'#69728a')
    note.setWordWrap(True);main.addWidget(note)
    info=label('',13,'#5145ba');info.setTextFormat(Qt.PlainText);info.setWordWrap(True)
    main.addWidget(info);main.addStretch()
    row=box()
    previous=button('',tr('恢复历史版本'),lambda:history(panel,g),'outline')
    row.addWidget(previous);row.addStretch()
    def apply(now=False):
        nonlocal p
        try:
            if scheduler.active:return
            folder=directory.text()
            if not folder and not enable.isChecked() and not now and not p:d.reject();return
            if not folder:raise ValueError(tr('备份目录'))
            if (now or enable.isChecked()) and not mem.options()['enabled']:raise ValueError(tr('请先开启本机加密缓存'))
            current=plans().get(g,{})
            period=count.value()*unit.currentData()
            moved=Path(folder)!=Path(current.get('directory',''))
            if (now or enable.isChecked()) and not Path(folder).is_dir():raise ValueError(tr('备份目录')+' · '+folder)
            new=dict(current,directory=folder,enabled=enable.isChecked(),keep=keep.value(),
                     hours=period,background=background.isChecked() and enable.isChecked(),revision=groups.create_id())
            if moved:
                pw=bk.ask(d,title,not filename(g,new).exists())
                if not pw:return
                if filename(g,new).exists():listing(filename(g,new),pw)
                new.update(password=pw,last=0,error='',retry=0)
            if moved or not current.get('enabled'):new['next']=int(time.time())
            elif period!=current.get('hours'):new['next']=int(time.time())+period*3600
            if new['background'] or current.get('background'):
                try:task(g,new)
                except Exception as e:
                    QMessageBox.warning(d,title,tr('Windows 计划任务设置失败')+'\n'+str(e));return
            save(g,new);p=new
            if now or due(p,time.time()):scheduler.start(g,now)
            refresh()
            if not now:d.accept()
        except Exception as e:QMessageBox.warning(d,title,message(e))
    run=button('',tr('立即备份'),lambda:apply(True),'outline')
    ok=button('',tr('保存设置'),lambda:apply(False),'primary')
    row.addWidget(run);row.addWidget(ok);main.addLayout(row)
    def refresh():
        current=plans().get(g,{})
        busy=bool(scheduler.active)
        ok.setEnabled(not busy);run.setEnabled(not busy)
        previous.setEnabled(bool(current) and not busy)
        if scheduler.active==g:info.setText(tr('正在备份…'));return
        if not current:info.setText('备份密码在本机加密保存。 / Backup passwords are encrypted locally.');return
        status=tr('上次备份')+'  '+stamp(current.get('last'))
        if current.get('last'):
            from ai_library import size
            status+='  ·  '+(tr('新增')+' '+size(current['added']) if current['changed'] else tr('无变化'))
        if current['enabled']:status+='\n'+tr('下次备份')+'  '+stamp(max(current['next'],current.get('retry',0)))
        err=current.get('error') or scheduler.failure.get(g,(0,''))[1]
        if err:status+='\n'+tr('备份失败')+' · '+err
        info.setText(status);info.setToolTip(str(filename(g,current)))
    scheduler.updated.connect(refresh)
    try:refresh();d.exec()
    finally:
        scheduler.updated.disconnect(refresh)
        d.deleteLater()

def history(panel,g=None):
    if not mem.options()['enabled']:
        QMessageBox.information(panel,tr('恢复历史版本'),tr('请先开启本机加密缓存'));return
    g=g or panel.g
    p=plans().get(g)
    title=tr('恢复历史版本')
    def choose():
        return QFileDialog.getOpenFileName(panel,title,p['directory'] if p else '','Xiaofan PDF (*.xfhistory)')[0]
    path=str(filename(g,p)) if p else choose()
    while path:
        try:
            password=p['password'] if p and Path(path)==filename(g,p) else bk.ask(panel,title,False)
            if not password:return
            versions=listing(path,password)
        except Exception as e:
            QMessageBox.warning(panel,title,message(e))
            path=choose();continue
        d=QDialog(panel);d.setProperty('helpTopic',18);d.setWindowTitle(title);d.resize(645,420)
        main=box(d,True,18,10)
        if versions:
            caption=label('',16,'#383269',True);caption.setTextFormat(Qt.PlainText)
            caption.setText(caption.fontMetrics().elidedText(versions[0][2],Qt.ElideMiddle,540))
            main.addWidget(caption)
        row=box()
        file=label('',13);file.setTextFormat(Qt.PlainText)
        file.setText(file.fontMetrics().elidedText(path,Qt.ElideMiddle,395));file.setToolTip(path)
        row.addWidget(file,1);row.addWidget(button('',tr('选择'),lambda:d.done(2),'outline'))
        main.addLayout(row)
        t=QTableWidget(len(versions),4)
        t.setHorizontalHeaderLabels([tr('备份时间'),'PDF',tr('对话'),tr('新增')])
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(40)
        from ai_library import size
        for i,(n,when,name,docs,turns,added) in enumerate(versions):
            for j,value in enumerate([f'#{n}   '+stamp(when),docs,turns,size(added)]):
                cell=QTableWidgetItem(str(value));cell.setToolTip(name);t.setItem(i,j,cell)
        if versions:t.selectRow(0)
        main.addWidget(t)
        tip=label(tr('恢复为独立文档组，保留已有资料。原文件夹需重新绑定。'),12,'#69728a')
        tip.setWordWrap(True);main.addWidget(tip)
        row=box();row.addStretch();row.addWidget(button('',tr('取消'),d.reject))
        def preview():
            idx=t.currentRow()
            if idx<0:return
            from ai_preview import open_preview
            try:
                selection=open_preview(d,path,password,versions[idx][0],g)
                if selection:d.selection=selection;d.done(3)
            except Exception as e:QMessageBox.warning(d,title,message(e))
        t.cellDoubleClicked.connect(lambda *_:preview())
        ok=button('',tr('恢复全部'),d.accept,'outline');ok.setEnabled(bool(versions));row.addWidget(ok)
        inspect=button('',tr('预览与选择恢复'),preview,'primary');inspect.setEnabled(bool(versions));row.addWidget(inspect)
        main.addLayout(row)
        action=d.exec();index=t.currentRow();d.deleteLater()
        if action==2:path=choose();continue
        if action in (1,3) and index>=0:
            bk.transfer(panel,None,(path,versions[index][0],getattr(d,'selection',None)),password,title)
        return
