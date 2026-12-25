"""First-run welcome and replayable practice on a fresh in-memory PDF."""
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QDialog,QFrame
from design import box,button,label
from languages import ui_text as tr
import languages as lang

SEEN='ui/welcomeSeen'
# Title, welcome, explanation, start, skip, and eight practice steps.
TEXT={
'zh':"""新手引导|欢迎使用小范 PDF 编辑器|用两页示例练习常用操作，不会改动原文件。随时可跳过，以后按 F1 可重新体验。|开始体验|跳过|点击左侧第 2 页缩略图，或向下滚动到第 2 页。|单击第 2 页的一行正文，试试直接编辑。|改几个字，按 Ctrl + Enter 确认。|点击撤销或按 Ctrl + Z，查看修改前的文字。|点击重做或按 Ctrl + Y，恢复刚才的修改。|已选高亮工具。按住鼠标左键，在一句话上拖过后松开。|在查找框输入 PDF，看看匹配的位置。|练习完成！点击“另存为”保存一份副本，或点 ✓ 留在示例中。""",
'en':"""Quick tour|Welcome to Xiaofan PDF Editor|Practice on a two-page sample. Your files stay unchanged. Skip anytime or press F1 later to replay.|Start tour|Skip|Click the second thumbnail or scroll to page 2.|Click a line on page 2 to edit it.|Change a few words and press Ctrl + Enter to apply.|Click Undo or press Ctrl + Z to see the original text.|Click Redo or press Ctrl + Y to restore your edit.|Highlight is ready. Drag across a sentence and release.|Type PDF in the search box to see the matches.|Tour complete! Use Save As to keep a copy, or click ✓ to stay in the sample.""",
'ja':"""初めての方へ|小范 PDF エディターへようこそ|2 ページのサンプルで練習します。元のファイルは変更されません。いつでもスキップでき、F1 から再開できます。|体験を始める|スキップ|左の 2 番目のサムネイルをクリックするか、2 ページ目までスクロールします。|2 ページ目の本文をクリックします。|文字を変更し、Ctrl + Enter で確定します。|「元に戻す」または Ctrl + Z で元の文字を確認します。|「やり直す」または Ctrl + Y で編集を復元します。|蛍光ペンを選択しました。文の上をドラッグして離します。|検索欄に PDF と入力して一致箇所を確認します。|練習完了！「名前を付けて保存」でコピーを保存するか、✓ でサンプルに戻ります。""",
'ko':"""시작 안내|샤오판 PDF 편집기에 오신 것을 환영합니다|두 페이지짜리 예제로 연습합니다. 원본은 변경되지 않습니다. 언제든 건너뛰거나 F1로 다시 시작할 수 있습니다.|시작하기|건너뛰기|왼쪽의 두 번째 축소판을 클릭하거나 2쪽으로 스크롤하세요.|2쪽에서 본문 한 줄을 클릭하세요.|몇 글자를 바꾸고 Ctrl + Enter로 적용하세요.|실행 취소 또는 Ctrl + Z로 원래 문장을 확인하세요.|다시 실행 또는 Ctrl + Y로 변경 내용을 복원하세요.|형광펜이 선택되었습니다. 문장 위를 드래그한 뒤 놓으세요.|검색창에 PDF를 입력해 일치하는 부분을 찾아보세요.|연습 완료! 다른 이름으로 저장하거나 ✓를 눌러 예제에 머무르세요.""",
'de':"""Einführung|Willkommen bei Xiaofan PDF Editor|Üben Sie mit einem zweiseitigen Beispiel. Ihre Dateien bleiben unverändert. Sie können die Tour jederzeit beenden und über F1 neu starten.|Tour starten|Überspringen|Klicken Sie links auf die zweite Miniatur oder scrollen Sie zu Seite 2.|Klicken Sie auf Seite 2 in eine Textzeile.|Ändern Sie einige Wörter und bestätigen Sie mit Strg + Enter.|Klicken Sie auf Rückgängig oder drücken Sie Strg + Z.|Mit Wiederholen oder Strg + Y stellen Sie die Änderung wieder her.|Der Textmarker ist aktiv. Ziehen Sie die Maus über einen Satz und lassen Sie los.|Geben Sie PDF in das Suchfeld ein, um Treffer zu sehen.|Geschafft! Mit „Speichern unter“ sichern Sie eine Kopie. Mit ✓ bleiben Sie im Beispiel.""",
'fr':"""Visite guidée|Bienvenue dans Xiaofan PDF Editor|Entraînez-vous sur un exemple de deux pages sans modifier vos fichiers. Quittez à tout moment et relancez la visite avec F1.|Commencer|Passer|Cliquez sur la deuxième miniature ou faites défiler jusqu’à la page 2.|Cliquez sur une ligne de texte de la page 2.|Modifiez quelques mots et validez avec Ctrl + Entrée.|Cliquez sur Annuler ou appuyez sur Ctrl + Z pour revoir le texte initial.|Cliquez sur Rétablir ou appuyez sur Ctrl + Y pour rétablir la modification.|Le surligneur est actif. Faites glisser la souris sur une phrase et relâchez.|Saisissez PDF dans la recherche pour voir les résultats.|Bravo ! Utilisez « Enregistrer sous » pour conserver une copie ou cliquez sur ✓ pour rester dans l’exemple.""",
'it':"""Visita guidata|Benvenuto in Xiaofan PDF Editor|Fai pratica su un esempio di due pagine senza modificare i tuoi file. Puoi uscire quando vuoi e ricominciare con F1.|Inizia|Salta|Fai clic sulla seconda miniatura o scorri fino a pagina 2.|Fai clic su una riga di testo a pagina 2.|Modifica qualche parola e conferma con Ctrl + Invio.|Fai clic su Annulla o premi Ctrl + Z per rivedere il testo iniziale.|Fai clic su Ripristina o premi Ctrl + Y per ripetere la modifica.|L’evidenziatore è attivo. Trascina il mouse su una frase e rilascia.|Digita PDF nella casella di ricerca per vedere i risultati.|Fatto! Usa «Salva con nome» per salvare una copia oppure premi ✓ per restare nell’esempio.""",
'pt':"""Visita guiada|Boas-vindas ao Xiaofan PDF Editor|Pratique com um exemplo de duas páginas sem alterar seus arquivos. Você pode sair a qualquer momento e recomeçar com F1.|Começar|Pular|Clique na segunda miniatura ou role até a página 2.|Clique em uma linha de texto na página 2.|Altere algumas palavras e confirme com Ctrl + Enter.|Clique em Desfazer ou pressione Ctrl + Z para ver o texto original.|Clique em Refazer ou pressione Ctrl + Y para recuperar a alteração.|O realce está ativo. Arraste o mouse sobre uma frase e solte.|Digite PDF na caixa de pesquisa para ver os resultados.|Tudo pronto! Use “Salvar como” para guardar uma cópia ou clique em ✓ para permanecer no exemplo.""",
'es':"""Visita guiada|Te damos la bienvenida a Xiaofan PDF Editor|Practica con un ejemplo de dos páginas sin modificar tus archivos. Puedes salir cuando quieras y volver a empezar con F1.|Empezar|Omitir|Haz clic en la segunda miniatura o desplázate a la página 2.|Haz clic en una línea de texto de la página 2.|Cambia unas palabras y confirma con Ctrl + Intro.|Pulsa Deshacer o Ctrl + Z para ver el texto original.|Pulsa Rehacer o Ctrl + Y para recuperar los cambios.|El resaltador está activo. Arrastra el ratón sobre una frase y suéltalo.|Escribe PDF en el cuadro de búsqueda para ver los resultados.|¡Listo! Usa «Guardar como» para guardar una copia o pulsa ✓ para seguir en el ejemplo.""",
'ru':"""Знакомство|Добро пожаловать в Xiaofan PDF Editor|Попробуйте основные функции на примере из двух страниц. Ваши файлы не изменятся. Можно выйти в любой момент и начать заново через F1.|Начать|Пропустить|Нажмите вторую миниатюру слева или прокрутите до страницы 2.|Нажмите на строку текста на второй странице.|Измените несколько слов и нажмите Ctrl + Enter.|Нажмите «Отменить» или Ctrl + Z, чтобы увидеть исходный текст.|Нажмите «Повторить» или Ctrl + Y, чтобы вернуть изменения.|Маркер включён. Проведите мышью по предложению, удерживая левую кнопку, затем отпустите её.|Введите PDF в поле поиска, чтобы увидеть совпадения.|Готово! Сохраните копию через «Сохранить как» или нажмите ✓, чтобы остаться в примере.""",
    'zh_TW': '新手引導|歡迎使用小范 PDF 編輯器|用兩頁示例練習常用操作，不會改動原檔案。隨時可跳過，以後按 F1 可重新體驗。|開始體驗|跳過|點選左側第 2 頁縮圖，或向下滾動到第 2 頁。|單擊第 2 頁的一行正文，試試直接編輯。|改幾個字，按 Ctrl + Enter 確認。|點選撤銷或按 Ctrl + Z，檢視修改前的文字。|點選重做或按 Ctrl + Y，恢復剛才的修改。|已選高亮工具。按住滑鼠左鍵，在一句話上拖過後鬆開。|在查詢框輸入 PDF，看看匹配的位置。|練習完成！點選“另存為”儲存一份副本，或點 ✓ 留在示例中。',
    'ar': 'جولة سريعة|مرحبًا بك في تحرير PDF Xiaofan|تدرب على نموذج عينة بصفحتين. ملفاتك تبقى دون تغيير. تخطي في أي وقت أو اضغط F1 لاحقًا لإعادة العرض.|بدء الجولة|تخطي|انقر على الصورة المصغرة الثانية أو اスクロول إلى الصفحة 2.|انقر على سطر في الصفحة 2 لتحريره.|تغيير بعض الكلمات واضغط Ctrl + Enter لتطبيقها.|انقر على إلغاء أو اضغط Ctrl + Z لرؤية النص الأصلي.|انقر على إعادة أو اضغط Ctrl + Y لاستعادة تعديلك.|التظليل جاهز. اسحب عبر جملة وإطلاق.|اكتب PDF في مربع البحث لرؤية النتائج.|تم الانتهاء من الجولة! استخدم حفظ باسم لحفظ نسخة، أو انقر على ✓ للبقاء في العينة.',
}

def words():
    return TEXT[lang.code].split('|')

def offer(w,force=False):
    from PySide6.QtWidgets import QButtonGroup,QGridLayout,QPushButton
    from lessons import Lesson, titles, copy
    settings=lang.settings()
    if not force and (w.pages or w.stack.currentIndex()!=0 or settings.value(SEEN,False,type=bool)):
        return
    title,_,_,start,skip=words()[:5]
    t=copy()
    d=w.welcome=QDialog(w)
    d.setWindowTitle(title)
    d.setWindowFlag(Qt.WindowContextHelpButtonHint,False)
    if w.testAttribute(Qt.WA_DontShowOnScreen):d.setAttribute(Qt.WA_DontShowOnScreen)
    d.setMinimumWidth(570)
    d.setStyleSheet("""QDialog{background:white}
        QPushButton#course{background:#f6f7fc;border:1px solid #e6e9f5;border-radius:10px;
            text-align:left;padding:7px 16px;font-size:14px;color:#33395f;font-weight:600}
        QPushButton#course:hover{border-color:#a29afa}
        QPushButton#course:checked{background:#efedff;color:#493cca;border:2px solid #7465ed;padding:6px 15px}""")
    layout=box(d,True,24,15)
    top=box(gap=12)
    logo=label('')
    logo.setPixmap(w.windowIcon().pixmap(40,40))
    top.addWidget(logo);top.addWidget(label(t[3],21,'#222948',True),1)
    layout.addLayout(top)
    from practice_tools import text as notices
    text=label(notices()[0],14,'#56617d');text.setWordWrap(True)
    layout.addWidget(text)
    grid=QGridLayout();grid.setSpacing(7)
    from PySide6.QtWidgets import QScrollArea,QWidget
    holder=QWidget();holder.setStyleSheet('background:white');holder.setLayout(grid)
    grid.setContentsMargins(0,0,0,0)
    pane=QScrollArea();pane.setFrameShape(QFrame.NoFrame);pane.setWidgetResizable(True)
    pane.setWidget(holder);layout.addWidget(pane)
    group=QButtonGroup(d)
    d.cards={}
    actions=box(gap=10)
    d.skip=button('',skip,d.reject)
    d.restart=button('',t[2],lambda:launch(True),'outline')
    d.begin=button('',start,lambda:launch(False),'primary')
    def launch(reset):
        d.accept()
        try:practice(w,d.selected,reset)
        except Exception as ex:w.warn(ex)
    def choose(key):
        d.selected=key
        if key=='cleanup':
            d.restart.hide()
            d.begin.setText(start)
            return
        course=Lesson(key)
        from practice_store import path
        resumable=course.saved>=0 and (not course.complete or path(key).exists())
        d.restart.setVisible(resumable)
        d.begin.setText(t[1] if resumable else t[2] if course.complete else start)
    import toolbox
    courses=list(titles().items())
    courses.insert(1,('cleanup',toolbox.TITLES['cleanup']))
    for i,(key,name) in enumerate(courses):
        if key=='cleanup':
            mark='✓' if settings.value('lesson/cleanup',0,type=int)==5 else '0/5'
        else:
            course=Lesson(key)
            count=len(course.items)
            mark='✓' if course.complete else f'{max(course.saved,0)}/{count}'
        card=d.cards[key]=QPushButton(f'{name}\n{mark}')
        card.setCheckable(True);card.setObjectName('course')
        card.setCursor(Qt.PointingHandCursor);card.setAutoDefault(False)
        group.addButton(card);grid.addWidget(card,i//2,i%2)
        card.clicked.connect(lambda _,k=key:choose(k))
    actions.addWidget(d.skip);actions.addStretch()
    actions.addWidget(d.restart);actions.addWidget(d.begin)
    layout.addLayout(actions)
    d.cards.get(settings.value('lesson/last'),d.cards['basic']).click()
    pane.setFixedHeight(min(grid.sizeHint().height()+4,max(160,w.screen().availableGeometry().height()-285)))
    d.setMinimumWidth(max(570,grid.sizeHint().width()+76,actions.sizeHint().width()+62))
    d.begin.setDefault(True)
    d.open()
    QTimer.singleShot(0,d,lambda:pane.ensureWidgetVisible(d.cards[d.selected],0,4))
    if not force:
        settings.setValue(SEEN,True)
        settings.sync()

def practice(w,key='basic',reset=False):
    if key=="cleanup":
        from lesson_cleanup import launch
        return launch(w)
    from lessons import Lesson
    return Lesson(key,reset).launch(w)

