"""Read-only views of authenticated history records and selective restore streams."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,hmac,html
from design import *
from languages import ui_text as tr
import ai_backup as bk
import ai_versions as versions
import ai_groups as groups
from ai_multi import CITE,refs

class Catalog:
    """Locate documents by their authenticated boundaries, also for 1.3.6 archives."""
    def __init__(self,repo,n):
        self.repo=repo
        m=repo.manifest(n)
        ids=self.ids=m['ids']
        self.token=(m['created'],hashlib.sha256(bk.encode(ids)).digest())
        self.name,self.files=repo.block(ids[0])
        self.locations=m.get('locations',{})
        self.docs=dict(self.files)
        bk.ensure(len(self.files)==len(self.docs)==m['docs'])
        null=hmac.digest(repo.mac,b'null','sha256').hex()
        empty=hmac.digest(repo.mac,b'','sha256').hex()
        self.ranges={}
        at=1
        for doc,name in self.files:
            start,core,_=m['parts'][doc]
            bk.ensure(start==at and start<core<len(ids))
            pdf_end=ids.index(empty,start,core)
            chat=ids.index(null,core)+1
            at=ids.index(null,chat)+1
            self.ranges[doc]=(start,pdf_end,chat,at)
        bk.ensure(len(ids)==at+m['turns']+2 and ids[-2]==null and repo.block(ids[-1])=='END')
        self.turns=[repo.block(k) for k in ids[at:-2]]
        self.links=[]
        for q,a,valid,past in self.turns:
            valid=set(map(tuple,valid))
            used=refs(a,valid) or valid
            self.links.append({past[i-1][0] for i,p in used if 0<i<=len(past)})

    def chats(self,doc):
        _,_,start,end=self.ranges[doc]
        return [self.repo.block(k) for k in self.ids[start:end-1]]

    def pdf(self,doc):
        start,end,_,_=self.ranges[doc]
        data=bytearray()
        for i in range(start,end):
            part=self.repo.block(self.ids[i],True)
            bk.ensure(0<len(part)<=bk.storage.MIB)
            data.extend(part)
            yield None
        bk.ensure(hashlib.sha256(data).hexdigest()==doc)
        yield data

    def included(self,selected,mixed):
        if selected==self.docs.keys():return set(range(len(self.turns)))
        return {i for i,used in enumerate(self.links) if used & selected and (mixed or used<=selected)}

    def selected_turns(self,selected,mixed):
        files=[entry for entry in self.files if entry[0] in selected]
        numbers={doc:j for j,(doc,_) in enumerate(files,1)}
        if len(files)==len(self.files):
            yield from self.turns
            return
        for idx in sorted(self.included(selected,mixed)):
            q,a,valid,past=self.turns[idx]
            # Remap document numbers by identity; never redirect a removed source.
            mapping={i:numbers[d] for i,(d,_) in enumerate(past,1) if d in numbers}
            valid=set(map(tuple,valid))
            def cite(match):
                i,p=map(int,match.groups())
                if (i,p) not in valid:return '〔'+tr('引用未核实')+'〕'
                if i not in mapping:return '〔'+tr('未恢复的来源')+'〕'
                return f'[D{mapping[i]}:P{p}]'
            yield [q,CITE.sub(cite,a),[[mapping[i],p] for i,p in sorted(valid) if i in mapping],files]

    def restore(self,selection,progress):
        selected,mixed,token=selection
        bk.ensure(token==self.token and selected and selected<=self.docs.keys())
        files=[e for e in self.files if e[0] in selected]
        def records():
            yield self.name,files
            for doc,name in files:
                start,_,_,end=self.ranges[doc]
                for i in range(start,end):yield self.ids[i]
            yield from self.selected_turns(selected,mixed)
            yield None
            yield 'END'
        source=iter(records())
        repo=self.repo
        class Subset:
            def read(self,binary=False):
                item=next(source)
                if isinstance(item,str) and item!='END':return repo.block(item,binary)
                return item
        return bk.restore_stream(Subset(),lambda:next(source,False) is False,progress)

def compare(cat,current):
    if current is None:return [(d,name,'',None) for d,name in cat.files]
    live=dict(current)
    added={k:p for k,p in current if k not in cat.docs}
    locations={cat.repo.path_id(p):k for k,p in added.items()}
    paired={}
    for d,name in cat.files:
        if d in live:paired[d]=d
        elif (key:=locations.get(cat.locations.get(d))) in added:
            paired[d]=key
            del added[key]
    remaining=Counter(name.casefold() for d,name in cat.files if d not in paired)
    byname=defaultdict(list)
    for k,p in added.items():byname[p.name.casefold()].append(k)
    rows=[]
    for d,name in cat.files:
        key=paired.get(d)
        candidates=byname[name.casefold()]
        if key==d:
            status='未变化' if live[key].name==name else '已改名'
        elif key:status='已修改'
        elif len(candidates)==remaining[name.casefold()]==1:
            key=candidates[0];del added[key];status='已修改'
        elif candidates:status='同名待核对'
        else:status='已删除'
        rows.append((d,name,status,live[key].name if key else None))
    for k,p in added.items():
        ambiguous=remaining[p.name.casefold()]>0
        rows.append((None,p.name,'同名待核对' if ambiguous else '新增',p.name))
    return rows

COLORS={'已修改':'#aa5a0b','已删除':'#b83849','新增':'#147660','已改名':'#5348bd','同名待核对':'#ad6112'}

class Preview(QDialog):
    def __init__(self,parent,cat,n,g):
        super().__init__(parent)
        self.cat=cat
        self.setWindowTitle(tr('预览与选择恢复')+f'   ·   #{n}')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.resize(1030,700)
        self.pdf=None;self.loading=None;self.doc=None;self.zoom=1.
        self.timer=QTimer(self);self.timer.timeout.connect(self.advance)
        main=box(self,True,18,10)
        row=box()
        row.addWidget(label(f'#{n}   '+versions.stamp(cat.token[0]),16,'#36306c',True))
        row.addStretch()
        row.addWidget(label(tr('历史版本 → 当前知识库'),13))
        self.target=QComboBox();self.target.setMaximumWidth(300);self.target.setMinimumWidth(158)
        self.groups=groups.inventory()
        self.target.addItem(tr('不对比'),None)
        for key,(name,*_) in self.groups.items():self.target.addItem(name,key)
        self.target.setCurrentIndex(max(0,self.target.findData(g)))
        row.addWidget(self.target);main.addLayout(row)
        self.summary=label('',13,'#5248ad');self.summary.setWordWrap(True)
        main.addWidget(self.summary)
        split=QSplitter();main.addWidget(split,1)
        left=QWidget();col=box(left,True,(0,0,10,0),7)
        self.table=t=QTableWidget(0,2)
        t.setHorizontalHeaderLabels(['PDF',tr('变化')])
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        t.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        t.verticalHeader().hide();t.verticalHeader().setDefaultSectionSize(38)
        col.addWidget(t)
        row=box()
        for caption,mode in [('全选',1),('取消全选',0),('仅修改和删除',2)]:
            row.addWidget(button('',tr(caption),lambda checked=False,m=mode:self.mark(m),'outline'))
        row.addStretch();col.addLayout(row)
        split.addWidget(left)
        self.tabs=tabs=QTabWidget()
        canvas=QWidget();pdfbox=box(canvas,True,(5,6,5,5),5)
        row=box();row.addStretch()
        self.page=QSpinBox();self.page.setMinimum(1)
        self.pages=label('')
        row.addWidget(button('','‹',self.page.stepDown,'outline'))
        row.addWidget(self.page);row.addWidget(self.pages)
        row.addWidget(button('','›',self.page.stepUp,'outline'))
        row.addWidget(button('','−',lambda:self.scale(.8),'outline'))
        row.addWidget(button('','+',lambda:self.scale(1.25),'outline'))
        row.addWidget(button('',tr('适合宽度'),lambda:self.scale(0),'outline'))
        row.addStretch();pdfbox.addLayout(row)
        self.area=QScrollArea();self.area.setAlignment(Qt.AlignHCenter|Qt.AlignTop)
        self.area.setStyleSheet('QScrollArea{background:#e9edf6;border:0}')
        self.image=label('',14,'#4a5071');self.area.setWidget(self.image)
        pdfbox.addWidget(self.area,1)
        self.single=QTextBrowser();self.multi=QTextBrowser()
        for view in [self.single,self.multi]:
            view.setOpenLinks(False);view.setOpenExternalLinks(False)
            view.document().setDocumentMargin(16)
            view.anchorClicked.connect(self.jump)
        tabs.addTab(canvas,'PDF');tabs.addTab(self.single,tr('单文档对话'));tabs.addTab(self.multi,tr('多文档对话'))
        split.addWidget(tabs);split.setSizes([370,620])
        self.mixed=QCheckBox(tr('包含跨文件对话（未选来源只保留回答文字）'))
        main.addWidget(self.mixed)
        row=box();self.note=label('',13,'#5248ad');self.note.setWordWrap(True)
        row.addWidget(self.note,1)
        row.addWidget(button('',tr('取消'),self.reject))
        self.ok=button('',tr('恢复所选'),self.accept,'primary')
        row.addWidget(self.ok);main.addLayout(row)
        self.target.currentIndexChanged.connect(self.refresh)
        self.mixed.toggled.connect(self.status)
        self.page.valueChanged.connect(self.render)
        self.tabs.currentChanged.connect(self.load)
        t.currentCellChanged.connect(self.load)
        t.itemChanged.connect(self.status)
        self.refresh()

    def checked(self):
        return {d for i,(d,*_) in enumerate(self.rows) if d and self.table.item(i,0).checkState()==Qt.Checked}

    def refresh(self,*args):
        old=self.checked() if hasattr(self,'rows') else set()
        g=self.target.currentData()
        self.rows=compare(self.cat,self.groups[g][1] if g else None)
        counts=Counter(r[2] for r in self.rows)
        self.summary.setText('    ·    '.join(tr(k)+' '+str(counts[k]) for k in [*COLORS,'未变化'] if counts[k]) or self.cat.name)
        t=self.table;t.blockSignals(True);t.setRowCount(0)
        name_counts=Counter(n.casefold() for _,n,_,_ in self.rows)
        for i,(d,name,status,now) in enumerate(self.rows):
            t.insertRow(i)
            text=name+(' → '+now if now and name!=now else '')
            if d and name_counts[name.casefold()]>1:text+='  ·  '+d[:8]
            cell=QTableWidgetItem(text)
            cell.setToolTip(text+('\nSHA-256  '+d if d else '\n'+tr('仅当前知识库有此文件')))
            if d:cell.setCheckState(Qt.Checked if d in old else Qt.Unchecked)
            else:cell.setForeground(QColor('#848da0'))
            badge=QTableWidgetItem(tr(status))
            badge.setForeground(QColor(COLORS.get(status,'#768096')))
            t.setItem(i,0,cell);t.setItem(i,1,badge)
        t.setCurrentCell(0,0);t.blockSignals(False)
        self.status();self.load()

    def mark(self,mode):
        self.table.blockSignals(True)
        for i,(d,name,status,_) in enumerate(self.rows):
            if d:self.table.item(i,0).setCheckState(Qt.Checked if mode==1 or mode==2 and status in ('已删除','已修改') else Qt.Unchecked)
        self.table.blockSignals(False);self.status()

    def status(self,*args):
        chosen=self.checked()
        self.ok.setEnabled(bool(chosen))
        self.mixed.setEnabled(len(chosen)<len(self.cat.files))
        self.included=self.cat.included(chosen,self.mixed.isChecked())
        count=len(self.included)
        if self.tabs.currentIndex()==2:
            scroll=self.multi.verticalScrollBar().value()
            self.transcript(self.multi,self.cat.turns)
            self.multi.verticalScrollBar().setValue(scroll)
        self.note.setText(f'PDF  {len(chosen)} / {len(self.cat.files)}   ·   '+tr('多文档对话')+f'  {count} / {len(self.cat.turns)}   ·   '+tr('恢复为新组'))

    def message(self,text):
        self.image.clear();self.image.setText(text);self.image.adjustSize()

    def release(self):
        self.timer.stop();self.loading=None
        if self.pdf is not None:self.pdf.close();self.pdf=None

    def load(self,*args):
        self.release()
        self.doc=self.rows[self.table.currentRow()][0]
        self.zoom=1.;self.want=1
        self.page.setEnabled(False);self.pages.setText('')
        self.message(tr('仅当前知识库有此文件') if not self.doc else '…')
        tab=self.tabs.currentIndex()
        try:
            if tab==2:
                self.transcript(self.multi,self.cat.turns)
            elif tab==1:
                self.transcript(self.single,self.cat.chats(self.doc) if self.doc else [])
            elif self.doc:
                self.loading=self.cat.pdf(self.doc);self.timer.start(0)
        except Exception as e:
            if tab:self.tabs.currentWidget().setPlainText(versions.message(e))
            else:self.message(versions.message(e))

    def advance(self):
        import pymupdf as mu
        try:
            data=next(self.loading)
            if data is None:return
            self.timer.stop();self.loading=None
            self.pdf=mu.open(stream=data,filetype='pdf')
            self.page.blockSignals(True);self.page.setRange(1,len(self.pdf))
            self.page.setValue(self.want);self.page.blockSignals(False)
            self.page.setEnabled(True);self.pages.setText('/ '+str(len(self.pdf)))
            self.render()
        except Exception as e:
            self.release();self.message(versions.message(e))

    def scale(self,k):
        self.zoom=max(.4,min(5,self.zoom*k)) if k else 1.
        self.render()

    def render(self,*args):
        import pymupdf as mu
        if self.pdf is None:return
        try:
            page=self.pdf[self.page.value()-1]
            rect=page.rect
            factor=min((max(200,self.area.viewport().width()-26)*self.zoom)/rect.width,3800/max(rect.width,rect.height))
            pix=page.get_pixmap(matrix=mu.Matrix(factor,factor),colorspace=mu.csRGB,alpha=False)
            img=QImage(pix.samples_mv,pix.width,pix.height,pix.stride,QImage.Format_RGB888)
            self.image.setPixmap(QPixmap.fromImage(img.copy()))
            self.image.resize(pix.width,pix.height)
            self.area.verticalScrollBar().setValue(0)
        except Exception as e:self.message(versions.message(e))

    def transcript(self,view,turns):
        out=[]
        def link(d,p):
            if d not in self.cat.docs:return '〔'+tr('未恢复的来源')+'〕'
            return f'<a href="doc:{d}/{p}">'+html.escape(self.cat.docs[d])+' · '+tr('第 {0} 页').format(p)+'</a>'
        for idx,turn in enumerate(turns):
            q,a,valid=turn[:3]
            answer=html.escape(a).replace('\n','<br>')
            if len(turn)==4:
                past=turn[3];used=set(map(tuple,valid))
                def replace(m):
                    i,p=map(int,m.groups())
                    if (i,p) not in used or not 1<=i<=len(past):return m.group()
                    return link(past[i-1][0],p)
                answer=CITE.sub(replace,answer)
                if not refs(a,used):answer+='<br>'+'  '.join(link(past[i-1][0],p) for i,p in sorted(used) if 0<i<=len(past))
            else:answer+='<br>'+'  '.join(link(self.doc,p) for p in valid)
            mark=''
            if view is self.multi and self.included:
                mark=('<span style="color:#147660">✓ '+tr('将恢复') if idx in self.included else '<span style="color:#7a8094">'+tr('仅预览'))+'</span>　'
            out.append('<p style="color:#5145ba">'+mark+'<b>'+html.escape(q)+'</b></p><p>'+answer+'</p>')
        view.setHtml('<hr>'.join(out) or tr('暂无记录'))

    def jump(self,url):
        if url.scheme()!='doc':return
        d,p=url.path().split('/')
        self.table.setCurrentCell(list(self.cat.docs).index(d),0)
        self.tabs.setCurrentIndex(0);self.want=int(p)

def open_preview(parent,path,password,n,g):
    with versions.vault(path,password) as repo:
        cat=Catalog(repo,n)
        # Release the SQLite read lock before entering the modal event loop.
        repo.db.commit()
        d=Preview(parent,cat,n,g)
        try:
            if d.exec()==QDialog.Accepted and d.checked():return d.checked(),d.mixed.isChecked(),cat.token
        finally:d.release();d.deleteLater()
