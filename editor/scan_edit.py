from languages import ui_text
"""Fixed-position editing of OCR lines, using the normal inline editor and undo stack."""
from dataclasses import replace
from base64 import b64decode
from types import SimpleNamespace
import json,sys,tempfile
from pathlib import Path
from itertools import groupby
from io import BytesIO
from PySide6.QtCore import QProcess,QTimer
from engine import Source, export, make_pdf
from original import runs,substitute,local_font
from fontbar import catalog

def raw(page):
    return export([replace(page,marks=(),stamp=None,folio=None)])

def cache(page):
    return page.src.__dict__.setdefault('scan_lines',{})

def key(page):return page.index,page.rot

def targets(page):
    found=cache(page).get(key(page),[])
    live=[r.cell for r in found if getattr(r,'live',False)]
    def in_cell(t):
        x,y,r,b=t.box
        return any(l<=(x+r)/2<=u and a<=(y+b)/2<=v for l,a,u,v in live)
    return [r for r in runs(page) if not in_cell(r)]+found

def candidate(page):
    import pypdfium2 as pdf
    if key(page) in cache(page):return False
    p=page.src.doc[page.index]
    try:
        for ob in p.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE],max_depth=4):
            x,y,r,b=ob.get_bounds()
            if abs((r-x)*(b-y))>=1200:return True
        if '/XFGrid' in page.src.reader.pages[page.index] or '/XFLayout' in page.src.reader.pages[page.index]:return True
        if sum(1 for _ in p.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_PATH],max_depth=1))>=4:return True
        resources=page.src.reader.pages[page.index].get('/Resources',{})
        if resources and any(f.get_object().get('/Subtype')=='/Type3' for f in (resources.get_object()['/Font'].values() if '/Font' in resources.get_object() else [])):return True
        from grid_edit import open_page
        from grid_infer import infer
        with open_page(page) as d:
            if next(infer(d[0]),None):return True
        cache(page)[key(page)]=[]
        return False
    finally:p.close()

def lines(data):
    return [SimpleNamespace(**s,scan=True,start=-1,matrix=(1,0,0,1,0,0)) for s in data]

class ScanManager:
    def __init__(self,w):
        self.w=w;self.current=None;self.pending=None;self.proc=None
        self.timer=QTimer(w);self.timer.setSingleShot(True);self.timer.timeout.connect(self.start)
    def stop(self):
        self.timer.stop();self.current=None;self.pending=None
        if self.proc:
            proc=self.proc;self.proc=None
            proc.kill();proc.waitForFinished(3000);proc.deleteLater()
            self.tmp.cleanup()
    def schedule(self,click=None):
        w=self.w
        if not w.pages or w.inline:return
        p=w.page()
        if self.current is not None and self.current is not p:self.stop()
        if key(p) in cache(p):
            if w.mode=='original':w.paper.targets=targets(p);w.paper.update()
            return False
        if not self.current:
            if not click and not w.mode:
                from ai_memory import cached_for_reading
                if cached_for_reading(p):return False
            try:
                if not candidate(p):return False
            except Exception:return False
            self.current=p;self.timer.start(220)
        if click:self.pending=click
        if not w.mode or w.mode=='original':
            w.hint.setText(ui_text('正在本地识别当前页，识别后自动定位到点击处…') if self.pending else ui_text('正在本地识别扫描文字…   ·   可以直接点击文字'))
        return True
    def start(self):
        if not self.current:return
        if not self.pending and not self.w.isVisible() and getattr(self.w,'documents',None) and self.w.documents.shell.pages.currentWidget() is not self.w:
            self.current=None
            self.deferred=True
            return
        self.deferred=False
        try:
            self.tmp=tempfile.TemporaryDirectory(prefix='XFScan-',ignore_cleanup_errors=True)
            root=Path(self.tmp.name)
            (root/'input.pdf').write_bytes(raw(self.current))
            (root/'task.json').write_text('{"kind":"scan_edit"}','utf8')
            args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
            self.proc=proc=QProcess(self.w)
            proc.finished.connect(lambda *args:self.done(proc))
            proc.errorOccurred.connect(lambda err:self.done(proc) if err==QProcess.FailedToStart else None)
            proc.setProcessChannelMode(QProcess.MergedChannels)
            proc.start(sys.executable,args+['--office-worker',str(root)])
        except Exception:
            if hasattr(self,'tmp'):self.tmp.cleanup()
            self.current=None;self.pending=None
            self.w.hint.setText(ui_text('无法启动本地识别，请重新点击文字。'))
    def done(self,proc):
        if proc is not self.proc:return
        w=self.w;page=self.current;point=self.pending
        self.proc=None;self.current=None;self.pending=None
        try:
            result=json.loads((Path(self.tmp.name)/'result.json').read_text('utf8'))
            cache(page)[key(page)]=found=lines(result['lines'])
            if any(hasattr(r,'plain') for r in found):
                getattr(page.src,'grid_maps',{}).pop(key(page),None)
                if w.pages and w.page() is page and w.mode=='grid' and not w.inline and not w.gridtools.active:
                    w.gridtools.refresh()
        except Exception:
            if w.pages and w.page() is page:
                w.hint.setText(ui_text('本地识别失败，点击文字重试。'))
                w.guide_event('problem',w.hint.text())
            return
        finally:
            proc.deleteLater();self.tmp.cleanup()
        if not w.pages or w.page() is not page or w.inline or w.mode not in ('','original'):return
        if w.mode=='original':w.paper.targets=targets(page);w.paper.update()
        w.hint.setText(ui_text('本地 OCR 已就绪   ·   单击文字修改，建议核对识别结果') if found else ui_text('此页未发现可编辑的扫描文字'))
        if point and w.isActiveWindow():w.paper.change_original(*point)

def derived(page,data,remaining):
    result=replace(page,src=Source(data=data),index=0,rot=0)
    cache(result)[key(result)]=remaining
    return result

def clear_line(page,line):
    import pymupdf as mu
    with mu.open(stream=raw(page),filetype='pdf') as doc:
        p=doc[0]
        if p.rotation:p.remove_rotation()
        group=line if isinstance(line,list) else [line]
        # Remove overlapping hidden OCR text, without deleting the scan or vector rules.
        spans=[(mu.Rect(s['bbox']),s) for b in p.get_text('dict',flags=mu.TEXT_PRESERVE_WHITESPACE)['blocks']
            for l in b.get('lines',[]) for s in l['spans']]
        live=next((a for a in group if getattr(a,'live',False)),None)
        if live:
            q=mu.Rect(live.cell)
            p.add_redact_annot(q+(1,1,-1,-1),fill=False,cross_out=False)
        redact=bool(live)
        for line in group:
            if getattr(line,"live",False):continue
            box=mu.Rect(line.box)
            def selected(s):
                return s.get('alpha')==0 or (getattr(line,'special',False) and s['text'].strip()==line.text)
            hidden=[(r,s) for r,s in spans if selected(s) and box.intersects(r)]
            if not hidden:continue
            redact=True
            cy=(box.y0+box.y1)*.5
            strip=mu.Rect(box.x0,cy-1,box.x1,cy+1)
            for r,s in hidden:
                if s['text'].strip()==line.text and r.y0<cy<r.y1:
                    strip.x0=min(strip.x0,r.x0);strip.x1=max(strip.x1,r.x1)
            if any(not selected(s) and s['text'].strip(' \u200b') and strip.intersects(r) for r,s in spans):
                raise ValueError(ui_text('此处与原有文字重叠，请先检查文字层。'))
            p.add_redact_annot(strip,fill=False,cross_out=False)
        if redact:p.apply_redactions(images=0,graphics=0,text=0)
        for line in group:
            if line.png:p.insert_image(mu.Rect(line.rect),stream=b64decode(line.png),overlay=True,keep_proportion=False)
        return derived(page,doc.tobytes(garbage=3,deflate=True),[r for r in cache(page)[key(page)] if r not in group])

class ScanLine:
    flowing=False;scan=True;simple=False;fonts=();plan=None;first=0;indent=0
    last_info=ui_text('已在原位更新扫描文字')
    def __init__(self,page,r):
        self.page=page;self.primary=r;self.parts=[r];self.positions={-1:0}
        self.text=r.text;self.left,y,right,b=r.box
        self.source_pt=self.pt=r.pt;self.step=max(r.pt*1.25,b-y)
        self.top=(y+b-self.pt)*.5;self.right=r.limit
        self.blank=clear_line(page,r)
    def write(self,*args,**kwargs):return self.blank
    def build(self,text):
        from pypdf import PdfReader
        from pypdf import PdfWriter
        from pypdf import Transformation
        if not text.strip():return [self.blank],1
        if '\n' in text:raise ValueError(ui_text('扫描文字按行原位修改，按 Ctrl + Enter 确认。'))
        r=self.primary
        from text_style import measure,draw_span
        faces,widths=measure(self,text)
        width=sum(widths)
        left,y,right,b=r.box
        space=r.limit-left
        scale=min(1,space/max(.01,width))
        if scale<.75:raise ValueError(ui_text('右侧空间不足，请缩短本行文字，避免覆盖相邻内容。'))
        w,h=self.blank.size()
        def draw(c):
            c.setFillColorRGB(*(v/255 for v in r.color))
            c.translate(left,h-(y+b)*.5);c.scale(scale,1)
            draw_span(c,text,faces,widths,0,len(text),0,-self.pt*.35)
            c.showPage()
        layer=PdfReader(BytesIO(make_pdf(w,h,draw))).pages[0]
        writer=PdfWriter();p=writer.add_page(self.blank.src.reader.pages[0])
        p.merge_transformed_page(layer,Transformation().translate(float(p.cropbox.left),float(p.cropbox.bottom)))
        out=BytesIO();writer.write(out)
        return [derived(self.blank,out.getvalue(),cache(self.blank)[key(self.blank)])],1

