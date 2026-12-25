import output_paths
from languages import ui_text
from design import *
from pdfops import *
from page_picker import PageGrid,choose_pages,compact
from compression import labels
from PySide6.QtCore import QSize
import math


def permission_labels():
    import languages
    return {
    'zh':'打开密码和编辑密码可单独设置，也可同时设置。|编辑密码|允许打印|允许复制文字|两种密码不能相同。|设置打开密码或编辑密码',
    'zh_TW':'開啟與編輯密碼可單獨或同時設定。|編輯密碼|允許列印|允許複製文字|兩種密碼不能相同。|設定開啟或編輯密碼',
    'en':'Set either password or both. Leave the open password blank for public reading.|Editing password|Allow printing|Allow text copying|Use different passwords.|Set open or editing password',
    'ja':'どちらか一方または両方を設定できます。|編集パスワード|印刷を許可|コピーを許可|別のパスワードを使用してください。|開く・編集パスワード',
    'ko':'한 가지 또는 둘 다 설정하세요.|편집 암호|인쇄 허용|텍스트 복사 허용|서로 다른 암호를 사용하세요.|열기 또는 편집 암호',
    'de':'Ein oder beide Kennwörter festlegen.|Bearbeitungskennwort|Drucken erlauben|Textkopie erlauben|Unterschiedliche Kennwörter verwenden.|Öffnen oder Bearbeiten schützen',
    'fr':'Définissez un mot de passe ou les deux.|Mot de passe de modification|Autoriser l’impression|Autoriser la copie|Utilisez deux mots de passe différents.|Protéger l’ouverture ou la modification',
    'it':'Imposta una o entrambe le password.|Password di modifica|Consenti stampa|Consenti copia|Usa password diverse.|Proteggi apertura o modifica',
    'pt':'Defina uma ou ambas as senhas.|Senha de edição|Permitir impressão|Permitir cópia|Use senhas diferentes.|Proteger abertura ou edição',
    'es':'Define una o ambas contraseñas.|Contraseña de edición|Permitir impresión|Permitir copiar|Usa contraseñas diferentes.|Proteger apertura o edición',
    'ru':'Задайте один или оба пароля.|Пароль редактирования|Разрешить печать|Разрешить копирование|Пароли должны отличаться.|Защита открытия или изменения',
    'ar':'عيّن كلمة مرور واحدة أو كلتيهما.|كلمة مرور التحرير|السماح بالطباعة|السماح بالنسخ|استخدم كلمتي مرور مختلفتين.|حماية الفتح أو التحرير'
    }[languages.code].split('|')

def refresh_language():
    global TOOLS,TITLES
    TOOLS=[
     ('merge',ui_text('合并 PDF'),ui_text('合并多份文件'),'merge'),
     ('split',ui_text('高级拆分'),ui_text('按页数、区间或大小'),'split'),
     ('pages',ui_text('批量页面管理'),ui_text('多选旋转、删除、提取'),'grid'),
     ('crop',ui_text('裁剪页面'),ui_text('框选区域或自动去白边'),'crop'),
     ('stamp',ui_text('添加水印'),ui_text('文字、图片与平铺'),'stamp'),
     ('cleanup',ui_text('擦除'),ui_text('无损移除与离线修复'),'stamp'),
     ('numbers',ui_text('自定义页码'),ui_text('跳过封面、位置与格式'),'number'),
     ('photos',ui_text('图片转 PDF'),ui_text('纸张、方向与页边距'),'picture'),
     ('raster',ui_text('PDF 转图片'),'JPG · PNG · WebP · TIFF …','camera'),
     ('images',ui_text('提取内嵌图片'),ui_text('提取图片并自动去重'),'export'),
     ('lock',ui_text('加密副本'),permission_labels()[5],'lock'),
     ('unlock',ui_text('解密副本'),ui_text('使用已知密码解除保护'),'unlock'),
     ('compress',labels()[0],ui_text('无损优化')+' / JPEG','zip')]
    TITLES={k:t for k,t,_,_ in TOOLS}

refresh_language()
PALETTE=[('#5b50dd','#eeecff'),('#267bc1','#e5f3ff'),('#138b76','#e1f6ee'),('#c47423','#fff0dc')]
FACES=['simhei.ttf','simsun.ttc','msyh.ttc','simkai.ttf','simfang.ttf']
FACE_NAMES=['黑体','宋体','微软雅黑','楷体','仿宋']
COLORS=['#52617a','#ca3e46','#4058c7','#188171','#161616','#ffffff']

def choose(items,index=0):
    c=QComboBox();c.addItems(items);c.setCurrentIndex(index);c.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    return c

def spin(lo,hi,v,suffix=''):
    c=QSpinBox();c.setRange(lo,hi);c.setValue(v);c.setSuffix(suffix);return c

def note(txt):
    t=label(txt,12,'#65708a');t.setWordWrap(True);return t

def field(l,name,*controls):
    row=box();t=label(name,13,'#58637e');t.setFixedWidth(100);t.setWordWrap(True);row.addWidget(t)
    for c in controls:row.addWidget(c,1)
    l.addLayout(row)
    return t

def buttons(l,d,title=None):
    title=title or ui_text('应用')
    row=box();row.addStretch()
    row.addWidget(button('',ui_text('取消'),d.reject,'outline'))
    d.ok=button('',title,d.accept,'primary');row.addWidget(d.ok)
    l.addLayout(row)
    for b in d.findChildren(QPushButton):b.setAutoDefault(False)

class Hub(QDialog):
    def __init__(self,w):
        super().__init__(w);self.setWindowTitle(ui_text('工具中心'));self.setMinimumWidth(840)
        self.key=None
        layout=box(self,True,24,16)
        row=box();row.addWidget(label(ui_text('工具中心'),22,'#242845',True));row.addStretch()
        row.addWidget(button('camera',ui_text(' OCR 识别'),lambda:self.pick('ocr'),'accent'));row.addWidget(button('office',ui_text(' Office 互转'),lambda:self.pick('office'),'accent'));row.addWidget(label(ui_text('本地化处理   ·   保留原件'),13,'#6b7892'));layout.addLayout(row)
        row.itemAt(2).widget().setProperty('helpTool','ocr')
        row.itemAt(3).widget().setProperty('helpTool','office')
        grid=QGridLayout();grid.setSpacing(11);layout.addLayout(grid)
        for i,(key,title,sub,ic) in enumerate(TOOLS):
            c,bg=PALETTE[(i//3)%len(PALETTE)];b=QPushButton();b.setCursor(Qt.PointingHandCursor);b.setFixedHeight(82);b.setProperty('helpTool',key)
            b.setStyleSheet('QPushButton{border:1px solid #e2e6f0;background:white;border-radius:13px} QPushButton:hover{border-color:#9287f4;background:#fbfaff}')
            l=box(b,False,14,11)
            pic=QLabel();pic.setFixedSize(39,39);pic.setAlignment(Qt.AlignCenter)
            pic.setStyleSheet('border-radius:11px;background:'+bg)
            pic.setPixmap(icon(ic,c,22).pixmap(22,22));l.addWidget(pic)
            names=box(None,True,0,6);names.addWidget(label(title,15,'#292f49',True));names.addWidget(label(sub,12,'#73809a'))
            for j in range(names.count()):names.itemAt(j).widget().setWordWrap(True)
            l.addLayout(names,1);b.clicked.connect(lambda _,k=key:self.pick(k));grid.addWidget(b,i//3,i%3)
        layout.addWidget(note(ui_text('使用当前文档。合并或转换图片时，新内容将追加到末尾。') if w.pages else ui_text('选择工具后打开文件，可一次选择多份 PDF 合并。')))
    def pick(self,k):
        self.key=k;self.accept()

class Scope(QComboBox):
    def __init__(self,w,current=False):
        super().__init__();self.w=w
        self.addItems([ui_text('全部页面'),ui_text('当前页'),ui_text('奇数页'),ui_text('偶数页'),ui_text('自定义范围')])
        self.setCurrentIndex(int(current));self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.lineEdit().setPlaceholderText(ui_text('例如 1,3-6'))
        self.activated.connect(self.custom)
    def pick_pages(self,parent,pages=None,angles=None):
        current=pages is None
        if current:pages=self.w.pages
        if not pages:return
        try:initial=self.ids(None if current else len(pages))
        except ValueError:initial=[]
        ids=choose_pages(parent,pages,initial,angles)
        if ids:self.setEditText(compact(ids))
    def custom(self,i):
        if i==4:self.setEditText('');self.lineEdit().setFocus()
    def ids(self,count=None):
        n=len(self.w.pages) if count is None else count
        s=self.currentText().strip()
        if s==ui_text('全部页面'):return list(range(n))
        if s==ui_text('当前页') and count is None:return [self.w.idx]
        if s==ui_text('奇数页'):return list(range(0,n,2))
        if s==ui_text('偶数页'):
            if n<2:raise ValueError(ui_text('没有偶数页。'))
            return list(range(1,n,2))
        return ranges(s,n)

class CanvasPreview(QLabel):
    changed=Signal()
    moved=Signal(object)
    grab_offset=None
    stamp_box=None
    def __init__(self,can_crop=False):
        super().__init__();self.setMinimumSize(300,275);self.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Ignored);self.setAlignment(Qt.AlignCenter)
        self.area=(0,0,1,1);self.bounds=QRect();self.anchor=None;self.can_crop=can_crop
        if can_crop:self.setCursor(Qt.CrossCursor)
    def display(self,p):
        w,h=p.size();scale=min(max(1,self.width()-16)/w,max(1,self.height()-10)/h,3000/max(w,h))
        if not self.can_crop:
            self.stamp_box=p.stamp.bounds(w,h) if p.stamp else None
            self.setCursor(Qt.OpenHandCursor if self.stamp_box else Qt.ArrowCursor)
        self.overlay=None
        if self.stamp_box and p.stamp.image:
            # Render only the page beneath the watermark. Keep alpha and rotate
            # the small preview texture, never the exported image.
            stamp=p.stamp
            img=render(replace(p,stamp=None),scale*1.7)
            pix=QPixmap()
            if not pix.loadFromData(stamp.image):raise ValueError(ui_text('请选择图片'))
            ratio=min(w*stamp.scale/100/pix.width(),h*.8/pix.height())
            a=math.radians(stamp.angle)
            width=pix.width()*ratio
            height=pix.height()*ratio
            fit=self.stamp_box[2]*2*w/(abs(width*math.cos(a))+abs(height*math.sin(a)))
            size=QSize(max(1,round(width*scale*fit*2)),max(1,round(height*scale*fit*2)))
            self.overlay=(pix.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation),stamp.angle,stamp.alpha)
        else:img=render(p,scale*1.7)
        pm=QPixmap.fromImage(img.toqimage());pm.setDevicePixelRatio(1.7)
        self.setPixmap(pm)
        self.bounds=QRect(0,0,round(img.width/1.7),round(img.height/1.7));self.bounds.moveCenter(self.rect().center())
        self.update()
    def relative(self,e):
        point=e.position()-self.bounds.topLeft()
        return point.x()/self.bounds.width(),point.y()/self.bounds.height()
    def mousePressEvent(self,e):
        if self.stamp_box and e.button()==Qt.LeftButton:
            x,y=self.relative(e)
            cx,cy,a,b=self.stamp_box
            if abs(x-cx)<=a and abs(y-cy)<=b:
                self.grab_offset=x-cx,y-cy,a,b
                self.setCursor(Qt.ClosedHandCursor)
                return
        if e.button()==Qt.LeftButton and self.can_crop and self.bounds.contains(e.pos()):self.anchor=e.pos()
    def mouseMoveEvent(self,e):
        if e.type()==QEvent.MouseMove and not e.buttons() & Qt.LeftButton:
            if self.grab_offset:self.setCursor(Qt.OpenHandCursor)
            self.grab_offset=self.anchor=None
            return
        if self.grab_offset:
            x,y=self.relative(e)
            dx,dy,a,b=self.grab_offset
            self.moved.emit((max(a,min(1-a,x-dx)),max(b,min(1-b,y-dy))))
            return
        if self.anchor is None:return
        r=QRect(self.anchor,e.pos()).normalized().intersected(self.bounds)
        if r.width()<8 or r.height()<8:return
        r.translate(-self.bounds.topLeft())
        self.area=r.x()/self.bounds.width(),r.y()/self.bounds.height(),(r.right()+1)/self.bounds.width(),(r.bottom()+1)/self.bounds.height()
        self.update();self.changed.emit()
    def mouseReleaseEvent(self,e):
        if e.button()!=Qt.LeftButton:return
        if self.grab_offset:
            self.mouseMoveEvent(e)
            self.grab_offset=None
            self.setCursor(Qt.OpenHandCursor)
            return
        valid=self.anchor is not None
        self.mouseMoveEvent(e);self.anchor=None
        if valid and getattr(self.window(),'tour',None):
            self.window().tour.progress.event_done('cropped')
    def paintEvent(self,e):
        super().paintEvent(e)
        if getattr(self,'overlay',None) and self.stamp_box:
            pix,angle,alpha=self.overlay
            cx,cy,_,_=self.stamp_box
            r=self.bounds
            painter=QPainter(self)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.setClipRect(r)
            painter.translate(r.x()+cx*r.width(),r.y()+cy*r.height())
            painter.rotate(-angle)
            painter.setOpacity(alpha/100)
            painter.drawPixmap(QRectF(-pix.width()/4,-pix.height()/4,pix.width()/2,pix.height()/2),pix,QRectF(pix.rect()))
            painter.end()
        if self.can_crop and self.bounds.width():
            l,t,r,b=self.area;v=self.bounds
            rect=QRectF(v.x()+l*v.width(),v.y()+t*v.height(),(r-l)*v.width(),(b-t)*v.height())
            p=QPainter(self);p.setClipRegion(QRegion(v).subtracted(QRegion(rect.toRect())))
            p.fillRect(v,QColor(24,31,61,118));p.setClipping(False)
            p.setPen(QPen(QColor('#6555ed'),2));p.drawRect(rect.adjusted(1,1,-1,-1));p.end()

class StyleTool(QDialog):
    def __init__(self,w,k):
        super().__init__(w);self.w=w;self.k=k;self.setWindowTitle(TITLES[k])
        self.file=b'';self.index=w.idx;self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.resize(1050,690)
        outer=box(self,True,0,0);main=box(gap=0);outer.addLayout(main)
        controls=bar(main,'background:white;',True,(22,22,22,22),11)
        controls.parentWidget().setFixedWidth(382)
        controls.addWidget(label(TITLES[k],21,'#272c49',True));controls.addSpacing(5)
        self.angles={}
        self.scope=Scope(w,k=='crop');field(controls,ui_text('应用范围'),self.scope,button('',ui_text('文件预览'),self.pick_pages,'outline'))
        self.preview=CanvasPreview(k=='crop')
        self.face=choose(FACE_NAMES)
        if k=='stamp':
            self.mode=choose([ui_text('文字水印'),ui_text('图片水印'),ui_text('移除本次水印')])
            field(controls,ui_text('水印类型'),self.mode)
            self.text=QLineEdit(ui_text('内部资料'));self.text.setMaxLength(100);self.text.setPlaceholderText(ui_text('输入水印文字'))
            controls.addWidget(self.text);self.image=button('picture',ui_text('选择水印图片'),self.pick,'outline')
            controls.addWidget(self.image);self.image.hide()
            self.color=choose([ui_text('灰蓝'),ui_text('红色'),ui_text('蓝色'),ui_text('绿色'),ui_text('黑色'),ui_text('白色')])
            self.font_title=field(controls,ui_text('字体颜色'),self.face,self.color)
            self.scale=spin(5,95,36,' %');self.angle=spin(-180,180,30,'°')
            field(controls,ui_text('相对宽度'),self.scale);field(controls,ui_text('倾斜角度'),self.angle)
            self.alpha=spin(1,100,22,' %');field(controls,ui_text('不透明度'),self.alpha)
            self.pos=choose([ui_text('左上'),ui_text('顶部居中'),ui_text('右上'),ui_text('左侧居中'),ui_text('正中'),ui_text('右侧居中'),ui_text('左下'),ui_text('底部居中'),ui_text('右下'),ui_text('平铺')],4)
            field(controls,ui_text('位置'),self.pos)
            self.stamp_center=None
            self.preview.setToolTip(labels()[6])
            self.preview.moved.connect(self.position_stamp)
            self.pos.activated.connect(lambda _:self.preview.moved.emit(None))
            self.pos.currentIndexChanged.connect(lambda _:self.position_stamp(None))
        elif k=='numbers':
            self.cover=QCheckBox(ui_text('跳过第一张封面'));controls.addWidget(self.cover)
            self.first=spin(1,99999,1);field(controls,ui_text('起始编号'),self.first)
            self.fmt=choose(['1 / 10','1',ui_text('第 1 页'),ui_text('第 1 页，共 10 页'),'– 1 –',ui_text('移除本次页码')])
            field(controls,ui_text('显示格式'),self.fmt)
            self.size=spin(6,48,11,' pt');field(controls,ui_text('字体字号'),self.face,self.size)
            self.pos=choose([ui_text('左上'),ui_text('顶部居中'),ui_text('右上'),ui_text('左下'),ui_text('底部居中'),ui_text('右下')],4);field(controls,ui_text('位置'),self.pos)
            controls.addWidget(note(ui_text('选中页连续编号，调整页序时自动更新。仅替换本次编辑新增的页码。')))
        else:
            self.auto=QCheckBox(ui_text('逐页自动裁剪白边'))
            controls.addWidget(self.auto)
            controls.addWidget(note(ui_text('在右侧用鼠标拖出要保留的区域。多页使用相同的相对位置和比例。')))
            controls.addWidget(button('undo',ui_text('重置选区'),self.reset,'outline'))
            controls.addWidget(note(ui_text('裁剪只改变可见区域，边缘内容仍存在，不能用于隐私脱敏。')))
            self.preview.changed.connect(self.manual)
        controls.addStretch()
        self.status=note('');self.status.setFixedHeight(44);controls.addWidget(self.status)
        buttons(controls,self,ui_text('应用到文档'))
        right=bar(main,'background:#e9ecf5;',True,18)
        right.addWidget(self.preview,1)
        nav=box();nav.addStretch();nav.addWidget(button('left','',lambda:self.turn(-1)))
        self.page_num=label('');nav.addWidget(self.page_num);nav.addWidget(button('right','',lambda:self.turn(1)));nav.addStretch()
        right.addLayout(nav)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.refresh)
        for obj in self.findChildren(QComboBox):obj.currentTextChanged.connect(self.changed)
        for obj in self.findChildren(QSpinBox):obj.valueChanged.connect(self.changed)
        for obj in self.findChildren(QCheckBox):obj.toggled.connect(self.changed)
        if k=='stamp':self.text.textChanged.connect(self.changed)
        self.refresh()
    def position_stamp(self,center):
        self.stamp_center=center
        if center and getattr(self.preview,'overlay',None) and self.preview.stamp_box:
            self.preview.stamp_box=(*center,*self.preview.stamp_box[2:])
            self.preview.update()
            return
        if hasattr(self,'timer') and not self.timer.isActive():self.timer.start(30)
    def reset(self):
        self.auto.setChecked(False);self.preview.area=(0,0,1,1);self.refresh()
    def manual(self):
        self.auto.setChecked(False);self.preview.update();self.ok.setEnabled(True)
    def pick(self):
        path=QFileDialog.getOpenFileName(self,ui_text('选择水印图片'),'',ui_text('图片 (*.png *.jpg *.jpeg *.bmp *.webp)'))[0]
        if path:
            self.file=image_data(path)[0];self.image.setText(Path(path).name[:20]);self.refresh()
    def changed(self,*args):
        self.timer.start(85)
    def turn(self,d):
        try:
            ids=self.ids();self.index=ids[(ids.index(self.index)+d)%len(ids)];self.refresh()
            if getattr(self,'tour',None) and self.ok.isEnabled():self.tour.progress.event_done('previewed')
        except Exception:self.refresh()
    def ids(self):
        ids=self.scope.ids()
        if self.k=='numbers' and self.cover.isChecked():ids=[i for i in ids if i]
        if not ids:raise ValueError(ui_text('请选择至少一页。'))
        return ids
    def pick_pages(self):
        self.scope.pick_pages(self,angles=self.angles)
        self.refresh()
    def create(self,ids,preview=False):
        pages=self.w.pages.copy()
        for i in ids:pages[i]=turn(pages[i],self.angles.get(i,0))
        if self.k=='stamp':
            m=self.mode.currentIndex()
            if m==1 and not self.file:raise ValueError(ui_text('请先选择一张水印图片。'))
            obj=Watermark(self.text.text(),self.file if m==1 else b'',self.scale.value(),self.angle.value(),self.alpha.value(),self.pos.currentIndex(),COLORS[self.color.currentIndex()],FACES[self.face.currentIndex()],self.stamp_center) if m!=2 else None
            if m==0 and not obj.text.strip():raise ValueError(ui_text('请输入水印文字。'))
            for i in ids:pages[i]=replace(pages[i],stamp=obj)
        elif self.k=='numbers':
            k=self.fmt.currentIndex()
            formats=['{n} / {total}','{n}',ui_text('第 {n} 页'),ui_text('第 {n} 页，共 {total} 页'),'– {n} –']
            obj=Folio(self.first.value(),formats[k],self.size.value(),FACES[self.face.currentIndex()],self.pos.currentIndex()) if k<5 else None
            chosen=set(ids)
            pages=[replace(p,folio=obj if i in chosen else None) if obj or i in chosen else p for i,p in enumerate(pages)]
            pages=renumber(pages)
        elif not preview:
            for i in ids:pages[i]=crop(pages[i],trim_box(pages[i]) if self.auto.isChecked() else self.preview.area)
        return pages
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'timer'):self.timer.start(120)
    def refresh(self):
        self.timer.stop()
        if self.k=='stamp':
            m=self.mode.currentIndex()
            for widget in (self.text,self.color,self.face,self.font_title):widget.setVisible(m==0)
            self.image.setVisible(m==1)
        try:
            ids=self.ids()
            if self.index not in ids:self.index=ids[0]
            p=self.create(ids,True)[self.index]
            if self.k=='crop' and self.auto.isChecked():self.preview.area=trim_box(p)
            self.preview.display(p)
            self.page_num.setText(ui_text('第 {0} 页  /  共 {1} 页').format(self.index + 1,len(self.w.pages)))
            self.ok.setEnabled(True)
            self.status.setText(labels()[6] if self.preview.stamp_box else ui_text('将处理 {0} 页   ·   可用 Ctrl + Z 撤销').format(len(ids)))
        except Exception as e:
            self.ok.setEnabled(False);self.status.setText(str(e)[:70])
    def accept(self):
        from reportlab.pdfbase import pdfmetrics
        try:
            ids=self.ids()
            if self.k=='crop' and not self.auto.isChecked() and self.preview.area==(0,0,1,1):raise ValueError(ui_text('请先在右侧框选区域，或勾选自动去白边。'))
            pages=self.create(ids)
            if self.k=='numbers' and pages[ids[0]].folio:
                for i in ids:
                    p=pages[i];w,h=p.size();f=p.folio
                    from original import local_font
                    if pdfmetrics.stringWidth(f.text,local_font(f.face).fontName,f.size)+30>w or h<f.size+26:
                        raise ValueError(ui_text('第 {0} 页太小，请缩小页码字号。').format(i + 1))
            render(pages[ids[0]],.4)
            self.w.record(pages,ids[0] if self.w.idx not in ids else self.w.idx)
            self.w.hint.setText(ui_text('已处理 {0} 页   ·   Ctrl + Z 撤销   ·   Ctrl + S 另存').format(len(ids)))
            super().accept()
        except Exception as ex:self.status.setText(str(ex)[:80])


def prompt_source(w,path,reading=False):
    secret=None
    while True:
        try:return read_source(path,secret),secret or ''
        except Restricted as locked:
            if reading:raise
            from protected_reader import authorize
            pair=authorize(w,path,locked)
            if not pair:raise Cancelled()
            return pair
        except PasswordNeeded:
            secret,ok=QInputDialog.getText(w,ui_text('打开加密文件'),(ui_text('密码不正确，请重试') if secret is not None else ui_text('请输入打开密码'))+'  ·  '+Path(path).name,QLineEdit.Password)
            if not ok:raise Cancelled()

def new_password(w,title=None):
    both=title is None
    t=permission_labels()
    d=QDialog(w);d.setProperty('helpTopic',7);d.setWindowTitle(title or ui_text('加密副本'));d.setMinimumWidth(440)
    l=box(d,True,18,8)
    l.addWidget(note(t[0] if both else ui_text('使用 AES-256 设置打开密码。请妥善保存密码，软件无法找回。')))
    a,b=QLineEdit(),QLineEdit()
    d.password_fields=(a,b)
    fields=[(ui_text('打开密码'),a),(ui_text('再次输入'),b)]
    if both:
        c,e=QLineEdit(),QLineEdit()
        d.owner_fields=(c,e)
        fields.extend([(t[1],c),(ui_text('再次输入'),e)])
    for name,x in fields:
        field(l,name,x);x.setEchoMode(QLineEdit.Password)
    if both:
        printing,copying=QCheckBox(t[2]),QCheckBox(t[3])
        d.permission_boxes=(printing,copying)
        row=QHBoxLayout()
        for x in d.permission_boxes:row.addWidget(x)
        l.addLayout(row)
    status=note('');l.addWidget(status);buttons(l,d,ui_text('继续'))
    def check():
        valid=False
        message=''
        for x,y in ([(a,b),(c,e)] if both else [(a,b)]):
            if not x.text() and not y.text():continue
            if not x.text().strip() or x.text()!=y.text() or len(x.text().encode())>127:
                valid=False
                if y.text() or len(x.text().encode())>127:message=ui_text('请确认两次密码一致，且不超过 127 字节。')
                break
            valid=True
        if both:
            for box_ in d.permission_boxes:box_.setEnabled(bool(c.text()))
            if c.text() and c.text()==a.text():valid=False;message=t[4]
        d.ok.setEnabled(valid)
        status.setText(message)
    for _,x in fields:x.textChanged.connect(check)
    check()
    if not w.guided(d).exec():raise Cancelled()
    if both and c.text():return PdfProtection(a.text(),c.text(),printing.isChecked(),copying.isChecked())
    return a.text()

def image_import(w):
    from file_queue import collect
    paths=collect(w,ui_text('选择图片'),ui_text('图片 (*.png *.jpg *.jpeg *.bmp *.webp)'))
    if not paths:return
    d=QDialog(w);d.setProperty('helpTopic',8);d.setWindowTitle(ui_text('图片转 PDF'));l=box(d,True,24,16);d.setMinimumWidth(385)
    l.addWidget(note(ui_text('已选择 {0} 张图片，每张一页。导入后可拖动缩略图调整顺序。').format(len(paths))))
    paper=choose(['A4','A3','A5',ui_text('美式信纸'),ui_text('按图片尺寸（96 DPI）')])
    direction=choose([ui_text('自动匹配'),ui_text('纵向'),ui_text('横向')]);margin=spin(0,70,8,' mm')
    field(l,ui_text('纸张'),paper);field(l,ui_text('方向'),direction);field(l,ui_text('页边距'),margin)
    fit=choose([ui_text('完整显示'),ui_text('铺满区域（裁掉边缘）'),ui_text('仅缩小，不放大（96 DPI）')])
    field(l,ui_text('适配方式'),fit)
    d.photo_fields=(paper,direction,margin,fit)
    buttons(l,d,ui_text('追加到文档') if w.pages else ui_text('生成并预览'))
    if w.guided(d).exec():w.load(paths,bool(w.pages),photo_options=(paper.currentIndex(),direction.currentIndex(),margin.value(),fit.currentIndex()))

class PageManager(QDialog):
    def __init__(self,w):
        super().__init__(w);self.w=w;self.setWindowTitle(ui_text('批量页面管理'));self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.resize(760,535)
        l=box(self,True,22,14);row=box();l.addLayout(row)
        self.scope=Scope(w);row.addWidget(self.scope,1)
        row.addWidget(button('',ui_text('按范围选择'),self.select_range,'accent'))
        self.visual=PageGrid(w.pages)
        l.addWidget(self.visual,1)
        self.grid=self.visual.grid
        self.count=self.visual.count
        self.timer=self.visual.timer
        self.visual.changed.connect(self.selection)
        self.visual.set_groups([[w.idx]])
        self.grid.setCurrentRow(w.idx,QItemSelectionModel.NoUpdate)
        self.grid.scrollToItem(self.grid.item(w.idx))
        self.scope.setCurrentIndex(1)
        self.scope.activated.connect(lambda i:self.select_range() if i<4 else None)
        self.scope.lineEdit().returnPressed.connect(self.select_range)
        self.explicit=False
        self.scanned=set();self.scans={};self.unknown=set()
        self.action=choose([ui_text('向右旋转 90°'),ui_text('向左旋转 90°'),ui_text('旋转 180°'),ui_text('删除选中页'),ui_text('提取为一份 PDF'),ui_text('自动方向')+' · OCR'])
        field(l,ui_text('批量操作'),self.action)
        self.separate=QCheckBox(ui_text('按原文件分别导出旋转副本（包含未选页，当前文档保持不变）'))
        l.addWidget(self.separate)
        self.multiple=len({p.src for p in w.pages})>1 and all(p.src.path and p.src.path.suffix.lower()=='.pdf' for p in w.pages)
        self.separate.setVisible(self.multiple)
        self.action.currentIndexChanged.connect(lambda i:self.separate.setVisible(self.multiple and (0<=i<3 or i==5)))
        buttons(l,self)
        self.action.currentIndexChanged.connect(self.mode_changed)
        self.auto_tools=QWidget()
        row=box(self.auto_tools,False,0,6)
        self.adjust_page=spin(1,len(w.pages),w.idx+1,ui_text(' 页'))
        self.adjust_page.valueChanged.connect(lambda n:self.grid.scrollToItem(self.grid.item(n-1)))
        row.addWidget(self.adjust_page)
        for name,angle in [('向左旋转 90°',270),('向右旋转 90°',90),('还原',0)]:
            row.addWidget(button('',ui_text(name),lambda a=angle:self.adjust_current(a),'outline'))
        self.visual.tools.addWidget(self.auto_tools)
        self.action.setPlaceholderText(ui_text('批量操作'))
        self.action.setCurrentIndex(-1)
        self.mode_changed(-1)
    def adjust_current(self,angle):
        i=self.adjust_page.value()-1
        if i not in self.visual.ids():self.w.warn(ui_text("请选中需要处理的页面。"));return
        self.scanned.add(i)
        self.unknown.discard(i)
        self.scans[i]=(self.scans.get(i,0)+angle)%360 if angle else 0
        self.preview()
    def mode_changed(self,k):
        if k!=5 and not self.explicit:
            self.scope.setCurrentIndex(1)
            self.visual.set_groups([[self.w.idx]])
        if k==5 and not self.explicit:
            self.scope.setCurrentIndex(0)
            self.visual.set_groups([list(range(len(self.w.pages)))])
        self.preview()
    def selection(self,ids):
        self.explicit=True
        self.scope.setEditText(compact(ids))
        self.preview()
    def select_range(self):
        try:ids=self.scope.ids()
        except Exception as e:self.w.warn(e);return
        self.explicit=True
        self.visual.set_groups([ids])
        self.preview()
    def preview(self):
        v=self.visual
        ids=v.ids()
        k=self.action.currentIndex()
        old=v.angles
        if k==5:
            v.angles={i:self.scans[i] for i in ids if i in self.scanned}
            v.uncertain={i for i in ids if i in self.unknown}
        else:
            v.angles={i:[90,270,180][k] for i in ids} if 0<=k<3 else {}
            v.uncertain.clear()
        v.update_pages([i for i in old.keys()|v.angles.keys() if old.get(i)!=v.angles.get(i)])
        v.set_groups([ids])
        self.auto_tools.setVisible(k==5 and bool(self.scanned))
        if k==5 and v.uncertain:
            v.count.setText(v.count.text()+'  ·  ? '+ui_text('未确定，保持原样')+' × '+str(len(v.uncertain)))
        self.ok.setText(ui_text('自动方向')+' · '+ui_text('文件预览') if k==5 and set(ids)-self.scanned else ui_text('应用'))
        self.ok.setEnabled(k>=0 and bool(ids))
    def accept(self):
        w=self.w;ids=self.visual.ids();k=self.action.currentIndex()
        if k<0 or not ids:return
        if k==5:
            pending=[i for i in ids if i not in self.scanned]
            if pending:
                if not self.visual.detect(pending):return
                self.adjust_page.setValue(pending[0]+1)
                self.scanned.update(pending)
                self.unknown.update(self.visual.uncertain)
                self.scans.update({i:self.visual.angles.get(i,0) for i in pending})
                self.preview()
                return
            if not any(self.visual.angles.values()):return super().accept()
        if k==4:
            if not w.saveas([w.pages[i] for i in ids]):return
        else:
            chosen=set(ids)
            if k==3 and len(ids)==len(w.pages):w.warn(ui_text('请至少保留一页。'));return
            pages=[self.visual.pages[i] for i,p in enumerate(w.pages) if k!=3 or i not in chosen]
            if (k<3 or k==5) and self.multiple and self.separate.isChecked():
                root=output_paths.directory(self,ui_text('选择保存位置，将按来源文件分别导出'))
                if not root:return
                dest=outdir(root,ui_text('批量旋转'))
                groups={}
                for p in pages:groups.setdefault(p.src,[]).append(p)
                try:
                    for n,(src,group) in enumerate(groups.items(),1):
                        save(dest/ui_text('{0:03d}_{1}_旋转.pdf').format(n,src.path.stem),protect(export(group),w.password))
                except Exception as e:
                    QMessageBox.warning(self,ui_text('导出未完成'),str(e)+ui_text('  已生成的副本位于 ')+str(dest));return
                w.hint.setText(ui_text('已导出 {0} 份旋转副本').format(len(groups)))
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(dest)))
            else:
                self.timer.stop();w.record(pages,min(ids[0],len(pages)-1))
        super().accept()

class OutputDialog(QDialog):
    def __init__(self,w,k):
        super().__init__(w);self.w=w;self.k=k;self.setWindowTitle(TITLES[k]);self.setMinimumWidth(435)
        l=box(self,True,25,16);l.addWidget(label(TITLES[k]+ui_text('   ·   {0} 页').format(len(w.pages)),18,'#252945',True))
        if k=='split':
            self.mode=choose([ui_text('每隔指定页数'),ui_text('自定义区间'),ui_text('限制每份文件大小'),ui_text('提取多页为一份 PDF')])
            field(l,ui_text('拆分方式'),self.mode)
            self.n=spin(1,len(w.pages),1,ui_text(' 页'));self.groups=QLineEdit();self.groups.setPlaceholderText(ui_text('例如 1-3,4-6,7'))
            self.mb=QDoubleSpinBox();self.mb.setRange(.01,9999);self.mb.setValue(10);self.mb.setSuffix(' MB')
            stack=QStackedWidget()
            self.extract=Scope(w)
            for x in [self.n,self.groups,self.mb,self.extract]:stack.addWidget(x)
            self.mode.currentIndexChanged.connect(stack.setCurrentIndex);field(l,ui_text('拆分参数'),stack)
            l.addWidget(note(ui_text('每个区间生成一份文件，区间用逗号分隔。按大小拆分时保留完整页面。')+(ui_text('拆分结果保留打开密码。') if w.password else '')))
        else:
            self.scope=Scope(w);field(l,ui_text('页面范围'),self.scope)
            if k=='raster':
                self.fmt=choose(['JPG','PNG','WEBP','TIFF','BMP','GIF','AVIF','JP2','PPM','TGA','PCX','QOI']);self.dpi=spin(36,600,150,' DPI');self.quality=spin(1,100,92,' %')
                field(l,ui_text('图片格式'),self.fmt);field(l,ui_text('分辨率'),self.dpi);field(l,'JPG / WebP / AVIF',self.quality)
                self.fmt.currentIndexChanged.connect(lambda i:self.quality.setEnabled(i in (0,2,6)))
                l.addWidget(note(ui_text('每页一张图。单边最多 6000 像素，总计最多 1800 万像素。')))
            else:l.addWidget(note(ui_text('提取源页面内嵌的位图并去重，可能包含裁剪范围外的内容。整页截图请用“PDF 转图片”。')))
            if w.password:l.addWidget(label(ui_text('导出的图片不受密码保护。'),13,'#bf541e'))
        self.setWindowFlag(Qt.WindowMaximizeButtonHint,True);self.setSizeGripEnabled(True);self.resize(825,655)
        self.visual=PageGrid(w.pages,{} if k in ("raster","split") else None);l.addWidget(self.visual,1)
        self.visual.grid.setCurrentRow(w.idx,QItemSelectionModel.NoUpdate)
        self.visual.changed.connect(self.manual_pages)
        self.visual.rotated.connect(self.update_plan)
        self.summary=QLabel();self.summary.setStyleSheet('color:#6833ba')
        self.summary.setTextFormat(Qt.PlainText)
        l.addWidget(self.summary)
        self.size_timer=QTimer(self);self.size_timer.setSingleShot(True)
        self.size_timer.timeout.connect(self.measure)
        self.plan=None
        self.finished.connect(lambda:self.size_timer.stop())
        buttons(l,self,ui_text('选择文件夹并导出'))
        if k=='split':
            for signal in (self.mode.currentIndexChanged,self.n.valueChanged,self.groups.textChanged,
                           self.mb.valueChanged,self.extract.currentTextChanged):
                signal.connect(self.update_plan)
        else:self.scope.currentTextChanged.connect(self.update_plan)
        self.update_plan()

    def manual_pages(self,ids):
        if self.k=='split':
            self.mode.setCurrentIndex(3)
            scope=self.extract
        else:scope=self.scope
        scope.setEditText(compact(ids))
        self.update_plan()

    def show_plan(self,groups):
        self.plan=groups
        self.ok.setEnabled(bool(groups) and all(groups))
        self.visual.set_groups(groups)
        text='   ·   '.join(f'#{n}  [{compact(ids)}]' for n,ids in enumerate(groups,1))
        self.summary.setToolTip(text)
        self.summary.setText(QFontMetrics(self.summary.font()).elidedText(text,Qt.ElideRight,max(320,self.width()-72)))

    def update_plan(self,*_):
        self.size_timer.stop()
        try:
            if self.k!='split':return self.show_plan([self.scope.ids()])
            n=len(self.w.pages);m=self.mode.currentIndex()
            if m==0:
                step=self.n.value()
                self.show_plan([list(range(i,min(n,i+step))) for i in range(0,n,step)])
            elif m==1:
                self.show_plan([ranges(v,n) for v in self.groups.text().replace('，',',').split(',')])
            elif m==2:
                self.show_plan([]);self.summary.setText(ui_text('正在分析页面'))
                self.size_timer.start(500)
            else:self.show_plan([self.extract.ids()])
        except ValueError as e:
            self.show_plan([]);self.summary.setText(str(e))

    def showEvent(self,e):
        super().showEvent(e)
        if self.k=='split' and self.mode.currentIndex()==2 and not self.plan:self.update_plan()
    def measure(self):
        if not self.isVisible():return
        self.visual.timer.stop()
        bar=QProgressDialog(ui_text('正在分析页面'),ui_text('取消'),0,len(self.w.pages),self)
        bar.setWindowModality(Qt.ApplicationModal);bar.setMinimumDuration(0)
        bar.setAutoReset(False);bar.setValue(0)
        def poll(i):
            bar.setValue(i);QApplication.processEvents()
            if bar.wasCanceled() or not self.isVisible():raise Cancelled()
        try:
            groups=[list(range(a-1,b)) for a,b,_ in parts(self.visual.pages,2,self.mb.value(),self.w.password,poll)]
            self.show_plan(groups)
        except Cancelled:self.summary.setText(ui_text('已取消转换。'))
        except Exception as e:self.summary.setText(str(e))
        finally:
            bar.close()
            if self.isVisible():self.visual.timer.start(12)

    def write(self,root,progress):
        w=self.w;k=self.k
        if k=='split':
            if not self.plan:raise ValueError(ui_text('请选中需要处理的页面。'))
            chunks=((ids[0]+1,ids[-1]+1,protect(export([self.visual.pages[i] for i in ids]),w.password)) for ids in self.plan)
        else:ids=self.scope.ids()
        self.dest=None;seen=set();num=0
        def put(name,data):
            if not self.dest:self.dest=outdir(root,w.filename+'_'+TITLES[k])
            save(self.dest/name,data)
        if k=='split':
            for j,(a,b,data) in enumerate(chunks,1):
                if progress(j-1,len(self.plan)):break
                if self.mode.currentIndex()==2 and len(data)>int(self.mb.value()*1024*1024):
                    raise ValueError(ui_text('第 {0} 页单独导出也超过限制，请提高大小上限。').format(a))
                put(f'{j:03d}_{a}-{b}.pdf',data);num+=1
        else:
            for j,i in enumerate(ids):
                if progress(j,len(ids)):break
                pg=self.visual.pages[i]
                if k=='images':
                    for ext,data in embedded(pg,seen):
                        num+=1;put(f'{i+1:04d}_{num:03d}'+ext,data)
                else:
                    buf=BytesIO();ext=self.fmt.currentText().lower();dpi=self.dpi.value()
                    im=render(pg,dpi/72);actual=min(dpi,im.width*72/pg.size()[0])
                    fmt={'jpg':'JPEG','jp2':'JPEG2000'}.get(ext,ext.upper())
                    opts={'dpi':(actual,actual)}
                    if ext in ('jpg','webp','avif'):opts['quality']=self.quality.value()
                    if ext=='tiff':opts['compression']='tiff_deflate'
                    im.save(buf,fmt,**opts)
                    put(f'{i+1:04d}.'+ext,buf.getvalue());num+=1
        return num
    def accept(self):
        root=output_paths.directory(self,ui_text('选择保存位置，将自动创建子文件夹'))
        if not root:return
        dlg=QProgressDialog(ui_text('正在导出…'),ui_text('停止'),0,100,self);dlg.setWindowModality(Qt.WindowModal);dlg.setMinimumDuration(0)
        def progress(i,n):
            dlg.setValue(min(99,int(100*i/n)));QApplication.processEvents();return dlg.wasCanceled()
        self.dest=None
        try:
            progress(0,1);n=self.write(root,progress);cancel=dlg.wasCanceled()
        except Exception as e:
            dlg.close();QMessageBox.warning(self,ui_text('导出未完成'),str(e)+(ui_text('  已生成的文件保留在 {0}').format(self.dest) if self.dest else ''));return
        finally:dlg.close()
        if not n:
            if not cancel:QMessageBox.information(self,ui_text('提取结果'),ui_text('没有找到可提取的内嵌图片。'))
            return
        self.w.hint.setText((ui_text('已停止，') if cancel else '')+ui_text('已导出 {0} 个文件').format(n))
        super().accept();QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.dest)))

