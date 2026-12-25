"""Portable password-protected knowledge-base snapshots. No paths are extracted."""
import os,json,hashlib,sqlite3,time,re,tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path
import mac_support as win32crypt
import ai_groups as groups
import ai_offline as pin
import ai_memory as mem
import ai_storage as storage
from design import *
from languages import ui_text as tr

MAGIC=b'XF-KB\x01'
MAX=64*1024**2
HASH=re.compile('[0-9a-f]{64}')

class Cancelled(Exception):pass

def ensure(ok):
    if not ok:raise ValueError(tr('密码错误或备份包已损坏'))

def encode(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()

class Stream:
    """Fresh salt per file. Position-bound AEAD records, including mandatory end."""
    def __init__(self,f,password,writing):
        self.f=f
        if writing:
            header=MAGIC+os.urandom(16)
            f.write(header)
        else:
            header=f.read(len(MAGIC)+16)
            ensure(len(header)==len(MAGIC)+16 and header.startswith(MAGIC))
        self.header=header
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.aes=AESGCM(hashlib.pbkdf2_hmac('sha256',password.encode(),header[-16:],600000,32))
        self.i=0

    def nonce(self):
        self.i+=1
        return self.i.to_bytes(12,'big')

    def write(self,obj):
        data=obj if isinstance(obj,bytes) else encode(obj)
        ensure(len(data)<=MAX)
        raw=self.aes.encrypt(self.nonce(),data,self.header)
        self.f.write(len(raw).to_bytes(4,'big'))
        self.f.write(raw)

    def read(self,binary=False):
        n=int.from_bytes(self.f.read(4),'big')
        ensure(16<=n<=MAX+16)
        raw=self.f.read(n)
        ensure(len(raw)==n)
        data=self.aes.decrypt(self.nonce(),raw,self.header)
        return data if binary else json.loads(data)

def portable(items):
    return [[doc,path.name] for doc,path in items]

def chunks(db,doc,path):
    base=storage.prefix(doc)
    marker=db.execute('SELECT body FROM items WHERE k=?',(base,)).fetchone()
    if marker:
        for i in range(1,int(marker[0])+1):
            k=base+':'+str(i)
            raw=db.execute('SELECT body FROM items WHERE k=?',(k,)).fetchone()
            ensure(raw)
            yield win32crypt.CryptUnprotectData(raw[0],k.encode(),None,None,1)[1]
    else:
        with path.open('rb') as f:
            while data:=f.read(storage.MIB):yield data

def document(out,db,doc,path,tick):
    core(out,db,doc,path,tick)
    extras(out,db,doc,tick)

def core(out,db,doc,path,tick):
    ready=db.execute('SELECT total,blank FROM checkpoints WHERE doc=? AND ready=1 AND total=n',(doc,)).fetchone()
    pdfdata=None if ready else bytearray()
    digest=hashlib.sha256()
    for part in chunks(db,doc,path):
        tick()
        digest.update(part)
        if pdfdata is not None:pdfdata.extend(part)
        out.write(part)
    if digest.hexdigest()!=doc:raise ValueError(tr('原件已变化，请先同步知识库'))
    out.write(b'')
    if ready:
        out.write(ready)
        for i in range(ready[0]+1):
            tick()
            out.write(pin.get(db,doc,i))
    else:
        # Fill only missing pages locally, including groups never pinned for offline use.
        import pymupdf as mu
        pages=[]
        counts=Counter()
        with mu.open(stream=pdfdata,filetype='pdf') as pdf,closing(mem.Store(True,doc)) as store:
            if pdf.needs_pass or not len(pdf):raise ValueError(tr('加密 PDF'))
            for i,page in enumerate(pdf):
                tick()
                k=mem.digest('page1',doc,i,0)
                try:text,k=pin.get(db,doc,i+1)
                except ValueError:text=pin.extract(page,store,k)
                pages.append([text,k])
                counts.update(pin.terms(text))
        out.write([len(pages),sum(not text.strip() for text,k in pages)])
        out.write({w:min(3,c) for w,c in counts.items()})
        for page in pages:out.write(page)

def extras(out,db,doc,tick):
    for key,body in db.execute('SELECT k,body FROM items WHERE k GLOB ? AND length(k)=129 ORDER BY k',(doc+':*',)):
        tick()
        suffix=key[65:]
        ensure(HASH.fullmatch(suffix))
        out.write([suffix,groups.unpack(suffix,body)])
    out.write(None)
    history,failed=groups.ai_archive.records(doc)
    ensure(not failed)
    for _,q,a,refs in history:out.write([q,a,sorted(refs)])
    out.write(None)

def backup(g,path,password,progress=lambda *args:None):
    path=Path(path)
    if path.exists():raise ValueError(tr('请使用新的文件名。'))
    name,items,turns=groups.read(g)
    if not items:raise ValueError(tr('组内文件不足'))
    tmp=tempfile.NamedTemporaryFile(dir=path.parent,suffix='.tmp',delete=False)
    try:
        with tmp,closing(pin.connect()) as db:
            out=Stream(tmp,password,True)
            out.write([name,portable(items)])
            for i,(doc,src) in enumerate(items):
                try:document(out,db,doc,src,lambda:progress(i,len(items),src.name))
                except Cancelled:raise
                except Exception as e:raise ValueError(src.name+' · '+str(e)) from e
            for _,q,a,refs,files in turns:
                progress(len(items),len(items),name)
                out.write([q,a,sorted(refs),portable(files)])
            out.write(None)
            out.write('END')
            tmp.flush()
            os.fsync(tmp.fileno())
        Path(tmp.name).rename(path)
    finally:Path(tmp.name).unlink(missing_ok=True)
    return g

def local(files,g):
    result=[]
    for doc,name in files:
        ensure(HASH.fullmatch(doc) and name and Path(name).name==name and not re.search(r'[\\/:*?"<>|\x00-\x1f]',name)
               and name not in ('.','..') and not Path(name).is_reserved())
        result.append([doc,str(mem.ROOT/'Imported'/g/doc[:12]/name)])
    return result

def restore_doc(stream,db,doc,path,tick):
    base=storage.prefix(doc)
    now=int(time.time())
    digest=hashlib.sha256()
    count=0
    def insert(key,body):
        db.execute('INSERT OR IGNORE INTO cache.items VALUES(?,?,?)',(key,now,body))
    while part:=stream.read(True):
        tick()
        ensure(len(part)<=storage.MIB)
        digest.update(part)
        count+=1
        k=base+':'+str(count)
        if not db.execute('SELECT 1 FROM cache.items WHERE k=?',(k,)).fetchone():
            insert(k,win32crypt.CryptProtectData(part,'Xiaofan PDF',k.encode(),None,None,1))
    ensure(count and digest.hexdigest()==doc)
    insert(base,str(count).encode())
    total,blank=stream.read()
    ensure(0<=blank<=total and total>0)
    for i in range(total+1):
        tick()
        obj=stream.read()
        if i:ensure(isinstance(obj[0],str) and obj[1]==mem.digest('page1',doc,i-1,0))
        else:ensure(isinstance(obj,dict))
        k=pin.key(doc,i)
        insert(k,groups.pack(k,obj))
    db.execute('INSERT OR REPLACE INTO cache.checkpoints VALUES(?,?,?,1,?)',(doc,total,total,blank))
    while (entry:=stream.read()) is not None:
        tick()
        key,obj=entry
        ensure(HASH.fullmatch(key))
        insert(doc+':'+key,groups.pack(key,obj))
    existing=Counter(encode(groups.unpack(doc,r[0])) for r in db.execute('SELECT body FROM turns WHERE doc=?',(doc,)))
    while (turn:=stream.read()) is not None:
        tick()
        q,a,refs=turn
        ensure(isinstance(q,str) and isinstance(a,str) and all(type(p)==int for p in refs))
        identity=encode(turn)
        if existing[identity]:existing[identity]-=1
        else:db.execute('INSERT INTO turns(doc,body) VALUES(?,?)',(doc,groups.pack(doc,turn)))
    encrypted=win32crypt.CryptProtectData(path.encode(),'Xiaofan PDF',doc.encode(),None,None,1)
    db.execute('INSERT OR IGNORE INTO files VALUES(?,?,?)',(doc,encrypted,now))

def restore(path,password,progress=lambda *args:None):
    with open(path,'rb') as f:
        return restore_stream(Stream(f,password,False),lambda: not f.read(1),progress)

def restore_stream(stream,finished,progress):
    import ai_library
    g=groups.create_id()
    name,files=stream.read()
    ensure(isinstance(name,str) and files)
    items=local(files,g)
    ensure(len(dict(items))==len(items))
    names={r[0] for r in groups.inventory().values()}
    original=name
    i=1
    while name in names:
        i+=1
        name=f'{original} ({i})'
    with closing(pin.connect()):pass
    with closing(groups.connect()):pass
    # Both SQLite files commit together. No source-machine paths or credentials.
    with closing(ai_library.connect()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO groups_ai VALUES(?,?,?)',(g,time.time_ns(),groups.pack(g,[name,items])))
        db.execute('INSERT INTO cache.offline_jobs VALUES(?,0)',(g,))
        db.execute('INSERT INTO cache.original_jobs VALUES(?)',(g,))
        for i,(doc,p) in enumerate(items):
            db.execute("INSERT INTO cache.pins VALUES(?,?,'')",(g,doc))
            restore_doc(stream,db,doc,p,lambda:progress(i,len(items),Path(p).name))
        while (turn:=stream.read()) is not None:
            progress(len(items),len(items),name)
            q,a,refs,past=turn
            ensure(isinstance(q,str) and isinstance(a,str) and all(type(j)==type(p)==int and 1<=j<=len(past) and p>0 for j,p in refs))
            db.execute('INSERT INTO group_turns(g,body) VALUES(?,?)',(g,groups.pack(g,[q,a,refs,local(past,g)])))
        ensure(stream.read()=='END' and finished())
    return g

class Transfer(QThread):
    update=Signal(int,int,str)
    def __init__(self,args):
        super().__init__()
        self.args=args
        self.error=''
        self.result=None
        self.last=None

    def report(self,i,n,name):
        if self.isInterruptionRequested():raise Cancelled()
        if i!=self.last:
            self.update.emit(i,n,name)
            self.last=i

    def run(self):
        from cryptography.exceptions import InvalidTag
        try:
            g,path,password=self.args
            if isinstance(path,tuple):
                from ai_versions import recover
                self.result=recover(*path[:2],password,self.report,selection=path[2] if len(path)>2 else None)
                return
            self.result=backup(g,path,password,self.report) if g else restore(path,password,self.report)
        except Cancelled:pass
        except InvalidTag:self.error=tr('密码错误或备份包已损坏')
        except Exception as e:
            self.error=tr('空间不足') if getattr(e,'sqlite_errorcode',None)==sqlite3.SQLITE_FULL else str(e) or type(e).__name__
        finally:self.args=None

def ask(panel,title,writing):
    d=QDialog(panel);d.setProperty('helpTopic',17);d.setWindowTitle(title);d.setMinimumWidth(455)
    main=box(d,True,20,12)
    tip=label(tr('包含当前 PDF、索引、分析缓存和相关对话。密码无法找回。' if writing else '恢复为独立文档组，保留已有资料。原文件夹需重新绑定。'),14)
    tip.setWordWrap(True);main.addWidget(tip)
    fields=[]
    for prompt in (['备份密码（至少 8 位）','再次输入密码'] if writing else ['备份密码']):
        field=QLineEdit();field.setEchoMode(QLineEdit.Password)
        field.setPlaceholderText(tr(prompt))
        main.addWidget(field);fields.append(field)
    row=box();row.addStretch();row.addWidget(button('',tr('取消'),d.reject))
    ok=button('',title,d.accept,'primary');ok.setDefault(True);ok.setEnabled(False)
    row.addWidget(ok);main.addLayout(row)
    def check():
        ok.setEnabled(len(fields[0].text())>=8 and fields[0].text()==fields[-1].text())
    for f in fields:f.textChanged.connect(check)
    password=fields[0].text() if d.exec()==QDialog.Accepted else None
    d.deleteLater()
    return password

def launch(panel,g):
    title=tr('备份当前知识库' if g else '恢复知识库')
    if not mem.options()['enabled']:
        QMessageBox.information(panel,title,tr('请先开启本机加密缓存'));return
    filt='Xiaofan PDF (*.xfkb)'
    if g:
        stem=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',panel.rows[g][0])[:75]
        import output_paths
        path=output_paths.save_file(panel,title,stem+time.strftime('-%Y%m%d-%H%M%S.xfkb'),filt)[0]
    else:path=QFileDialog.getOpenFileName(panel,title,'',filt)[0]
    if not path:return
    if g and not path.lower().endswith('.xfkb'):path+='.xfkb'
    password=ask(panel,title,bool(g))
    if not password:return
    transfer(panel,g,path,password,title)

def transfer(panel,g,path,password,title):
    manager=panel.lib.w.offline
    sync=panel.sync
    if sync.active or sync.pending or panel.lib.w.backups.active:
        QMessageBox.information(panel,title,tr('正在同步，请稍后重试'));return
    sync.transferring=manager.transferring=True
    active=manager.active
    if active:manager.cancel(active)
    job=Transfer((g,path,password))
    class Progress(QDialog):
        def reject(self):
            if job.isRunning():
                job.requestInterruption()
                cancel.setEnabled(False)
            else:super().reject()
    d=Progress(panel);d.setProperty('helpTopic',17);d.setWindowTitle(title);d.setMinimumWidth(420)
    layout=box(d,True,20,12)
    msg=label(title,14);msg.setTextFormat(Qt.PlainText);layout.addWidget(msg)
    bar=QProgressBar();bar.setRange(0,0);layout.addWidget(bar)
    cancel=button('',tr('取消'),d.reject);layout.addWidget(cancel,0,Qt.AlignRight)
    def report(i,n,name):
        bar.setRange(0,n);bar.setValue(i)
        msg.setText(f'{min(i+1,n)} / {n}   '+msg.fontMetrics().elidedText(name,Qt.ElideMiddle,305))
    job.update.connect(report)
    job.finished.connect(d.accept)
    try:
        job.start();d.exec();job.wait()
    finally:
        sync.transferring=manager.transferring=False
        if active:manager.sync(active)
        manager.launch()
        d.deleteLater()
    if job.error:QMessageBox.warning(panel,title,job.error)
    elif job.result:
        if not g:
            panel.search.clear();panel.g=job.result
            panel.lib.reload();panel.reload()
        QMessageBox.information(panel,title,tr('已保存至 ')+path if g else tr('恢复完成，可继续提问'))

def menu(panel):
    m=QMenu(panel)
    save=m.addAction(tr('备份当前知识库'));save.setEnabled(bool(panel.g and panel.rows[panel.g][1]))
    load=m.addAction(tr('恢复知识库'))
    m.addSeparator()
    schedule=m.addAction(tr('定时与增量备份'));schedule.setEnabled(bool(panel.g))
    versions=m.addAction(tr('恢复历史版本'))
    action=m.exec(panel.backup.mapToGlobal(QPoint(0,panel.backup.height())))
    m.deleteLater()
    if action and getattr(panel.lib,'tour',None):
        panel.lib.tour.progress.event_done('menu', 'save' if action==save else 'schedule' if action==schedule else 'history' if action==versions else 'load')
    if action in (save,load):launch(panel,panel.g if action==save else None)
    if action in (schedule,versions):
        import ai_versions
        if action==schedule:ai_versions.configure(panel)
        else:ai_versions.history(panel)
