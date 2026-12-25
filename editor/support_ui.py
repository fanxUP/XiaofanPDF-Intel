"""Voluntary support. No network access until the user opens a link."""
from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QButtonGroup, QPushButton

import languages as lang
from design import bar, box, button, icon, label

PLATFORMS = (('爱发电', 'https://ifdian.net/a/fanjunjie'),
             ('Patreon', 'https://www.patreon.com/17343686/join'))

# Button, purpose, scanning hint, open, copy, copied, fallback
TEXT = {
    'zh': ('支持作者','赞助完全自愿，所有功能均可免费使用。','扫码或点击下方按钮，支持小范 PDF 编辑器的开发。','前往','复制链接','已复制','无法打开浏览器，请复制链接。'),
    'en': ('Support me','Support is optional. All features remain free.','Scan or use the button below to support Xiaofan PDF Editor.','Open','Copy link','Copied','Could not open the browser. Copy the link instead.'),
    'ja': ('開発者を応援','支援は任意です。すべての機能は無料で使えます。','QR コードまたは下のボタンから開発を応援できます。','開く','リンクをコピー','コピーしました','ブラウザーを開けません。リンクをコピーしてください。'),
    'ko': ('개발자 후원','후원은 선택 사항이며 모든 기능은 무료입니다.','QR 코드를 스캔하거나 아래 버튼을 눌러 개발을 후원하세요.','열기','링크 복사','복사됨','브라우저를 열 수 없습니다. 링크를 복사하세요.'),
    'de': ('Unterstützen','Die Unterstützung ist freiwillig. Alle Funktionen bleiben kostenlos.','Scanne den QR-Code oder klicke unten, um die Entwicklung zu unterstützen.','Öffnen','Link kopieren','Kopiert','Browser konnte nicht geöffnet werden. Bitte kopiere den Link.'),
    'fr': ('Soutenir','Le soutien est facultatif. Toutes les fonctions restent gratuites.','Scannez le code ou cliquez ci-dessous pour soutenir le développement.','Ouvrir','Copier le lien','Lien copié','Impossible d’ouvrir le navigateur. Copiez le lien.'),
    'it': ('Sostieni','Il sostegno è facoltativo. Tutte le funzioni restano gratuite.','Scansiona il codice o fai clic qui sotto per sostenere lo sviluppo.','Apri','Copia link','Copiato','Impossibile aprire il browser. Copia il link.'),
    'pt': ('Apoiar','O apoio é opcional. Todos os recursos continuam gratuitos.','Leia o código ou clique abaixo para apoiar o desenvolvimento.','Abrir','Copiar link','Copiado','Não foi possível abrir o navegador. Copie o link.'),
    'es': ('Apoyar','El apoyo es voluntario. Todas las funciones siguen siendo gratuitas.','Escanea el código o haz clic abajo para apoyar el desarrollo.','Abrir','Copiar enlace','Copiado','No se pudo abrir el navegador. Copia el enlace.'),
    'ru': ('Поддержать','Поддержка добровольна. Все функции остаются бесплатными.','Отсканируйте код или нажмите кнопку ниже, чтобы поддержать разработку.','Открыть','Копировать ссылку','Скопировано','Не удалось открыть браузер. Скопируйте ссылку.'),
    'zh_TW': ('支援作者', '贊助完全自願，所有功能均可免費使用。', '掃碼或點選下方按鈕，支援小范 PDF 編輯器的開發。', '前往', '複製連結', '已複製', '無法開啟瀏覽器，請複製連結。'),
    'ar': ('دعمني', 'الدعم اختياري. تظل جميع الميزات مجانية.', 'قم بالمسح أو استخدم الزر أدناه لدعم تحرير PDF Xiaofan.', 'فتح', 'نسخ الرابط', 'تم النسخ', 'لم يتم فتح المتصفح. قم بنسخ الرابط بدلاً من ذلك.'),
}


def qr_pixmap(url):
    import cv2
    qr = cv2.QRCodeEncoder_create().encode(url)
    # OpenCV already includes a two-module border.
    modules = qr[2:-2, 2:-2]
    # Four clear modules on every side. Render at 2x for high-DPI displays.
    size = (len(modules) + 8) * 10
    image = QPixmap(size, size)
    image.fill(Qt.white)
    painter = QPainter(image)
    ink = QColor('#281444')
    for y, row in enumerate(modules):
        for x, pixel in enumerate(row):
            if pixel == 0:
                painter.fillRect((x + 4)*10, (y + 4)*10, 10, 10, ink)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


class SupportDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.words = TEXT[lang.code]
        title, note, hint, _, copy, _, _ = self.words
        self.setWindowTitle(title)
        self.setFixedWidth(456)
        layout = box(self, True, 18, 14)
        header = bar(layout, 'border-radius:16px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #401295,stop:1 #8036ec)', margin=18, gap=14)
        heart = QLabel()
        heart.setPixmap(icon('heart','white',32).pixmap(32,32))
        header.addWidget(heart)
        intro = box(None, True, 0, 4)
        intro.addWidget(label(title,21,'white',True))
        subtitle = label(note,13,'#f3eaff')
        subtitle.setWordWrap(True)
        intro.addWidget(subtitle)
        header.addLayout(intro,1)
        tabs = bar(layout,'background:#eee9fa;border-radius:12px',margin=4,gap=4)
        tabs.parentWidget().setFixedHeight(46)
        self.group = QButtonGroup(self)
        for i, (name, _) in enumerate(PLATFORMS):
            tab = QPushButton(name)
            tab.setCursor(Qt.PointingHandCursor)
            tab.setCheckable(True)
            tab.setStyleSheet('QPushButton{color:#645978;font-weight:600} QPushButton:checked{background:white;color:#6021c8;border:1px solid #dfd5f4}')
            tabs.addWidget(tab,1)
            self.group.addButton(tab,i)
        card = bar(layout,'background:white;border:1px solid #e6dff4;border-radius:16px',True,14,6)
        self.qr = QLabel()
        self.qr.setFixedSize(190,190)
        self.qr.setAlignment(Qt.AlignCenter)
        card.addWidget(self.qr,0,Qt.AlignCenter)
        self.hint = label(hint,13,'#645978')
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)
        card.addWidget(self.hint)
        self.link = button('', 'URL', self.visit, 'accent')
        self.link.setLayoutDirection(Qt.LeftToRight)
        self.link.setStyleSheet('font-size:13px')
        card.addWidget(self.link)
        actions = box(None,False,0,10)
        self.copy_button = button('copy',copy,self.copy_link,'outline')
        self.launch = button('external',self.words[3],self.visit,'primary')
        actions.addWidget(self.copy_button)
        actions.addWidget(self.launch,1)
        layout.addLayout(actions)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: self.copy_button.setText(copy))
        self.group.idClicked.connect(self.select)
        self.select(0 if lang.code in ('zh','zh_TW') else 1)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        layout.activate()
        self.setFixedHeight(layout.heightForWidth(self.width()))

    def select(self, index):
        self.group.button(index).setChecked(True)
        name, self.url = PLATFORMS[index]
        self.timer.stop()
        self.copy_button.setText(self.words[4])
        self.qr.setPixmap(qr_pixmap(self.url))
        self.qr.setAccessibleName(name+' QR')
        self.link.setText(self.url)
        self.hint.setText(self.words[2])
        self.launch.setText(name+' '+self.words[3] if lang.code in ('ja','ko') else self.words[3]+' '+name)

    def copy_link(self):
        QApplication.clipboard().setText(self.url)
        self.copy_button.setText(self.words[5])
        self.timer.start(1600)

    def visit(self):
        if not QDesktopServices.openUrl(QUrl(self.url)):
            self.hint.setText(self.words[6])


def support_button(parent):
    def show():
        dialog = SupportDialog(parent)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.open()
    title = TEXT[lang.code][0]
    entry = button('heart',title,show,'accent',title)
    entry.setAccessibleName(title)
    return entry
