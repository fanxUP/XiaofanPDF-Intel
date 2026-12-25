import output_paths
"""Local inventory. Paths are encrypted; searchable text stays in memory."""
from contextlib import closing
from pathlib import Path
import time,html,re,io
import mac_support as win32crypt
import ai_archive as archive
import ai_groups
import ai_memory as memory
from languages import ui_text as tr
from design import *
from engine import save

def connect():
    db=archive.connect()
    db.execute('CREATE TABLE IF NOT EXISTS files(doc TEXT PRIMARY KEY,path BLOB,t INTEGER)')
    db.execute('ATTACH DATABASE ? AS cache',(str(memory.DB),))
    memory.storage.limit(db,'cache')
    db.execute('CREATE TABLE IF NOT EXISTS cache.items(k TEXT PRIMARY KEY,t INTEGER,body BLOB)')
    db.execute('PRAGMA cache.secure_delete=ON')
    return db

def remember(doc,path,update=False):
    if not doc or not path or not (archive.DB.exists() or memory.DB.exists()):return
    try:
        with closing(connect()) as db,db:
            if not db.execute('SELECT 1 FROM turns WHERE doc=? UNION ALL SELECT 1 FROM cache.items WHERE k GLOB ? LIMIT 1',(doc,doc+':*')).fetchone():
                db.execute('DELETE FROM files WHERE doc=?',(doc,))
                return
            raw=win32crypt.CryptProtectData(str(path).encode(),'Xiaofan PDF',doc.encode(),None,None,1)
            if update:db.execute('INSERT OR REPLACE INTO files VALUES(?,?,?)',(doc,raw,int(time.time())))
            else:
                db.execute('INSERT OR IGNORE INTO files VALUES(?,?,0)',(doc,raw))
                db.execute('UPDATE files SET path=? WHERE doc=?',(raw,doc))
    except Exception:pass

def size(n):
    if n<1024:return f'{n} B'
    if n<1048576:return f'{n/1024:.1f} KB'
    return f'{n/1048576:.1f} MB'

def inventory():
    if memory.DB.exists():
        with closing(memory.open_db()) as db:memory.expire(db)
    with closing(connect()) as db,db:
        rows={doc:[n,b,0,0,None] for doc,n,b in db.execute('SELECT doc,count(*),sum(length(body)) FROM turns GROUP BY doc')}
        for doc,b,t in db.execute("""SELECT CASE WHEN length(k)=64 THEN '' ELSE substr(k,1,64) END AS d,
                                   sum(length(body)),max(t) FROM cache.items GROUP BY d"""):
            row=rows.setdefault(doc,[0,0,0,0,None])
            row[2]=b;row[3]=t
        for doc,encrypted,t in db.execute('SELECT doc,path,t FROM files').fetchall():
            if doc not in rows:
                db.execute('DELETE FROM files WHERE doc=?',(doc,))
                continue
            rows[doc][3]=max(rows[doc][3],t)
            try:rows[doc][4]=Path(win32crypt.CryptUnprotectData(encrypted,doc.encode(),None,None,1)[1].decode())
            except Exception:pass
    return dict(sorted(rows.items(),key=lambda pair:pair[1][3],reverse=True))

def purge(docs,chat,cache,turn=None):
    with closing(connect()) as db:
        with db:
            for doc in docs:
                if chat:
                    if turn is None:db.execute('DELETE FROM turns WHERE doc=?',(doc,))
                    else:db.execute('DELETE FROM turns WHERE doc=? AND id=?',(doc,turn))
                if cache:
                    if doc:
                        from ai_offline import clear
                        clear(db,doc,'cache')
                        db.execute('DELETE FROM cache.items WHERE k GLOB ?',(doc+':*',))
                    else:db.execute('DELETE FROM cache.items WHERE length(k)=64')
                if not db.execute('SELECT 1 FROM turns WHERE doc=? UNION ALL SELECT 1 FROM cache.items WHERE k GLOB ? LIMIT 1',(doc,doc+':*')).fetchone():
                    db.execute('DELETE FROM files WHERE doc=?',(doc,))
        for schema in ('main','cache'):
            try:
                if db.execute(f'PRAGMA {schema}.freelist_count').fetchone()[0]:db.execute(f'VACUUM {schema}')
            except Exception:pass

def clean(s):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]','',s)

def export_bytes(name,turns,kind):
    title=tr('AI 对话记录')
    blocks=[(title,18,'30296B'),(name,12,'586680')]
    for n,(_,q,a,refs) in enumerate(turns,1):
        blocks.extend([(f'{n:02}   /   '+tr('提问'),11,'594DD0'),(q,11,'25294C'),(tr('小范 AI 助手'),11,'167468'),(a,11,'24283E')])
        if refs:blocks.append((tr('参考页')+'   '+', '.join(map(str,sorted(refs))),9,'646D84'))
    if kind=='docx':
        from docx import Document
        from docx.shared import Pt,RGBColor,Mm
        from docx.oxml.ns import qn
        out=io.BytesIO()
        doc=Document()
        sec=doc.sections[0]
        sec.page_width=Mm(210);sec.page_height=Mm(297)
        sec.left_margin=sec.right_margin=Mm(21)
        for s,pt,color in blocks:
            p=doc.add_paragraph()
            p.paragraph_format.space_after=Pt(7)
            p.paragraph_format.keep_with_next=color in ('594DD0','167468')
            run=p.add_run(clean(s))
            run.font.name='Calibri'
            run._element.rPr.rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
            run.font.size=Pt(pt)
            run.font.color.rgb=RGBColor.from_string(color)
            run.bold=color in ('30296B','594DD0','167468')
        doc.save(out)
        return out.getvalue()
    buf=QBuffer();buf.open(QIODevice.WriteOnly)
    writer=QPdfWriter(buf)
    writer.setResolution(144)
    writer.setTitle(title)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(2,2,2,2))
    doc=QTextDocument()
    doc.setDefaultFont(QFont('Microsoft YaHei',11))
    doc.setHtml(''.join(f'<p style="white-space:pre-wrap;font-size:{pt}pt;color:#{color};margin-bottom:9pt">{html.escape(clean(s))}</p>' for s,pt,color in blocks))
    doc.print_(writer)
    del writer
    return bytes(buf.data())

class Library(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w
        self.group=[]
        self.group_id=None
        self.group_jump=None
        self.selection=set()
        self.resize(1010,660)
        self.setWindowTitle(tr('AI 记录与缓存'))
        self.setStyleSheet("""
        QTableWidget,QTextBrowser{background:white;border:1px solid #dfe2ef;border-radius:10px;outline:0}
        QTableWidget::item{padding:5px;border-bottom:1px solid #eff0f8}
        QTableWidget::item:selected{background:#efedff;color:#4434ad}
        QHeaderView::section{background:#f0f2fa;color:#545d79;padding:8px;border:0}
        QPushButton#remove{color:#b33e4c}""")
        main=box(self,True,20,12)
        row=box()
        row.addWidget(label(tr('AI 记录与缓存'),20,'#25264b',True))
        row.addStretch()
        self.stats=label('',12,'#65728b')
        row.addWidget(self.stats)
        self.storage_btn=button('',tr('缓存设置'),lambda:memory.storage.configure(self),'outline')
        row.addWidget(self.storage_btn)
        self.new_folder=button('',tr('＋ 文件夹知识库'),lambda:ai_groups.folders.bind(self.groups),'outline')
        row.addWidget(self.new_folder);main.addLayout(row)
        self.tabs=QTabWidget()
        self.tabs.setStyleSheet('QTabWidget::pane{border:0} QTabBar::tab{padding:8px 18px;color:#566280;background:transparent;border-bottom:2px solid #dedff0} QTabBar::tab:selected{color:#5145c9;border-bottom:2px solid #6056ef}')
        main.addWidget(self.tabs,1)
        single=QWidget()
        self.tabs.addTab(single,tr('单文档'))
        main=box(single,True,(0,8,0,0),10)
        self.search=QLineEdit()
        self.search.setPlaceholderText(tr('搜索文件名、路径、问题或回答'))
        self.search.setClearButtonEnabled(True)
        main.addWidget(self.search)
        split=QSplitter()
        main.addWidget(split,1)
        left=QWidget()
        col=box(left,True,(0,0,6,0),8)
        split.addWidget(left)
        self.table=t=QTableWidget(0,4)
        t.setHorizontalHeaderLabels(['PDF',tr('对话'),tr('缓存'),tr('合计')])
        t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(48)
        t.setShowGrid(False);t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        for i in (1,2,3):t.horizontalHeader().setSectionResizeMode(i,QHeaderView.ResizeToContents)
        col.addWidget(t,1)
        row=box()
        self.all=QCheckBox(tr('全选'))
        self.all.clicked.connect(self.mark)
        row.addWidget(self.all)
        self.count=label('',12)
        row.addWidget(self.count);row.addStretch()
        self.remove=button('',tr('清理')+' ▾',self.choose,'remove')
        row.addWidget(self.remove)
        self.multi=button('ai',tr('多文档问答'),self.launch_multi,'primary')
        row.addWidget(self.multi)
        self.multi.setToolTip(tr('请至少勾选两份 PDF'))
        col.addLayout(row)
        right=QWidget()
        col=box(right,True,(6,0,0,0),8)
        split.addWidget(right)
        self.name=label('',16,'#383269',True)
        self.name.setMinimumWidth(1)
        self.info=label('',12,'#626981');self.info.setWordWrap(True)
        col.addWidget(self.name);col.addWidget(self.info)
        self.view=QTextBrowser()
        self.view.setOpenLinks(False);self.view.setOpenExternalLinks(False)
        self.view.document().setDocumentMargin(16)
        self.view.anchorClicked.connect(self.link)
        col.addWidget(self.view,1)
        row=box()
        self.export=button('export',tr('导出')+' ▾',self.export_menu,'outline')
        row.addWidget(self.export)
        self.locate=button('',tr('关联 PDF'),lambda:self.open_pdf(True),'accent')
        row.addWidget(self.locate)
        row.addStretch()
        self.openbtn=button('',tr('继续提问'),self.open_pdf,'primary')
        row.addWidget(self.openbtn);col.addLayout(row)
        split.setSizes([465,505])
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.filter)
        self.search.textChanged.connect(lambda:self.timer.start(200))
        t.currentCellChanged.connect(self.preview)
        t.itemChanged.connect(self.checked)
        t.cellDoubleClicked.connect(lambda *_:self.open_pdf())
        self.reload(w.ai.document)
        self.groups=ai_groups.Panel(self)
        self.tabs.addTab(self.groups,tr('多文档对话'))
        self.tabs.currentChanged.connect(lambda i:self.stats.setVisible(i==0))
        self.tabs.currentChanged.connect(lambda i:self.new_folder.setVisible(i==0))
        for b in self.findChildren(QPushButton):b.setAutoDefault(False)

    def title(self,doc):
        path=self.rows[doc][4]
        if path:
            if path.name.casefold() in self.repeated:return path.parent.name+'/'+path.name
            return path.name
        return tr('待关联 PDF')+' · '+doc[:8] if doc else tr('旧版未分类缓存')

    def reload(self,prefer=None):
        self.rows=inventory()
        names=[row[4].name.casefold() for row in self.rows.values() if row[4]]
        self.repeated={name for name in set(names) if names.count(name)>1}
        self.selection.clear()
        self.matches={}
        disk=sum(p.stat().st_size for p in (archive.DB,memory.DB) if p.exists())
        self.stats.setText(f"PDF  {len(self.rows)-int('' in self.rows)}     ·     "+tr('对话')+f"  {sum(r[0] for r in self.rows.values())}     ·     "+tr('磁盘占用')+'  '+size(disk))
        self.filter(prefer)

    def filter(self,prefer=None):
        text=self.search.text().strip().casefold()
        t=self.table
        t.blockSignals(True);t.setRowCount(0)
        self.ids=[]
        for doc,(n,b,c,ts,path) in self.rows.items():
            if text and text not in (self.title(doc)+' '+str(path or '')).casefold():
                if not n:continue
                if doc not in self.matches:
                    self.matches[doc]='\n'.join(q+'\n'+a for q,a,_ in archive.load(doc)[0]).casefold()
                if text not in self.matches[doc]:continue
            j=len(self.ids);self.ids.append(doc);t.insertRow(j)
            for i,s in enumerate((self.title(doc),str(n),size(c),size(c+b))):
                item=QTableWidgetItem(s)
                if i==0:item.setCheckState(Qt.Checked if doc in self.selection else Qt.Unchecked)
                item.setToolTip(str(path or self.title(doc))+'\n'+tr('对话')+'  '+size(b)+'   ·   '+tr('缓存')+'  '+size(c))
                t.setItem(j,i,item)
        t.blockSignals(False)
        if self.ids:t.setCurrentCell(self.ids.index(prefer) if prefer in self.ids else 0,0)
        self.preview()
        self.checked()

    def preview(self,*args):
        j=self.table.currentRow()
        self.doc=self.ids[j] if 0<=j<len(self.ids) else None
        self.records=[];self.view.clear()
        for btn in (self.openbtn,self.locate):btn.setEnabled(bool(self.doc))
        self.export.setEnabled(False)
        self.name.clear();self.info.clear()
        if self.doc is None:
            self.view.setPlainText(tr('暂无记录'));return
        n,b,c,ts,path=self.rows[self.doc]
        name=self.title(self.doc)
        self.name.setText(QFontMetrics(self.name.font()).elidedText(name,Qt.ElideMiddle,385))
        self.name.setToolTip(str(path or name))
        self.name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        date=time.strftime('%Y-%m-%d %H:%M',time.localtime(ts))+'    ·    ' if ts else ''
        self.info.setText(date+tr('对话')+'  '+size(b)+'    ·    '+tr('缓存')+'  '+size(c))
        self.records,failed=archive.records(self.doc)
        self.export.setEnabled(bool(self.records))
        parts=[]
        if failed:parts.append(html.escape(tr('部分对话无法读取')))
        for i,(key,q,a,refs) in enumerate(self.records,1):
            parts.append(f'<p><b style="color:#5442c4">{i:02}　{html.escape(q).replace(chr(10),"<br>")}</b></p>')
            parts.append('<p>'+html.escape(a).replace('\n','<br>')+'</p>')
            pages=tr('参考页')+' '+', '.join(map(str,sorted(refs))) if refs else ''
            parts.append(f'<p style="color:#788097;font-size:11px">{pages}　<a href="remove:{key}" style="color:#a34f62">{tr("删除本轮")}</a></p><hr>')
        self.view.setHtml(''.join(parts) or tr('暂无对话'))
        if self.search.text().strip():self.view.find(self.search.text().strip())

    def marked(self):
        return [doc for i,doc in enumerate(self.ids) if self.table.item(i,0).checkState()==Qt.Checked]

    def mark(self,on):
        self.table.blockSignals(True)
        for i in range(len(self.ids)):self.table.item(i,0).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.table.blockSignals(False)
        self.checked()

    def checked(self,*args):
        docs=self.marked()
        self.selection.difference_update(self.ids)
        self.selection.update(docs)
        self.multi.setEnabled(len(self.selection)>=2 and '' not in self.selection)
        self.all.setChecked(bool(docs) and len(docs)==len(self.ids))
        self.remove.setEnabled(bool(self.ids) and not self.selection.difference(self.ids))
        self.count.setText(tr('已选 {0} 项').format(len(self.selection)) if self.selection else tr('当前项'))

    def launch_multi(self):
        items=[]
        for doc in self.rows:
            if doc not in self.selection or not doc:continue
            path=self.rows[doc][4]
            if not path or not path.is_file():
                path=QFileDialog.getOpenFileName(self,tr('关联 PDF')+' · '+self.title(doc),'','PDF (*.pdf)')[0]
                if not path:return
                path=Path(path)
            items.append((doc,path))
        if len(items)>=2:
            self.group=items
            self.accept()

    def choose(self):
        docs=self.marked() or [self.doc]
        menu=QMenu(self)
        actions=[menu.addAction(tr(title)) for title in ('仅删除对话','仅清理缓存','删除对话和缓存')]
        action=menu.exec(self.remove.mapToGlobal(QPoint(0,0)))
        menu.deleteLater()
        if action in actions:self.delete(docs,actions.index(action),action.text())

    def link(self,url):
        if url.scheme()=='remove' and url.path().isdigit():
            self.delete([self.doc],0,tr('删除本轮'),int(url.path()))

    def delete(self,docs,mode,title,turn=None):
        note='\n'.join(self.title(d) for d in docs[:5])
        if len(docs)>5:note+='\n…'
        prompt=title+'\n'+tr('已选 {0} 项').format(len(docs))+'\n'+note+'\n\n'+tr('此操作无法撤销，不删除 PDF 原文件。')
        if QMessageBox.question(self,title,prompt,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        try:
            purge(docs,mode!=1,mode!=0,turn)
            ai=self.w.ai
            if ai.document in docs:
                if mode!=1:ai.bind_document(ai.document)
                if mode!=0:ai.extract.data=[];ai.extract.notes={};ai.extract.regions={}
            self.reload(self.doc)
        except Exception:QMessageBox.warning(self,title,tr('清空失败，请重试'))

    def open_pdf(self,locate=False):
        if not self.doc:return
        if not locate and self.doc==self.w.ai.document and self.w.pages:
            self.accept();return
        path=self.rows[self.doc][4]
        data=None if locate else memory.storage.original(self.doc)
        if data:
            if self.w.load([str(path or (self.doc[:8]+'.pdf'))],expected=self.doc,cached_pdf=data):self.accept()
            return
        if locate or not path or not path.is_file():
            path=QFileDialog.getOpenFileName(self,tr('关联 PDF'),'','PDF (*.pdf)')[0]
            if not path:return
        if self.w.load([str(path)],expected=self.doc):self.accept()

    def export_menu(self):
        menu=QMenu(self)
        word=menu.addAction('Word  ·  .docx')
        pdf=menu.addAction('PDF  ·  .pdf')
        selected=menu.exec(self.export.mapToGlobal(QPoint(0,0)))
        menu.deleteLater()
        if selected in (word,pdf):self.write('docx' if selected==word else 'pdf')

    def write(self,kind):
        name=self.rows[self.doc][4].name if self.rows[self.doc][4] else self.title(self.doc)
        path=output_paths.save_file(self,tr('导出'),Path(name).stem+' - '+tr('AI 对话记录')+'.'+kind,kind.upper()+' (*.'+kind+')')[0]
        if not path:return
        try:
            path=Path(path).resolve()
            if path.suffix.lower()!='.'+kind or path in getattr(self.w,'inputs',set()) or any(row[4]==path for row in self.rows.values()):
                raise ValueError(tr('请使用新的文件名。'))
            save(path,export_bytes(name,self.records,kind))
            self.info.setText(tr('已保存至 ')+path.name)
        except Exception as e:QMessageBox.warning(self,tr('导出'),str(e))

def show(w):
    if getattr(w,'_editor_waiting',False):w.ensure_editor()
    if getattr(w,'multi',None) and w.multi.busy:
        w.multi.showNormal();w.multi.raise_();w.multi.activateWindow()
        return
    if w.ai.busy:
        w.ai.state.setText(tr('正在处理上一条请求，可点“停止”后再发送。'))
        return
    try:
        dialog=w.guided(Library(w))
        result=dialog.exec()
        dialog.deleteLater()
        if result==QDialog.Accepted:
            if dialog.group or dialog.group_id:
                from ai_multi import Multi
                old=getattr(w,'multi',None)
                if old:
                    old.close()
                    old.deleteLater()
                w.multi=Multi(w,dialog.group,dialog.group_id)
                w.multi.show()
                w.multi.input.setFocus()
                if dialog.group_jump:w.multi.jump(dialog.group_jump)
                return
            if w.ai.isHidden():w.ai.toggle()
            w.ai.focus_prompt()
    except Exception as e:w.warn(e)
