"""Observe guided operations. Never call a tool's submit, save or send method."""
from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtWidgets import QComboBox, QAbstractSpinBox, QLineEdit, QAbstractButton
from shiboken6 import isValid
import languages as lang
from languages import ui_text as tr

# Automatic progress, no match, connection, group, blank input, undo, correction.
COPY={
'zh':'自动跟进|没有匹配结果，请缩短关键词或勾选“含扫描图片”。|请查看下方错误，核对连接和模型后重试。|请勾选至少两份不同的 PDF。|请填写此项后继续。|已撤销。按 Ctrl + Y 重做后再保存。|请修正后重试',
'en':'Auto advance|No matches. Shorten the search or include scanned images.|Check the error below, connection and model, then retry.|Select at least two different PDFs.|Fill in this field to continue.|Undone. Press Ctrl + Y to redo before saving.|Please correct and retry',
'ja':'自動で進む|一致なし。検索語を短くするか、スキャン画像を含めてください。|下のエラー、接続、モデルを確認して再試行してください。|異なる PDF を 2 件以上選択してください。|この項目を入力してください。|元に戻しました。保存前に Ctrl + Y でやり直してください。|修正して再試行してください',
'ko':'자동 진행|검색어를 줄이거나 스캔 이미지를 포함하세요.|아래 오류와 연결 및 모델을 확인한 후 다시 시도하세요.|서로 다른 PDF를 두 개 이상 선택하세요.|이 항목을 입력하세요.|실행 취소됨. 저장 전 Ctrl + Y로 다시 실행하세요.|수정 후 다시 시도하세요',
'de':'Automatisch weiter|Keine Treffer. Suchbegriff kürzen oder Scans einbeziehen.|Fehler unten, Verbindung und Modell prüfen und erneut versuchen.|Mindestens zwei verschiedene PDFs auswählen.|Bitte dieses Feld ausfüllen.|Rückgängig gemacht. Vor dem Speichern mit Strg + Y wiederholen.|Bitte korrigieren und erneut versuchen',
'fr':'Avance automatique|Aucun résultat. Raccourcissez la recherche ou incluez les pages numérisées.|Vérifiez l’erreur, la connexion et le modèle avant de réessayer.|Cochez au moins deux PDF différents.|Renseignez ce champ.|Action annulée. Rétablissez avec Ctrl + Y avant d’enregistrer.|Corrigez et réessayez',
'it':'Avanzamento automatico|Nessun risultato. Accorcia la ricerca o includi le scansioni.|Controlla errore, connessione e modello e riprova.|Seleziona almeno due PDF diversi.|Compila questo campo.|Azione annullata. Ripeti con Ctrl + Y prima di salvare.|Correggi e riprova',
'pt':'Avanço automático|Sem resultados. Encurte a busca ou inclua imagens digitalizadas.|Confira o erro, a conexão e o modelo e tente de novo.|Selecione pelo menos dois PDFs diferentes.|Preencha este campo.|Ação desfeita. Use Ctrl + Y antes de salvar.|Corrija e tente novamente',
'es':'Avance automático|Sin resultados. Acorta la búsqueda o incluye imágenes escaneadas.|Revisa el error, la conexión y el modelo e inténtalo de nuevo.|Selecciona al menos dos PDF distintos.|Completa este campo.|Acción deshecha. Pulsa Ctrl + Y para rehacer antes de guardar.|Corrige y vuelve a intentarlo',
'ru':'Автопереход|Нет совпадений. Сократите запрос или включите сканы.|Проверьте ошибку ниже, подключение и модель и повторите попытку.|Выберите хотя бы два разных PDF.|Заполните это поле.|Действие отменено. Нажмите Ctrl + Y перед сохранением.|Исправьте и повторите попытку',
    'zh_TW': '自動跟進|沒有匹配結果，請縮短關鍵詞或勾選“含掃描圖片”。|請檢視下方錯誤，核對連線和模型後重試。|請勾選至少兩份不同的 PDF。|請填寫此項後繼續。|已撤銷。按 Ctrl + Y 重做後再儲存。|請修正後重試',
    'ar': 'التقدم التلقائي|لا توجد نتائج. قلل من البحث أو ضم الصور المسح الضوئي.|قم بمراجعة الخطأ أدناه، الاتصال والنموذج، ثم حاول مرة أخرى.|اختر على الأقل اثنين من PDF مختلفين.|أدخل هذا الحقل للاستمرار.|تم إلغاؤه. اضغط Ctrl + Y لإعادة التنفيذ قبل الحفظ.|يرجى تصحيح وإعادة المحاولة',
}

# A control can have alternatives for the same step. Missing/hidden fields never
# cause completion on their own. Values are read only when the user acts.
FIELDS={
 'stamp':['scope','mode text image','pos','alpha angle scale color face'],
 'crop':['scope','auto preview'],
 'numbers':['scope','first','pos','fmt size face'],
 'split':['mode','n groups mb extract'],
 'raster':['scope','fmt','dpi quality'],
 'images':['scope'], 'pages':['scope'],
 'print':['dest','scope range','size direction','nup duplex'],
 'office':['direction','file','scope mode fit'],
 'ocr':['file','scope','mode'],
 'settings':['name','url','key','model'],
 'ai':['ai.scope'], 'memory':['qa_limit','summary_limit','memory_enabled'],
 'history':['search'], 'vision':['ai.auto_pic'],
 'offline':['groups.offline.choice'],
}
EDIT={'original','scan','demo'}

class Progress(QObject):
    def __init__(self,strip):
        super().__init__(strip)
        self.s=strip
        self.h=h=strip.host
        self.k=k=strip.key
        self.words=COPY[lang.code].split('|')
        self.failed=False
        self.closed=False
        self.links=[]
        self.delay=QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.settled)
        self.fields={}
        self.undone=False
        self.quiet=QTimer(self)
        self.quiet.setSingleShot(True)
        self.quiet.timeout.connect(self.after_edit)
        strip.counter.setToolTip(self.words[0])
        for i,row in enumerate(FIELDS.get(k,[])):
            for path in row.split():
                obj=h
                for name in path.split('.'):obj=getattr(obj,name,None)
                self.watch(obj,i,path)
        if k=='settings':self.on(h.client.error,self.api_failed)
        if k=='lock':
            for obj in h.password_fields:self.watch(obj,0,'password')
        if k=='photos':
            for j,obj in enumerate(h.photo_fields):self.watch(obj,min(j,1),'photo')
        if k=='office':
            for obj in h.formats:self.watch(obj,2,'format')
        if k=='pages':self.on(h.grid.itemSelectionChanged,self.selection)
        if k in ('multi','history'):self.on(h.table.itemChanged,self.selection)
        if k in ('backup','restore','offline'):self.on(h.groups.table.itemSelectionChanged,self.selection)
        if k in ('open','merge','review'):self.on(h.area.verticalScrollBar().actionTriggered,self.scrolled)
        if k=='find':self.on(h.finder.field.textChanged,self.reset_search)

    def on(self,signal,slot):
        self.links.append(signal.connect(slot))

    def watch(self,obj,i,path):
        if obj is None:return
        self.fields[obj]=(i,path,obj)
        if isinstance(obj,QComboBox):
            self.on(obj.activated,self.chosen)
            if obj.isEditable():
                line=obj.lineEdit()
                self.fields[line]=(i,path,obj)
                self.on(line.textEdited,self.typing)
                self.on(line.editingFinished,self.confirm)
        elif isinstance(obj,QAbstractSpinBox):
            self.on(obj.valueChanged,self.typing)
            self.on(obj.editingFinished,self.confirm)
        elif isinstance(obj,QLineEdit):
            self.on(obj.textEdited,self.typing)
            self.on(obj.editingFinished,self.confirm)
        elif isinstance(obj,QAbstractButton):
            self.on(obj.clicked,self.chosen)


    def close(self):
        self.closed=True
        self.delay.stop()
        self.quiet.stop()
        for link in self.links:QObject.disconnect(link)
        self.links.clear()
        self.fields.clear()

    def enter(self,text):
        self.delay.stop()
        self.quiet.stop()
        self.normal=text
        self.failed=False
        self.s.body.setStyleSheet('')
        self.s.counter.setText(f'{self.s.index+1}/{len(self.s.items)}')

    def message(self,text='',bad=False):
        self.failed=bad
        body=self.s.body
        body.setStyleSheet('QTextBrowser{color:#923800;background:#fff1dc;border-radius:4px}' if bad else '')
        value=('⚠  ' if bad else '')+(text or self.normal)
        body.setPlainText(value)
        body.setToolTip(value)
        body.setAccessibleName(value)
        self.s.place()

    def goto(self,n):
        if n!=self.s.index:self.s.move(n-self.s.index)
        elif self.failed:self.message()

    def reach(self,n):
        if n>self.s.index:self.goto(n)
        elif self.failed:self.message()

    def api_failed(self,*_):
        self.message(self.words[2],True)

    def scrolled(self,*_):
        if self.h.area.verticalScrollBar().maximum()>0:
            if self.k=='review' and self.s.index==0:return
            self.reach(1 if self.k=='open' else 2)

    def reset_search(self,*_):
        self.goto(0)

    def selection(self,*_):
        h=self.h
        if self.k=='pages':
            if h.grid.selectedItems():self.reach(1)
            elif self.s.index:
                self.goto(0)
                self.message(tr('请选择至少一页。'),True)
        elif self.k in ('history','multi'):
            if h.multi.isEnabled():self.reach(1)
            elif self.k=='multi':
                self.goto(0)
                self.message(self.words[3],True)
        elif h.groups.g:self.reach(1)

    def typing(self,*_):
        if self.failed:self.message()
        self.pending=self.fields[self.sender()]
        self.delay.start(700)

    def settled(self):
        # A pause is sufficient to report an error. For free text wait for
        # Enter or focus transfer to avoid treating partial input as final.
        i,path,obj=self.pending
        if isValid(obj):
            self.check(i,path,obj,isinstance(obj,QAbstractSpinBox) or path=='search')

    def confirm(self,*_):
        obj=self.sender()
        if isinstance(obj,QLineEdit) and not obj.isModified():return
        self.chosen()

    def chosen(self,*_):
        entry=self.fields.get(self.sender())
        if entry:
            self.delay.stop()
            self.check(*entry,True)

    def validate(self,i,path,obj):
        h,k=self.h,self.k
        if path=='password':
            a,b=h.password_fields
            if not b.text():return False
            if not h.ok.isEnabled():raise ValueError(tr('请确认两次密码一致，且不超过 127 字节。'))
        if k=='settings' and i:
            from ai_api import endpoint
            local=endpoint(h.url.text())[1]
            if i>=2 and not local and not h.key.text().strip():raise ValueError(tr('API Key')+' · '+self.words[4])
            if i==3 and not h.model.currentText().strip():raise ValueError(tr('文本模型')+' · '+self.words[4])
        if k=='print':
            if h.scope.currentIndex()==2:
                if path=='scope' and not h.range.text():return False
                from engine import ranges
                ranges(h.range.text(),len(h.pages))
        if k in ('stamp','numbers','crop'):h.ids()
        if k=='stamp' and i>=1:
            if h.mode.currentIndex()==1 and not h.file:raise ValueError(tr('请先选择一张水印图片。'))
            if h.mode.currentIndex()==0 and not h.text.text().strip():raise ValueError(tr('请输入水印文字。'))
        if k=='crop' and i==1 and not h.auto.isChecked() and h.preview.area==(0,0,1,1):
            raise ValueError(tr('请先在右侧框选区域，或勾选自动去白边。'))
        if k=='split' and i==1:
            m=h.mode.currentIndex()
            if m==1:
                from engine import ranges
                ranges(h.groups.text(),len(h.w.pages))
            elif m==3:h.extract.ids()
        if k in ('pages','raster','images'):h.scope.ids()
        if k in ('office','ocr'):
            if path=='file' and not h.source:return False
            if not h.source and (h.importing or not h.w.pages):
                if path=='direction':return True
                raise ValueError(tr('选择源文件'))
            if not h.scope.isHidden():h.scope.ids()
        if path=='search':
            if not h.search.text().strip():return False
            if not h.ids:raise ValueError(tr('未找到'))
        return True

    def check(self,i,path,obj,advance):
        if self.closed or not self.s.isVisible() or not obj.isVisible():return
        h,k=self.h,self.k
        if path in ('scope','extract') and isinstance(obj,QComboBox) and obj.currentIndex()==4 and not obj.currentText() and self.sender() is obj:return
        try:
            if not self.validate(i,path,obj):return
        except (ValueError,OverflowError) as e:
            if i<self.s.index:self.goto(i)
            self.message(str(e) or self.words[6],True)
            return
        if self.failed:self.message()
        if not advance:return
        if k=='split' and path=='mode' and self.s.index>=1:
            self.s.move(1-self.s.index)
            return
        if k in ('office','ocr') and path=='file' and h.scope.isHidden():
            self.goto(2 if k=='ocr' else 3)
        elif k=='office' and path=='direction':self.goto(1)
        elif k=='settings' and path=='name':self.goto(1)
        elif k=='stamp' and path=='mode' and h.mode.currentIndex()==2:self.goto(3)
        elif k=='settings' and path=='url':
            from ai_api import endpoint
            self.goto(3 if endpoint(h.url.text())[1] else 2)
        elif k=='history' and h.ids:self.reach(1)
        else:self.reach(i+1)

    def after_edit(self):
        ed=self.h.inline
        if ed is not None and not ed.error and not ed.check.isActive():
            self.reach(1 if self.k=='demo' else 2)

    def event_done(self,event,detail=''):
        if self.closed:return
        k,h=self.k,self.h
        if event=='cropped' and k=='crop':
            self.check(1,'preview',h.preview,True)
        if event=='previewed' and k in ('stamp','numbers') and self.s.index==3:
            self.reach(4)
        if k in EDIT or k=='grid':
            self.quiet.stop()
            if event=='miss':self.message(tr('请点击框内文字，未框选的区域未识别到文字。'),True)
            elif event=='problem':self.message(str(detail),True)
            elif event=='editing' and k!='grid':self.goto(0 if k=='demo' else 1)
            elif event=='cancelled' and k!='grid':self.goto(0)
            elif event=='edited' and k!='grid':self.quiet.start(550)
            elif event=='committed':self.reach(1 if k in ('demo','grid') else 3)
        if k=='demo':
            if event=='undo':self.undone=True;self.goto(1);self.message(self.words[5])
            if event=='redo' and self.undone:self.undone=False;self.goto(2)
        if k=='grid':
            if event=='griderror':self.message(str(detail),True)
            if event=='cells':
                x,y,u,v=detail
                if (u-x)*(v-y)>1:self.reach(2)
                elif self.failed:self.message()
            if event=='gridop':
                if detail=='resize':self.s.stop()
                elif detail=='merge' or detail.startswith('split'):self.reach(4)
                elif detail in ('above','below','left','right','delrow','delcol'):self.reach(3)
        if event=='saved' and k in ('demo','open','merge','compress','unlock','original','scan','review','text','picture','pen'):self.s.stop()
        elif k in ('text','picture','pen','review') and event==k:self.reach(2 if k=='pen' else 1)
        elif k in ('text','picture','pen','review') and event=='adjust':self.reach(2)
        elif k=='find':
            if event=='found':self.reach(1)
            elif event=='empty':self.message(self.words[1],True)
        elif k in ('ai','vision') and event=='aihint':self.message(detail,True)
        elif k in ('ai','vision') and event=='aierror':self.message(self.words[2],True)
        elif k=='settings' and event=='tested':self.reach(4)
        elif k=='vision' and event=='attached':self.reach(2)
        elif k in ('ai','vision') and event=='answer':self.reach(2 if k=='ai' else 3)
        elif k=='folder' and event in ('bound','managed'):self.reach(1 if event=='bound' else 2)
        elif k=='offline' and event=='started':self.reach(2)
        elif event=='menu' and k=='backup' and detail in ('save','schedule'):self.reach(1 if detail=='save' else 2)
        elif event=='menu' and k=='restore' and detail=='history':self.reach(1)

class PracticeProgress(Progress):
    """Advance only on real editor events. The arrows never execute a document action."""
    def __init__(self,strip):
        super().__init__(strip)
        self.switching=False
        self.search_ready=QTimer(self)
        self.search_ready.setSingleShot(True)
        self.search_ready.timeout.connect(self.matches_ready)
        self.on(self.h.finder.field.textChanged,self.query_changed)
        self.on(self.h.area.verticalScrollBar().valueChanged,self.scrolling)
        self.check_page=QTimer(self)
        self.check_page.setSingleShot(True)
        self.check_page.timeout.connect(self.page_ready)

    def scrolling(self,*_):
        if self.s.index==0:self.check_page.start(170)

    def page_ready(self):
        if self.h.idx==1 and self.s.index==0:self.goto(1)

    def query_changed(self,*_):
        self.search_ready.stop()
        if self.failed:self.message()

    def matches_ready(self):
        if self.s.index==6 and self.h.finder.results:self.goto(7)

    def prepare(self,n):
        h=self.h
        if self.switching:return False
        self.switching=True
        try:
            if h.inline and n!=2 and not h.finish():return False
            if n<6 and not h.finder.isHidden():h.finder.dismiss()
            if n==1:h.tool('original')
            elif n==5:
                h.tool('review')
                h.review.choose('highlight')
            elif n==6:h.finder.show_find()
            elif n!=2:h.tool('')
            return True
        finally:self.switching=False

    def event_done(self,event,detail=''):
        if self.closed:return
        if event=='problem':return self.message(str(detail),True)
        if self.switching:return
        i=self.s.index
        if event=='miss' and i in (1,2):
            self.message(tr('请点击框内文字，未框选的区域未识别到文字。'),True)
        elif event=='edited' and self.failed:self.message()
        elif event=='page2' and i==0:self.goto(1)
        elif event=='editing' and i in (0,1):self.goto(2)
        elif event=='cancelled' and i==2:self.goto(1)
        elif event=='committed' and i in (1,2):self.goto(3)
        elif event=='undo' and i==3:self.goto(4)
        elif event=='redo' and i==4:self.goto(5)
        elif event=='review' and i==5:self.goto(6)
        elif event=='found' and i==6:self.search_ready.start(600)
        elif event=='empty' and i==6:self.message(self.words[1],True)
        elif event=='saved' and i==7:self.s.move(1)

    def close(self):
        self.search_ready.stop()
        self.check_page.stop()
        super().close()
        if self.h.pages and self.h.inline is None and self.h.mode in ('review','original'):
            self.h.tool('')


