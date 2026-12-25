from languages import ui_text
from design import *
from engine import *

class Pad(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(540,210)
        self.setCursor(Qt.CrossCursor)
        self.reset()
    def reset(self):
        self.pic=QImage(self.size()*2,QImage.Format_ARGB32)
        self.pic.fill(Qt.transparent)
        self.bounds=QRect()
        self.update()
    def mousePressEvent(self,e):
        self.last=e.pos()
        self.mouseMoveEvent(e)
    def mouseMoveEvent(self,e):
        if not e.buttons() & Qt.LeftButton: return
        p=QPainter(self.pic);p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#192340'),6,Qt.SolidLine,Qt.RoundCap))
        p.drawLine(self.last*2,e.pos()*2);p.end()
        self.last=e.pos()
        self.bounds=self.bounds.united(QRect(self.last*2,QSize(1,1)))
        self.update()
    def paintEvent(self,e):
        p=QPainter(self);p.fillRect(self.rect(),Qt.white)
        p.setPen(QPen(QColor('#c6ccdc'),1,Qt.DashLine))
        p.drawLine(25,158,515,158)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(self.rect(),self.pic)
    def value(self):
        if self.bounds.isEmpty(): return
        img=self.pic.copy(self.bounds.adjusted(-6,-6,6,6).intersected(self.pic.rect()))
        buf=QBuffer();buf.open(QIODevice.WriteOnly);img.save(buf,'PNG')
        return bytes(buf.data()),img.width(),img.height()

def edit(parent,kind,old=None):
    from reportlab.pdfbase import pdfmetrics
    d=QDialog(parent);d.setProperty('helpTopic',5);d.setWindowTitle({'text':ui_text('添加文字'),'pen':ui_text('添加签名'),'picture':ui_text('插入图片')}[kind])
    l=box(d,True,20,14)
    row=box()
    spin=QSpinBox();spin.setRange(5,1500);spin.setSuffix(' pt')
    if kind=='text':
        field=QTextEdit();field.setPlaceholderText(ui_text('在这里输入文字，按回车换行'));field.setFixedSize(420,135)
        field.setAcceptRichText(False)
        field.setPlainText(old.value if old else '')
        l.addWidget(field)
        spin.setMaximum(150);spin.setValue(old.size if old else 18)
        row.addWidget(label(ui_text('字号')))
        colors={ui_text('墨黑'):'#20243b',ui_text('蓝色'):'#2456cb',ui_text('红色'):'#dc394b',ui_text('绿色'):'#168564',ui_text('白色'):'#ffffff'}
        choice=QComboBox();choice.addItems(colors)
        if old and old.color in colors.values(): choice.setCurrentIndex(list(colors.values()).index(old.color))
        row.addWidget(spin);row.addWidget(choice)
    else:
        if old:
            data=old.value;w,h=old.w,old.h
        elif kind=='pen':
            pad=Pad();pic=QLabel();pic.setFixedSize(540,210);pic.setAlignment(Qt.AlignCenter)
            pic.setStyleSheet('background:white;border:1px solid #dfe1ed;border-radius:7px')
            source=QStackedWidget();source.addWidget(pad);source.addWidget(pic)
            header=box();header.addWidget(label(ui_text('用鼠标签名，或选择本机签名图片'),14,'#525a75'))
            header.addStretch()
            def load_signature():
                path=QFileDialog.getOpenFileName(d,ui_text('选择本机签名图片'),'',ui_text('图片 (*.png *.jpg *.jpeg *.bmp *.webp)'))[0]
                if not path:return
                try:
                    pic.value=image_data(path)
                    im=QPixmap();im.loadFromData(pic.value[0])
                    pic.setPixmap(im.scaled(508,185,Qt.KeepAspectRatio,Qt.SmoothTransformation))
                    source.setCurrentIndex(1)
                except Exception as ex:QMessageBox.warning(d,ui_text('无法加载图片'),str(ex)[:140])
            header.addWidget(button('picture',ui_text('导入签名图片'),load_signature,'accent'))
            l.addLayout(header);l.addWidget(source)
            row.addWidget(button('undo',ui_text('重新手写'),lambda:(source.setCurrentIndex(0),pad.reset()),'outline'))
        else:
            path=QFileDialog.getOpenFileName(parent,ui_text('选择图片'),'',ui_text('图片 (*.jpg *.jpeg *.png *.bmp *.webp)'))[0]
            if not path:return
            data,w,h=image_data(path)
            prev=QLabel();im=QPixmap();im.loadFromData(data);prev.setPixmap(im.scaled(320,190,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            l.addWidget(prev)
        spin.setValue(round(old.w) if old else (116 if kind=='pen' else 180))
        row.addWidget(label(ui_text('宽度')));row.addWidget(spin)
    row.addStretch()
    row.addWidget(button('',ui_text('取消'),d.reject))
    row.addWidget(button('',ui_text('确定'),d.accept,'primary'))
    l.addLayout(row)
    if not d.exec():return
    size=spin.value()
    if kind=='text':
        data=field.toPlainText().rstrip().replace('\t','    ')
        if not data:return
        lines=data.split('\n')
        w=max(pdfmetrics.stringWidth(t,font(),size) for t in lines)+2
        return Mark(kind,data,0,0,w,size*1.3*len(lines),size,colors[choice.currentText()])
    if kind=='pen' and not old:
        value=pic.value if source.currentIndex()==1 else pad.value()
        if not value:return
        data,w,h=value
    return Mark(kind,data,0,0,size,size*h/w)

