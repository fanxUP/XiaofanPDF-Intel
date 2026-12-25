"""Per-user practice snapshots. Only the sample session owns a draft."""
import json, os, base64, zlib
import mac_support as win32crypt
from pathlib import Path
from dataclasses import asdict
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QComboBox,QLineEdit,QCheckBox,QSpinBox,QDoubleSpinBox
from engine import Source,Mark,Page,save
from pdfops import Watermark,Folio

# No credentials, printer names, file paths or arbitrary widget values.
FIELDS={
    'office':'direction mode scope auto fit',
    'split':'mode n groups mb extract',
    'print':'scope range size direction fit percent parity reverse color nup duplex',
    'stamp':'scope mode text color face scale angle alpha pos',
}
def path(course):
    return Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'/'TutorialDrafts'/(course+'.bin')

def encode(obj):
    if isinstance(obj,bytes):return {'bytes':base64.b64encode(obj).decode('ascii')}
    raise TypeError(type(obj).__name__)

def decode(obj):
    if list(obj)==['bytes']:return base64.b64decode(obj['bytes'])
    return obj

def pack(pages,idx,sources):
    result=[]
    for p in pages:
        key=p.src.content_hash
        if key not in sources:sources[key]=p.src.reader.stream.getvalue()
        result.append([key,p.index,p.rot,[asdict(m) for m in p.marks],
            asdict(p.stamp) if p.stamp else None,asdict(p.folio) if p.folio else None])
    return result,idx

def read(course):
    file=path(course)
    if not file.exists():return None
    data=win32crypt.CryptUnprotectData(file.read_bytes(),course.encode(),None,None,1)[1]
    state=json.loads(zlib.decompress(data),object_hook=decode)
    sources={key:Source(data=raw) for key,raw in state.pop('sources').items()}
    def unpack(row):
        items,idx=row
        pages=[]
        for key,i,rot,marks,stamp,folio in items:
            for m in marks:
                if isinstance(m['value'],list):m['value']=tuple(tuple(p) for p in m['value'])
            pages.append(Page(sources[key],i,rot,tuple(Mark(**m) for m in marks),
                              Watermark(**stamp) if stamp else None,Folio(**folio) if folio else None))
        return pages,idx
    state['current']=unpack(state['current'])
    for k in ('hist','future'):state[k]=[unpack(x) for x in state[k]]
    return state

class Draft:
    def __init__(self,w,course,state):
        self.w=w
        self.course=course
        self.form=state['form'] if state else {}
        self.timer=QTimer(w)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.flush)
        self.failed=False
        w.draft=self
    def later(self,*_):
        if self.w.draft is self:self.timer.start(450)
    def detach(self):
        self.timer.stop()
        self.timer.deleteLater()
        self.w.draft=None
    def dialog(self,h):
        k=self.course
        if k not in FIELDS:return
        if k=='print':h.dest.setCurrentIndex(h.dest.count()-1)
        if k=='stamp' and self.form.get('image'):h.file=self.form['image']
        fields=FIELDS[k].split()
        for name in fields:
            obj=getattr(h,name,None)
            v=self.form.get(name)
            if v is None:continue
            if isinstance(obj,QComboBox):
                obj.setCurrentIndex(v[0])
                if obj.isEditable() and v[1] is not None:obj.setEditText(v[1])
            elif isinstance(obj,QLineEdit):obj.setText(v)
            elif isinstance(obj,QCheckBox):obj.setChecked(v)
            elif isinstance(obj,(QSpinBox,QDoubleSpinBox)):obj.setValue(v)
        if k=='stamp':h.stamp_center=self.form.get('center');h.refresh()
        def capture(*args):
            if self.w.draft is not self:return
            for name in fields:
                obj=getattr(h,name,None)
                if isinstance(obj,QComboBox):
                    self.form[name]=[obj.currentIndex(),obj.currentText() if obj.isEditable() and obj.currentText()!=obj.itemText(obj.currentIndex()) else None]
                elif isinstance(obj,QLineEdit):self.form[name]=obj.text()
                elif isinstance(obj,QCheckBox):self.form[name]=obj.isChecked()
                elif isinstance(obj,(QSpinBox,QDoubleSpinBox)):self.form[name]=obj.value()
            if k=='stamp':self.form['image']=h.file;self.form['center']=h.stamp_center
            self.later()
        for name in fields:
            obj=getattr(h,name,None)
            if isinstance(obj,QComboBox):obj.currentTextChanged.connect(capture)
            elif isinstance(obj,QLineEdit):obj.textChanged.connect(capture)
            elif isinstance(obj,QCheckBox):obj.toggled.connect(capture)
            elif isinstance(obj,(QSpinBox,QDoubleSpinBox)):obj.valueChanged.connect(capture)
        if k=='stamp':h.image.clicked.connect(capture);h.preview.moved.connect(capture)
        h.finished.connect(capture)
        h.finished.connect(lambda *_:self.flush())
    def flush(self):
        w=self.w
        if w.draft is not self or not w.pages:return False
        self.timer.stop()
        try:
            sources={}
            pages,idx=w.pages,w.idx
            hist=w.hist[-8:]
            ed=w.inline
            if ed and not ed.error and not ed.check.isActive() and ed.content()!=ed.initial:
                start=idx-getattr(ed.par,'grid_offset',0)
                pages=pages[:start]+list(ed.values)+pages[start+ed.replace_count:]
                idx=min(idx,len(pages)-1)
                hist=hist+[(w.pages,w.idx)]
            data=dict(sources=sources,current=pack(pages,idx,sources),
                hist=[pack(p,i,sources) for p,i in hist],future=[pack(p,i,sources) for p,i in w.future[-8:]],
                zoom=w.zoom,scroll=[w.area.horizontalScrollBar().value(),w.area.verticalScrollBar().value()],
                mark=w.paper.sel,form=self.form,review=[w.review.kind,w.review.size.value(),w.review.color.value],
                selection=w.gridtools.selection if w.mode=='grid' else None)
            if self.course=='ai':data['prompt']=w.ai.input.toPlainText()
            if self.course=='basic':data['find']=w.finder.field.text()
            file=path(self.course)
            file.parent.mkdir(exist_ok=True,parents=True)
            body=zlib.compress(json.dumps(data,default=encode).encode(),1)
            save(file,win32crypt.CryptProtectData(body,'Xiaofan PDF',self.course.encode(),None,None,1))
            self.failed=False
            return True
        except Exception as error:
            if not self.failed:w.hint.setText(str(error)[:160])
            self.failed=True
            return False
    def view(self,state):
        w=self.w
        if state['mark'] in range(len(w.page().marks)):w.paper.select(state['mark'])
        def scroll():
            if w.draft is not self:return
            x,y=state['scroll']
            w.area.horizontalScrollBar().setValue(x)
            w.area.verticalScrollBar().setValue(y)
        QTimer.singleShot(90,w,scroll)

