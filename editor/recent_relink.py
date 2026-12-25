"""Match missing recent PDFs by their exact on-disk bytes, entirely locally."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
import os
import sqlite3
import stat
import base64
import recent_similarity as similarity

from PySide6.QtCore import QTimer, Qt, QByteArray
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QProgressBar
from design import box, label, button
from languages import ui_text as tr


def stamp(s):
    return s.st_size,s.st_mtime_ns,s.st_ino


def identity(path,stop=None):
    with path.open('rb') as f:
        before=stamp(os.fstat(f.fileno()))
        h=sha256()
        while True:
            if stop and stop.is_set():return None
            chunk=f.read(1024*1024)
            if not chunk:break
            h.update(chunk)
        if before!=stamp(os.fstat(f.fileno())) or before!=stamp(path.stat()):
            raise OSError('File changed during scan')
    return h.hexdigest(),before


def legacy(paths,stop):
    # Read only the existing document-id/path map. No chat content is read.
    import ai_archive
    import mac_support as win32crypt
    candidates=defaultdict(set)
    if not paths or not ai_archive.DB.is_file():return {}
    try:
        with closing(sqlite3.connect(ai_archive.DB.as_uri()+'?mode=ro',uri=True,timeout=.3)) as db:
            for digest,blob in db.execute('SELECT doc,path FROM files WHERE length(doc)=64'):
                if stop.is_set():return {}
                try:
                    raw=win32crypt.CryptUnprotectData(blob,digest.encode(),None,None,1)[1]
                    path=Path(raw.decode())
                    if path in paths:candidates[path].add(digest)
                except Exception:continue
    except sqlite3.Error:return {}
    return {p:next(iter(ids)) for p,ids in candidates.items() if len(ids)==1}


def exists(path):
    try:
        path.stat()
        return True
    except FileNotFoundError:return False
    except OSError:return None


class Scan:
    def __init__(self,root,entries,covers=None):
        self.root=Path(root)
        self.entries={p:r.copy() for p,r in entries.items()}
        self.stop=Event()
        self.count=self.skipped=self.unknown=self.total=0
        self.covers=covers or {}
        self.ratings={}
        self.candidate_hash={}
        self.features={}
        self.phase=False
        self.matches={}
        self.targets={}
        self.digests={}
        self.defaults={}
        self.failed=False

    def run(self):
        try:self.find()
        except Exception:self.failed=True

    def skip(self,error):
        self.skipped+=1

    def find(self):
        missing={}
        for p,r in self.entries.items():
            if self.stop.is_set():return
            present=exists(p)
            if present is False:missing[p]=r
            elif present is None:self.skipped+=1
        self.total=len(missing)
        self.targets={p:[] for p in missing}
        old={p for p,r in missing.items() if not r.get('sha256')}
        fallback=legacy(old,self.stop) if old else {}
        wanted=defaultdict(list)
        sizes=set()
        for p,r in missing.items():
            key=r.get('sha256') or fallback.get(p)
            if not key:
                self.unknown+=1
                continue
            self.digests[p]=key
            wanted[key].append(p)
            sizes.add(r.get('bytes'))
        if not missing:return
        candidates={}
        found=defaultdict(list)
        for folder,dirs,files in os.walk(self.root,onerror=self.skip,followlinks=False):
            if self.stop.is_set():return
            dirs[:]=[d for d in dirs if not (Path(folder)/d).is_junction()]
            for name in files:
                if self.stop.is_set():return
                if not name.lower().endswith('.pdf'):continue
                path=Path(folder)/name
                self.count+=1
                try:
                    info=path.lstat()
                    if not stat.S_ISREG(info.st_mode):continue
                    if path not in self.entries:candidates[path]=stamp(info)
                    if not wanted or (None not in sizes and info.st_size not in sizes):continue
                    result=identity(path,self.stop)
                    if not result:return
                    digest,snapshot=result
                    self.candidate_hash[path]=digest
                    if digest in wanted:
                        found[digest].append((path,snapshot))
                except OSError as ex:self.skip(ex)
        for digest,paths in wanted.items():
            if self.stop.is_set():return
            hits=sorted(path for path,_ in found[digest])
            for src in paths:self.targets[src]=hits
            if len(paths)==1 and len(hits)==1 and hits[0] not in self.entries:
                self.defaults[paths[0]]=hits[0]

        unresolved=[p for p in missing if not self.targets[p]]
        if not unresolved or self.stop.is_set():return
        self.phase=True
        self.count=0
        inks={p:similarity.ink(self.covers.get(p)) for p in unresolved}
        ranked={p:[] for p in unresolved}
        for dest,data in similarity.extract(candidates,self.stop):
            self.count+=1
            if not data:continue
            cover=similarity.ink(base64.b64decode(data.get('cover','')))
            for src in unresolved:
                rating=similarity.compare(src,missing[src],inks[src],dest,data,cover)
                if rating is None:continue
                group=ranked[src]
                group.append((rating[0],dest,rating[1],data))
                group.sort(key=lambda t:(-t[0],str(t[1])))
                del group[8:]
        for src,group in ranked.items():
            for score,dest,parts,data in group:
                if self.stop.is_set():return
                try:
                    if stamp(dest.stat())!=candidates[dest]:continue
                    if dest not in self.candidate_hash:
                        result=identity(dest,self.stop)
                        if not result:return
                        if result[1]!=candidates[dest]:continue
                        self.candidate_hash[dest]=result[0]
                except OSError:continue
                self.targets[src].append(dest)
                self.ratings[src,dest]=(score,parts)
                self.features[dest]=data

    def verify(self,selected):
        # Only a confirmed selection may produce an applicable match.
        self.phase=False
        self.matches.clear()
        self.count=0
        try:
            counts=Counter(selected.values())
            for src,dest in selected.items():
                if self.stop.is_set():return
                self.count+=1
                if (dest not in self.targets[src] or dest in self.entries or
                        counts[dest]!=1 or exists(src) is not False):
                    continue
                try:
                    if not stat.S_ISREG(dest.lstat().st_mode):continue
                    result=identity(dest,self.stop)
                    if not result:return
                    digest,snapshot=result
                    if digest==self.candidate_hash.get(dest):
                        self.matches[src]=(dest,digest,snapshot[0])
                except OSError:continue
        except Exception:self.failed=True

    def apply(self,panel):
        if self.failed or self.stop.is_set():return 0
        docs=panel.owner.documents
        history=panel.history
        previous=[]
        replacements={}
        for src,(dest,digest,size) in self.matches.items():
            item=history.entries.get(src)
            saved=self.entries[src]
            if not item or item['id']!=saved['id'] or dest in history.entries:continue
            if saved.get('sha256')!=item.get('sha256'):continue

            if src in panel.cleaning:continue
            key='recent/thumb/'+item['id']
            backup=bytes(history.cfg.value(key) or b'')
            score=self.ratings.get((src,dest),(100,{}))[0]
            previous.append(dict(old=item.copy(),new=str(dest),digest=digest,score=score,cover=base64.b64encode(backup).decode()))
            replacements[src]=dest
        if not replacements:return 0
        try:history.journal.add(previous)
        except Exception:
            QMessageBox.warning(panel,tr('关联历史'),tr('无法保存关联历史，操作已取消。'))
            return 0
        for src,dest in replacements.items():
            item=history.entries[src]
            key='recent/thumb/'+item['id']
            _,digest,size=self.matches[src]
            if (src,dest) in self.ratings:
                data=self.features[dest]
                history.cfg.remove(key)
                if data.get('cover'):history.cfg.setValue(key,QByteArray(base64.b64decode(data['cover'])))
                for field in ('sample','pages','locked'):
                    item.pop(field,None)
                    if field in data:item[field]=data[field]
            item.update(path=str(dest),sha256=digest,bytes=size)
            panel.states.pop(src,None)
            panel.pending.pop(src,None)
            panel.states[dest]='ok'
        if replacements:
            history.entries={replacements.get(p,p):r for p,r in history.entries.items()}
            history.commit()
            docs.closed=[(replacements.get(p,p),i,n,z) for p,i,n,z in docs.closed]
            for w in docs.windows:
                old=getattr(w,'reopen_path',None)
                if old in replacements:
                    if (old,replacements[old]) in self.ratings:
                        # The open editor still contains the previous revision.
                        # Its in-memory document and unsaved edits must be kept separate.
                        continue
                    w.batch_chain=getattr(w,'batch_chain',[])+[(old,replacements[old])]
                    w.reopen_path=replacements[old]
                    w.inputs.add(w.reopen_path)
                    w.filename=w.reopen_path.stem
                    if w.ai.library_path==old:w.ai.library_path=w.reopen_path
                    caption=(tr('已加密  ·  ') if w.password else '')+w.filename
                    w.title.setText(('●  ' if w.dirty else '')+w.title.fontMetrics().elidedText(caption,Qt.ElideMiddle,164))
                    w.title.setToolTip(str(w.reopen_path))
            docs.sync()
            panel.search.clear()
            panel.refresh()
        return len(replacements)


def undo(panel,batch=None,keys=None):
    history=panel.history
    cfg=history.cfg
    try:
        journal=history.journal
        if batch is None:batch=journal.latest()
        previous=[c for c in journal.rows(batch,history.entries) if not c['undone'] and (keys is None or c['key'] in keys)]
        changes=[c for c in previous if c['state']=='可撤销']
        if not changes:
            QMessageBox.information(panel,tr('关联历史'),tr('没有可撤销的记录'))
            return 0
        journal.mark(batch,[c['key'] for c in changes])
    except Exception:
        QMessageBox.warning(panel,tr('关联历史'),tr('无法保存关联历史，操作已取消。'))
        return 0
    restored={}
    for change in changes:
        old=change['old']
        src,dest=Path(old['path']),Path(change['new'])
        restored[dest]=src
        history.entries[dest]=old
        key='recent/thumb/'+old['id']
        cfg.remove(key)
        if change['cover']:cfg.setValue(key,QByteArray(base64.b64decode(change['cover'])))
        for p in (src,dest):
            panel.pending.pop(p,None)
            panel.states.pop(p,None)
            panel.cleaning.pop(p,None)
    history.entries={restored.get(p,p):r for p,r in history.entries.items()}
    history.commit()
    docs=panel.owner.documents
    docs.closed=[(restored.get(p,p),i,n,z) for p,i,n,z in docs.closed]
    # Never point an editor containing a different PDF at a missing original.
    for w in docs.windows:
        dest=getattr(w,'reopen_path',None)
        chain=getattr(w,'batch_chain',[])
        if dest in restored and chain and chain[-1]==(restored[dest],dest):
            w.reopen_path=restored[dest]
            w.filename=w.reopen_path.stem
            if w.ai.library_path==dest:w.ai.library_path=w.reopen_path
            w.title.setText(w.title.fontMetrics().elidedText(w.filename,Qt.ElideMiddle,164))
            w.title.setToolTip(str(w.reopen_path))
            chain.pop()
    docs.sync()
    panel.search.clear()
    panel.refresh()
    panel.check_files()
    if len(restored)<len(previous):
        QMessageBox.information(panel,tr('撤销关联'),tr('文件或记录已变化，已跳过 {n} 份。').format(n=len(previous)-len(restored)))

    return len(restored)

def start(panel):
    folder=QFileDialog.getExistingDirectory(panel,tr('选择查找范围（包括子文件夹）'))
    if not folder:return
    covers={p:bytes(panel.history.cfg.value('recent/thumb/'+r['id']) or b'') for p,r in panel.history.entries.items()}
    scan=Scan(folder,panel.history.entries,covers)
    if not wait_for(panel,scan,scan.run):return
    from relink_review import Review
    review=Review(panel,scan)
    accepted=review.exec()
    selected=review.selected()
    review.deleteLater()
    if not accepted or not selected:return
    if not wait_for(panel,scan,lambda:scan.verify(selected)):return
    changed=scan.apply(panel)
    lines=[tr('已重新关联 {n} 份，共 {total} 份失效记录。').format(n=changed,total=scan.total)]
    if changed<len(selected):lines.append(tr('文件或记录已变化，已跳过 {n} 份。').format(n=len(selected)-changed))
    if changed<scan.total:lines.append(tr('其余记录已保留，可手动重新定位。'))
    QMessageBox.information(panel,tr('批量重新关联'),'\n'.join(lines))


def wait_for(panel,scan,task):
    scan.count=0
    dialog=QDialog(panel)
    dialog.setWindowTitle(tr('批量重新关联'))
    dialog.setMinimumWidth(410)
    layout=box(dialog,True,22,12)
    status=label('',14)
    layout.addWidget(status)
    bar=QProgressBar()
    bar.setRange(0,0)
    layout.addWidget(bar)
    layout.addWidget(button('',tr('取消'),dialog.reject,'outline'))
    worker=Thread(target=task,daemon=True)
    timer=QTimer(dialog)
    def tick():
        status.setText((tr('正在比对相似度 · {n}') if scan.phase else tr('正在核对文件内容 · 已扫描 {n} 份 PDF')).format(n=scan.count))
        if not worker.is_alive():dialog.accept()
    timer.timeout.connect(tick)
    worker.start()
    timer.start(120)
    accepted=dialog.exec()
    timer.stop()
    dialog.deleteLater()
    if not accepted:
        scan.stop.set()
        return
    if scan.failed:
        QMessageBox.warning(panel,tr('批量重新关联'),tr('未能完成扫描，记录未更改。'))
        return
    return True
