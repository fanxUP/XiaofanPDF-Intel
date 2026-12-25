"""V1.9.0 desktop navigation. Keep document mutations in the existing editor."""
from design import *
import languages as lang
from languages import ui_text as tr
import toolbox as tb
from ui_polish import DropPanel,word
from pathlib import Path

V='#6839df'
WORDS={
'zh':'文件|开始|编辑|插入|页面|转换|保护|视图|帮助|阅读|已固定|扫描文字编辑|搜索功能|当前文字|编辑文字|识别结果|试用示例文档|拖入文件即可打开|上次打开|缩略图|压缩 PDF|PDF 转 Word|功能区',
'zh_TW':'檔案|常用|編輯|插入|頁面|轉換|保護|檢視|說明|閱讀|已釘選|掃描文字編輯|搜尋功能|目前文字|編輯文字|辨識結果|試用範例文件|拖入檔案即可開啟|上次開啟|縮圖|壓縮 PDF|PDF 轉 Word|功能區',
'en':'File|Home|Edit|Insert|Pages|Convert|Protect|View|Help|Read|Pinned|Edit scanned text|Find a tool|Current text|Edit text|OCR results|Open sample|Drop files here to open|Last opened|Thumbnails|Compress PDF|PDF to Word|Ribbon',
'ja':'ファイル|ホーム|編集|挿入|ページ|変換|保護|表示|ヘルプ|閲覧|ピン留め|スキャン文字の編集|機能を検索|現在の文字|文字を編集|認識結果|サンプルを開く|ファイルをドロップして開く|前回開いた日時|サムネイル|PDF 圧縮|PDF から Word|リボン',
'ko':'파일|홈|편집|삽입|페이지|변환|보호|보기|도움말|읽기|고정됨|스캔 텍스트 편집|기능 검색|현재 텍스트|텍스트 편집|인식 결과|예제 열기|파일을 끌어 놓아 열기|마지막 열기|축소판|PDF 압축|PDF를 Word로|리본',
'de':'Datei|Start|Bearbeiten|Einfügen|Seiten|Konvertieren|Schutz|Ansicht|Hilfe|Lesen|Angeheftet|Scantext bearbeiten|Werkzeug suchen|Aktueller Text|Text bearbeiten|OCR-Ergebnis|Beispiel öffnen|Dateien zum Öffnen hier ablegen|Zuletzt geöffnet|Miniaturen|PDF verkleinern|PDF in Word|Menüband',
'fr':'Fichier|Accueil|Édition|Insertion|Pages|Convertir|Protéger|Affichage|Aide|Lecture|Épinglés|Modifier le texte numérisé|Chercher un outil|Texte actuel|Modifier le texte|Résultat OCR|Ouvrir un exemple|Déposez les fichiers ici pour les ouvrir|Dernière ouverture|Miniatures|Compresser PDF|PDF en Word|Ruban',
'it':'File|Home|Modifica|Inserisci|Pagine|Converti|Proteggi|Vista|Guida|Lettura|Preferiti|Modifica testo acquisito|Cerca strumento|Testo attuale|Modifica testo|Risultati OCR|Apri esempio|Trascina qui i file per aprirli|Ultima apertura|Miniature|Comprimi PDF|PDF in Word|Barra multifunzione',
'pt':'Arquivo|Início|Editar|Inserir|Páginas|Converter|Proteger|Exibir|Ajuda|Leitura|Fixados|Editar texto digitalizado|Buscar ferramenta|Texto atual|Editar texto|Resultado OCR|Abrir exemplo|Solte arquivos aqui para abrir|Última abertura|Miniaturas|Comprimir PDF|PDF para Word|Faixa de opções',
'es':'Archivo|Inicio|Editar|Insertar|Páginas|Convertir|Proteger|Vista|Ayuda|Lectura|Fijados|Editar texto escaneado|Buscar herramienta|Texto actual|Editar texto|Resultado OCR|Abrir ejemplo|Suelta archivos aquí para abrirlos|Última apertura|Miniaturas|Comprimir PDF|PDF a Word|Cinta',
'ru':'Файл|Главная|Правка|Вставка|Страницы|Конвертация|Защита|Вид|Помощь|Чтение|Закреплённые|Правка текста скана|Найти инструмент|Текущий текст|Правка текста|Результаты OCR|Открыть пример|Перетащите файлы сюда, чтобы открыть|Последнее открытие|Миниатюры|Сжать PDF|PDF в Word|Лента',
'ar':'ملف|الرئيسية|تحرير|إدراج|الصفحات|تحويل|حماية|عرض|مساعدة|قراءة|المثبّتة|تحرير النص الممسوح|البحث عن أداة|النص الحالي|تحرير النص|نتائج التعرف|فتح مثال|أفلت الملفات هنا لفتحها|آخر فتح|الصور المصغّرة|ضغط PDF|PDF إلى Word|الشريط'}
def t(n):return WORDS[lang.code].split('|')[n]

paths.update(eraser='M4 12L14 2 22 10 11 21H8L2 15Z M8 8L16 16 M11 21H22',high='M3 18L13 8 17 12 7 22H3Z M13 8L17 4 21 8 17 12 M13 21H22',word='M14 3H5v18h14V8l-5-5v5h5M8 11l2 6 2-4 2 4 2-6',slide='M3 4H21V17H3Z M12 17V21 M8 21H16 M7 13L11 9 14 11 17 7',sheet='M3 4H21V20H3Z M3 9H21 M3 14H21 M9 9V20 M15 9V20',panel='M3 4H21V20H3Z M9 4V20',down='M5 9L12 16 19 9',up='M5 15L12 8 19 15',gear='M3 6h18M3 12h18M3 18h18M8 4v4M15 10v4M8 16v4')
class HomeCard(QToolButton):
    def paintEvent(self,event):
        opt=QStyleOptionToolButton()
        self.initStyleOption(opt)
        opt.icon=QIcon();opt.text=''
        p=QPainter(self)
        self.style().drawComplexControl(QStyle.CC_ToolButton,opt,p,self)
        side=self.iconSize().height()
        h=self.fontMetrics().height()
        y=(self.height()-side-8-h)//2
        self.icon().paint(p,QRect((self.width()-side)//2,y,side,side))
        p.setPen(QColor('#5d29cf' if self.underMouse() else '#273147'))
        p.drawText(QRect(0,y+side+8,self.width(),h),Qt.AlignCenter,self.text())
        p.end()

def tile(k,title,fn,home=False):
    b=HomeCard() if home else QToolButton();b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    col={'word':'#3077da','picture':'#159989','camera':V,'high':'#df920a','sheet':'#18976e','review':'#3274dc','merge':V,'split':'#0e9685','slide':'#da6532','zip':'#158f7e','eraser':V,'text':V}
    sz=28 if home else 23
    b.setIcon(icon(k,col.get(k,'#38435e'),sz));b.setIconSize(QSize(sz,sz))
    b.setText(title);b.setToolTip(title);b.setAccessibleName(title)
    b.setCursor(Qt.PointingHandCursor);b.clicked.connect(lambda:fn())
    b.setStyleSheet('QToolButton{color:#273147;font-size:13px;padding:4px;'+('background:white;border:1px solid #e1e4ef;border-radius:10px' if home else 'background:transparent;border:0;border-radius:6px')+'} QToolButton:hover,QToolButton:checked{background:#eeeaff;color:#5d29cf}')
    b.setFixedHeight(87 if home else 57)
    b.ensurePolished();b.setMinimumWidth(max(76 if home else 62,b.fontMetrics().horizontalAdvance(title)+20))
    if home:b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    return b

class Compact(QObject):
    def __init__(self,w):
        super().__init__(w)
        self.items=[(b,b.text()) for b in (w.ai_btn,w.exp,w.save_button)]
        for b,title in self.items:
            b.setAccessibleName(title)
            b.setToolTip(title+'   '+b.toolTip())
        w.installEventFilter(self)
    def eventFilter(self,obj,event):
        if event.type() in (QEvent.Resize,QEvent.Show):
            small=obj.width()<(1190 if lang.code in ('zh','zh_TW') else 1340)
            for b,title in self.items:
                b.setText('' if small else title)
                b.setStyleSheet('QPushButton{padding:5px 8px}' if small else '')
        return False

class Strip(QWidget):
    def __init__(self,height):
        super().__init__()
        row=box(self,False,0,0);self.setFixedHeight(height)
        a=self.area=QScrollArea();a.setFrameShape(QFrame.NoFrame)
        a.setStyleSheet('QScrollArea{background:white;border:0}')
        a.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);a.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        a.setWidgetResizable(True)
        self.body=QWidget();self.body.setObjectName('stripBody');self.body.setStyleSheet('QWidget#stripBody{background-color:white}')
        self.row=box(self.body,False,0,1)
        self.row.setSizeConstraint(QLayout.SetMinimumSize)
        a.setWidget(self.body);sb=a.horizontalScrollBar()
        self.arrows=[]
        for direction,k in [(-1,'left'),(1,'right')]:
            if direction==1:row.addWidget(a,1)
            key=('right' if direction<0 else 'left') if lang.code=='ar' else k
            b=button(key,'',lambda d=direction:sb.setValue(sb.value()+d*max(80,a.width()-94)))
            b.setFixedSize(26,32);b.setStyleSheet("padding:0;background:#f2eeff");b.setAutoRepeat(True);b.hide()
            self.arrows.append(b);row.addWidget(b)
        sb.rangeChanged.connect(self.update_arrows)
    def update_arrows(self,lo,hi):
        for b in self.arrows:b.setVisible(hi>0)

def home(w):
    import startup_health as health
    from recent_files import Recent
    from feedback_ui import feedback_button
    from support_ui import support_button
    from legal_view import show_notices,caption
    screen=QWidget();w.stack.addWidget(screen)
    main=box(screen,False,0,0)
    nav=bar(main,'background:white;border-right:1px solid #e3e6ee',True,(13,22,13,14),5)
    nav.parentWidget().setFixedWidth(216)
    brand=box();nav.addLayout(brand);w.brand(brand)
    title=brand.itemAt(1).widget();title.setWordWrap(True);title.setStyleSheet('font-size:16px;font-weight:bold;color:#21263a')
    nav.addSpacing(14)
    def add(b):
        b.setToolTip(b.toolTip() or b.text());b.setAccessibleName(b.toolTip())
        b.setFixedHeight(39);b.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        b.setStyleSheet('QPushButton{text-align:'+('right' if lang.code=='ar' else 'left')+';padding:6px 10px;font-size:13px} QPushButton:checked{background:#eeeaff;color:#6032ce}')
        b.setText(b.fontMetrics().elidedText(b.text(),Qt.ElideRight,140));nav.addWidget(b);return b
    add(button('folder',tr('打开文件'),w.open,'primary'))
    add(button('play',t(16),lambda:w.load([],demo_mode=True)))
    w.recent=Recent(w)
    def show(pin):
        w.recent.pinned_only=pin;w.recent.search.clear();w.recent.refresh()
        allfiles.setChecked(not pin);pins.setChecked(pin)
    allfiles=add(button('history',tr('最近打开'),lambda:show(False)))
    pins=add(button('pin',t(10),lambda:show(True)))
    for b in (allfiles,pins):b.setCheckable(True)
    allfiles.setChecked(True)
    add(button('grid',tr('工具中心'),w.open_hub))
    def show_library():
        from ai_library import show
        show(w)
    add(button('ai',tr('AI 记录与缓存'),show_library))
    add(button('office',tr(' Office 互转').strip(),w.home_office))
    add(button('picture',tr('图片转 PDF'),lambda:w.launch_tool('photos')))
    nav.addStretch()
    w.help_button=add(button('help',tr('使用帮助')+'  F1',w.show_help))
    w.feedback_button=add(feedback_button(w));w.support_button=add(support_button(w))
    add(button('safe',caption(),lambda:show_notices(w)))
    nav.addWidget(label('    V1.9.0  OSS',12,'#747d95'))
    mainbox=box(None,True,(27,20,27,12),13);main.addLayout(mainbox,1)
    head=box();mainbox.addLayout(head);head.addWidget(label(tr('常用工具'),20,'#20273c',True));head.addStretch()
    head.addWidget(button('grid',tr('工具中心'),w.open_hub,'accent'))
    cards=Strip(91);cards.body.setStyleSheet('QWidget#stripBody{background:transparent}');cards.area.setStyleSheet('background:transparent;border:0')
    cards.row.setSpacing(10);mainbox.addWidget(cards)
    for key,k,txt in [('office','word',t(21)),('raster','picture',tb.TITLES['raster']),('merge','merge',tr('合并 PDF')),('split','split',tr('高级拆分')),('ocr','camera',tr('OCR 识别…').rstrip('…')),('cleanup','eraser',tb.TITLES['cleanup']),('compress','zip',t(20))]:
        cards.row.addWidget(tile(k,txt,lambda key=key:w.launch_tool(key),True),1)
    zone=DropPanel();mainbox.addWidget(zone)
    drop=box(zone,False,(18,16,18,16),18)
    drop.addStretch();ic=QLabel();ic.setPixmap(icon('folder',V,32).pixmap(32,32));drop.addWidget(ic)
    text=box(None,True,0,4);drop.addLayout(text);text.addWidget(label(t(17),16,'#302457',True))
    hint=label(tr('拖入 PDF 或图片开始编辑，也可拖入 Word、Excel 或 PPT 转为 PDF。'),12,'#646881');hint.setWordWrap(True);hint.setMinimumWidth(310);hint.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Preferred);text.addWidget(hint)
    drop.addWidget(button('folder',tr('打开文件'),w.open,'accent'));drop.addStretch()
    mainbox.addWidget(w.recent,1)
    foot=box();mainbox.addLayout(foot)
    if health.SAFE:foot.addWidget(label('Safe mode',12,V))
    foot.addWidget(label(tr('启动时'),13));w.startup=QComboBox()
    w.startup.addItems([tr('打开首页'),tr('恢复上次的标签页')]);w.startup.setCurrentIndex(int(w.documents.resume))
    w.startup.setAccessibleName(tr('启动时'));w.startup.activated.connect(w.documents.set_resume)
    foot.addWidget(w.startup);foot.addStretch();foot.addWidget(label(tr('语言'),13));foot.addWidget(lang.selector(w))

class Inspect(QWidget):
    def __init__(self,w):
        super().__init__();self.w=w;self.busy=False
        self.setFixedWidth(253);self.setAttribute(Qt.WA_StyledBackground)
        self.mini=QFrame(w.area.viewport())
        self.mini.setObjectName('formatMini')
        self.mini.setStyleSheet('QFrame#formatMini{background:white;border:1px solid #c9bdf2;border-radius:7px}')
        tools=box(self.mini,False,(5,3,5,3),3)
        for k,txt,fn in [('','B',w.fontbar.bold.click),('','A',w.fontbar.ink.click),('undo','',w.undo),('redo','',lambda:w.undo(True)),('save','',w.finish)]:
            b=button(k,txt,fn);b.setFocusPolicy(Qt.NoFocus);b.setFixedSize(32,32);b.setStyleSheet('QPushButton{padding:0;font-weight:bold} QPushButton:hover{background:#efeaff}')
            b.setToolTip({'undo':w.u.toolTip(),'redo':w.r.toolTip(),'save':tr('应用修改')}.get(k,w.fontbar.ink.toolTip() if txt=='A' else w.fontbar.bold.toolTip()))
            tools.addWidget(b)
        self.mini.hide()
        w.area.verticalScrollBar().valueChanged.connect(self.place)
        w.area.horizontalScrollBar().valueChanged.connect(self.place);self.setObjectName('inspect')
        self.setStyleSheet('QWidget#inspect{background:white;border-left:1px solid #dce0eb}')
        l=box(self,True,(14,18,14,12),12)
        title=label(t(11),16,'#232c41',True);title.setWordWrap(True);l.addWidget(title)
        l.addWidget(label(t(13),13,V,True))
        self.field=QTextEdit();self.field.setAcceptRichText(False);self.field.setMaximumHeight(172);self.field.setMinimumHeight(50)
        self.field.setStyleSheet('QTextEdit{border:1px solid #ac94ff;border-radius:6px;padding:5px;background:#fbfaff}')
        l.addWidget(self.field)
        info=label(tr('本地 OCR 已就绪   ·   单击文字修改，建议核对识别结果'),12,'#747e95');info.setWordWrap(True);l.addWidget(info)
        l.addStretch()
        l.addWidget(button('save',tr('应用修改'),w.finish,'primary'));l.addWidget(button('',tr('取消'),lambda:w.finish(True)))
        self.field.textChanged.connect(self.push)
        self.hide()
    def place(self,*_):
        ed=self.w.inline;vp=self.w.area.viewport()
        if self.isHidden() or not ed or not ed.isVisible() or not ed.textCursor().hasSelection():
            self.mini.hide();return
        pos=ed.mapTo(vp,ed.cursorRect().topLeft())
        self.mini.adjustSize()
        if pos.y()<=self.mini.height()+6 or pos.y()>vp.height() or vp.width()<self.mini.width():
            self.mini.hide();return
        self.mini.move(max(0,min(vp.width()-self.mini.width(),pos.x()-40)),pos.y()-self.mini.height()-6)
        self.mini.show();self.mini.raise_()
    def bind(self,ed):
        if not ed or not getattr(ed.par,'scan',False):
            self.mini.hide();self.hide();return
        ed.selectionChanged.connect(self.place)
        self.busy=True;self.field.setPlainText(ed.toPlainText());self.busy=False
        ed.textChanged.connect(self.pull)
        self.setVisible(self.w.ai.isHidden())
    def push(self):
        ed=self.w.inline
        if self.busy or not ed:return
        self.busy=True
        try:
            a,b=ed.toPlainText(),self.field.toPlainText()
            start=end=0
            while start<min(len(a),len(b)) and a[start]==b[start]:start+=1
            while end<min(len(a),len(b))-start and a[-end-1]==b[-end-1]:end+=1
            cur=ed.textCursor()
            def units(s):return len(s.encode('utf-16-le'))//2
            cur.setPosition(units(a[:start]));cur.setPosition(units(a[:len(a)-end]),QTextCursor.KeepAnchor)
            cur.insertText(b[start:len(b)-end]);ed.setTextCursor(cur)
        finally:self.busy=False
    def pull(self):
        if self.busy or self.sender() is not self.w.inline:return
        self.busy=True;self.field.setPlainText(self.w.inline.toPlainText());self.busy=False

def ribbon(w,main,top):
    from review import TOOLS
    from legal_view import show_notices,caption
    nav=Strip(39);w.nav=nav;top.addWidget(nav,1)
    w.groups=QStackedWidget();main.addWidget(w.groups);w.groups.setFixedHeight(86)
    w.groups.setStyleSheet('QStackedWidget{background:white;border:0}')
    w.tools={};w.commands={};w.tabs_ui=[]
    def add(key,ic,title,fn):w.commands[key]=(ic,title,fn)
    def mode(k):
        if w.finish():w.tool(k)
    for k,ic,title in [('', 'cursor',tr('选择')),('original','text',t(14)),('text','plus',tr('加文字')),('picture','picture',tr('图片')),('pen','pen',tr('签名')),('grid','grid',tr('表格')),('review','review',tr('批注'))]:
        add(k,ic,title,lambda k=k:mode(k))
    for k,title,_,ic in tb.TOOLS:
        add(k,'eraser' if k=='cleanup' else ic,title,lambda k=k:w.launch_tool(k))
    add('ocr','camera',tr('OCR 识别…').rstrip('…'),w.ocr)
    add('office','office',tr(' Office 互转').strip(),w.office)
    add('native','stamp',word(0),lambda:w.launch_tool('native'))
    def mark(k):
        if w.finish():w.tool('review');w.review.choose(k)
    for k,title in TOOLS.items():
        add(k,'high' if k=='highlight' else 'pen' if k=='ink' else 'review',title,lambda k=k:mark(k))
    for k,ic,title in [('word','word',t(21)),('excel','sheet','Excel'),('ppt','slide','PowerPoint')]:
        add(k,ic,title,lambda k=k:w.office(k))
    for k,ic,title,fn in [
        ('open','folder',tr('打开'),w.open),('append','plus',tr('追加'),lambda:w.open(True)),
        ('print','printer',tr('打印'),w.print_pages),('save','save',tr('另存为'),w.saveas),
        ('find','find',tr('全文查找  Ctrl + F').split('  ')[0],w.finder.show_find),
        ('all','grid',tr('工具中心'),w.open_hub),('help','help',tr('使用帮助'),w.show_help),
        ('notice','safe',caption(),lambda:show_notices(w)),('support','heart',w.support_button.toolTip(),w.support_button.click),
        ('mail','mail',w.feedback_button.toolTip(),w.feedback_button.click),
        ('width','fit',tr('适合宽度'),w.fit_width),('fit','fit',tr('适合整页'),lambda:w.scale(0)),
        ('in','plus',tr('放大'),lambda:w.scale(1.25)),('out','minus',tr('缩小'),lambda:w.scale(.8)),
        ('side','panel',t(19),lambda:w.side.setVisible(w.side.isHidden())),
        ('ai','ai',tr('AI 助手'),w.ai.toggle),('extract','split',tr('提取指定页为 PDF…'),w.extract)]:
        add(k,ic,title,fn)
    tabs=[(t(0),[(t(0),'open append save print'),(tr('导出'),'word excel ppt raster compress')]),
      (t(1),[(t(9),'select find'),(t(2),'original text picture grid'),(tr('批注'),'review highlight pen'),(t(4),'merge split pages'),(tr('常用工具'),'word ocr cleanup all')]),
      (t(2),[(t(2),'select original text picture grid'),(tr('擦除'),'native cleanup'),(t(15),'ocr'),(t(3),'numbers stamp pen')]),
      (t(3),[(t(3),'text picture pen numbers stamp append')]),
      (tr('批注'),[(tr('批注'),'select highlight underline ink arrow rect oval note'),(tr('签名'),'pen')]),
      (t(4),[(t(4),'pages merge split extract crop append numbers')]),
      (t(5),[(tr('导出'),'word excel ppt raster images compress'),(t(5),'photos office ocr')]),
      ('OCR',[(t(11),'select original ocr cleanup'),(tr('导出'),'word excel ppt raster')]),
      (t(6),[(t(6),'lock unlock stamp native')]),(t(7),[(t(9),'side fit width in out find')]),
      (t(8),[(t(8),'help mail support notice')])]
    w.mirrors=[]
    def switch(index):
        for n,b in enumerate(w.tabs_ui):b.setChecked(n==index)
        w.groups.setCurrentIndex(index);w.groups.show()
        nav.area.ensureWidgetVisible(w.tabs_ui[index],5,0)
    w.switch_group=switch
    for index,(title,groups) in enumerate(tabs):
        b=button('',title,lambda n=index:switch(n));b.setCheckable(True);b.setFixedHeight(38)
        b.setStyleSheet('QPushButton{border-radius:0;padding:4px 10px;border-bottom:3px solid transparent}QPushButton:hover{background:#f6f4ff}QPushButton:checked{border-bottom:3px solid #6839df;color:#622fda;font-weight:bold}')
        nav.row.addWidget(b);w.tabs_ui.append(b)
        strip=Strip(86);w.groups.addWidget(strip)
        for title,keys in groups:
            group=bar(strip.row,'background:white;border-right:1px solid #e8e9ef',True,(6,2,6,2),0)
            row=box(None,False,0,2);group.addLayout(row)
            for k in keys.split():
                if k=='select':k=''
                ic,txt,fn=w.commands[k]
                item=tile(ic,txt,fn);row.addWidget(item)
                if k in ('','original','text','picture','grid','pen','review'):
                    item.setCheckable(True);w.mirrors.append((k,item))
                    if index==1:w.tools[k]=item
                if k=='cleanup' and index==1:w.cleanupButton=item
                if k=='numbers' and index==3:w.numberbutton=item
            caption_label=label(title,11,'#798196');caption_label.setAlignment(Qt.AlignCenter);group.addWidget(caption_label)
        strip.row.addStretch(1)
    nav.row.addStretch();switch(1)
    search=QLineEdit();w.command=search;search.setPlaceholderText(t(12)+'   Alt+Q');search.setMinimumWidth(84);search.setMaximumWidth(155);search.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed);search.setClearButtonEnabled(True)
    search.setToolTip(t(12)+'   Alt+Q')
    entries={title:fn for _,title,fn in w.commands.values()}
    if lang.code=='zh':
        for title,k in [('图片转文字','ocr'),('去水印','cleanup'),('去除水印','cleanup'),('擦除','cleanup'),('擦除','cleanup'),('旋转','pages'),('修改原文','original'),('转表格','excel'),('压缩','compress')]:entries[title]=w.commands[k][2]
    c=QCompleter(sorted(entries),search);c.setCaseSensitivity(Qt.CaseInsensitive);c.setFilterMode(Qt.MatchContains);search.setCompleter(c)
    def execute():
        s=search.text().strip()
        matches=[k for k in entries if s.casefold() in k.casefold()]
        if not s or not matches:return
        search.clear();c.popup().hide();w.paper.setFocus()
        entries[s if s in entries else matches[0]]()
    c.activated.connect(lambda *_:QTimer.singleShot(0,execute))
    search.returnPressed.connect(lambda:QTimer.singleShot(0,execute))
    top.addWidget(search)
    QShortcut(QKeySequence('Alt+Q'),search,activated=search.setFocus)
    top.addWidget(w.ai_btn);top.addWidget(w.exp);top.addWidget(w.save_button)
    toggle=button('up','',lambda:w.groups.setVisible(w.groups.isHidden()),tip=t(22))
    top.addWidget(toggle)
    w.compact=Compact(w)
    def arrows():toggle.setIcon(icon('down' if w.groups.isHidden() else 'up'))
    toggle.clicked.connect(arrows);w.groups.currentChanged.connect(lambda *_:arrows())
    for b in w.tabs_ui:b.clicked.connect(arrows)

class Status(QLabel):
    def setText(self,s):
        self.setToolTip(s)
        super().setText(s)
    def __init__(self):
        super().__init__()
        self.setStyleSheet('font-size:12px;color:#666e82')
