from languages import ui_text
"""Incremental page search. Temporary hits never enter the PDF layer."""
import json,sys,tempfile,unicodedata
from pathlib import Path
from dataclasses import replace
from design import *
from engine import export,Mark
import scan_edit as sc

def fold(text):
    return ''.join(unicodedata.normalize('NFKC',text).casefold().split())

def matches(lines,needle):
    import pymupdf as mu
    chars=[];refs=[]
    for n,row in enumerate(lines):
        for char,box in row:
            for value in fold(char):
                chars.append(value);refs.append((n,box))
    text=''.join(chars);offset=0
    while needle:
        i=text.find(needle,offset)
        if i<0:return
        group={}
        for line,b in refs[i:i+len(needle)]:
            group[line]=group[line]|b if line in group else mu.Rect(b)
        yield tuple(group.values())
        offset=i+len(needle)

def native(page,q):
    import pymupdf as mu
    with mu.open(stream=export([page]),filetype='pdf') as d:
        p=d[0]
        if p.rotation:p.remove_rotation()
        data=p.get_text('rawdict',flags=mu.TEXT_PRESERVE_WHITESPACE)
        lines=[[(ch['c'],mu.Rect(ch['bbox'])) for s in l['spans'] for ch in s['chars']]
               for block in data['blocks'] for l in block.get('lines',[])]
        return list(matches(lines,q)),bool(p.get_image_info())

def scanned(found,q):
    import pymupdf as mu
    rows=[]
    for r in found:
        if getattr(r,'live',False) or not r.text:continue
        x,y,u,v=r.box
        widths=[.56 if ch.isascii() else 1 for ch in r.text]
        unit=(u-x)/sum(widths);row=[]
        for ch,step in zip(r.text,widths):
            row.append((ch,mu.Rect(x,y,x+step*unit,v)));x+=step*unit
        rows.append(row)
    return matches(rows,q)

class Finder(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.proc=None;self.results=[];self.at=-1;self.by_page={}
        self.setStyleSheet('Finder{background:#F6F7FE;border-bottom:1px solid #E2E5F1}')
        row=box(self,False,(18,5,16,5),8)
        self.field=QLineEdit();self.field.setPlaceholderText(ui_text('输入要查找的文字'));self.field.setClearButtonEnabled(True)
        self.field.setMaximumWidth(360);row.addWidget(self.field,1)
        self.count=label('',13);self.count.setMinimumWidth(88);row.addWidget(self.count)
        row.addWidget(button('left','',lambda:self.jump(-1),tip=ui_text('上一个  Shift + F3')))
        row.addWidget(button('right','',lambda:self.jump(1),tip=ui_text('下一个  F3')))
        self.ocr=QCheckBox(ui_text('含扫描图片'));self.ocr.setToolTip(ui_text('使用本地 OCR，识别大文档需要较长时间'))
        row.addWidget(self.ocr)
        self.apply=button('',ui_text('高亮此处'),self.keep,'accent');row.addWidget(self.apply)
        self.all_button=button('',ui_text('全部高亮'),lambda:self.keep(True),'accent',ui_text('一次标出所有结果，可用 Ctrl + Z 撤销'))
        row.addWidget(self.all_button)
        row.addWidget(button('',ui_text('关闭'),self.dismiss));row.addStretch()
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.step)
        self.field.textChanged.connect(self.reset);self.ocr.toggled.connect(self.reset)
        self.field.returnPressed.connect(lambda:self.jump(1));self.hide()
    def show_find(self):
        if not self.w.pages or not self.w.finish():return
        self.w.tool('');self.show();self.field.setFocus();self.field.selectAll()
        if not self.results:self.reset()
    def stop(self):
        self.timer.stop()
        if self.proc:
            p=self.proc;self.proc=None;p.kill();p.waitForFinished(2000);p.deleteLater()
            self.tmp.cleanup()
    def dismiss(self):
        self.stop();self.hide();self.results=[];self.by_page={};self.at=-1
        self.repaint_pages()
    def reset(self):
        self.stop();self.results=[];self.at=-1;self.by_page={};self.next=0;self.failed=0
        self.q=fold(self.field.text());self.apply.setEnabled(False);self.all_button.setEnabled(False)
        self.count.setText(ui_text('查找中…') if self.q else '');self.repaint_pages()
        if self.q and not self.isHidden():self.timer.start(230)
    def repaint_pages(self):
        if hasattr(self.w,'canvas'):
            for p in self.w.canvas.papers.values():p.update()
    def step(self):
        if self.isHidden() or not self.q:return
        if self.next>=len(self.w.pages):self.status();return
        pg=self.w.pages[self.next]
        try:
            hits,images=native(pg,self.q)
            if self.ocr.isChecked() and images:
                found=sc.cache(pg).get(sc.key(pg))
                if found is None:
                    self.tmp=tempfile.TemporaryDirectory(prefix='XFRead-');root=Path(self.tmp.name)
                    (root/'input.pdf').write_bytes(sc.raw(pg))
                    (root/'task.json').write_text('{"kind":"scan_edit"}','utf8')
                    self.proc=proc=QProcess(self)
                    proc.finished.connect(lambda *args:self.ocr_done(proc,pg,hits))
                    proc.errorOccurred.connect(lambda e:self.ocr_done(proc,pg,hits) if e==QProcess.FailedToStart else None)
                    args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
                    proc.start(sys.executable,args+['--office-worker',str(root)])
                    self.status();return
                hits.extend(scanned(found,self.q))
        except Exception:
            self.failed+=1;hits=[]
        self.add(hits)
    def ocr_done(self,proc,page,hits):
        if proc is not self.proc:return
        self.proc=None
        try:
            data=json.loads((Path(self.tmp.name)/'result.json').read_text('utf8'))
            found=sc.lines(data['lines']);sc.cache(page)[sc.key(page)]=found
            hits.extend(scanned(found,self.q))
        except Exception:self.failed+=1
        finally:proc.deleteLater();self.tmp.cleanup()
        self.add(hits)
    def add(self,hits):
        for rects in sorted(hits,key=lambda group:(group[0].y0,group[0].x0)):
            idx=len(self.results)
            self.by_page.setdefault(self.next,[]).append(idx);self.results.append((self.next,rects))
        self.next+=1
        if self.results and self.at<0:self.jump(1)
        else:self.status()
        self.timer.start(3)
    def status(self):
        if self.q and (self.results or self.next>=len(self.w.pages)):
            self.w.guide_event('found' if self.results else 'empty')
        msg=f'{self.at+1} / {len(self.results)}' if self.results else ui_text('未找到')
        if self.next<len(self.w.pages):msg=(msg+'  ·  ' if self.results else '')+ui_text('检索 {0}/{1}').format(self.next + 1,len(self.w.pages))
        if self.failed:msg+=ui_text('  ·  {0} 页未完成').format(self.failed)
        self.count.setText(msg);self.apply.setEnabled(bool(self.results))
        self.all_button.setEnabled(bool(self.results) and self.next>=len(self.w.pages) and not self.proc)
        self.repaint_pages()
    def jump(self,direction):
        if not self.results:return
        self.at=(self.at+direction)%len(self.results)
        i,group=self.results[self.at];w=self.w;w.go(i);p=w.canvas.ensure(i)
        r=group[0];w.area.ensureVisible(p.x()+round(r.x0*p.sx),p.y()+round(r.y0*p.sy),80,105)
        self.status();self.field.setFocus()
    def keep(self,every=False):
        if self.at<0:return
        i=self.results[self.at][0];w=self.w
        selected=self.results if every else [self.results[self.at]]
        if len(selected)>1000:
            QMessageBox.information(w,ui_text('匹配项过多'),ui_text('一次最多高亮 1000 处，请输入更具体的关键词。'));return
        if len(selected)>100 and QMessageBox.question(w,ui_text('全部高亮'),ui_text('要高亮 {0} 处匹配文字吗？').format(len(selected)))!=QMessageBox.Yes:return
        grouped={}
        for page,group in selected:
            grouped.setdefault(page,[]).extend(Mark('highlight',(),r.x0,r.y0,r.width,r.height,1,'#FFD339') for r in group if not r.is_empty)
        pages=w.pages.copy()
        for page,marks in grouped.items():
            pages[page]=replace(pages[page],marks=pages[page].marks+tuple(marks))
        old=w.area.verticalScrollBar().value();w.record(pages,i,keep_search=True);w.area.verticalScrollBar().setValue(old)
        self.field.setFocus()
        w.hint.setText(ui_text('已高亮 {0} 处   ·   Ctrl + Z 撤销').format(len(selected)))
    def paint(self,p):
        if p.index not in self.by_page:return
        qp=QPainter(p);qp.scale(p.sx,p.sy)
        for i in self.by_page[p.index]:
            for x,y,u,v in self.results[i][1]:
                qp.fillRect(QRectF(x,y,u-x,v-y),QColor(255,141,40,130) if i==self.at else QColor(255,225,45,90))
        qp.end()

