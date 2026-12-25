"""Completed PDF chat turns, encrypted for the current Windows account."""
import json,sqlite3,zlib
from contextlib import closing
import mac_support as win32crypt
import ai_memory as memory

DB=memory.ROOT/'dialogues.sqlite'

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=.5)
    db.execute('PRAGMA secure_delete=ON')
    db.execute('CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, doc TEXT NOT NULL, body BLOB NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS doc_order ON turns(doc,id)')
    return db

def save(doc,turn):
    if not doc:return
    question,answer,refs=turn
    raw=json.dumps([question,answer,sorted(refs)],ensure_ascii=False).encode()
    body=win32crypt.CryptProtectData(zlib.compress(raw),'Xiaofan PDF',doc.encode(),None,None,1)
    with closing(connect()) as db,db:
        db.execute('INSERT INTO turns(doc,body) VALUES(?,?)',(doc,body))

def records(doc):
    records=[]
    failed=False
    if doc and DB.exists():
        with closing(connect()) as db:
            for key,body in db.execute('SELECT id,body FROM turns WHERE doc=? ORDER BY id',(doc,)):
                try:
                    raw=win32crypt.CryptUnprotectData(body,doc.encode(),None,None,1)[1]
                    question,answer,refs=json.loads(zlib.decompress(raw))
                    records.append((key,question,answer,set(refs)))
                except Exception:failed=True
    return records,failed

def load(doc):
    rows,failed=records(doc)
    return [r[1:] for r in rows],failed

def remove(doc):
    if doc and DB.exists():
        with closing(connect()) as db,db:
            db.execute('DELETE FROM turns WHERE doc=?',(doc,))

def context(history):
    messages=[]
    for question,answer,refs in history[-2:]:
        if not refs:continue
        messages.extend([dict(role='user',content=question[:400]),
                         dict(role='assistant',content=answer[:900])])
    return messages
