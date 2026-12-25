import output_paths
"""Encrypted group metadata and source snapshots. Never store PDF bytes or credentials."""
from contextlib import closing
from pathlib import Path
import html,json,re,time,uuid,zlib
import mac_support as win32crypt
from design import *
from languages import ui_text as tr
import ai_archive
import ai_memory
import ai_folders as folders
from engine import save

def connect():
    db=ai_archive.connect()
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('CREATE TABLE IF NOT EXISTS groups_ai(g TEXT PRIMARY KEY,t INTEGER,body BLOB NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS group_turns(id INTEGER PRIMARY KEY,g TEXT REFERENCES groups_ai(g) ON DELETE CASCADE,body BLOB NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS group_order ON group_turns(g,id)')
    db.execute('CREATE TABLE IF NOT EXISTS folder_ai(g TEXT PRIMARY KEY REFERENCES groups_ai(g) ON DELETE CASCADE,body BLOB NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS backup_plans(g TEXT PRIMARY KEY REFERENCES groups_ai(g) ON DELETE CASCADE,body BLOB NOT NULL)')
    return db

def pack(g,data):
    return win32crypt.CryptProtectData(zlib.compress(json.dumps(data,ensure_ascii=False).encode()),
                                       'Xiaofan PDF',g.encode(),None,None,1)

def unpack(g,data):
    return json.loads(zlib.decompress(win32crypt.CryptUnprotectData(data,g.encode(),None,None,1)[1]))

def entries(items):
    return [(key,str(path)) for key,path in items]

def paths(items):
    return [(key,Path(path)) for key,path in items]

def create_id():return uuid.uuid4().hex

def write(g,name,items,turn=None):
    with closing(connect()) as db,db:
        db.execute('INSERT INTO groups_ai VALUES(?,?,?) ON CONFLICT(g) DO UPDATE SET t=excluded.t,body=excluded.body',
                   (g,time.time_ns(),pack(g,[name,entries(items)])))
        if not turn:folders.manual(db,g,items)
        if turn:
            q,a,refs=turn
            return db.execute('INSERT INTO group_turns(g,body) VALUES(?,?)',(g,pack(g,[q,a,sorted(refs),entries(items)]))).lastrowid

def read(g):
    with closing(connect()) as db:
        name,items=unpack(g,db.execute('SELECT body FROM groups_ai WHERE g=?',(g,)).fetchone()[0])
        turns=[]
        for key,raw in db.execute('SELECT id,body FROM group_turns WHERE g=? ORDER BY id',(g,)):
            q,a,valid,files=unpack(g,raw)
            turns.append((key,q,a,set(map(tuple,valid)),paths(files)))
    return name,paths(items),turns

def inventory():
    rows={}
    if not ai_archive.DB.exists():return rows
    with closing(connect()) as db:
        for g,t,body,n,b in db.execute("""SELECT a.g,a.t,a.body,count(h.id),coalesce(sum(length(h.body)),0)
            FROM groups_ai a LEFT JOIN group_turns h ON a.g=h.g GROUP BY a.g ORDER BY a.t DESC"""):
            try:name,files=unpack(g,body)
            except Exception:continue
            rows[g]=(name,paths(files),t/1e9,n,b+len(body))
    return rows

def delete(g,turn=None,whole=False):
    if whole:
        import ai_versions
        if ai_versions.plans().get(g,{}).get('background'):ai_versions.task(g,None)
    with closing(connect()) as db,db:
        if whole:db.execute('DELETE FROM groups_ai WHERE g=?',(g,))
        elif turn is None:db.execute('DELETE FROM group_turns WHERE g=?',(g,))
        else:db.execute('DELETE FROM group_turns WHERE g=? AND id=?',(g,turn))

def enabled():return ai_memory.options().get('chat',True)

def edit(parent,name,items):
    from toolbox import prompt_source,Cancelled
    d=QDialog(parent);d.setProperty('helpTopic',15)
    d.setWindowTitle(tr('编辑文档组'))
    d.resize(530,410)
    main=box(d,True,18,10)
    main.addWidget(label(tr('文档组名称'),14,'#362e72',True))
    title=QLineEdit(name)
    title.setMaxLength(120)
    main.addWidget(title)
    row=box()
    row.addWidget(label('PDF',14,'#362e72',True))
    row.addStretch()
    files=list(items)
    view=QListWidget()
    view.setSelectionMode(QAbstractItemView.ExtendedSelection)
    def refresh():
        view.clear()
        for key,path in files:
            item=QListWidgetItem(path.name+'     ·     '+path.parent.name)
            item.setToolTip(str(path))
            view.addItem(item)
        ok.setEnabled(bool(files and title.text().strip()))
        remove.setEnabled(False)
    def add():
        for path in QFileDialog.getOpenFileNames(d,tr('添加 PDF'),'','PDF (*.pdf)')[0]:
            try:
                src,_=prompt_source(d,path)
                key=src.content_hash
                idx=next((n for n,x in enumerate(files) if x[0]==key),len(files))
                files[idx:idx+1]=[(key,Path(path).resolve())]
            except Cancelled:continue
            except Exception as ex:QMessageBox.warning(d,tr('添加 PDF'),str(ex))
        refresh()
    def drop():
        for i in sorted((view.row(x) for x in view.selectedItems()),reverse=True):files.pop(i)
        refresh()
    row.addWidget(button('','＋ '+tr('添加 PDF'),add,'accent'))
    remove=button('',tr('移出文档组'),drop)
    row.addWidget(remove)
    main.addLayout(row);main.addWidget(view,1)
    note=label(tr('移除文件后保留旧对话及其引用，后续分析只使用组内文件。'),12,'#69728a')
    note.setWordWrap(True);main.addWidget(note)
    row=box();row.addStretch()
    row.addWidget(button('',tr('取消'),d.reject))
    ok=button('',tr('保存并返回'),d.accept,'primary')
    row.addWidget(ok);main.addLayout(row)
    for b in d.findChildren(QPushButton):b.setAutoDefault(False)
    view.itemSelectionChanged.connect(lambda:remove.setEnabled(bool(view.selectedItems())))
    title.textChanged.connect(lambda:ok.setEnabled(bool(files and title.text().strip())))
    refresh();title.selectAll();title.setFocus()
    result=(title.text().strip(),files) if d.exec()==QDialog.Accepted else None
    d.deleteLater()
    return result

def plain(answer,valid,files):
    from ai_multi import CITE,sources
    src=sources(files)
    def cite(m):
        i,p=map(int,m.groups())
        return '〔'+src[i-1].title+' · '+tr('第 {0} 页').format(p)+'〕' if (i,p) in valid and 0<i<=len(src) else tr('引用未核实')
    return CITE.sub(cite,answer)

def export_data(name,items,turns,kind):
    from ai_library import export_bytes
    from ai_multi import sources,refs
    records=[]
    for key,q,a,valid,files in turns:
        src=sources(files)
        reported=refs(a,valid)
        lines=[src[i-1].title+' · '+tr('第 {0} 页').format(p) for i,p in sorted(reported or valid) if 0<i<=len(src)]
        text=plain(a,valid,files)
        if files!=items:text=' · '.join(s.title for s in src)+'\n\n'+text
        if lines:text+='\n\n'+(tr('参考页') if reported else tr('模型未标注有效来源，以下仅为所用材料。'))+'\n'+'\n'.join(lines)
        records.append((key,q,text,[]))
    heading=name+'\n\n'+tr('当前组内文件')+'\n'+'\n'.join(s.title for s in sources(items))
    return export_bytes(heading,records,kind)

def export(parent,btn,name,items,turns):
    menu=QMenu(parent)
    word=menu.addAction('Word  ·  .docx')
    pdf=menu.addAction('PDF  ·  .pdf')
    choice=menu.exec(btn.mapToGlobal(QPoint(0,btn.height())))
    menu.deleteLater()
    if choice not in (word,pdf):return
    kind='docx' if choice==word else 'pdf'
    stem=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',name)[:85]
    dest=output_paths.save_file(parent,tr('导出'),stem+' - '+tr('AI 对话记录')+'.'+kind,kind.upper()+' (*.'+kind+')')[0]
    if not dest:return
    try:
        path=Path(dest).resolve()
        if path.suffix.lower()!='.'+kind or path.exists():raise ValueError(tr('请使用新的文件名。'))
        save(path,export_data(name,items,turns,kind))
        QMessageBox.information(parent,tr('导出'),tr('已保存至 ')+str(path))
    except Exception as e:QMessageBox.warning(parent,tr('导出'),str(e))

class Panel(QWidget):
    def __init__(self,lib):
        super().__init__()
        self.sync=lib.w.folder_sync
        self.sync.changed.connect(self.synced)
        self.lib=lib;self.g=None;self.turns=[]
        main=box(self,True,(0,8,0,0),10)
        self.search=QLineEdit()
        self.search.setPlaceholderText(tr('搜索组名、文件名、问题或回答'))
        self.search.setClearButtonEnabled(True)
        row=box()
        row.addWidget(self.search,1)
        from ai_backup import menu as backup_menu
        self.backup=button('',tr('备份与恢复')+' ▾',lambda:backup_menu(self),'outline')
        row.addWidget(self.backup)
        row.addWidget(button('',tr('＋ 文件夹知识库'),lambda:folders.bind(self),'accent'))
        main.addLayout(row)
        split=QSplitter()
        main.addWidget(split,1)
        self.table=t=QTableWidget(0,3)
        t.setHorizontalHeaderLabels([tr('文档组名称'),'PDF',tr('对话')])
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(50);t.setShowGrid(False)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        for i in (1,2):t.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
        split.addWidget(t)
        rhs=QWidget()
        col=box(rhs,True,(8,0,0,0),8)
        self.title=label('',16,'#383269',True);self.title.setMinimumWidth(0);self.title.setTextFormat(Qt.PlainText)
        self.info=label('',12,'#69728a')
        col.addWidget(self.title);col.addWidget(self.info)
        from ai_offline import Controls
        self.offline=Controls(self);col.addWidget(self.offline)
        self.view=QTextBrowser();self.view.setOpenLinks(False);self.view.setOpenExternalLinks(False)
        self.view.document().setDocumentMargin(16)
        self.view.anchorClicked.connect(self.link)
        col.addWidget(self.view,1)
        split.addWidget(rhs);split.setSizes([365,580])
        row=box()
        self.delete_btn=button('',tr('清理')+' ▾',self.choose,'remove')
        self.edit_btn=button('',tr('编辑文档组'),self.modify,'outline')
        self.export_btn=button('export',tr('导出')+' ▾',self.write,'outline')
        self.open_btn=button('ai',tr('继续提问'),self.resume,'primary')
        self.folder_btn=button('',tr('绑定文件夹'),lambda:folders.menu(self),'outline')
        self.manage_btn=button('',tr('管理文件夹'),lambda:folders.bind(self,True),'outline')
        row.addWidget(self.delete_btn);row.addWidget(self.folder_btn);row.addWidget(self.manage_btn);row.addStretch()
        for b in (self.edit_btn,self.export_btn,self.open_btn):row.addWidget(b)
        main.addLayout(row)
        self.timer=QTimer(self);self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.filter)
        self.search.textChanged.connect(lambda:self.timer.start(200))
        t.currentCellChanged.connect(self.preview)
        t.cellDoubleClicked.connect(lambda *_:self.resume())
        self.reload()

    def synced(self,g):
        if g not in self.bound:return
        self.bound.update(folders.bindings(g))
        pos=self.view.verticalScrollBar().value()
        if self.rows.get(g)!=inventory().get(g):self.reload()
        elif self.g==g:
            self.sync_info()
            self.show_turns(self.rows[g][1])
        self.view.verticalScrollBar().setValue(pos)

    def reload(self):
        self.bound=folders.bindings()
        self.rows=inventory()
        self.matches={}
        self.filter()

    def filter(self):
        query=self.search.text().strip().casefold()
        t=self.table;t.blockSignals(True);t.setRowCount(0)
        self.ids=[]
        for g,(name,files,ts,n,b) in self.rows.items():
            if query and query not in (name+' '+' '.join(p.name for _,p in files)).casefold():
                if g not in self.matches:
                    try:self.matches[g]='\n'.join(q+'\n'+a+'\n'+' '.join(p.name for _,p in past) for _,q,a,_,past in read(g)[2]).casefold()
                    except Exception:self.matches[g]=''
                if query not in self.matches[g]:continue
            j=len(self.ids);self.ids.append(g);t.insertRow(j)
            for i,value in enumerate((('▣  ' if g in self.bound else '')+name,str(len(files)),str(n))):
                item=QTableWidgetItem(value);item.setToolTip(name);t.setItem(j,i,item)
        t.blockSignals(False)
        if self.ids:t.setCurrentCell(self.ids.index(self.g) if self.g in self.ids else 0,0)
        self.preview()

    def preview(self,*args):
        j=self.table.currentRow()
        self.g=self.ids[j] if j>=0 else None
        self.title.clear();self.info.clear();self.turns=[]
        self.offline.refresh()
        for b in (self.delete_btn,self.edit_btn,self.open_btn):b.setEnabled(bool(self.g))
        self.manage_btn.setVisible(self.g in self.bound)
        self.folder_btn.setEnabled(bool(self.g))
        self.folder_btn.setText(tr('同步')+' ▾' if self.g in self.bound else tr('绑定文件夹'))
        self.folder_btn.setMinimumWidth(self.folder_btn.sizeHint().width()+8)
        self.export_btn.setEnabled(False)
        if not self.g:
            self.view.setPlainText(tr('暂无记录') if self.rows else tr('勾选至少两份 PDF，点击多文档问答创建文档组。'))
            return
        name,items,t,n,b=self.rows[self.g]
        self.title.setText(QFontMetrics(self.title.font()).elidedText(name,Qt.ElideRight,490))
        self.sync_info()
        self.show_turns(items)

    def sync_info(self):
        from ai_library import size
        name,items,t,n,b=self.rows[self.g]
        self.info.setText(time.strftime('%Y-%m-%d %H:%M',time.localtime(t))+'    ·    '+size(b))
        if self.g in self.bound:
            state=self.bound[self.g]
            msg=self.sync.status.get(self.g,tr('文件夹知识库'))
            self.info.setTextFormat(Qt.PlainText)
            self.info.setText(self.info.text()+'    ·    '+self.info.fontMetrics().elidedText(msg,Qt.ElideRight,265))
            self.info.setToolTip(msg)
        else:self.info.setToolTip('')

    def show_turns(self,items):
        from ai_multi import sources,rich
        state=self.bound.get(self.g)
        try:self.turns=read(self.g)[2]
        except Exception:
            self.view.setPlainText(tr('部分对话无法读取'));return
        self.export_btn.setEnabled(bool(self.turns))
        parts=['<b>'+tr('当前组内文件')+'</b><p>'+'<br>'.join(html.escape(x.title) for x in sources(items))+'</p>']
        if self.g in self.bound:
            labels=[]
            for path,sub in folders.roots(state):
                info=folders.report(state,path,sub)
                status,count,last=folders.summary(info)
                color='#b55216' if info['error'] else '#147660' if info['last'] else '#6256df'
                caption=html.escape(path)+(' · '+tr('包含子文件夹') if sub else '')
                labels.append(f'<p>{caption}<br><b style="color:{color}">{status}</b>　PDF {count}　'+tr('上次成功同步')+' '+last+'</p>')
            parts.insert(0,''.join(labels))
        for key,q,a,valid,files in self.turns:
            body=rich(a,sources(files),valid).replace('href="source:',f'href="past:{key}/')
            parts.append(f'<hr><p style="color:#5145bf"><b>{html.escape(q)}</b></p>'+body+
                         f'<p><a href="delete:{key}" style="color:#ad4355">{tr("删除本轮")}</a></p>')
        self.view.setHtml(''.join(parts))
        if self.search.text().strip():self.view.find(self.search.text().strip())

    def resume(self):
        if not self.g:return
        self.lib.group_id=self.g
        self.lib.group=self.rows[self.g][1]
        self.lib.accept()

    def write(self):
        name,items=self.rows[self.g][:2]
        export(self,self.export_btn,name,items,self.turns)

    def active(self):
        m=getattr(self.lib.w,'multi',None)
        return m if m and m.gid==self.g else None

    def modify(self):
        name,items=self.rows[self.g][:2]
        self.sync.editing=self.g
        try:result=edit(self,name,items)
        finally:self.sync.editing=None
        if not result:return
        try:
            write(self.g,*result)
            self.lib.w.offline.sync(self.g)
            if self.active():self.active().set_group(*result)
            self.reload()
        except Exception as e:QMessageBox.warning(self,tr('编辑文档组'),str(e))

    def link(self,url):
        if url.scheme()=='delete' and url.path().isdigit():self.remove(int(url.path()))
        if url.scheme()=='past' and re.fullmatch(r'\d+/\d+/\d+',url.path()):
            self.lib.group_jump=url
            self.resume()

    def choose(self):
        menu=QMenu(self)
        clear=menu.addAction(tr('清空组内对话'))
        drop=menu.addAction(tr('删除文档组'))
        choice=menu.exec(self.delete_btn.mapToGlobal(QPoint()))
        menu.deleteLater()
        if choice==drop:self.remove(whole=True)
        elif choice==clear:self.remove()

    def remove(self,turn=None,whole=False):
        title=tr('删除文档组' if whole else '删除本轮' if turn else '清空组内对话')
        prompt=html.escape(self.rows[self.g][0])+'\n'+title+'？\n'+tr('此操作无法撤销，不删除 PDF 原文件。')
        if QMessageBox.question(self,title,prompt,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:
            delete(self.g,turn,whole)
            if whole:self.lib.w.offline.remove(self.g)
            active=self.active()
            if active:
                if whole:
                    active.close();active.deleteLater();self.lib.w.multi=None
                else:active.restore()
            self.reload()
        except Exception as e:QMessageBox.warning(self,title,str(e))

