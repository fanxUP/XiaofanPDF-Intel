"""Per-user batch journal. Paths and restoration data are encrypted with Windows DPAPI."""
import json
import os
import sqlite3
import zlib
from contextlib import contextmanager, closing
from datetime import datetime
from pathlib import Path
import mac_support as win32crypt


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def protect(change):
    raw=zlib.compress(json.dumps(change,ensure_ascii=False).encode())
    return win32crypt.CryptProtectData(raw,'Xiaofan PDF',None,None,None,1)


def unpack(raw):
    return json.loads(zlib.decompress(win32crypt.CryptUnprotectData(raw,None,None,None,1)[1]))


class Journal:
    def __init__(self,cfg):
        self.path=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'/'relink-history.sqlite'
        if cfg.contains('recent/undo'):
            try:
                changes=json.loads(cfg.value('recent/undo'))
                if changes:
                    for c in changes:
                        c['score']=None
                    self.add(changes,legacy=True)
                cfg.remove('recent/undo')
                cfg.sync()
            except Exception:
                # Keep the old snapshot if migration failed.
                pass

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path,timeout=2)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY,created TEXT,legacy INTEGER UNIQUE)')
            db.execute('CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY,batch INTEGER NOT NULL,record TEXT NOT NULL,payload BLOB NOT NULL,undone TEXT)')
            db.execute('CREATE INDEX IF NOT EXISTS by_batch ON changes(batch)')
            db.execute('CREATE INDEX IF NOT EXISTS by_record ON changes(record,batch)')
            yield db

    def add(self,changes,legacy=False):
        if not changes:return
        with self.connect() as db:
            cur=db.execute('INSERT OR IGNORE INTO batches(created,legacy) VALUES(?,?)',
                           (None if legacy else now(),1 if legacy else None))
            if not cur.rowcount:return
            batch=cur.lastrowid
            db.executemany('INSERT INTO changes(batch,record,payload) VALUES(?,?,?)',
                           ((batch,c['old']['id'],protect(c)) for c in changes))
            return batch

    def batches(self):
        if not self.path.exists():return []
        with self.connect() as db:
            return db.execute('''SELECT b.id,b.created,count(*),count(c.undone)
                FROM batches b JOIN changes c ON c.batch=b.id
                GROUP BY b.id ORDER BY b.id DESC''').fetchall()

    def latest(self):
        if not self.path.exists():return None
        with self.connect() as db:
            return db.execute('SELECT max(batch) FROM changes WHERE undone IS NULL AND batch=(SELECT max(id) FROM batches)').fetchone()[0]

    def rows(self,batch,entries):
        with self.connect() as db:
            result=[]
            for key,raw,undone,later in db.execute('''SELECT c.id,c.payload,c.undone,
                EXISTS(SELECT 1 FROM changes d WHERE d.record=c.record AND d.batch>c.batch AND d.undone IS NULL)
                FROM changes c WHERE c.batch=? ORDER BY c.id''',(batch,)):
                change=unpack(raw)
                old=change['old']
                current=entries.get(Path(change['new']))
                if undone:state='已撤销'
                elif later:state='请先撤销后续关联'
                elif not current or current['id']!=old['id'] or current.get('sha256')!=change['digest']:
                    state='记录已变更或移除'
                elif Path(old['path']) in entries:state='原路径已占用'
                else:state='可撤销'
                result.append(dict(change,key=key,state=state,undone=undone))
            return result

    def mark(self,batch,keys):
        with self.connect() as db:
            time=now()
            for key in keys:
                cur=db.execute('UPDATE changes SET undone=? WHERE id=? AND batch=? AND undone IS NULL',(time,key,batch))
                if cur.rowcount!=1:raise ValueError('Batch changed')
