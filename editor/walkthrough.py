"""Offline, allow-listed routes. Manual content is always plain text."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolBar, QLabel, QFileDialog
import languages as lang
from languages import ui_text as tr
from manual_context import TOOLS
import toolbox

WORDS={
 'zh':'跟着做|上一步|下一步|结束引导',
 'en':'Guided practice|Previous step|Next step|End guide',
 'ja':'操作ガイド|前の手順|次の手順|ガイドを終了',
 'ko':'따라 하기|이전 단계|다음 단계|안내 종료',
 'de':'Schritt für Schritt|Zurück|Weiter|Anleitung beenden',
 'fr':'Pas à pas|Étape précédente|Étape suivante|Quitter le guide',
 'it':'Guida pratica|Passaggio precedente|Passaggio successivo|Chiudi guida',
 'pt':'Passo a passo|Passo anterior|Próximo passo|Encerrar guia',
 'es':'Paso a paso|Paso anterior|Paso siguiente|Cerrar guía',
 'ru':'Пошагово|Предыдущий шаг|Следующий шаг|Завершить обучение',
    'zh_TW': '跟著做|上一步|下一步|結束引導',
    'ar': 'التدريب الموجه|الخطوة السابقة|الخطوة التالية|نهاية الدليل',
}
PROMPTS={
 'zh':('请设置「{}」。选定或确认后，引导会自动继续。','确认设置后，点击「{}」。'),
 'en':('Set “{}”. The guide continues when you select or confirm a value.','Check your settings, then click “{}”.'),
 'ja':('「{}」を設定してください。選択または確定すると自動で進みます。','設定を確認し、「{}」をクリックします。'),
 'ko':('“{}” 값을 선택하거나 확정하면 다음 단계로 넘어갑니다.','설정을 확인하고 “{}”을(를) 클릭하세요.'),
 'de':('„{}“ einstellen. Nach Auswahl oder Bestätigung geht es automatisch weiter.','Einstellungen prüfen und auf „{}“ klicken.'),
 'fr':('Réglez « {} ». Le guide avance dès la sélection ou la validation.','Vérifiez les réglages et cliquez sur « {} ».'),
 'it':('Imposta «{}». La guida prosegue dopo la selezione o la conferma.','Verifica le impostazioni e fai clic su «{}».'),
 'es':('Configura «{}». La guía avanza al elegir o confirmar el valor.','Revisa los ajustes y haz clic en «{}».'),
 'pt':('Configure “{}”. O guia avança ao selecionar ou confirmar o valor.','Confira as opções e clique em “{}”.'),
 'ru':('Настройте «{}». После выбора или подтверждения переход произойдёт автоматически.','Проверьте настройки и нажмите «{}».'),
    'zh_TW': ('請設定「{}」。選定或確認後，引導會自動繼續。', '確認設定後，點選「{}」。'),
    'ar': ('حدد “{}”. سيستمر الدليل عند اختيارك أو تأكيد قيمة.', 'تحقق من إعداداتك، ثم انقر على “{}”.'),
}
ROUTES=[
 'demo open hub','demo open','open find pages','original','grid',
 'text picture pen find review','merge pages split','crop stamp numbers lock unlock',
 'photos raster images compress','print','ocr scan','office','settings','ai',
 'vision memory','history multi','folder offline','backup','restore','find settings hub','cleanup']
NAMES=dict(ocr='OCR 识别',office='Office 互转',demo='示例文档',open='打开文件',hub='工具中心',original='修改原文',grid='表格',
 text='加文字',picture='图片',pen='签名',find='全文查找  Ctrl + F',review='批注',print='打印',
 scan='修改原文',settings='AI 设置',ai='AI 助手',vision='自动识图',memory='识图与缓存',
 history='AI 记录与缓存',multi='多文档问答',folder='文件夹知识库',offline='一键离线缓存',
 backup='备份与恢复',restore='预览与选择恢复')
LIBRARY={'history','multi','folder','offline','backup','restore'}

# Chapter, then (control path, paragraph or table cell). Reuse the reviewed translations.
STEPS={
 'demo':(1,('area',6),('',7),('',8)),
 'open':(2,('area',4),('',6)),
 'original':(3,('area',2),('',3),('',4),('',9)),
 'grid':(4,('area',2),('gridtools',(4,2)),('gridtools',(4,3)),('gridtools',(4,4)),('area',(4,5))),
 'text':(5,('area',1),('',3)), 'picture':(5,('area',1),('',3)),
 'pen':(5,('area',1),('',2),('',3)), 'find':(5,('finder.field',6),('finder',7)),
 'review':(5,('review',10),('area',11),('',12)),
 'merge':(6,('',2),('',3),('',(2,6,None))),
 'pages':(6,('scope','页面范围'),('grid',3)),
 'split':(6,('mode','拆分方式'),('','拆分参数'),('ok','选择文件夹并导出')),
 'crop':(7,('scope','应用范围'),('preview',1),('',2)),
 'stamp':(7,('scope','应用范围'),('mode','水印类型'),('pos','位置'),('preview',4),('ok','应用到文档')),
 'numbers':(7,('scope','应用范围'),('first','起始编号'),('pos','位置'),('preview',5),('',6)),
 'lock':(7,('',(8,2)),('',9)), 'unlock':(7,('',(8,3)),('',9)),
 'photos':(8,('',1),('',2),('',3)),
 'raster':(8,('scope','页面范围'),('fmt',6),('dpi',8),('ok','选择文件夹并导出')),
 'images':(8,('scope',7),('ok','选择文件夹并导出')),
 'compress':(8,('',10),('',(2,6,None))),
 'print':(9,('dest',2),('scope','打印范围'),('size',3),('nup',4),('',5)),
 'scan':(10,('area',(2,2)),('',(3,3,None)),('',(3,4,None)),('',5)),
 'ocr':(10,('file','选择文件'),('scope','导出范围'),('',(2,3)),('ok',(2,4))),
 'office':(11,('direction','转换方向'),('file',0),('scope','导出范围'),('ok','转换并保存')),
 'settings':(12,('name',(3,2)),('url',(3,3)),('key',(3,4)),('model',(3,5)),('testbtn',4)),
 'ai':(13,('ai.scope',2),('ai.input',3),('ai',4)),
 'vision':(14,('ai',1),('ai.vision',2),('ai.input',3),('ai.auto_pic',5)),
 'memory':(14,('qa_limit',(6,3)),('summary_limit',(6,4)),('memory_enabled',8),('',10)),
 'history':(15,('search',3),('table',5)),
 'multi':(15,('table',5),('multi',6),('',7)),
 'folder':(16,('new_folder',1),('groups.manage_btn',2),('',4)),
 'offline':(16,('groups.offline',7),('groups.offline',8),('',9)),
 'backup':(17,('groups.backup',0),('',2),('',7),('',8)),
 'restore':(18,('groups.backup',0),('',1),('',4),('',6),('',7)),
 'hub':(6,('@merge',2),('@pages',3),('@ocr',(10,2,3)),('@office',(11,0,None))),
}

def steps(chapters,key):
    chapter,*items=STEPS[key]
    for path,item in items:
        if isinstance(item,str):
            text=PROMPTS[lang.code][int(path in ('ok','file'))].format(tr(item))
        else:
            if isinstance(item,tuple) and len(item)==3:
                topic,row,cell=item
                data=chapters[topic-1][1][row]
                text=data[1] if cell is None else ' · '.join(data[cell])
            elif isinstance(item,tuple):
                row,cell=item
                text=' · '.join(chapters[chapter-1][1][row][cell])
            else:
                text=chapters[chapter-1][1][item][1]
        yield path,text

def caption(key):
    return tr(NAMES[key]) if key in NAMES else toolbox.TITLES[key]

def current(d):
    kind=type(d).__name__
    if kind=='Convert':return 'ocr' if d.ocr_entry else 'office'
    if kind in ('StyleTool','OutputDialog'):return d.k
    if hasattr(d,'memory_enabled'):return 'memory'
    if kind=='QDialog':return {7:'lock',8:'photos'}.get(d.property('helpTopic'))
    return {'PrintPanel':'print','PageManager':'pages','Settings':'settings'}.get(kind)

class Actions(QToolBar):
    def __init__(self,g,editor):
        super().__init__(g)
        self.g=g
        self.editor=editor
        self.topic=None
        self.setStyleSheet('QToolBar{border:0;spacing:5px} QToolButton{padding:5px 9px;background:#eeedff;color:#483ec1;border-radius:5px} QToolButton:hover{background:#dedbff}')
    def populate(self,i):
        if self.topic==i:return
        self.topic=i
        self.clear()
        owner=self.g.parentWidget()
        keys=ROUTES[i].split()
        if owner is not self.editor:
            kind=type(owner).__name__
            if kind=='Hub':keys=[k for k in keys if k in TOOLS]
            elif kind=='Library':keys=[k for k in keys if k in LIBRARY]
            else:keys=[k for k in keys if k==current(owner)]
        self.setVisible(bool(keys))
        if keys:
            self.addWidget(QLabel('  '+WORDS[lang.code].split('|')[0]+'  '))
            for key in keys:
                a=self.addAction('▶  '+caption(key))
                a.setData(key)
                a.triggered.connect(lambda checked=False,k=key:self.start(k))
    def start(self,key):
        if key not in ROUTES[self.topic].split():return
        g=self.g
        owner=g.parentWidget()
        if key=='cleanup':
            from lesson_cleanup import launch
            g.hide()
            return launch(self.editor)
        tour=Tour(self.editor,key,g.chapters)
        g.hide()
        if owner is self.editor:
            if not tour.launch():g.show();g.raise_()
        elif type(owner).__name__=='Hub':
            owner.tour_action=tour.launch
            owner.accept()
        else:
            tour.attach(owner)
            owner.raise_();owner.activateWindow()

class Tour:
    def __init__(self,w,key,chapters):
        self.w=w
        self.key=key
        self.items=list(steps(chapters,key))
        if key=='split':
            self.split_examples={i:' · '.join(chapters[5][1][5][i]) for i in range(2,6)}
    def launch(self):
        w,k=self.w,self.key
        if not w.finish():return False
        if w.ai.vision.picker:w.ai.vision.cancel()
        if k=='demo':
            if not w.load([],demo_mode=True):return False
        elif k=='open' or (not w.pages and k not in LIBRARY|{'office','ocr','photos','hub','merge'}):
            paths=QFileDialog.getOpenFileNames(w,tr('打开文件'),'','PDF (*.pdf)')[0]
            if not paths or not w.load(paths):return False
        if k=='merge':
            from file_queue import collect
            paths=collect(w,caption(k))
            if not paths or not w.load(paths,bool(w.pages)):return False
        if getattr(w,'tour',None):w.tour.stop()
        if k in LIBRARY or k in {'print','hub'} or (k in TOOLS and k not in {'merge','compress','unlock'}):
            w.pending_tour=self
            try:
                if k in LIBRARY:
                    import ai_library
                    ai_library.show(w)
                elif k=='print':w.print_pages()
                elif k=='hub':w.open_hub()
                else:w.launch_tool(k)
                return w.pending_tour is None
            finally:w.pending_tour=None
        w.raise_();w.activateWindow()
        if k in {'ai','settings','vision','memory'}:
            if w.ai.isHidden():w.ai.toggle()
            if k=='memory':
                if not w.ai.memory_btn.isEnabled():return False
                import ai_memory
                ai_memory.configure(w.ai,self)
                return True
            if k=='settings':
                w.ai.configure()
                self.attach(w.ai.dialog)
                return True
        elif k=='find':w.finder.show_find()
        elif k in {'compress','unlock'}:
            w.launch_tool(k)
            if k=='unlock' and not w.password:return False
        else:w.tool({'scan':'original','open':'','demo':'original','merge':''}.get(k,k))
        self.attach(w)
        if k=='merge':w.tour.move(1)
        return True
    def attach(self,host):
        if getattr(host,'tour',None):host.tour.stop()
        host.tour=Strip(host,self)
        host.tour.show()
        host.tour.place()
        if host is not self.w:host.finished.connect(host.tour.stop)

from guide_auto import Progress, PracticeProgress
from guide_bubble import Bubble

class Strip(Bubble):
    def __init__(self,host,tour):
        super().__init__(host)
        self.host=host
        self.items=tour.items
        if tour.key=='split':self.split_examples=tour.split_examples
        self.lesson=tour
        self.course=getattr(tour,"course","basic")
        self.key=tour.key
        intro=self.key=='intro'
        self.practice=hasattr(tour,'remember')
        self.setup(tour.title if intro else caption(self.key),WORDS[lang.code].split('|'))
        from lessons import LessonProgress
        from practice_tools import ToolProgress
        cls=(PracticeProgress if self.course=="basic" else LessonProgress) if intro else ToolProgress if self.practice else Progress
        self.progress=cls(self)
        self.index=-1
        self.move(1+getattr(tour,"start",0))
    def move(self,delta):
        i=self.index+delta
        if i>=len(self.items):
            if self.practice:
                self.lesson.remember(len(self.items))
                self.stop()
                if self.host is not self.lesson.w and self.host.isVisible():
                    self.host.reject()
                return
            return self.stop()
        if i<0:return
        if self.practice and not self.progress.prepare(i):return
        self.index=i
        if self.practice:self.lesson.remember(i)
        path,text=self.items[i]
        if self.key=='split' and i==1:
            text=self.split_examples[[4,2,5,3][self.host.mode.currentIndex()]]
        self.counter.setText(f'{i+1}/{len(self.items)}')
        self.buttons[0].setEnabled(i>0)
        last=i+1==len(self.items)
        nxt=self.buttons[1]
        nxt.setText('✓' if last else '›')
        nxt.setToolTip(tr('完成') if last else WORDS[lang.code].split('|')[2])
        nxt.setAccessibleName(nxt.toolTip())
        self.body.setPlainText(text)
        self.body.setToolTip(text)
        self.body.setAccessibleName(text)
        if self.key in LIBRARY:
            self.host.tabs.setCurrentIndex(int(self.key in ('offline','backup','restore') or self.key=='folder' and i>0))
        self.pin=None
        self.progress.enter(text)
        self.place()

    def stop(self,*args):
        if self.host.tour is not self:return
        self.progress.close()
        if self.practice and getattr(self.lesson.w,'draft',None):
            self.lesson.w.draft.flush()
        self.host.tour=None
        self.dismiss()
