"""Local feedback draft. Never attach PDF content, logs or account details."""
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QPlainTextEdit, QPushButton
from design import bar, box, button, label
import languages as lang

ADDRESS = 'xf@fanjunjie.cn'
TEXT = dict(
    zh='意见反馈|报告问题|改进建议|请描述操作步骤和实际结果，或你希望改进的地方。|请勿填写隐私信息或密钥。邮件将在邮件应用中打开，由你确认发送。|复制邮箱|复制内容|写邮件|已复制|请复制内容和邮箱，使用网页邮箱发送。',
    zh_TW='意見回饋|回報問題|改善建議|請描述操作步驟與實際結果，或你希望改善的地方。|請勿填寫個資或金鑰。郵件會在郵件應用程式中開啟，由你確認寄出。|複製信箱|複製內容|撰寫郵件|已複製|請複製內容與信箱，使用網頁郵件寄出。',
    en='Feedback|Report a bug|Suggest an improvement|What did you try? What happened? What would you change?|Leave out private data and API keys. Review and send the draft in your email app.|Copy email|Copy text|Write email|Copied|Copy the text and address to send via webmail.',
    ja='ご意見|不具合の報告|改善提案|操作手順と結果、または改善点を入力してください。|個人情報やキーは入力しないでください。メールアプリで確認して送信します。|アドレスをコピー|内容をコピー|メールを作成|コピーしました|内容とアドレスをコピーしてウェブメールで送信してください。',
    ko='의견 보내기|오류 신고|개선 제안|진행한 단계와 결과 또는 개선할 점을 적어 주세요.|개인 정보와 키를 제외하세요. 메일 앱에서 확인 후 전송하세요.|주소 복사|내용 복사|메일 작성|복사됨|주소와 내용을 복사해 웹메일로 보내세요.',
    de='Feedback|Fehler melden|Verbesserung vorschlagen|Beschreibe die Schritte und das Ergebnis oder deinen Vorschlag.|Keine privaten Daten oder API-Schlüssel angeben. Prüfe und sende den Entwurf in der Mail-App.|Adresse kopieren|Text kopieren|E-Mail schreiben|Kopiert|Kopiere Text und Adresse für den Versand per Webmail.',
    fr='Votre avis|Signaler un problème|Proposer une amélioration|Décrivez les étapes et le résultat ou votre suggestion.|Évitez les données privées et les clés API. Vérifiez puis envoyez le brouillon dans votre messagerie.|Copier l’adresse|Copier le texte|Écrire un e-mail|Copié|Copiez le texte et l’adresse dans votre messagerie en ligne.',
    it='Feedback|Segnala un problema|Suggerisci migliorie|Descrivi i passaggi e il risultato o la tua proposta.|Ometti dati privati e chiavi API. Controlla e invia la bozza dalla tua app di posta.|Copia indirizzo|Copia testo|Scrivi email|Copiato|Copia il testo e l’indirizzo nella webmail.',
    pt='Comentários|Relatar um erro|Sugerir melhorias|Descreva os passos e o resultado ou a sua sugestão.|Omita dados pessoais e chaves de API. Reveja e envie o rascunho na aplicação de e-mail.|Copiar endereço|Copiar texto|Escrever e-mail|Copiado|Copie o texto e o endereço para o webmail.',
    es='Comentarios|Informar de un error|Sugerir mejoras|Describe los pasos y el resultado o tu sugerencia.|Omite datos privados y claves API. Revisa y envía el borrador desde tu aplicación de correo.|Copiar dirección|Copiar texto|Escribir correo|Copiado|Copia el texto y la dirección en tu correo web.',
    ru='Обратная связь|Сообщить об ошибке|Предложить улучшение|Опишите шаги и результат или ваше предложение.|Не указывайте личные данные и ключи API. Проверьте и отправьте письмо в почтовом приложении.|Копировать адрес|Копировать текст|Написать письмо|Скопировано|Скопируйте текст и адрес в веб-почту.',
    ar='ملاحظات|الإبلاغ عن مشكلة|اقتراح تحسين|صف الخطوات والنتيجة أو التحسين الذي تقترحه.|تجنب البيانات الشخصية ومفاتيح API. راجع الرسالة وأرسلها من تطبيق البريد.|نسخ العنوان|نسخ النص|كتابة رسالة|تم النسخ|انسخ النص والعنوان وأرسل الرسالة عبر بريد الويب.',
)

class Feedback(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.words = TEXT[lang.code].split('|')
        title, bug, idea, hint, note, address, copy, write, *_ = self.words
        self.setWindowTitle(title)
        self.resize(530, 420)
        layout = box(self, True, 20, 12)
        top = bar(layout, 'border-radius:14px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #401295,stop:1 #8036ec)', True, 18)
        top.addWidget(label(title, 22, 'white', True))
        top.addWidget(label('Xiaofan PDF   /   1.9.0 OSS', 13, '#eee5ff'))
        row = box(None, False)
        layout.addLayout(row)
        self.kind = QComboBox()
        self.kind.addItems([bug, idea])
        row.addWidget(self.kind)
        row.addStretch()
        email = label(ADDRESS, 14, '#5621af', True)
        email.setLayoutDirection(Qt.LeftToRight)
        email.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(email)
        self.address = button('copy', '', lambda: self.copy(ADDRESS), 'accent', address)
        self.address.setAccessibleName(address)
        row.addWidget(self.address)
        self.body = QPlainTextEdit()
        self.body.setPlaceholderText(hint)
        self.body.setAccessibleName(hint)
        self.body.setStyleSheet('background:white;border:1px solid #d9d0ef;border-radius:10px;padding:9px')
        layout.addWidget(self.body, 1)
        self.notice = label(note, 13, '#605376')
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        actions = box(None, False)
        layout.addLayout(actions)
        actions.addStretch()
        self.clip = button('copy', copy, lambda: self.copy(self.subject()+'\n\n'+self.message()), 'outline')
        self.mail = button('mail', write, self.compose, 'primary')
        import startup_health as health
        caption={'zh':'启动诊断','zh_TW':'啟動診斷','ja':'起動診断','ko':'시작 진단','de':'Diagnose','fr':'Diagnostic','it':'Diagnostica','pt':'Diagnóstico','ru':'Диагностика','es':'Diagnóstico','ar':'التشخيص'}.get(lang.code,'Diagnostics')
        actions.addWidget(button('help',caption,health.run_tool,'outline'))
        actions.addWidget(self.clip)
        actions.addWidget(self.mail)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: self.notice.setText(note))
        self.body.setFocus()

    def subject(self):
        return '[Xiaofan PDF 1.9.0 OSS] '+self.kind.currentText()

    def message(self):
        return self.body.toPlainText().strip()+'\n\nXiaofan PDF 1.9.0 OSS / '+lang.LANGS[lang.code]

    def copy(self, text):
        QApplication.clipboard().setText(text)
        self.notice.setText(self.words[8])
        self.timer.start(1800)

    def compose(self):
        self.timer.stop()
        encode = lambda s: bytes(QUrl.toPercentEncoding(s))
        uri = b'mailto:'+ADDRESS.encode()+b'?subject='+encode(self.subject())+b'&body='+encode(self.message().replace('\n','\r\n'))
        if len(uri)>1900 or not QDesktopServices.openUrl(QUrl.fromEncoded(uri)):
            self.notice.setText(self.words[9])
        else:
            self.notice.setText(self.words[4])

def feedback_button(parent):
    title = TEXT[lang.code].split('|')[0]
    b = button('mail', title, lambda: Feedback(parent).exec(), 'accent', title)
    b.setAccessibleName(title)
    return b
