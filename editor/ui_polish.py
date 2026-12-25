from design import *
import languages as lang

WORDS={
'zh':'移除 PDF 水印对象|放弃本次所有修复？|放弃后，本次窗口内的修复将丢失。原文件不会改变。|继续编辑|放弃修复|仅移除带水印标记的对象，无需涂抹。|未发现带标记的水印，可切换至 AI 涂抹修复。|开始移除|处理所选页面？|开始处理|批量处理将按相同设置应用到所选页面。请在另存前检查结果。|AI 涂抹修复',
'zh_TW':'移除 PDF 浮水印物件|放棄所有修復？|此視窗中的修復將會遺失，原始檔案不會變更。|繼續編輯|放棄修復|僅移除已標記的浮水印，無需塗抹。|找不到已標記的浮水印。可切換至 AI 塗抹修復。|開始移除|處理選取的頁面？|開始處理|相同設定會套用至選取的頁面。另存前請檢查結果。|AI 塗抹修復',
'en':'Remove PDF watermarks|Discard all repairs?|Edits in this window will be lost. The original file will stay unchanged.|Keep editing|Discard|Remove tagged watermarks without brushing.|No tagged watermarks found. Try the AI brush.|Remove|Process selected pages?|Process|The same settings will apply to every selected page. Review the results before saving a copy.|AI brush',
'ja':'PDF 透かしを削除|修復を破棄しますか？|この画面の修復内容が失われます。元のファイルは変わりません。|編集を続ける|破棄|マーク付きの透かしだけを削除します。ブラシは不要です。|透かしが見つかりません。AI をお試しください。|削除する|選択ページを処理しますか？|実行|選択ページに同じ設定を適用します。保存前に結果をご確認ください。|AI ブラシ',
'ko':'PDF 워터마크 제거|복구를 모두 취소할까요?|이 창에서 수정한 내용은 사라집니다. 원본은 변경되지 않습니다.|계속 편집|버리기|브러시 없이 표시된 워터마크만 제거합니다.|워터마크가 없습니다. AI 브러시를 사용해 보세요.|제거|선택한 페이지를 처리할까요?|시작|같은 설정으로 처리합니다. 저장하기 전에 확인하세요.|AI 브러시',
'de':'PDF-Wasserzeichen entfernen|Reparaturen verwerfen?|Alle Änderungen in diesem Fenster gehen verloren. Die Originaldatei bleibt unverändert.|Weiter bearbeiten|Verwerfen|Entfernt markierte Wasserzeichen ohne Pinsel.|Keine markierten Wasserzeichen. Versuchen Sie den AI-Pinsel.|Entfernen|Seiten bearbeiten?|Starten|Gleiche Einstellungen für alle gewählten Seiten. Vor dem Speichern prüfen.|KI-Pinsel',
'fr':'Retirer les filigranes PDF|Abandonner les retouches ?|Toutes les retouches de cette fenêtre seront perdues. Le fichier original reste intact.|Continuer|Abandonner|Retire les filigranes balisés sans pinceau.|Aucun filigrane balisé. Essayez le pinceau AI.|Retirer|Traiter les pages ?|Appliquer|Mêmes paramètres pour les pages choisies. Vérifiez avant d’enregistrer.|Pinceau IA',
'it':'Rimuovi filigrane PDF|Scartare le modifiche?|Le modifiche in questa finestra andranno perse. Il file originale resterà invariato.|Continua|Scarta|Rimuove filigrane contrassegnate senza pennello.|Nessuna filigrana contrassegnata. Prova AI.|Rimuovi|Elaborare le pagine?|Applica|Stesse impostazioni per le pagine scelte. Verifica prima di salvare.|Pennello IA',
'pt':'Remover marcas do PDF|Descartar os reparos?|As alterações desta janela serão perdidas. O arquivo original ficará intacto.|Continuar|Descartar|Remove marcas identificadas sem pincel.|Nenhuma marca identificada. Experimente o pincel AI.|Remover|Processar as páginas?|Aplicar|Os mesmos ajustes serão usados nas páginas selecionadas. Confira antes de salvar.|Pincel IA',
'es':'Quitar marcas de agua PDF|¿Descartar los cambios?|Se perderán los cambios de esta ventana. El archivo original se conservará.|Seguir editando|Descartar|Elimina marcas etiquetadas sin pincel.|No hay marcas etiquetadas. Prueba el pincel AI.|Eliminar|¿Procesar las páginas?|Aplicar|Los mismos ajustes se aplicarán a las páginas seleccionadas. Revisa antes de guardar.|Pincel IA',
'ru':'Удалить водяные знаки PDF|Отменить все исправления?|Изменения в этом окне будут потеряны. Исходный файл сохранится.|Продолжить|Сбросить|Удаляет помеченные водяные знаки без кисти.|Метки не найдены. Попробуйте кисть AI.|Удалить|Обработать страницы?|Начать|Настройки применятся ко всем выбранным страницам. Проверьте перед сохранением.|Кисть ИИ',
'ar':'إزالة علامات PDF المائية|تجاهل جميع الإصلاحات؟|ستفقد تعديلات هذه النافذة. سيبقى الملف الأصلي دون تغيير.|متابعة التحرير|تجاهل|إزالة العلامات المائية الموسومة دون استخدام الفرشاة.|لا توجد علامات موسومة. جرب فرشاة AI.|إزالة|معالجة الصفحات المحددة؟|بدء المعالجة|سيتم تطبيق نفس الإعدادات على الصفحات المحددة. راجع النتائج قبل الحفظ.|فرشاة ذكية'}
def word(index):
    if index==12:return WORDS[lang.code].split("|")[11]
    if index==11:return dict(zh='AI 修复',zh_TW='AI 修復',en='AI repair',ja='AI 修復',ko='AI 복원',de='KI-Reparatur',fr='Réparation IA',it='Riparazione IA',pt='Reparo por IA',es='Reparación IA',ru='ИИ-ретушь',ar='إصلاح بالذكاء الاصطناعي')[lang.code]
    return WORDS[lang.code].split('|')[index]

class DropPanel(QWidget):
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen=QPen(QColor('#a78ce9'));pen.setWidthF(1.35);pen.setDashPattern([4.,3.])
        p.setPen(pen);p.setBrush(QColor('#f1eeff'))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(2,2,-2,-2),12,12)
        p.end()

class Confirm(QDialog):
    def __init__(self,parent,count=0):
        super().__init__(parent)
        self.setWindowTitle(parent.windowTitle())
        self.setWindowFlags(Qt.Dialog|Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        layout=box(self,True,22,0)
        card=QFrame();card.setObjectName('questionCard')
        card.setStyleSheet('QFrame#questionCard{background:white;border:1px solid #ddd7f3;border-radius:16px}')
        shadow=QGraphicsDropShadowEffect(card);shadow.setBlurRadius(21);shadow.setOffset(0,5);shadow.setColor(QColor(35,19,71,62));card.setGraphicsEffect(shadow)
        layout.addWidget(card)
        content=box(card,True,(24,23,24,21),14)
        heading=box(None,False,0,13);content.addLayout(heading)
        badge=QLabel();badge.setFixedSize(44,44);badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet('background:#f0ebff;border-radius:13px')
        badge.setPixmap(icon('grid' if count else 'undo','#6839df',24).pixmap(24,24));heading.addWidget(badge)
        title=label(word(8 if count else 1),18,'#21233b',True);title.setWordWrap(True);heading.addWidget(title,1)
        message=label((str(count)+'  ·  '+word(10)) if count else word(2),14,'#60677c')
        message.setWordWrap(True);content.addWidget(message)
        content.addSpacing(4)
        actions=box(None,False,0,10);content.addLayout(actions);actions.addStretch()
        self.back=button('',lang.ui_text('取消') if count else word(3),self.reject,'outline' if count else 'primary')
        self.proceed=button('',word(9 if count else 4),self.accept,'primary' if count else 'outline')
        if not count:self.proceed.setStyleSheet('QPushButton{color:#bb344d;background:#fff4f5;border:1px solid #f8dae1;padding:8px 15px}QPushButton:hover{background:#ffe4e9}')
        for b in (self.proceed,self.back) if not count else (self.back,self.proceed):
            b.setMinimumHeight(38);b.setAutoDefault(False);actions.addWidget(b)
        self.back.setDefault(True);self.back.setFocus()
        self.setFixedWidth(446 if lang.code in ('zh','zh_TW') else 492)
        self.adjustSize()

def ask(parent,count=0):
    d=Confirm(parent,count)
    try:return d.exec()==QDialog.Accepted
    finally:d.deleteLater()

MESSAGE_STYLE="""
QMessageBox{background:white}
QMessageBox QLabel{color:#29283d;font-size:14px;padding:6px}
QMessageBox QPushButton{background:#f1edff;border:1px solid #ddd4fc;color:#5427b1;min-width:68px;padding:8px 13px;border-radius:7px}
QMessageBox QPushButton:hover{background:#e7dfff}
QMessageBox QPushButton:default{background:#6737db;color:white;border-color:#6737db}
"""

