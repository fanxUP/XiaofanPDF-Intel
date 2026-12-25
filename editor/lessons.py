"""Local practice documents and checkpoints. Never serialize PDF or chat content in settings."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import engine
import scan_edit
from practice_tools import EXTRA,MODAL,instructions,chapters,sample
from practice_store import Draft,read
import languages as lang
from languages import ui_text as tr
from lesson_text import words as copy, names as titles
from guide_auto import Progress
from design import button

def brief(key,project='A'):
    t=copy()
    def paint(c):
        c.setFillColorRGB(.36,.31,.87)
        c.roundRect(50,759,48,6,3,fill=1,stroke=0)
        c.setFont(engine.font(True),13)
        c.drawString(50,730,t[5]+'   /   '+titles()[key])
        c.setFillColorRGB(.12,.16,.3)
        c.setFont(engine.font(True),25)
        c.drawString(50,676,t[6]+'   '+project)
        c.setFont(engine.font(True),16)
        c.drawString(50,626,t[7]+'     '+('2030-06-12' if project=='A' else '2030-07-20'))
        if key in ('grid','office'):
            c.setStrokeColorRGB(.21,.24,.42)
            for x in (50,218,385,545):c.line(x,580,x,340)
            for n in range(7):c.line(50,580-n*40,545,580-n*40)
            c.setFont(engine.font(True),12)
            for n in range(6):
                row=(t[6],t[7],'ID') if not n else (project+f' · 0{n}',f'2030-06-{7+n}',str(310+n))
                for x,v in zip((62,230,397),row):c.drawString(x,555-40*n,v)
        elif key=='scan':
            c.drawString(50,578,'PDF   /   OCR   2026')
            c.drawString(50,530,t[11])
        else:
            c.setFillColorRGB(.94,.94,1)
            c.roundRect(50,480,495,96,10,fill=1,stroke=0)
            c.setFillColorRGB(.3,.24,.72)
            c.drawString(70,524,t[11])
    raw=engine.sample_pdf(595,842,paint)
    if key!='scan':return raw
    image=engine.render(engine.Source(data=raw).pages()[0],2.5)
    return engine.make_pdf(595,842,lambda c:c.drawImage(engine.ImageReader(image),0,0,595,842))

def folder():
    root=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'/'Tutorial'/lang.code
    root.mkdir(exist_ok=True,parents=True)
    for letter in 'AB':
        file=root/(letter+'.pdf')
        if not file.exists():
            with file.open('xb') as dest:dest.write(brief('library',letter))
    return root

def steps(key):
    import onboarding
    base=onboarding.words()
    t=copy()
    save=('save_button',base[-1])
    if key in EXTRA:return instructions(key,save)
    if key=='basic':return list(zip(('list','area','area','u','r','area','finder.field','save_button'),base[5:]))
    if key=='grid':return [('area',t[8]),('merge_target',t[8]),('split_target',tr('拆分')+'  →  '+tr('还原合并格')),save]
    if key=='scan':return [('area',t[9]),('area',base[7]),save]
    if key=='office':return [('direction',t[10]),('formats_target','PDF  →  Word / Excel / PowerPoint'),('ok',tr('转换并保存'))]
    if key=='ai':return [('ai.input',tr('全文问答')+'   ·   '+t[11]),('ai.lesson_demo',t[13]),('ai.chat',t[7]+'   ·   2030-06-12')]
    return [('new_folder',t[14]),('groups.offline.action',t[15]),('groups.offline',tr('一键离线缓存')+'   ·   A.pdf + B.pdf')]

class Lesson:
    key='intro'
    def __init__(self,course,reset=False):
        self.course=course
        self.reset=reset
        if course in EXTRA:self.key=course
        if course=='split':self.split_examples={i:' · '.join(chapters()[5][1][5][i]) for i in range(2,6)}
        self.title=titles()[course]
        self.items=steps(course)
        self.saved=lang.settings().value('lesson/'+course,-1,type=int)
        self.complete=self.saved>=len(self.items)
        self.start=0 if reset or self.complete else max(0,self.saved)
    def remember(self,index):
        s=lang.settings()
        s.setValue('lesson/'+self.course,index)
        s.setValue('lesson/last',self.course)
        s.sync()
        if index>=len(self.items) and not getattr(self,'advanced',False):
            self.advanced=True
            self.queue_next()
    def queue_next(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        order=list(titles())
        remaining=order[order.index(self.course)+1:]
        if not remaining:return
        w=self.w
        draft=w.draft
        host=getattr(self,'host',w)
        def advance():
            if not w.isVisible() or w.draft is not draft or getattr(w,'tour',None):return
            if QApplication.activeModalWidget() or getattr(w,'pending_tour',None):
                QTimer.singleShot(250,w,advance)
                return
            Lesson(remaining[0]).launch(w)
        if host is not w and host.isVisible():
            host.finished.connect(lambda *_:QTimer.singleShot(250,w,advance))
        else:QTimer.singleShot(350,w,advance)
    def launch(self,w):
        self.w=w
        k=self.course
        if k=='library':
            import ai_library
            if not w.finish():return False
            self.directory=folder()
            if getattr(w,'tour',None):w.tour.stop()
            w.pending_tour=self
            try:ai_library.show(w)
            finally:w.pending_tour=None
            return True
        if not w.finish():return False
        if w.draft and not w.draft.flush():
            w.warn(w.hint.text())
            return False
        state=None if self.reset else read(k)
        if self.complete and state:
            self.start=len(self.items)-1
        raw=state['current'][0][0].src.reader.stream.getvalue() if state else (
            sample(k) if k in EXTRA else None if k=='basic' else brief(k))
        w.resetting=self.reset and w.draft and w.draft.course==k
        try:
            if not w.load([],demo_mode=True,practice_data=raw):return False
        finally:w.resetting=False
        if state:
            w.pages,w.idx=state['current']
            w.hist,w.future,w.zoom=state['hist'],state['future'],state['zoom']
            w.refresh()
        draft=Draft(w,k,state)
        if state:draft.view(state)
        else:draft.flush()
        if not w.ai.isHidden():w.ai.toggle()
        if k in EXTRA:
            if k in MODAL:
                w.pending_tour=self
                if k=='lock':self.start=0
                try:
                    if k=='print':w.print_pages()
                    elif w.launch_tool(k) and k=='lock':self.remember(len(self.items))
                finally:w.pending_tour=None
            else:
                if state and k=='review':
                    kind,size,color=state['review']
                    w.review.choose(kind);w.review.size.setValue(size);w.review.color.choose(color)
                self.attach(w)
            return True
        if k!='scan':
            w.scanner.stop()
            scan_edit.cache(w.page())[scan_edit.key(w.page())]=[]
        w.finder.field.clear()
        if k=='office':
            from office_ui import Convert
            d=Convert(w)
            self.attach(d)
            d.exec()
            d.deleteLater()
            return True
        if state and k=='basic':
            if self.start==2:self.start=1
            if self.start==6:w.finder.field.setText(state.get('find',''))
        if k=='basic' and self.start and not state:
            w.go(1)
            if 2<=self.start<=4:
                from scan_edit import targets
                from inline_ui import begin
                w.tool('original')
                r=next((r for r in targets(w.page()) if 200<r.box[1]<400),None)
                if r:
                    x,y,_,v=r.box
                    begin(w,x+4,(y+v)/2)
                if w.inline is None:self.start=1
                elif self.start>=3:
                    w.inline.insertPlainText('OK ')
                    if w.finish():
                        if self.start==4:w.undo()
                    else:self.start=2
        if k=='grid':
            w.tool('grid')
            g=w.gridtools
            w.merge_target=g.layout().itemAt(2).widget()
            w.split_target=g.layout().itemAt(3).widget()
            if self.start in (1,2) and g.regions:
                g.active=g.regions[0]
                g.selection=tuple((state or {}).get('selection') or (0,1,2,2))
                g.anchor=g.selection[:2]
                if self.start==2 and not state:g.command('merge')
        elif k=='scan':
            w.tool('original')
            if self.start==1:self.items[1]=self.items[0]
        elif k=='ai':
            w.ai.toggle()
            w.ai.scope.setCurrentIndex(0)
            if state:w.ai.input.setPlainText(state.get('prompt',''))
            elif self.start:w.ai.input.setPlainText(copy()[11])
        self.attach(w)
        w.raise_();w.activateWindow()
        return True
    def attach(self,h):
        from walkthrough import Tour
        if self.course=='library':
            h.lesson_folder=str(self.directory)
            self.group=lang.settings().value('lesson/bound','')
            if self.group not in h.groups.bound:self.start=0
        if self.course=='office':
            h.formats_target=h.formats[0]
        if self.course in MODAL or self.course=='office':self.w.draft.dialog(h)
        self.host=h
        Tour.attach(self,h)

class LessonProgress(Progress):
    def __init__(self,s):
        super().__init__(s)
        h=self.h
        self.lesson=s.lesson
        self.course=s.course
        if self.course=='ai':
            panel=h.ai
            panel.lesson_demo=button('',copy()[12],self.example,'outline')
            panel.layout().insertWidget(2,panel.lesson_demo)
            self.on(panel.input.textChanged,self.typing)
            panel.input.setFocus()
        elif self.course=='office':
            self.on(h.direction.activated,self.direction)
            for b in h.formats:self.on(b.clicked,self.format)
            self.on(h.accepted,self.converted)
            if not self.lesson.start:lang.settings().setValue('lesson/reverse',h.importing)
            if self.lesson.start==2:
                h.select(max(0,min(2,lang.settings().value('lesson/format',0,type=int))))
            if h.importing or self.lesson.start and lang.settings().value('lesson/reverse',False,type=bool):
                h.direction.setCurrentIndex(1)
                self.word()
                self.lesson.start=2
    def prepare(self,n):
        h=self.h
        if self.course=='library':
            if n and self.lesson.group not in h.groups.ids:
                self.message(copy()[14],True)
                return False
            h.tabs.setCurrentIndex(int(n>0))
            if n:
                h.groups.table.setCurrentCell(h.groups.ids.index(self.lesson.group),0)
        if self.course=='ai':
            h.ai.lesson_demo.setVisible(n!=2)
            if n==2 and not h.ai.history:
                t=copy()
                h.ai.chat.setPlainText(t[12]+'\n\n'+t[11]+'\n\n'+t[6]+' A   ·   '+t[7]+'   2030-06-12\n\nPDF   ·   1')
            elif n<2:h.ai.paint_chat()
        if self.course=='office' and n==2 and not h.importing:
            lang.settings().setValue('lesson/format',h.i)
        if self.course=='office' and n==1 and h.importing:
            self.s.items[1]=('file',tr('选择文件')+'  ·  Word → PDF')
        return True
    def typing(self):
        if self.h.draft:self.h.draft.later()
        if self.h.ai.input.toPlainText().strip():self.reach(1)
    def example(self):
        self.goto(2)
    def word(self):
        from docx import Document
        if not hasattr(self.h,'sample_dir'):
            self.h.sample_dir=TemporaryDirectory(ignore_cleanup_errors=True)
            self.h.finished.connect(lambda *_,tmp=self.h.sample_dir:tmp.cleanup())
        self.temp=self.h.sample_dir
        path=Path(self.temp.name)/'Project-A.docx'
        doc=Document();doc.add_heading(copy()[6]+' A',0)
        doc.add_paragraph(copy()[7]+'   2030-06-12')
        doc.save(path)
        self.h.use(str(path))
    def direction(self,i):
        lang.settings().setValue('lesson/reverse',bool(i))
        if i:
            self.word()
            self.goto(2)
        else:
            self.s.items[1]=steps('office')[1]
            self.goto(1)
    def format(self,*args):
        if not self.h.importing:self.reach(2)
    def converted(self):
        if self.h.output:self.lesson.remember(len(self.s.items))
    def event_done(self,event,detail=''):
        if self.closed:return
        k=self.course
        if event in ('problem','griderror','aierror'):return self.message(str(detail),True)
        if k in ('grid','scan') and event=='saved' and self.s.index==len(self.s.items)-1:self.s.move(1)
        elif k=='grid':
            if event=='cells' and self.s.index<=1:
                x,y,u,v=detail
                if v-y==1 and u-x==2:self.reach(1)
                else:self.message(copy()[8],True)
            if event=='gridop' and detail=='merge':self.reach(2)
            if event=='gridop' and detail.startswith('split'):self.reach(3)
        elif k=='scan':
            if event=='editing':self.reach(1)
            if event=='committed':self.reach(2)
            if event=='miss':self.message(copy()[9],True)
            if event=='cancelled':self.goto(0)
        elif k=='ai' and event=='answer':self.reach(2)
        elif k=='library':
            if event=='bound':
                self.lesson.group=self.h.groups.g
                lang.settings().setValue('lesson/bound',self.lesson.group)
                self.goto(1)
            if event=='started' and self.h.groups.g==self.lesson.group:self.reach(2)
    def close(self):
        super().close()
        if self.course=='ai':
            p=self.h.ai
            p.lesson_demo.hide();p.lesson_demo.deleteLater()
            p.paint_chat()
        if self.course=='library':self.h.lesson_folder=None
        if self.course in ('grid','scan') and self.h.pages and self.h.inline is None and self.h.mode in ('grid','original'):
            self.h.tool('')

