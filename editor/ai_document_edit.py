import output_paths
"""Whole-document editing. Requests contain numbered plain text, never source files."""
import json,re
from pathlib import Path
from design import *
import ai_api,ai_docs,languages as lang
from languages import ui_text as tr
from engine import save
from review_pdf import save_reviews
from pdfops import protect

from ai_relayout import Unit,units,render,connect,join
from toolbox import Scope
import scan_edit

def batches(groups):
    jobs=[];batch={};length=0
    for num,items in groups.items():
        for j,u in enumerate(items):
            u.result=''
            if u.continuation:continue
            source=join(u.source,u.tail.source) if u.tail else u.source
            if not any(c.isalpha() for c in source):
                u.result=u.source
                continue
            parts=re.findall(r'.{1,1000}(?:\s+|$)|.{1,1000}',source,re.S)
            for k,part in enumerate(parts):
                if batch and (length+len(part)>1400 or len(batch)>=30):
                    jobs.append(batch);batch={};length=0
                batch[f'{num}.{j+1}.{k+1}']=(u,part)
                length+=len(part)
    if batch:jobs.append(batch)
    return jobs

def request(task,batch):
    messages=ai_docs.messages(task,'',edit=True)
    messages[0]['content']+=' 按编号逐项处理。只返回一个JSON对象，键为原编号，值为对应结果字符串。不得合并、增删编号或输出代码围栏。以段落为单位，不要逐行断句。保留原文的日期、证券代码、公告编号、金额、正负号、持股方向和否定词。公司名称和简称前后一致。译文简练、自然，不得自行概括或补充事实。'
    messages[1]['content']=task+'\nJSON:\n'+json.dumps({k:v[1] for k,v in batch.items()},ensure_ascii=False)
    return messages

def consume(batch,answer):
    clean=re.sub(r'^\s*```(?:json)?\s*|\s*```\s*$','',answer,flags=re.I)
    try:obj=json.loads(clean)
    except ValueError:obj=None
    if not isinstance(obj,dict) or obj.keys()!=batch.keys() or any(not isinstance(v,str) or not v.strip() or '\x00' in v for v in obj.values()):
        raise ValueError(tr('模型返回的段落不完整，请重试。'))
    for key,(u,part) in batch.items():
        value=re.sub(r'\s*\n\s*',' ',obj[key]).strip()
        if not value or len(value)>max(500,len(part)*15):raise ValueError(tr('模型返回的段落不完整，请重试。'))
        u.result+=value+(' ' if part[-1:].isspace() else '')

class DocumentEdit(QDialog):
    def __init__(self,panel,kind,task):
        super().__init__(panel.w)
        self.panel=panel;self.w=panel.w;self.config=panel.config
        self.kind=kind;self.task=task;self.pages=list(self.w.pages);self.password=self.w.password
        self.setWindowTitle(tr('整份 PDF')+' · '+kind)
        self.resize(590,570)
        layout=box(self,True,20,10)
        scope_row=box();scope_row.addWidget(label(tr('导出范围')+'  (2-4, 7)',13))
        self.scope=Scope(self.w);scope_row.addWidget(self.scope,1)
        self.angles={}
        self.pick=button('',tr('文件预览'),self.pick_pages,'outline')
        scope_row.addWidget(self.pick);layout.addLayout(scope_row)
        self.language=QComboBox()
        for code,name in lang.LANGS.items():self.language.addItem(name,code)
        self.language.setCurrentIndex(self.language.findData('en' if lang.code in ('zh','zh_TW') else 'zh' if lang.code=='en' else lang.code))
        if kind==tr('翻译'):
            lang_row=box();lang_row.addWidget(label(tr('翻译')+'  →',14));lang_row.addWidget(self.language,1);layout.addLayout(lang_row)
        else:self.language.hide()
        url,local=ai_api.endpoint(self.config[0])
        title=label(url+'  /  '+self.config[1],13,'#5420af',True)
        title.setWordWrap(True);layout.addWidget(title)
        notice=label(tr('仅发送所选页的预览文字，可能产生费用。未选页原样保留，结果另存为 PDF。'),13)
        notice.setWordWrap(True);layout.addWidget(notice)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);layout.addWidget(self.preview,1)
        self.status=label('',13);self.status.setTextFormat(Qt.PlainText);self.status.setWordWrap(True);layout.addWidget(self.status)
        self.bar=QProgressBar();self.bar.setRange(0,0);layout.addWidget(self.bar)
        row=box();layout.addLayout(row);row.addStretch()
        row.addWidget(button('',tr('取消'),self.reject,'outline'))
        self.go=button('save',tr('确认发送并生成 PDF'),self.begin,'primary')
        row.addWidget(self.go);self.go.setEnabled(False)
        self.client=ai_api.Client(self);self.extract=ai_docs.Extract(self);self.extract.edit_scans=True
        self.client.done.connect(self.answer);self.client.error.connect(self.fail)
        self.extract.progress.connect(self.status.setText);self.extract.ready.connect(self.ready)
        self.running=False;self.groups={}
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.read_pages)
        self.scope.currentTextChanged.connect(self.change_pages)
        self.change_pages()
    def pick_pages(self):
        self.scope.pick_pages(self,angles=self.angles)
        self.change_pages()
    def change_pages(self,*_):
        self.go.setEnabled(False);self.preview.clear();self.groups={};self.jobs=[]
        self.extract.stop();self.delay.stop()
        if hasattr(self,'index'):del self.index
        try:self.ids=sorted(self.scope.ids())
        except ValueError as exc:self.status.setText(str(exc));return
        from pdfops import turn
        self.pages=list(self.w.pages)
        for i in self.ids:self.pages[i]=turn(self.pages[i],self.angles.get(i,0))
        self.delay.start(260)
    def read_pages(self):
        self.bar.setRange(0,0)
        self.extract.start([(i+1,self.pages[i]) for i in self.ids])
    def done(self,code):
        self.delay.stop();self.running=False;self.client.cancel();self.extract.stop()
        super().done(code)
    def ready(self,data,missed):
        import pymupdf as mu
        try:
            self.raw=save_reviews(self.pages)
            with mu.open(stream=self.raw,filetype='pdf') as doc:
                self.groups={}
                for i,text in data:
                    pg=self.pages[i-1]
                    lines=scan_edit.cache(pg).get(scan_edit.key(pg),[]) if i in self.extract.ocr_pages else []
                    rows=units(doc[i-1],text,lines)
                    if rows:self.groups[i]=rows
                    elif i not in missed:missed.append(i)
            connect(self.groups)
            self.jobs=batches(self.groups)
            self.preview.setPlainText('\n\n'.join(f'[{i}] '+ '\n'.join(u.source for u in rows) for i,rows in self.groups.items()))
            self.bar.setRange(0,max(len(self.jobs),1));self.bar.setValue(0)
            self.status.setText(f'{len(self.groups)} / {len(self.ids)} '+tr('页')+(' · '+tr('未读到文字的页码：')+','.join(map(str,missed)) if missed else ''))
            self.go.setEnabled(bool(self.jobs))
        except Exception as e:self.fail(str(e))
    def begin(self):
        path=output_paths.save_file(self,tr('另存为'),self.w.filename+'_'+self.kind+'.pdf','PDF (*.pdf)')[0]
        if not path:return
        self.dest=Path(path).resolve()
        if self.dest.suffix.lower()!='.pdf' or self.dest in self.w.inputs:
            return self.status.setText(tr('请选择新文件名，保留原件。'))
        if not hasattr(self,'index') or getattr(self,'target_lang',None)!=self.language.currentText():
            self.index=0;self.jobs=batches(self.groups)
        self.target_lang=self.language.currentText()
        self.pick.setEnabled(False);self.scope.setEnabled(False);self.running=True;self.go.setEnabled(False);self.language.setEnabled(False)
        self.command='Translate all text into '+self.language.currentText() if self.kind==tr('翻译') else self.task
        self.next_job()
    def next_job(self):
        if not self.running:return
        self.bar.setValue(self.index)
        if self.index<len(self.jobs):
            self.status.setText(f'{self.kind}   {self.index+1} / {len(self.jobs)}')
            self.client.start(self.config,request(self.command,self.jobs[self.index]),6000)
            return
        try:
            def progress(n,total):
                self.status.setText(tr('正在准备文档…')+f' {n} / {total}')
                QApplication.processEvents()
                if not self.running:raise InterruptedError()
            data,_=render(self.raw,self.groups,progress)
            save(self.dest,protect(data,self.password))
            msg=str(self.dest)

            self.panel.state.setText(msg)
            box=QMessageBox(self)
            box.setWindowTitle(tr('转换完成'));box.setText(msg)
            folder=box.addButton(tr('打开文件夹'),QMessageBox.ActionRole)
            launch=box.addButton(tr('打开文件'),QMessageBox.AcceptRole)
            box.addButton(tr('关闭'),QMessageBox.RejectRole)
            box.exec()
            self.accept()
            if box.clickedButton()==folder:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dest.parent)))
            if box.clickedButton()==launch:
                window=self.w
                path=str(self.dest)
                QTimer.singleShot(0,lambda:window.open_files([path]))
        except InterruptedError:return
        except Exception as e:self.fail(str(e))
    def answer(self,value):
        if not self.running:return
        answer,count,truncated=value
        if count:self.panel.total+=count
        else:self.panel.estimated+=round((len(answer)+sum(len(v[1]) for v in self.jobs[self.index].values()))*.8)
        self.panel.tokens()
        try:
            if truncated:raise ValueError(tr('模型返回的段落不完整，请重试。'))
            job=self.jobs[self.index]
            saved=[(u,u.result) for u,_ in job.values()]
            try:
                consume(job,answer)
                for u,part in job.values():
                    if (self.kind==tr('翻译') and self.language.currentData()=='en'
                            and len(re.findall('[一-龥]',part))>12 and not re.search('[a-zA-Z]{2,}',u.result)):
                        raise ValueError(tr('模型返回的段落不完整，请重试。'))
                    for number in re.findall(r'(?<!\d)\d{4}-\d{3}(?!\d)|(?<!\d)\d{6,}(?!\d)',part):
                        if number not in u.result.replace(' ','').replace('–','-'):
                            raise ValueError(tr('模型返回的段落不完整，请重试。')+' '+number)
            except ValueError:
                for u,old in saved:u.result=old
                raise
        except ValueError as e:self.fail(str(e));return
        self.index+=1;QTimer.singleShot(0,self.next_job)
    def fail(self,msg):
        self.pick.setEnabled(True);self.scope.setEnabled(True);self.running=False;self.status.setText(msg)
        if self.groups:
            self.go.setEnabled(hasattr(self,'index') and bool(self.jobs));self.language.setEnabled(True)
