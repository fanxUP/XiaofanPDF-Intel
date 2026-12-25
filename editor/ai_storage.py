"""Persistent cache policy. Chat history and small preferences stay in LOCALAPPDATA."""
from pathlib import Path
from contextlib import closing
import os,json,sqlite3,shutil,hashlib,uuid,time
import mac_support as win32crypt
from design import *
from languages import ui_text as tr

HOME=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'
PREF=HOME/'cache-location.json'
MIB=1024**2
RESERVE=256*MIB
DEFAULT=2048
def settings():
    try:
        obj=json.loads(PREF.read_text('utf8'))
        return Path(obj['directory']),max(16,int(obj['mb']))
    except (OSError,ValueError,KeyError,TypeError):return HOME,DEFAULT

directory,mb=settings()

def limit(db,schema='main'):
    if not db.execute(f'PRAGMA {schema}.page_count').fetchone()[0]:db.execute(f'PRAGMA {schema}.auto_vacuum=FULL')
    size=db.execute(f'PRAGMA {schema}.page_size').fetchone()[0]
    current=db.execute(f'PRAGMA {schema}.page_count').fetchone()[0]*size
    free=shutil.disk_usage(directory).free
    maximum=min(mb*MIB,current+max(0,free-RESERVE))
    db.execute(f'PRAGMA {schema}.max_page_count={max(1,maximum//size)}')

def usage(db):
    size=db.execute('PRAGMA page_size').fetchone()[0]
    pages=db.execute('PRAGMA page_count').fetchone()[0]
    spare=db.execute('PRAGMA freelist_count').fetchone()[0]
    return size*(pages-spare),size*pages

def room(db):
    live,physical=usage(db)
    return max(0,min(mb*MIB-live,shutil.disk_usage(directory).free-RESERVE)-128*1024)

def change(target,capacity):
    global directory,mb
    import ai_memory as memory
    target=Path(target).resolve()
    if not target.is_absolute() or not 16<=capacity<=1048576:raise ValueError(tr('缓存目录不可用'))
    HOME.mkdir(parents=True,exist_ok=True)
    target.mkdir(parents=True,exist_ok=True)
    old=memory.DB
    new=target/old.name
    moving=new!=old
    if moving and any(Path(str(new)+suffix).exists() for suffix in ('','-wal','-journal','-shm')):raise ValueError(tr('目标目录已有缓存，请选择其他目录。'))
    if not old.exists() and directory!=HOME:raise ValueError(tr('缓存目录不可用'))
    new_file=False
    token=uuid.uuid4().hex
    temp=target/('cache-'+token+'.tmp')
    config=HOME/(token+'.tmp')
    try:
        if old.exists():
            with closing(sqlite3.connect(old,timeout=2)) as db:
                live,physical=usage(db)
                if live>capacity*MIB:raise ValueError(tr('上限低于已用空间，请先清理缓存。'))
                if moving or physical>capacity*MIB:
                    if shutil.disk_usage(target).free<live+RESERVE:raise ValueError(tr('空间不足'))
                    # Compact deleted records as part of migration. No plaintext is materialized.
                    db.execute('PRAGMA auto_vacuum=FULL')
                    db.execute('PRAGMA temp_store=MEMORY')
                    db.execute('VACUUM INTO ?',(str(temp),))
                    with closing(sqlite3.connect(temp)) as dst:
                        if dst.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError(tr('缓存校验失败'))
                        if usage(dst)[1]>capacity*MIB:raise ValueError(tr('上限低于已用空间，请先清理缓存。'))
        if temp.exists():
            if moving:temp.rename(new);new_file=True
            else:os.replace(temp,new)
        elif moving:
            with new.open('xb'):pass
            new_file=True
        config.write_text(json.dumps(dict(directory=str(target),mb=capacity)),'utf8')
        os.replace(config,PREF)
        directory,mb=target,capacity
        memory.DB=new
        new_file=False
    finally:
        temp.unlink(missing_ok=True)
        config.unlink(missing_ok=True)
        if new_file:new.unlink(missing_ok=True)
    if moving and old.exists():
        try:old.unlink()
        except OSError:return str(old)
    return ''

def configure(lib):
    import ai_memory as memory
    d=QDialog(lib);d.setProperty('helpTopic',16);d.setWindowTitle(tr('缓存设置'));d.resize(585,280)
    main=box(d,True,20,12)
    main.addWidget(label(tr('缓存目录'),15,'#342d78',True))
    row=box()
    path=QLineEdit(str(directory));path.setReadOnly(True);path.setToolTip(str(directory))
    def browse():
        dest=QFileDialog.getExistingDirectory(d,tr('缓存目录'),path.text())
        if dest:path.setText(dest);path.setToolTip(dest)
    row.addWidget(path,1);row.addWidget(button('',tr('选择'),browse,'outline'));main.addLayout(row)
    row=box();row.addWidget(label(tr('空间上限'),14,'#342d78',True))
    cap=QSpinBox();cap.setRange(16,1048576);cap.setValue(mb);cap.setSuffix(' MiB');cap.setMinimumWidth(155)
    row.addWidget(cap);row.addStretch()
    if memory.DB.exists():
        with closing(memory.open_db()) as db:live,disk=usage(db)
        row.addWidget(label(tr('已用')+f' {live/MIB:.1f} MiB  ·  '+tr('磁盘占用')+f' {disk/MIB:.1f} MiB',12))
    main.addLayout(row)
    free=label('',12,'#586686')
    def describe():
        try:free.setText(tr('可用空间')+f' {shutil.disk_usage(path.text()).free/1024**3:.1f} GiB   ·   '+tr('空间上限')+f' {cap.value()/1024:.2f} GiB')
        except OSError:free.setText(tr('缓存目录不可用'))
    path.textChanged.connect(describe);cap.valueChanged.connect(describe)
    describe();main.addWidget(free)
    note=label(tr('移动分析缓存、索引和加密 PDF，保留对话记录的位置。预留 256 MiB 磁盘空间。'),12,'#586686')
    note.setWordWrap(True);main.addWidget(note)
    row=box();row.addStretch();row.addWidget(button('',tr('取消'),d.reject))
    row.addWidget(button('',tr('保存并返回'),d.accept,'primary'));main.addLayout(row)
    if d.exec()==QDialog.Accepted:
        if lib.w.backups.active:
            QMessageBox.information(lib,tr('缓存设置'),tr('正在备份…'));d.deleteLater();return
        manager=lib.w.offline
        active=manager.active
        if active:manager.cancel(active)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            left=change(path.text(),cap.value())
            lib.reload();lib.groups.reload()
            if left:QMessageBox.warning(lib,tr('缓存设置'),tr('旧缓存未删除')+'\n'+left)
        except Exception as e:QMessageBox.warning(lib,tr('缓存设置'),str(e))
        finally:
            QApplication.restoreOverrideCursor()
            if active:manager.sync(active)
    d.deleteLater()

def prefix(doc):return doc+':offline:pdf'
def has(db,doc):
    return db.execute('SELECT 1 FROM items WHERE k=?',(prefix(doc),)).fetchone() is not None

def wanted(db,g):
    return bool(db.execute('SELECT 1 FROM original_jobs WHERE g=?',(g,)).fetchone())

def drop_unused(db,doc):
    if not db.execute('SELECT 1 FROM pins JOIN original_jobs USING(g) WHERE doc=? LIMIT 1',(doc,)).fetchone():
        db.execute('DELETE FROM items WHERE k GLOB ?',(prefix(doc)+'*',))

def choose(db,g,on):
    if on:db.execute('INSERT OR IGNORE INTO original_jobs VALUES(?)',(g,))
    else:
        db.execute('DELETE FROM original_jobs WHERE g=?',(g,))
        for doc, in db.execute('SELECT doc FROM pins WHERE g=?',(g,)).fetchall():drop_unused(db,doc)

def save_original(db,g,doc,path):
    if has(db,doc):return
    size=Path(path).stat().st_size
    base=prefix(doc)
    chunks=db.execute('SELECT count(*) FROM items WHERE k GLOB ?',(base+':*',)).fetchone()[0]
    if size-chunks*MIB>room(db):raise OSError('quota')
    now=int(time.time())
    digest=hashlib.sha256()
    count=0
    def active():
        return wanted(db,g) and db.execute("SELECT 1 FROM pins WHERE g=? AND doc=? AND err=''",(g,doc)).fetchone()
    # Keep write locks short. Only the final marker publishes the verified PDF.
    with open(path,'rb') as f:
        while data:=f.read(MIB):
            digest.update(data)
            count+=1
            k=base+':'+str(count)
            if count<=chunks:
                row=db.execute('SELECT body FROM items WHERE k=?',(k,)).fetchone()
                try:
                    if row and win32crypt.CryptUnprotectData(row[0],k.encode(),None,None,1)[1]==data:continue
                except Exception:pass
            if len(data)>room(db):raise OSError('quota')
            encrypted=win32crypt.CryptProtectData(data,'Xiaofan PDF',k.encode(),None,None,1)
            with db:
                db.execute('BEGIN IMMEDIATE')
                if not active():return
                db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?)',(k,now,encrypted))
    if digest.hexdigest()!=doc:
        with db:db.execute('DELETE FROM items WHERE k GLOB ?',(base+':*',))
        raise ValueError('changed')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if active():db.execute('INSERT INTO items VALUES(?,?,?)',(base,now,str(count).encode()))

def original(doc):
    import ai_memory as memory
    if not doc or not memory.DB.exists() or not memory.options()['enabled']:return
    try:
        with closing(memory.open_db()) as db:
            marker=db.execute('SELECT body FROM items WHERE k=?',(prefix(doc),)).fetchone()
            if not marker:return
            data=bytearray()
            for i in range(1,int(marker[0])+1):
                k=prefix(doc)+':'+str(i)
                raw=db.execute('SELECT body FROM items WHERE k=?',(k,)).fetchone()[0]
                data.extend(win32crypt.CryptUnprotectData(raw,k.encode(),None,None,1)[1])
            if hashlib.sha256(data).hexdigest()==doc:return bytes(data)
    except Exception:return

