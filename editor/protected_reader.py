from pathlib import Path
import pymupdf as mu
import languages
from languages import ui_text as tr
from pdfops import read_source, PasswordNeeded, Restricted
from PySide6.QtCore import Qt,QTimer,QEvent,QRect
from PySide6.QtGui import QImage,QPixmap,QPainter,QKeySequence,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
 QScrollArea,QSpinBox,QApplication,QInputDialog,QLineEdit,QMessageBox,QFileDialog)
from PySide6.QtPrintSupport import QPrinter,QPrintDialog

# Read the exact authenticated snapshot. Never pass restricted pages to editor tools.
def labels():
    return {
    'zh':'受保护 · 只读|编辑文档|请输入权限密码|复制本页文字|保存原件副本|文档权限不允许此操作|已复制本页文字|未找到可复制的文字',
    'zh_TW':'受保護 · 唯讀|編輯文件|請輸入權限密碼|複製本頁文字|儲存原件副本|文件權限不允許此操作|已複製本頁文字|找不到可複製的文字',
    'en':'Protected · Read only|Edit document|Enter permissions password|Copy page text|Save original copy|Document permissions restrict this action|Page text copied|No text available',
    'ja':'保護中 · 読み取り専用|編集|権限パスワードを入力|ページの文字をコピー|原本のコピーを保存|許可されていません|コピーしました|文字がありません',
    'ko':'보호됨 · 읽기 전용|편집|권한 암호 입력|페이지 텍스트 복사|원본 사본 저장|권한이 없습니다|복사했습니다|텍스트 없음',
    'de':'Geschützt · Nur lesen|Bearbeiten|Berechtigungskennwort eingeben|Seitentext kopieren|Originalkopie speichern|Aktion nicht erlaubt|Text kopiert|Kein Text',
    'fr':'Protégé · Lecture seule|Modifier|Saisir le mot de passe de permissions|Copier le texte de la page|Copier l’original|Action non autorisée|Texte copié|Aucun texte',
    'it':'Protetto · Sola lettura|Modifica|Password autorizzazioni|Copia testo pagina|Salva copia originale|Azione non consentita|Testo copiato|Nessun testo',
    'pt':'Protegido · Só leitura|Editar|Senha de permissões|Copiar texto da página|Salvar cópia original|Ação não permitida|Texto copiado|Sem texto',
    'es':'Protegido · Solo lectura|Editar|Contraseña de permisos|Copiar texto de página|Guardar copia original|Acción no permitida|Texto copiado|Sin texto',
    'ru':'Защищено · Только чтение|Изменить|Введите пароль разрешений|Копировать текст страницы|Копия оригинала|Действие запрещено|Текст скопирован|Нет текста',
    'ar':'محمي · للقراءة فقط|تحرير|أدخل كلمة مرور الأذونات|نسخ نص الصفحة|حفظ نسخة أصلية|غير مسموح|تم النسخ|لا يوجد نص'
    }[languages.code].split('|')

def authorize(parent,path,locked):
    if locked.signature_view:
        QMessageBox.information(parent,labels()[0],labels()[0])
        return None
    # A wrong permissions password must never fall through to unrestricted editing.
    text=labels()
    prompt=text[2]
    while True:
        key,ok=QInputDialog.getText(parent,text[1],prompt+' · '+Path(path).name,QLineEdit.Password)
        if not ok:return None
        if key:
            try:
                src=read_source(path,key,snapshot=locked.data)
                return src,locked.secret or ''
            except (Restricted,PasswordNeeded):pass
        prompt=tr('密码不正确，请重试')+' · '+text[2]

class Reader(QDialog):
    def __init__(self,docs,path,locked,parent=None):
        super().__init__(parent or docs.current(),Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        import sys
        if sys.argv[1:]==['--self-test']:self.setAttribute(Qt.WA_DontShowOnScreen)
        self.docs=docs
        self.path=Path(path)
        self.locked=Restricted(locked.data,locked.secret,locked.rights,locked.signature_view)
        self.doc=mu.open(stream=locked.data,filetype='pdf')
        if self.doc.needs_pass and not self.doc.authenticate(locked.secret):raise ValueError(tr('密码不正确，请重试'))
        if not len(self.doc):raise ValueError('PDF')
        self.rights=self.doc.permissions & locked.rights
        self.texts=t=labels()
        self.setWindowTitle(self.path.name+' — '+t[0])
        self.setWindowFlags(self.windowFlags()|Qt.WindowMaximizeButtonHint|Qt.WindowMinimizeButtonHint)
        area=self.screen().availableGeometry()
        self.resize(int(area.width()*.84),int(area.height()*.88))
        self.setStyleSheet('QDialog{background:#f6f7fc;color:#192445} QPushButton{background:white;border:1px solid #d8d9ee;border-radius:6px;padding:7px;color:#452592} QPushButton:hover{background:#ede9ff} QPushButton:disabled{color:#9095a7} QPushButton#edit{background:#6533cd;color:white} QScrollArea{background:#e7e9f2;border:0}')
        layout=QVBoxLayout(self)
        bar=QHBoxLayout()
        layout.addLayout(bar)
        def button(title,slot):
            b=QPushButton(title)
            b.setAutoDefault(False)
            b.clicked.connect(lambda checked=False:slot())
            bar.addWidget(b)
            return b
        title=QLabel(t[0])
        title.setStyleSheet('color:#6334c2;font-weight:bold;padding:6px')
        bar.addWidget(title)
        bar.addStretch()
        self.copy_button=button(t[3],self.copy_text)
        self.print_button=button(tr('打印'),self.print_doc)
        for b,flag in [(self.copy_button,16),(self.print_button,4)]:
            b.setEnabled(bool(self.rights & flag))
            if not b.isEnabled():b.setToolTip(t[5])
        button(t[4],self.save_copy)
        if not locked.signature_view:button(t[1],self.edit).setObjectName('edit')
        self.scroll=QScrollArea()
        self.scroll.setAlignment(Qt.AlignCenter)
        self.canvas=QLabel()
        self.scroll.setWidget(self.canvas)
        layout.addWidget(self.scroll,1)
        bar=QHBoxLayout()
        layout.addLayout(bar)
        self.note=QLabel()
        bar.addWidget(self.note)
        bar.addStretch()
        self.prev=button('‹',lambda:self.step(-1))
        self.num=QSpinBox()
        self.num.setRange(1,len(self.doc))
        self.num.setKeyboardTracking(False)
        bar.addWidget(self.num)
        bar.addWidget(QLabel('/ '+str(len(self.doc))))
        self.next=button('›',lambda:self.step(1))
        bar.addStretch()
        self.zoom=0
        button('−',lambda:self.scale(.8))
        self.percent=QLabel()
        bar.addWidget(self.percent)
        button('+',lambda:self.scale(1.25))
        button(tr('适合宽度'),lambda:self.scale(0))
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.draw)
        self.num.valueChanged.connect(self.draw)
        for k,fn in [('PgDown',lambda:self.step(1)),('PgUp',lambda:self.step(-1)),('Ctrl+0',lambda:self.scale(0)),('Ctrl+P',self.print_doc),('Ctrl+S',self.save_copy)]:
            QShortcut(QKeySequence(k),self).activated.connect(fn)
        self.scroll.viewport().installEventFilter(self)
        self.draw()
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Wheel and event.modifiers() & Qt.ControlModifier:
            self.scale(1.25 if event.angleDelta().y()>0 else .8)
            return True
        if event.type()==QEvent.Resize and not self.zoom:self.timer.start(70)
        return super().eventFilter(obj,event)
    def step(self,n):
        self.num.setValue(self.num.value()+n)
    def scale(self,k):
        self.zoom=max(.1,min(6,self.factor*k)) if k else 0
        self.draw()
    @staticmethod
    def image(page,scale):
        import math
        rect=page.rect
        scale=min(scale,math.sqrt(8000000/max(1,rect.width*rect.height)),16000/max(1,rect.width,rect.height))
        pix=page.get_pixmap(matrix=mu.Matrix(scale,scale),colorspace=mu.csRGB,alpha=False)
        return QImage(pix.samples,pix.width,pix.height,pix.stride,QImage.Format_RGB888).copy(),scale
    def draw(self,*args):
        try:
            n=self.num.value()
            page=self.doc[n-1]
            img,self.factor=self.image(page,self.zoom or max(1,self.scroll.viewport().width()-24)/max(1,page.rect.width))
            self.canvas.setPixmap(QPixmap.fromImage(img))
            self.canvas.resize(img.size())
            self.scroll.verticalScrollBar().setValue(0)
            self.prev.setEnabled(n>1)
            self.next.setEnabled(n<len(self.doc))
            self.percent.setText(f'{self.factor:.0%}')
            self.note.clear()
        except Exception as e:
            self.canvas.clear()
            self.note.setText(str(e)[:70])
    def copy_text(self):
        if not self.rights & 16:return
        text=self.doc[self.num.value()-1].get_text()
        if text:QApplication.clipboard().setText(text)
        self.note.setText(self.texts[6 if text else 7])
    def save_copy(self):
        dest=QFileDialog.getSaveFileName(self,self.texts[4],self.path.stem+' (copy).pdf','PDF (*.pdf)')[0]
        if not dest:return
        try:
            from engine import save
            if Path(dest).resolve()==self.path.resolve():raise ValueError(tr('为保护原件，请使用新的文件名。'))
            save(Path(dest),self.locked.data)
        except Exception as e:QMessageBox.warning(self,self.texts[4],str(e))
    def edit(self):
        if self.locked.signature_view:return
        try:
            approved=authorize(self,self.path,self.locked)
            if approved and self.docs.open_external([self.path],approved=approved):self.close()
        except Exception as e:QMessageBox.warning(self,self.texts[1],str(e))
    def print_doc(self):
        if not self.rights & 4:return
        printer=QPrinter(QPrinter.HighResolution)
        dlg=QPrintDialog(printer,self)
        dlg.setMinMax(1,len(self.doc))
        if not dlg.exec():return
        painter=QPainter()
        try:
            if not painter.begin(printer):raise ValueError(tr('打印任务未能正常完成。'))
            start=max(1,printer.fromPage())
            for i in range(start,(printer.toPage() or len(self.doc))+1):
                if i>start and not printer.newPage():raise ValueError(tr('打印任务未能正常完成。'))
                page=self.doc[i-1]
                img,_=self.image(page,(300 if self.rights & 2048 else 120)/72)
                size=img.size().scaled(painter.viewport().size(),Qt.KeepAspectRatio)
                rect=QRect(0,0,size.width(),size.height())
                rect.moveCenter(painter.viewport().center())
                painter.drawImage(rect,img)
        except Exception as e:QMessageBox.warning(self,tr('打印'),str(e))
        finally:
            if painter.isActive():painter.end()
