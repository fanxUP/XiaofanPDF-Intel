import output_paths
from languages import ui_text
from pdfops import protect
"""Shared sheet layout for print preview, native printers and local PDF proofs."""
from design import *
from engine import render,ranges,save
from PySide6.QtPrintSupport import QPrinter,QPrinterInfo
from pathlib import Path
from tempfile import TemporaryDirectory

def combo(values):
    c=QComboBox();c.addItems(values);c.setMinimumContentsLength(7)
    c.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    return c

class PrintPanel(QDialog):
    def __init__(self,w):
        super().__init__(w)
        self.w=w;self.angles={};self.pages=w.pages;self.sheet=0;self.sheets=[];self.device=None
        self.setWindowTitle(ui_text('打印与预览  ·  小范 PDF 编辑器'))
        self.setStyleSheet('QComboBox{padding-right:18px;} QSpinBox{padding-right:16px;}')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.resize(940,670);self.setMinimumSize(800,590)
        outer=box(self,True,0,0);main=box(gap=0);outer.addLayout(main)
        left=bar(main,'background:white;',True,(24,19,24,19),10)
        left.parentWidget().setFixedWidth(410)
        heading=box();heading.addWidget(label(ui_text('打印'),22,'#252745',True));heading.addStretch()
        self.summary=label('',13,'#6355db');heading.addWidget(self.summary);left.addLayout(heading)
        self.dest=combo(QPrinterInfo.availablePrinterNames()+[ui_text('保存打印版 PDF（本机）')])
        self.dest.setCurrentIndex(max(0,self.dest.findText(QPrinterInfo.defaultPrinterName())))
        left.addWidget(self.dest)
        def pair(name,control,other=''):
            row=box();t=label(name,13,'#616986');t.setFixedWidth(100);t.setWordWrap(True);row.addWidget(t);row.addWidget(control,1)
            if other:row.addWidget(other,1)
            left.addLayout(row)
        self.count=QSpinBox();self.count.setRange(1,999);self.count.setValue(1)
        self.color=combo([ui_text('彩色'),ui_text('灰度')])
        pair(ui_text('份数'),self.count,self.color)
        self.scope=combo([ui_text('全部页面'),ui_text('当前页（第 {0} 页）').format(w.idx + 1),ui_text('指定页码')])
        pair(ui_text('打印范围'),self.scope,button('',ui_text('文件预览'),self.choose_pages,'outline'))
        self.range=QLineEdit();self.range.setPlaceholderText(ui_text('例如 1,3-6,8'));self.range.hide()
        left.addWidget(self.range)
        self.parity=combo([ui_text('所有页'),ui_text('仅奇数页'),ui_text('仅偶数页')]);self.reverse=QCheckBox(ui_text('逆序打印'))
        pair(ui_text('筛选'),self.parity,self.reverse)
        self.size=combo(['A4','A3','A5','Letter'])
        self.direction=combo([ui_text('自动方向'),ui_text('纵向'),ui_text('横向')])
        pair(ui_text('纸张'),self.size,self.direction)
        self.fit=combo([ui_text('适合可打印区域'),ui_text('只缩小过大的页面'),ui_text('实际大小（100%）'),ui_text('自定义缩放')])
        pair(ui_text('缩放'),self.fit)
        self.percent=QSpinBox();self.percent.setRange(10,400);self.percent.setValue(100);self.percent.setSuffix(' %');self.percent.hide()
        left.addWidget(self.percent)
        self.nup=combo([ui_text('每张 1 页'),ui_text('每张 2 页'),ui_text('每张 4 页')])
        pair(ui_text('合印'),self.nup)
        self.duplex=combo([ui_text('单面打印'),ui_text('双面 · 长边翻转'),ui_text('双面 · 短边翻转')])
        pair(ui_text('双面'),self.duplex)
        self.note=label('',12,'#737891');self.note.setWordWrap(True);self.note.setMinimumHeight(40);left.addWidget(self.note)
        left.addStretch()
        actions=box();actions.addWidget(button('',ui_text('取消'),self.reject,'outline'),1)
        self.send=button('printer',ui_text('打印'),self.submit,'primary');self.send.setAutoDefault(False);self.send.setDefault(False)
        actions.addWidget(self.send,2);left.addLayout(actions)
        for b in self.findChildren(QPushButton):b.setAutoDefault(False)
        right=bar(main,'background:#e9ecf5;',True,(23,17,23,15),9)
        self.preview=QLabel();self.preview.setAlignment(Qt.AlignCenter);self.preview.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored)
        right.addWidget(self.preview,1)
        nav=box();nav.addStretch();self.prev=button('left','',lambda:self.turn(-1));nav.addWidget(self.prev)
        self.page_label=label('');nav.addWidget(self.page_label)
        self.next=button('right','',lambda:self.turn(1));nav.addWidget(self.next);nav.addStretch()
        right.addLayout(nav)
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.refresh)
        for c in self.findChildren(QComboBox):c.currentIndexChanged.connect(self.changed)
        self.dest.currentIndexChanged.connect(self.configure)
        self.reverse.toggled.connect(self.changed);self.range.textChanged.connect(self.changed)
        self.percent.valueChanged.connect(self.changed);self.count.valueChanged.connect(self.changed)
        self.configure();self.changed()
    def local(self):return self.dest.currentIndex()==self.dest.count()-1
    def choose_pages(self):
        from page_picker import compact,choose_pages
        from engine import ranges
        try:
            ids=[list(range(len(self.w.pages))),[self.w.idx],[]][self.scope.currentIndex()]
            if not ids:ids=ranges(self.range.text(),len(self.w.pages))
        except ValueError:ids=[]
        selected=choose_pages(self,self.w.pages,ids,self.angles)
        if selected:
            from pdfops import turn
            self.pages=[turn(page,self.angles.get(i,0)) for i,page in enumerate(self.w.pages)]
            self.scope.setCurrentIndex(2)
            self.range.setText(compact(selected))
            self.parity.setCurrentIndex(0)
            self.changed()
    def configure(self):
        self.count.setEnabled(not self.local())
        self.send.setText(ui_text('保存 PDF') if self.local() else ui_text('打印'))
        self.duplex.setCurrentIndex(0)
        info=QPrinterInfo.printerInfo(self.dest.currentText()) if not self.local() else None
        modes=info.supportedDuplexModes() if info else []
        self.duplex.setEnabled(any(m!=QPrinter.DuplexNone for m in modes))
        self.device=QPrinter(info,QPrinter.HighResolution) if info else QPrinter(QPrinter.HighResolution)
        if not info:self.device.setOutputFormat(QPrinter.PdfFormat)
    def changed(self,*args):
        self.sheet=0
        self.range.setVisible(self.scope.currentIndex()==2)
        self.percent.setVisible(self.fit.currentIndex()==3)
        if self.nup.currentIndex() and self.fit.currentIndex()>1:self.fit.setCurrentIndex(0)
        self.fit.setEnabled(self.nup.currentIndex()==0)
        self.send.setEnabled(False);self.delay.start(120)
    def resizeEvent(self,e):
        super().resizeEvent(e)
        if hasattr(self,'delay'):self.delay.start(90)
    def turn(self,d):
        self.sheet+=d;self.refresh()
    def plan(self):
        n=len(self.pages);s=self.scope.currentIndex()
        ids=list(range(n)) if s==0 else [self.w.idx] if s==1 else ranges(self.range.text(),n)
        parity=self.parity.currentIndex()
        if parity:ids=[i for i in ids if i%2==parity-1]
        if not ids:raise ValueError(ui_text('当前范围内没有符合条件的页面。'))
        if self.reverse.isChecked():ids.reverse()
        k=2**self.nup.currentIndex()
        self.sheets=[ids[i:i+k] for i in range(0,len(ids),k)]
        p=self.device
        if not self.local() and not p.isValid():raise ValueError(ui_text('打印机不可用，请重新选择。'))
        paper=QPageSize([QPageSize.A4,QPageSize.A3,QPageSize.A5,QPageSize.Letter][self.size.currentIndex()])
        if not p.setPageSize(paper) and p.pageLayout().pageSize().id()!=paper.id():raise ValueError(ui_text('打印机不支持此纸张。'))
        w,h=self.pages[ids[0]].size()
        horizontal=self.direction.currentIndex()==2 or (not self.direction.currentIndex() and ((w>h)!=(k==2)))
        p.setPageOrientation(QPageLayout.Landscape if horizontal else QPageLayout.Portrait)
        p.setColorMode(QPrinter.GrayScale if self.color.currentIndex() else QPrinter.Color)
        if not self.local():
            p.setDuplex([QPrinter.DuplexNone,QPrinter.DuplexLongSide,QPrinter.DuplexShortSide][self.duplex.currentIndex()])
            p.setCopyCount(self.count.value());p.setCollateCopies(True)
        p.setDocName(self.w.filename)
        self.sheet=min(max(self.sheet,0),len(self.sheets)-1)
        self.summary.setText(ui_text('{0} 页  /  {1} 面').format(len(ids),len(self.sheets)))
        self.page_label.setText(ui_text('第 {0} / {1} 面').format(self.sheet + 1,len(self.sheets)))
        self.prev.setEnabled(self.sheet>0);self.next.setEnabled(self.sheet+1<len(self.sheets))
    def draw(self,painter,ids,rect,dpi):
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        k=self.nup.currentIndex()
        cols=2 if k==2 or (k==1 and rect.width()>rect.height()) else 1
        rows=(2**k)//cols
        cw,ch=rect.width()/cols,rect.height()/rows
        cropped=False
        for j,i in enumerate(ids):
            pg=self.pages[i];w,h=pg.size()
            cell=QRectF(rect.x()+cw*(j%cols),rect.y()+ch*(j//cols),cw,ch)
            if k:cell.adjust(3,3,-3,-3)
            rotate=self.direction.currentIndex()==0 and ((w>h)!=(cell.width()>cell.height()))
            if rotate:w,h=h,w
            scale=min(cell.width()/w,cell.height()/h)
            if not k:scale=[scale,min(1,scale),1,self.percent.value()/100][self.fit.currentIndex()]
            if scale*w>cell.width()+.5 or scale*h>cell.height()+.5:cropped=True
            img=render(pg,min(5.56,dpi/72)*scale)
            if rotate:img=img.rotate(-90,expand=True)
            if self.color.currentIndex():img=img.convert('L').convert('RGB')
            target=QRectF(0,0,w*scale,h*scale);target.moveCenter(cell.center())
            painter.save();painter.setClipRect(cell);painter.drawImage(target,img.toqimage());painter.restore()
        return cropped
    def refresh(self):
        self.delay.stop()
        try:
            self.plan()
            layout=self.device.pageLayout();full=layout.fullRectPoints()
            z=max(.1,min((self.preview.width()-10)/full.width(),(self.preview.height()-10)/full.height()))
            pm=QPixmap(round(full.width()*z*2),round(full.height()*z*2));pm.fill(Qt.white)
            qp=QPainter(pm);qp.scale(z*2,z*2)
            try:cut=self.draw(qp,self.sheets[self.sheet],QRectF(layout.paintRectPoints()),144*z)
            finally:qp.end()
            pm.setDevicePixelRatio(2);self.preview.setPixmap(pm)
            self.note.setText(ui_text('此面超出可打印范围，边缘会被裁切。') if cut else ui_text('按当前编辑结果打印。自动方向会旋转横竖混排的页面。'))
            self.send.setEnabled(True)
        except Exception as ex:
            self.send.setEnabled(False);self.note.setText(str(ex)[:70]);self.preview.clear()
    def output(self,path=None):
        self.plan();p=self.device
        if self.local():
            if not path:raise ValueError(ui_text('请选择保存位置。'))
            p.setOutputFileName(str(path));p.setResolution(300)
        elif path:raise ValueError(ui_text('请先切换到保存打印版 PDF。'))
        qp=QPainter()
        if not qp.begin(p):raise ValueError(ui_text('未能启动打印，任务可能已取消。'))
        try:
            for i,ids in enumerate(self.sheets):
                if i and not p.newPage():raise ValueError(ui_text('打印机无法继续分页。'))
                qp.save();qp.scale(p.resolution()/72,p.resolution()/72)
                try:self.draw(qp,ids,QRectF(0,0,p.pageLayout().paintRectPoints().width(),p.pageLayout().paintRectPoints().height()),p.resolution())
                finally:qp.restore()
        except Exception:
            p.abort();raise
        finally:ok=qp.end()
        if not ok or p.printerState()==QPrinter.Error:raise ValueError(ui_text('打印任务未能正常完成。'))
    def submit(self):
        if not self.send.isEnabled():return
        try:
            if self.local():
                dst=output_paths.save_file(self,ui_text('保存打印版 PDF'),self.w.filename+ui_text('_打印.pdf'),'PDF (*.pdf)')[0]
                if not dst:return
                if Path(dst).resolve() in self.w.inputs:raise ValueError(ui_text('请使用新文件名，避免覆盖原件。'))
                with TemporaryDirectory() as tmp:
                    path=Path(tmp)/'proof.pdf';self.output(path);save(dst,protect(path.read_bytes(),self.w.password))
            else:self.output()
            self.w.hint.setText(ui_text('已保存打印版 PDF') if self.local() else ui_text('已提交打印任务'))
            self.accept()
        except Exception as ex:QMessageBox.warning(self,ui_text('打印'),str(ex)[:280])

