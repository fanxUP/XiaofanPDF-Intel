"""Local disposable practice. No open document or backup store is used."""
from design import *
from engine import make_pdf,Source
import languages as lang
from repair_ui import Cleanup
from onboarding import words

def lines():
    return TEXT[lang.code].split('|')

def sample():
    def draw(c):
        c.setFillColorRGB(.95,.94,1);c.rect(0,0,760,480,fill=1,stroke=0)
        c.setFillColorRGB(.30,.16,.65);c.roundRect(35,35,690,410,22,fill=1,stroke=0)
        c.setFillColorRGB(.55,.36,.94);c.circle(136,327,85,fill=1,stroke=0)
        c.setFillColorRGB(.97,.96,1);c.circle(136,327,48,fill=1,stroke=0)
        c.setFont('Helvetica-Bold',20);c.drawString(85,92,'XIAOFAN    /    PDF                                      1.9.0')
        c.setFillColorRGB(.82,.76,.98);c.setFont('Helvetica-Bold',23)
        c.drawCentredString(380,224,'SAMPLE')
        c.addLiteral('/Artifact << /Subtype /Watermark >> BDC')
        c.saveState();c.translate(547,333);c.rotate(12)
        c.setFillColorRGB(1,.73,.39);c.setFont('Helvetica-Bold',44)
        c.drawCentredString(0,0,'DRAFT')
        c.restoreState();c.addLiteral('EMC')
    return Source(data=make_pdf(760,480,draw)).pages()

class Exercise(Cleanup):
    def __init__(self,parent):
        self.sandbox=QWidget(parent)
        self.sandbox.hide()
        self.sandbox.idx=0
        self.sandbox.pages=sample()
        super().__init__(self.sandbox)
        self.setWindowTitle(words()[0]+' · '+self.windowTitle())
        self.how=QLabel()
        self.how.setWordWrap(True)
        self.how.setStyleSheet('background:#eee9ff;border-radius:8px;padding:12px;color:#452094;font-size:15px;font-weight:600')
        self.layout().insertWidget(0,self.how)
        self.more.setEnabled(False)
        self.mode.setCurrentIndex(0)
        self.mode.setEnabled(False)
        self.nativeButton.hide()
        self.view.zoomed.connect(self.on_zoom)
        self.phase=0
        self.step(0)
        self.finished.connect(lambda _:self.sandbox.deleteLater())
    def step(self,i):
        self.phase=i
        self.how.setText(f'{min(5,i+1)} / 5     '+lines()[i])
    def on_zoom(self,n):
        if self.phase==1 and n>100:self.step(2)
    def stroke(self):
        if self.phase==1:
            self.view.strokes.clear();self.view.update()
            return
        super().stroke()
    def run(self,apply):
        n=len(self.history)
        super().run(apply)
        self.mode.setEnabled(False)
        self.more.setEnabled(False)
        if len(self.history)<=n:return
        if self.phase==0:
            self.mode.setCurrentIndex(3 if self.mi_ready else 2)
            self.nativeButton.hide()
            self.shape.setCurrentIndex(1)
            self.brush.setValue(38)
            self.view.zoom(0)
            self.step(1)
        elif self.phase==2:self.step(3)
    def compare(self,v):
        super().compare(v)
        if self.phase==3 and not v:self.step(4)
    def undo_edit(self):
        if self.phase<3 or self.busy:return
        super().undo_edit()
        if self.phase==4:
            self.step(5)
            lang.settings().setValue('lesson/cleanup',5)
        elif self.phase==3:self.step(2)
    def finish(self):
        if not self.busy:self.accept()
    def reject(self):
        if not self.busy:QDialog.reject(self)

def launch(parent):
    d=Exercise(parent)
    d.exec()

TEXT={
'zh':'练习不会改动你的文件。点右侧的移除按钮，删除 PDF 自带的橙色 DRAFT 水印。|转动滚轮或点 + 放大中间的 SAMPLE。按住鼠标中键或右键可以平移。|用画笔涂过 SAMPLE，松手等待修复。可调整画笔粗细。|按住下方的“按住看原图”，对比修复前后的效果，再松开。|按 Ctrl+Z 或点撤销上一步，恢复刚才涂掉的文字。|练习完成。点“完成”退出，练习页会自动丢弃。',
'zh_TW':'練習不會改動你的檔案。按右側移除按鈕，刪除 PDF 內建的橙色 DRAFT 浮水印。|滾動滑鼠滾輪或按 + 放大 SAMPLE。按住中鍵或右鍵平移。|用畫筆塗過 SAMPLE，放開等待修復。|按住下方的原圖按鈕比較修復效果，再放開。|按 Ctrl+Z 或復原上一步。|練習完成。按完成退出，練習頁會自動捨棄。',
'en':'This sample is disposable. Use the removal button on the right to remove the orange DRAFT watermark embedded in the PDF.|Zoom in on SAMPLE with the wheel or +. Drag with the middle or right button to pan.|Brush over SAMPLE and release to repair.|Hold the original button below to compare, then release.|Press Ctrl+Z or Undo to restore the lettering.|Done! Finish to discard the practice page.',
'ja':'練習用です。右の削除ボタンでオレンジ色の DRAFT 透かしを削除します。|ホイールか + で SAMPLE を拡大。中または右ドラッグで移動。|SAMPLE をブラシで塗り、離すと修復します。|下の原画ボタンを長押しして比較し、離します。|Ctrl+Z で元に戻します。|完了で練習ページを破棄します。',
'ko':'연습용입니다. 오른쪽 제거 버튼으로 주황색 DRAFT 워터마크를 지우세요.|휠이나 + 로 SAMPLE을 확대하세요. 가운데 또는 오른쪽 버튼으로 이동합니다.|SAMPLE을 칠하고 손을 떼면 복원됩니다.|아래 원본 버튼을 길게 눌러 비교한 뒤 놓으세요.|Ctrl+Z 로 실행 취소하세요.|완료를 누르면 연습 페이지가 삭제됩니다.',
'de':'Entferne das orange DRAFT im Beispiel über die Schaltfläche rechts.|SAMPLE mit Mausrad oder + vergrößern. Mit mittlerer oder rechter Taste ziehen.|Über SAMPLE malen und loslassen.|Original unten gedrückt halten, vergleichen und loslassen.|Mit Ctrl+Z rückgängig machen.|Fertig. Beim Beenden wird das Beispiel verworfen.',
'fr':'Sur cet exemple, supprimez DRAFT en orange avec le bouton à droite.|Zoomez sur SAMPLE avec la molette ou +. Déplacez avec le bouton central ou droit.|Peignez sur SAMPLE puis relâchez pour réparer.|Maintenez le bouton de l’original en bas puis relâchez.|Annulez avec Ctrl+Z.|Terminez pour fermer cet exercice sans enregistrer.',
'it':'Rimuovi DRAFT in arancione con il pulsante a destra nella pagina di prova.|Ingrandisci SAMPLE con la rotella o +. Trascina con il tasto centrale o destro.|Passa il pennello su SAMPLE e rilascia.|Tieni premuto il pulsante originale in basso, confronta e rilascia.|Annulla con Ctrl+Z.|Fine. La pagina di prova verrà scartata.',
'pt':'Na página de teste, remova DRAFT em laranja com o botão à direita.|Amplie SAMPLE com a roda ou +. Arraste com o botão do meio ou direito.|Pinte sobre SAMPLE e solte para reparar.|Segure o botão do original abaixo, compare e solte.|Desfaça com Ctrl+Z.|Conclua para descartar a página de teste.',
'es':'En el ejemplo, elimina DRAFT en naranja con el botón de la derecha.|Amplía SAMPLE con la rueda o +. Arrastra con el botón central o derecho.|Pinta sobre SAMPLE y suelta para reparar.|Mantén pulsado el botón del original abajo, compara y suelta.|Deshaz con Ctrl+Z.|Finaliza para descartar la página de práctica.',
'ru':'На учебной странице удалите оранжевую метку DRAFT кнопкой справа.|Увеличьте SAMPLE колесом или +. Перемещайте средней или правой кнопкой.|Закрасьте SAMPLE и отпустите кнопку.|Удерживайте кнопку оригинала внизу, сравните и отпустите.|Нажмите Ctrl+Z для отмены.|Готово. При выходе учебная страница будет удалена.',
'ar':'في صفحة التدريب أزل علامة DRAFT البرتقالية بزر الإزالة على اليمين.|كبّر SAMPLE بالعجلة أو +. اسحب بالزر الأوسط أو الأيمن للتحريك.|مرّر الفرشاة على SAMPLE ثم حرّر الزر للإصلاح.|اضغط مطولاً على زر الأصل أسفل الصفحة للمقارنة ثم اتركه.|اضغط Ctrl+Z للتراجع.|اكتمل التدريب. اضغط إنهاء لتجاهل صفحة التدريب.'
}
