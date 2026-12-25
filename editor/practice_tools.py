"""Extra interactive courses built on the editor's own commands."""
import json
import languages as lang
from languages import ui_text as tr
import engine
from lesson_text import words
from guide_auto import Progress

EXTRA=('merge','split','compress','stamp','pen','review','lock','print')
MODAL=('split','stamp','lock','print')
TEXT={
'zh':'进度和练习文档自动保存在本机。重新开始会替换该课草稿，密码不会保存。|点击下方的“追加”加入示例 B，在左侧拖动缩略图调整顺序。|点击下方的“无损压缩”，比较大小后保存压缩副本。|点击页面签名，手写或导入图片。签名会随练习草稿保存。|选一种批注工具，在页面上拖动。|默认保存为 PDF，练习时无需使用实体打印机。',
'en':'Progress and practice files save locally. Restart replaces this draft. Passwords are never saved.|Click Append below to add sample B. Drag thumbnails to reorder pages.|Click Lossless compression below, compare sizes and save a copy.|Click the page to draw or import a signature. It stays in your draft.|Choose an annotation tool and drag on the page.|Save to PDF is selected for practice. No physical printer is needed.',
'ja':'進捗と練習用文書は端末に自動保存されます。最初から始めると下書きが置き換わります。パスワードは保存されません。|下の追加ボタンでサンプル B を追加し、サムネイルをドラッグして並べ替えます。|下の無劣化圧縮を押し、サイズを比較してコピーを保存します。|ページをクリックし、署名を手書きするか画像を読み込みます。署名は下書きに保存されます。|注釈ツールを選び、ページ上でドラッグします。|練習では PDF 保存が初期設定です。プリンターは不要です。',
'ko':'진도와 연습 파일은 기기에 자동 저장됩니다. 처음부터 시작하면 초안이 교체됩니다. 암호는 저장하지 않습니다.|아래 추가 버튼으로 예제 B를 추가하고 축소판을 끌어 순서를 바꾸세요.|아래 무손실 압축을 누르고 크기를 비교한 후 사본을 저장하세요.|페이지를 눌러 서명을 그리거나 가져오세요. 서명은 초안에 저장됩니다.|주석 도구를 선택하고 페이지에서 드래그하세요.|기본값은 PDF 저장입니다. 프린터가 필요 없습니다.',
'de':'Fortschritt und Übungsdatei werden lokal gespeichert. Neustart ersetzt den Entwurf. Passwörter werden nie gespeichert.|Unten Beispiel B anfügen und die Seiten durch Ziehen der Miniaturen sortieren.|Unten verlustfrei komprimieren, Größen vergleichen und eine Kopie speichern.|Auf die Seite klicken und die Unterschrift zeichnen oder importieren. Sie bleibt im Entwurf.|Ein Kommentarwerkzeug wählen und auf der Seite ziehen.|Für die Übung ist die PDF-Ausgabe voreingestellt. Kein Drucker erforderlich.',
'fr':'Progression et exercices enregistrés sur cet appareil. Recommencer remplace le brouillon. Aucun mot de passe conservé.|Ajoutez le fichier B avec le bouton du bas, puis déplacez les miniatures pour trier les pages.|Lancez la compression sans perte en bas, comparez les tailles et enregistrez une copie.|Cliquez sur la page pour signer ou importer une signature. Elle reste dans le brouillon.|Choisissez un outil d’annotation et faites glisser sur la page.|La sortie PDF est présélectionnée. Aucune imprimante nécessaire.',
'it':'Progressi ed esercizi si salvano in locale. Ricominciare sostituisce la bozza. Le password non vengono salvate.|Aggiungi il file B con il pulsante in basso e trascina le miniature per riordinare le pagine.|Avvia la compressione senza perdita in basso, confronta le dimensioni e salva una copia.|Fai clic sulla pagina per disegnare o importare la firma. Resterà nella bozza.|Scegli uno strumento di annotazione e trascina sulla pagina.|È preselezionato il salvataggio in PDF. Non serve una stampante.',
'pt':'O progresso e os exercícios são salvos localmente. Recomeçar substitui o rascunho. As senhas não são salvas.|Adicione o exemplo B pelo botão abaixo e arraste as miniaturas para ordenar as páginas.|Use a compressão sem perdas abaixo, compare os tamanhos e salve uma cópia.|Clique na página para desenhar ou importar a assinatura. Ela fica no rascunho.|Escolha uma ferramenta de anotação e arraste na página.|A saída em PDF já está selecionada. Não é preciso ter impressora.',
'es':'El progreso y los ejercicios se guardan localmente. Reiniciar sustituye el borrador. Las contraseñas no se guardan.|Añade el ejemplo B con el botón inferior y arrastra las miniaturas para reordenar las páginas.|Pulsa la compresión sin pérdida de abajo, compara tamaños y guarda una copia.|Haz clic en la página para dibujar o importar una firma. Se guarda en el borrador.|Elige una herramienta de anotación y arrastra en la página.|Se ha seleccionado guardar en PDF. No necesitas impresora.',
'ru':'Прогресс и упражнения сохраняются локально. Начало заново заменяет черновик. Пароли не сохраняются.|Кнопкой внизу добавьте пример B и перетащите миниатюры для изменения порядка страниц.|Выберите внизу сжатие без потерь, сравните размеры и сохраните копию.|Нажмите на страницу и нарисуйте или импортируйте подпись. Она сохранится в черновике.|Выберите инструмент аннотации и проведите по странице.|По умолчанию выбран вывод в PDF. Принтер не требуется.',
    'zh_TW': '進度和練習文件自動儲存在本機。重新開始會替換該課草稿，密碼不會儲存。|點選下方的“追加”加入示例 B，在左側拖動縮圖調整順序。|點選下方的“無失真壓縮”，比較大小後儲存壓縮副本。|點選頁面簽名，手寫或匯入圖片。簽名會隨練習草稿儲存。|選一種批註工具，在頁面上拖動。|預設儲存為 PDF，練習時無需使用實體印表機。',
    'ar': 'التقدم وملفات التدريب تُحفظ محليًا. إعادة البدء يحل محل هذا المسودة. كلمات المرور لا تُحفظ أبدًا.|انقر على إضافة أدناه لإضافة العينة B. اسحب الصور المصغرة لتغيير ترتيب الصفحات.|انقر على الضغط الخالي من الخسارة أدناه، قارن الأحجام واحفظ نسخة.|انقر على الصفحة لرسم أو استيراد توقيع. يبقى في مسودتك.|اختر أداة التحديد واسحب على الصفحة.|تم اختيار حفظ إلى PDF للتدريب. لا حاجة لطابعة فعلية.',
}

def text():
    return TEXT[lang.code].split('|')

def chapters():
    from manual_view import ROOT
    return json.loads((ROOT/lang.code/'topics.json').read_text('utf8'))

def instructions(k,save):
    from walkthrough import steps
    t=text()
    items=list(steps(chapters(),k))
    if k=='merge':return [('course_action',t[1]),('list',t[1].split('，')[-1] if lang.code=='zh' else items[1][1]),save]
    if k=='compress':
        from compression import labels
        return [('course_action',labels()[0]+'  →  '+tr('另存为')),('course_action',items[0][1])]
    if k=='pen':return [('area',t[3]),('area',items[2][1]),save]
    if k=='review':return [('review',t[4]),('area',items[0][1]),save]
    if k=='print':items[0]=('dest',t[5]+' '+items[0][1])
    if k=='lock':items[1]=('',tr('再次输入')+'  →  '+tr('继续'))
    return items

def sample(k,letter='A'):
    from walkthrough import caption
    def paint(c):
        count=6 if k=='split' else 4 if k in ('print','stamp','compress') else 1
        if k=='compress':c.setPageCompression(0)
        for i in range(count):
            c.setFillColorRGB(.37,.32,.86)
            c.roundRect(52,753,47,6,3,fill=1,stroke=0)
            c.setFont(engine.font(True),14)
            c.drawString(52,718,words()[5]+'  /  '+caption(k))
            c.setFillColorRGB(.14,.18,.31)
            c.setFont(engine.font(True),25)
            c.drawString(52,657,words()[6]+'   '+letter+'    /    '+str(i+1).zfill(2))
            c.setFont(engine.font(True),16)
            c.drawString(52,600,words()[7]+'     2030-06-'+str(12+i+(letter=='B')))
            c.setStrokeColorRGB(.65,.66,.86)
            if k=='pen':
                c.drawString(52,494,tr('签名'));c.line(52,419,352,419)
            else:
                c.setFont(engine.font(True),13)
                for j in range(9):
                    y=542-j*46
                    c.drawString(52,y,f'{letter}-{i+1}{j+1}       '+words()[6]+f'    {j+1:02}           2030-06-{12+j:02}')
                    c.line(52,y-15,535,y-15)
            c.showPage()
    return engine.sample_pdf(595,842,paint)

class ToolProgress(Progress):
    def __init__(self,s):
        super().__init__(s)
        w=self.h
        if self.k in MODAL:
            if self.k!='lock':self.on(w.accepted,self.complete)
        elif self.k in ('merge','compress'):
            w.course_action.setText(tr('追加')+'  ·  B' if self.k=='merge' else s.lesson.title)
            self.on(w.course_action.clicked,self.run)
        elif self.k=='review':
            for b in w.review.buttons.values():self.on(b.clicked,self.chosen_tool)
    def chosen_tool(self,*_):
        self.reach(1)
    def run(self,*_):
        w=self.h
        try:
            if not w.finish():return
            if self.k=='merge':
                w.record(w.pages+engine.Source(data=sample('merge','B')).pages(),len(w.pages))
                self.goto(1)
            else:
                self.reach(1)
                if w.compress():self.complete()
        except Exception as e:self.message(str(e),True)
    def prepare(self,n):
        w=self.h
        if self.k=='merge':w.course_action.setVisible(n==0)
        if self.k=='compress':w.course_action.show()
        if self.k=='pen' and w.mode!=('pen' if n==0 else ''):w.tool('pen' if n==0 else '')
        if self.k=='review':w.tool('review' if n<2 else '')
        return True
    def complete(self):
        self.s.lesson.remember(len(self.s.items))
        if self.h.tour is self.s:self.s.stop()
    def event_done(self,event,detail=''):
        if self.closed:return
        if event=='saved':return self.complete()
        if event=='reordered' and self.k=='merge':return self.reach(2)
        if event=='pen' and self.k=='pen':return self.reach(1)
        if event=='review' and self.k=='review':return self.reach(2)
        super().event_done(event,detail)
    def close(self):
        super().close()
        if self.k not in MODAL:
            self.h.course_action.hide()
            if self.h.pages and self.h.mode in ('pen','review'):self.h.tool('')

