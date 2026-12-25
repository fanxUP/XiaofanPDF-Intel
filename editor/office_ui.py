import output_paths
from languages import ui_text
from toolbox import *
from office_native import FORMATS,KINDS,backend,NEED,ALT
import json,tempfile,sys,time
NAMES=['Word','Excel','PPT']
KEYS=list(FORMATS)
def refresh_language():
    global OFFICE_FILTER,HELP,PUBLISH,COLS
    OFFICE_FILTER=ui_text('Office 文档 (*.docx *.doc *.xlsx *.xls *.pptx *.ppt)')
    COLS=['#2664c7','#13855e','#cb532b']
    HELP=[
        ui_text('自动识别跨页段落、合并单元格、双栏和三栏正文。图片可单独移动，识别出的表格可直接编辑。'),
        ui_text('每页一张工作表，优先识别有边框表格。数字可计算，原始公式不能恢复。请核对合并单元格和编号。'),
        ui_text('每页一张幻灯片。文字可编辑，图形和图片作为背景。不同尺寸页面按比例居中。')]
    PUBLISH=[
        ui_text('通过本机 Word 导出，沿用原文档的纸张、页边距和分页。'),
        ui_text('通过本机 Excel 导出可见工作表，沿用打印区域。宽表可缩放至一页宽。'),
        ui_text('通过本机 PowerPoint 导出可见幻灯片。动画、音视频不会在 PDF 中播放。')]
    

refresh_language()
class Convert(QDialog):
    def __init__(self,w,kind='word',source=None,ocr_entry=False):
        super().__init__(w);self.w=w;self.angles={};self.source=None;self.busy=False;self.output=None
        self.ocr_entry=ocr_entry;title=ui_text('OCR 识别') if ocr_entry else ui_text('Office 互转')
        self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.setWindowTitle(title);self.setMinimumWidth(550)
        l=box(self,True,25,15)
        row=box();row.addWidget(label(title,22,'#242845',True));row.addStretch()
        row.addWidget(label(ui_text('本地化处理'),12,'#198567'));l.addLayout(row)
        self.direction=choose(['PDF  →  Office','Office  →  PDF'],int(bool(source)))
        if not ocr_entry:field(l,ui_text('转换方向'),self.direction)
        else:self.direction.hide()
        row=box(None,False,0,10);self.formats=[];l.addLayout(row)
        for i,name in enumerate(NAMES):
            b=QPushButton(name);b.setCheckable(True);b.setAutoExclusive(False);b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(54);b.setStyleSheet('QPushButton{font-size:16px;font-weight:600;background:white;border:1px solid #e0e3ef;border-radius:10px;color:'+COLS[i]+'} QPushButton:checked{background:'+['#eaf2ff','#e5f6ee','#fff0e9'][i]+';border:1px solid '+COLS[i]+'}')
            b.setVisible(not ocr_entry)
            b.clicked.connect(lambda _,j=i:self.select(j));row.addWidget(b,1);self.formats.append(b)
        self.file=button('folder',ui_text('选择文件'),self.pick,'outline');self.file.setMinimumHeight(42);l.addWidget(self.file)
        self.scope=Scope(w)
        self.preview_pages=button('',ui_text('文件预览'),self.pick_pages,'outline')
        self.scope_title=field(l,ui_text('导出范围'),self.scope,self.preview_pages)
        self.mode=choose([ui_text('优先可编辑'),ui_text('保留原貌（整页图片）')]);self.mode_title=field(l,ui_text('转换模式'),self.mode)
        self.auto=QCheckBox(ui_text('自动识别扫描页和图片中的文字、表格（本地 OCR）'));self.auto.setChecked(True);l.addWidget(self.auto)
        self.auto.toggled.connect(self.refresh)
        self.fast=QCheckBox(ui_text('快速模式：较低分辨率，适合预览'))
        self.fast.setToolTip(ui_text('速度更快，细小文字和复杂表格的识别可能略差；正式使用请关闭并核对结果。'))
        l.addWidget(self.fast)
        self.engines=['auto','builtin','libre']
        self.engine=choose([ui_text('自动选择'),ui_text('内置引擎'),'LibreOffice'])
        self.engine_title=field(l,ui_text('转换引擎'),self.engine)
        self.fit=QCheckBox(ui_text('将每张工作表缩放至一页宽'));l.addWidget(self.fit)
        self.desc=note('');self.desc.setMinimumHeight(58);l.addWidget(self.desc)
        self.open_pdf=QCheckBox(ui_text('完成后在小范 PDF 编辑器中打开'));self.open_pdf.setChecked(not w.pages);l.addWidget(self.open_pdf)
        self.msg=note('');self.msg.setStyleSheet('color:#ac4929');l.addWidget(self.msg)
        self.msg.setMinimumHeight(24)
        row=box();row.addStretch()
        self.cancel=button('',ui_text('取消'),self.reject,'outline');row.addWidget(self.cancel)
        self.ok=button('export',ui_text('转换并保存'),self.run,'primary');row.addWidget(self.ok);l.addLayout(row)
        self.direction.currentIndexChanged.connect(self.change)
        self.engine.currentIndexChanged.connect(self.engine_changed)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.select(KEYS.index(kind))
        if source:self.use(source)
        elif not self.ocr_entry and self.i==0 and w.pages and all(getattr(p.src,'path',None) and p.src.path.suffix.lower()!='.pdf' for p in w.pages):
            self.mode.setCurrentIndex(1)
        for b in self.findChildren(QPushButton):b.setAutoDefault(False)
    def engine_changed(self):
        self.scope.setCurrentIndex(0)
        self.refresh()
    def change(self):
        self.angles.clear();self.source=None;self.scope.setCurrentIndex(0);self.refresh()
    def select(self,i):
        self.i=i
        self.mode.blockSignals(True)
        self.mode.setItemText(0,ui_text('连续排版（可编辑）') if i==0 else ui_text('优先可编辑'))
        if i==0 and self.mode.count()==2:self.mode.addItem(ui_text('保留原分页（可编辑）'))
        if i!=0 and self.mode.count()==3:
            if self.mode.currentIndex()==2:self.mode.setCurrentIndex(0)
            self.mode.removeItem(2)
        if self.ocr_entry:
            self.mode.clear();self.mode.addItems([ui_text('可编辑 Word（文字和表格）'),ui_text('可搜索 PDF（保留原图）')])
        self.mode.blockSignals(False)
        if self.importing and self.source and KINDS.get(self.source.suffix.lower())!=KEYS[i]:self.source=None
        for j,b in enumerate(self.formats):b.setChecked(i==j)
        self.refresh()
    @property
    def importing(self):return self.direction.currentIndex()==1
    def use(self,path):
        self.angles.clear();self.source=Path(path).resolve();self.scope.setCurrentIndex(0)
        if self.importing:self.select(KEYS.index(KINDS[self.source.suffix.lower()]))
        else:
            if self.i==0 and not self.ocr_entry and self.source.suffix.lower()!='.pdf':
                self.mode.setCurrentIndex(1)
            self.refresh()
    def pick(self):
        if self.importing:
            name,a,b=FORMATS[KEYS[self.i]]
            filt=f'{name} (*.{a} *.{b});;'+OFFICE_FILTER
        else:filt=ui_text('PDF 和图片 (*.pdf *.png *.jpg *.jpeg *.bmp *.webp)') if self.i==0 else 'PDF (*.pdf)'
        path=QFileDialog.getOpenFileName(self,ui_text('选择源文件'),'',filt)[0]
        if path:self.use(path)
    def pick_pages(self):
        try:
            if not self.source and (self.importing or not self.w.pages):
                self.pick()
                if not self.source:return
            if self.importing:
                with tempfile.TemporaryDirectory(prefix='XFPreview-') as tmp:
                    root=Path(tmp)
                    process(self,root,dict(kind=KEYS[self.i],source=str(self.source),dest='preview.pdf',
                                           engine=self.engines[self.engine.currentIndex()],importing=True,fit=self.fit.isChecked()))
                    src=Source(data=(root/'preview.pdf').read_bytes())
                    self.scope.pick_pages(self,src.pages())
            elif self.source:
                src,_=prompt_source(self,self.source)
                self.scope.pick_pages(self,src.pages(),self.angles)
            else:self.scope.pick_pages(self,angles=self.angles)
        except Cancelled:return
        except Exception as exc:self.msg.setText(str(exc))
    def refresh(self):
        incoming=self.importing;active=bool(self.w.pages) and not incoming and not self.source
        self.file.setText(QFontMetrics(self.file.font()).elidedText(self.source.name if self.source else (ui_text('当前文档   ·   ')+self.w.filename if active else ui_text('选择 ')+(NAMES[self.i] if incoming else ui_text('PDF 或图片') if self.i==0 else 'PDF')+ui_text(' 文件')),Qt.ElideMiddle,390))
        self.file.setToolTip(ui_text('点击更换文件'))
        self.preview_pages.setVisible(True);self.scope.setVisible(True);self.scope_title.setVisible(True)
        self.scope.model().item(1).setEnabled(active)
        if not active and self.scope.currentText()==ui_text('当前页'):self.scope.setCurrentIndex(0)
        self.scope_title.setText(ui_text('导出范围'))
        self.scope.setToolTip(ui_text('请输入页码，例如 1,3-5'))
        self.mode.setVisible(not incoming);self.mode_title.setVisible(not incoming)
        self.fit.setVisible(incoming and self.i==1);self.open_pdf.setVisible(incoming)
        desc=PUBLISH[self.i] if incoming else HELP[self.i]+ui_text(' 扫描页或不适合拆分的页面保留为图片。') if self.mode.currentIndex()==0 else ui_text('按整页图片保留字体和版式，文字无法单独编辑。适合扫描件、复杂图文和缺少原字体的文档。')
        if not incoming and self.i==0 and self.mode.currentIndex()==2:
            desc=ui_text('按原 PDF 页面分节，保留图形背景。图文不一起移动，内容超出时可能增加页数。')
        self.auto.setVisible(not self.ocr_entry and not incoming and self.i in (0,1) and self.mode.currentIndex()==0)
        ocr_used=not incoming and (self.ocr_entry or (self.i in (0,1) and self.mode.currentIndex()==0 and self.auto.isChecked()))
        self.fast.setVisible(ocr_used)
        if not incoming and self.i==0 and self.mode.currentIndex()==0 and self.auto.isChecked():
            desc=ui_text('保留原有可编辑文字，自动识别中英文扫描件，重建段落和表格。扫描件字体为近似匹配，请核对数字、合并单元格和分栏。')
        if not incoming and self.i==1 and self.mode.currentIndex()==0 and self.auto.isChecked():
            desc=HELP[1]+' · '+ui_text('OCR 识别')
        if self.ocr_entry and self.mode.currentIndex()==1:
            desc=ui_text('保留原始页面外观，添加可搜索、可复制的隐藏文字层。已有文字的区域会跳过。')
        self.engine.setVisible(incoming);self.engine_title.setVisible(incoming)
        if incoming:
            tool=backend(KEYS[self.i],self.engines[self.engine.currentIndex()])
            if not tool:desc=ui_text(NEED)
            elif tool=='builtin':
                desc=ui_text('内置引擎')+' · DOCX / XLSX / PPTX · '+ui_text('请预览核对，复杂排版、图表及公式可能有差异。')
            elif isinstance(tool,Path):
                desc=ui_text(ALT)
                self.fit.hide()
            elif tool!='microsoft':desc='WPS Office · '+ui_text('文件预览')
            else:desc='Microsoft Office · '+desc
        self.desc.setText(desc)
        self.msg.setText(ui_text('仅打开可信的本地文件。') if incoming else ui_text('Office 副本不继承 PDF 打开密码。') if active and self.w.password and not (self.ocr_entry and self.mode.currentIndex()==1) else '')
        QTimer.singleShot(0,self.adjustSize)
    def reject(self):
        if not self.busy:super().reject()
    def run(self):
        if self.busy:return
        try:
            incoming=self.importing;w=self.w
            if not self.source and (incoming or not w.pages):
                self.pick()
                if not self.source:return
            searchable=self.ocr_entry and self.mode.currentIndex()==1
            key=getattr(w,'password','')
            kind='searchable' if searchable else KEYS[self.i];ext='pdf' if incoming or searchable else FORMATS[kind][1]
            pages=[]
            if not incoming:
                if self.source:
                    src,key=prompt_source(self,self.source)
                    if not searchable and key and QMessageBox.question(self,ui_text('导出确认'),ui_text('Office 副本不含打开密码，继续导出吗？'))!=QMessageBox.Yes:return
                    all_pages=src.pages()
                    ids=self.scope.ids(len(all_pages))
                else:all_pages=w.pages;ids=self.scope.ids()
                from pdfops import turn
                pages=[turn(all_pages[i],self.angles.get(i,0)) for i in ids]
            base=self.source.with_suffix('') if self.source else Path(w.filename)
            target=output_paths.save_file(self,ui_text('保存转换结果'),str(base)+ui_text('_转换.')+ext,f'{ext.upper()} (*.{ext})')[0]
            if not target:return
            path=Path(target).resolve()
            if path.suffix.lower()!='.'+ext:raise ValueError(ui_text('请使用 .')+ext+ui_text(' 扩展名。'))
            if path==self.source or path in getattr(w,'inputs',set()):raise ValueError(ui_text('请选择新文件名，保留原件。'))
            self.busy=True;self.ok.setEnabled(False);self.cancel.setEnabled(False)
            self.msg.setText(ui_text('正在准备文档…'));QApplication.processEvents()
            opts=dict(engine=self.engines[self.engine.currentIndex()],source=str(self.source),importing=incoming,kind=kind,ocr=self.auto.isChecked(),fit=self.fit.isChecked(),editable=self.mode.currentIndex()!=1,fixed=self.mode.currentIndex()==2,fast=self.fast.isChecked(),count=len(pages),dest='result.'+ext)
            with tempfile.TemporaryDirectory(prefix='XFOffice-') as tmp:
                root=Path(tmp)
                if not incoming:(root/'input.pdf').write_bytes(export(pages))
                result=process(self,root,opts)
                data=(root/opts['dest']).read_bytes()
                if incoming:
                    from io import BytesIO
                    from pypdf import PdfReader,PdfWriter
                    reader=PdfReader(BytesIO(data))
                    ids=self.scope.ids(len(reader.pages))
                    if ids!=list(range(len(reader.pages))):
                        writer=PdfWriter()
                        writer.append(reader,pages=ids,import_outline=False)
                        out=BytesIO();writer.write(out);data=out.getvalue()
                        result['pages']=len(ids)
                if incoming and result.get('engine')=='builtin' and backend(kind,opts['engine'])!='builtin':
                    if QMessageBox.question(self,ui_text('内置引擎'), 'WPS Office → '+ui_text('内置引擎')+'\n'+ui_text('请预览核对，复杂排版、图表及公式可能有差异。')+'\n'+ui_text('转换并保存')+'?',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
                save(path,protect(data,key) if searchable else data)
            self.output=path
            self.accept()
            if incoming and self.open_pdf.isChecked() and w.load([path]):return
            msg=QMessageBox(w);msg.setWindowTitle(ui_text('转换完成'))
            msg.setText(ui_text('已转换 {0} 页   ·   {1}').format(result['pages'],path.name))
            info=str(path.parent)
            if result['images']:info+=ui_text('\n其中 {0} 页以整页图片保留，请检查版面。').format(result['images'])
            stats=result.get('ocr')
            if stats and (stats['pages'] or stats['empty']):
                info+=ui_text('\n本地 OCR 识别了 {0} 页，共 {1} 个文字区域。').format(stats['pages'],stats['lines'])
                if stats['low']:info+=ui_text('\n有 {0} 处识别置信度较低，请核对原件。').format(stats['low'])
                if stats['empty']:info+=ui_text('\n有 {0} 页未识别到文字。').format(stats['empty'])
            msg.setInformativeText(info)
            folder=msg.addButton(ui_text('打开文件夹'),QMessageBox.ActionRole)
            launch=msg.addButton(ui_text('打开文件'),QMessageBox.AcceptRole)
            msg.addButton(ui_text('关闭'),QMessageBox.RejectRole);msg.exec()
            if msg.clickedButton()==launch and path.suffix.lower()=='.pdf':
                w.open_files([str(path)])
                return
            if msg.clickedButton() in (folder,launch):QDesktopServices.openUrl(QUrl.fromLocalFile(str(path if msg.clickedButton()==launch else path.parent)))
        except Cancelled:self.msg.setText(ui_text('已取消转换。'))
        except Exception as e:self.msg.setText(str(e)[:310]);self.adjustSize()
        finally:self.busy=False;self.ok.setEnabled(True);self.cancel.setEnabled(True)

def process(parent,root,opts):
    (root/'task.json').write_text(json.dumps(opts),encoding='utf8')
    args=[] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))]
    proc=QProcess();proc.setProcessChannelMode(QProcess.MergedChannels)
    proc.start(sys.executable,args+['--office-worker',str(root)])
    if not proc.waitForStarted(8000):raise ValueError(ui_text('无法启动本地转换组件。'))
    status=root/'status';start=time.monotonic()
    bar=QProgressDialog(ui_text('正在本地转换…'),ui_text('取消'),0,0,parent)
    bar.setMinimumWidth(330);bar.setMinimumDuration(0);bar.setWindowModality(Qt.ApplicationModal);bar.setEnabled(True);bar.show()
    stopped=False;last=None;changed=start
    try:
        # The GUI event loop may have delivered finished between two polls.
        while proc.state()!=QProcess.NotRunning and not proc.waitForFinished(90):
            QApplication.processEvents()
            elapsed=int(time.monotonic()-start)
            if bar.wasCanceled() and opts['importing']:
                stopped=True;parent.msg.setText(ui_text('正在等待 Office 关闭源文件，本次结果不会保存。'))
            if (bar.wasCanceled() and not opts['importing']) or time.monotonic()-changed>600:
                proc.kill();proc.waitForFinished(5000)
                if time.monotonic()-changed>600:raise ValueError(ui_text('转换超时，请检查 Office 是否有提示窗口。'))
                raise Cancelled()
            try:progress=ui_text('第 ')+status.read_text('utf8')+ui_text(' 页') if status.exists() else ui_text('正在调用本地 Office') if opts['importing'] else ui_text('正在分析页面')
            except OSError:continue
            if progress!=last:last=progress;changed=time.monotonic()
            bar.setLabelText(ui_text('{0}   ·   {1} 秒').format(progress,elapsed))
        if stopped or bar.wasCanceled():raise Cancelled()
        if not (root/'result.json').exists():raise ValueError(ui_text('转换组件意外退出。可尝试保留原貌模式或减少转换页数。'))
        reply=json.loads((root/'result.json').read_text('utf8'))
        if 'error' in reply:raise ValueError(reply['error'])
        return reply
    finally:bar.close()
