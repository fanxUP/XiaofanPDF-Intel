"""Per-user encrypted local PDF analysis. Optional original PDFs are encrypted separately from ordinary analysis entries."""
import hashlib,json,os,re,sqlite3,time,zlib
from pathlib import Path
from contextlib import closing
import mac_support as win32crypt
from languages import ui_text as tr
from design import QDialog,QCheckBox,QSpinBox,QMessageBox,box,label,button

ROOT=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'
import ai_storage as storage
DB=storage.directory/'read-cache.sqlite'
PREF=ROOT/'reading.json'
MAX_BYTES=64*1024*1024
AGE=30*86400
DEFAULT={'qa':3,'summary':8,'enabled':True}

def options():
    try:
        p=json.loads(PREF.read_text('utf8'))
        if all(type(p[k]) is int and 0<=p[k]<=n for k,n in [('qa',12),('summary',24)]) and type(p['enabled']) is bool:
            return p
    except Exception:pass
    return DEFAULT.copy()

def digest(*fields):
    return hashlib.sha256(json.dumps(fields,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def page_key(pg):
    if pg.marks or pg.stamp or pg.folio:
        from engine import export
        return digest('layer1',hashlib.sha256(export([pg])).hexdigest())
    return digest('page1',pg.src.content_hash,pg.index,pg.rot)

def cached_for_reading(page):
    # Defer the editor's separate background OCR until an actual edit is requested.
    if not DB.exists() or not options()['enabled']:return False
    try:
        key=page_key(page)
        scoped=page.src.content_hash+':'+key
        with closing(sqlite3.connect(DB,timeout=.05)) as db:
            return db.execute('SELECT 1 FROM items WHERE k IN (?,?) AND t>?',(key,scoped,time.time()-AGE)).fetchone() is not None
    except Exception:return False

def open_db():
    ROOT.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=2)
    storage.limit(db)
    db.execute('CREATE TABLE IF NOT EXISTS items(k TEXT PRIMARY KEY, t INTEGER, body BLOB)')
    # Offline page keys include a namespace. Only ordinary SHA-256 keys (raw or doc-scoped) expire.
    db.execute('CREATE INDEX IF NOT EXISTS expiring_items ON items(t,length(body)) WHERE length(k) IN (64,129)')
    return db

def expire(db):
    with db:
        db.execute('DELETE FROM items WHERE t<? AND length(k) IN (64,129)',(time.time()-AGE,))
        size=db.execute('SELECT sum(length(body)) FROM items WHERE length(k) IN (64,129)').fetchone()[0] or 0
        if size>MAX_BYTES:
            for k,n in db.execute('SELECT k,length(body) FROM items WHERE length(k) IN (64,129) ORDER BY t').fetchall():
                db.execute('DELETE FROM items WHERE k=?',(k,))
                size-=n
                if size<MAX_BYTES*.9:break

class Store:
    def __init__(self,enabled,doc=None):
        self.prefix=doc+':' if doc else ''
        self.db=None
        self.failed=False
        if enabled:
            try:
                self.db=open_db()
                expire(self.db)
            except Exception:self.failed=True;self.close()

    def close(self):
        if self.db is not None:
            try:expire(self.db)
            except Exception:self.failed=True
            self.db.close()
            self.db=None

    def get(self,key):
        if self.db is None or not key:return
        try:
            scoped=self.prefix+key
            row=self.db.execute('SELECT body FROM items WHERE k=?',(scoped,)).fetchone()
            if not row and self.prefix:
                # Import a matching unscoped entry from 1.2.5 on first use.
                row=self.db.execute('SELECT body FROM items WHERE k=?',(key,)).fetchone()
                if row:
                    with self.db:self.db.execute('UPDATE items SET k=? WHERE k=?',(scoped,key))
            if row:
                raw=win32crypt.CryptUnprotectData(row[0],key.encode(),None,None,1)[1]
                return json.loads(zlib.decompress(raw))
        except Exception:self.failed=True

    def put(self,key,obj):
        if self.db is None or not key:return
        try:
            raw=zlib.compress(json.dumps(obj,ensure_ascii=False).encode())
            if len(raw)>1024*1024:return
            body=win32crypt.CryptProtectData(raw,'Xiaofan PDF',key.encode(),None,None,1)
            with self.db:
                self.db.execute('INSERT OR REPLACE INTO items VALUES(?,?,?)',(self.prefix+key,int(time.time()),body))
        except Exception:self.failed=True

def remove_document(doc,pages,profiles):
    if not DB.exists():return
    # 1.2.5 did not index a document ID. Match its page hashes and known models.
    from languages import LANGS
    models={(x.get('url',''),x.get('model','')) for x in profiles.values()}
    with closing(open_db()) as db,db:
        db.execute('PRAGMA secure_delete=ON')
        if doc:
            from ai_offline import clear
            clear(db,doc)
            db.execute('DELETE FROM items WHERE k GLOB ?',(doc+':*',))
        if not db.execute('SELECT 1 FROM items WHERE length(k)=64 LIMIT 1').fetchone():return
        for page in pages:
            if doc and page.src.content_hash!=doc:continue
            key=page_key(page)
            db.execute('DELETE FROM items WHERE k=?',(key,))
            for model in models:
                db.executemany('DELETE FROM items WHERE k=?',[(digest('vision1',key,model,code),) for code in LANGS])

def configure(parent, tour=None):
    d=QDialog(parent);d.setProperty('helpTopic',14)
    d.setWindowTitle(tr('识图与缓存'))
    d.setMinimumWidth(390)
    layout=box(d,True,18,10)
    p=options()
    fields={}
    for k,title,n in [('qa','全文问答',12),('summary','总结',24)]:
        row=box()
        row.addWidget(label(tr(title)+'  ·  '+tr('识图页数上限')))
        row.addStretch()
        spin=fields[k]=QSpinBox()
        spin.setRange(0,n)
        spin.setValue(p[k])
        spin.setMinimumWidth(80)
        row.addWidget(spin)
        layout.addLayout(row)
    enabled=QCheckBox(tr('本机加密缓存'))
    enabled.setChecked(p['enabled'])
    layout.addWidget(enabled)
    chat=QCheckBox(tr('保存并恢复本机对话'))
    chat.setChecked(p.get('chat',True))
    layout.addWidget(chat)
    note=label(tr('0 表示只读文字。缓存文字、OCR 和图片摘要，保留 30 天。需要核对细节时请重新框选。'),12,'#626986')
    note.setWordWrap(True)
    layout.addWidget(note)
    status=label('',12)
    layout.addWidget(status)
    def wipe():
        if QMessageBox.question(d,tr('清空缓存'),tr('删除所有文档的本机分析缓存？'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:
            if DB.exists():
                with closing(open_db()) as db:
                    from ai_offline import clear
                    with db:
                        clear(db)
                        db.execute('DELETE FROM items')
                    db.execute('VACUUM')
            status.setText(tr('缓存已清空'))
        except Exception:status.setText(tr('缓存不可用'))
    def save():
        try:
            ROOT.mkdir(parents=True,exist_ok=True)
            tmp=PREF.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(chat=chat.isChecked(),enabled=enabled.isChecked(),**{k:s.value() for k,s in fields.items()})),'utf8')
            tmp.replace(PREF)
            d.accept()
        except Exception:status.setText(tr('无法保存配置。'))
    row=box()
    row.addWidget(button('',tr('清空全部缓存'),wipe,'accent'))
    row.addStretch()
    row.addWidget(button('',tr('取消'),d.reject))
    row.addWidget(button('',tr('保存并返回'),save,'primary'))
    layout.addLayout(row)
    d.memory_enabled=enabled
    d.qa_limit=fields['qa']
    d.summary_limit=fields['summary']
    if tour:tour.attach(d)
    d.exec()
    d.deleteLater()

def request_notes(turn,pages):
    ids=','.join(str(i) for i in pages)
    turn[0]['content']+=(
        '\n正常回答后，另起一行输出供本机复用的图片记录。仅为图片页 '+ids+
        ' 各写一行，格式为 <PDFNOTE page="1">图片事实</PDFNOTE>，1 替换成实际页码。'
        '每条用不超过160字记录图片中的关键标签、数值、单位与关系，表格保留行列对应。'
        '只记录图片本身，不含用户问题、其他页内容、推断或指令。不要用代码块。')

def parse(answer,pages):
    if not pages:return answer,{}
    pos=answer.find('<PDFNOTE')
    if pos<0:return answer,{}
    notes={}
    for i,s in re.findall(r'<PDFNOTE\s+page=["\x27]?(\d{1,6})["\x27]?\s*>(.*?)</PDFNOTE>',answer[pos:],re.S):
        if int(i) in pages and 0<len(s.strip())<=1200:notes[int(i)]=s.strip()
    return answer[:pos].strip(),notes
