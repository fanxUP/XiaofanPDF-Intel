"""Review candidate files without opening editor tabs or modifying history."""
from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QImage, QPixmap, QColor
from PySide6.QtWidgets import (QDialog,QTableWidget,QTableWidgetItem,QAbstractItemView,
    QHeaderView,QComboBox,QLabel,QScrollArea,QSizePolicy,QInputDialog,QLineEdit)
from design import box, label, button
from languages import ui_text as tr


class Review(QDialog):
    def __init__(self,parent,scan):
        super().__init__(parent)
        self.scan=scan
        self.sources=list(scan.targets)
        self.choices=scan.defaults.copy()
        for src,targets in scan.targets.items():
            if targets and (src,targets[0]) in scan.ratings:self.choices[src]=targets[0]
        self.doc=None
        self.zoom=1
        self.setWindowTitle(tr('批量重新关联'))
        self.resize(1100,710)
        layout=box(self,True,20,12)
        header=box()
        header.addWidget(label(tr('核对扫描结果'),20,'#302445',True))
        header.addStretch()
        header.addWidget(button('',tr('全选精确匹配'),lambda:self.mark(True),'accent'))
        header.addWidget(button('',tr('取消全选'),lambda:self.mark(False),'accent'))
        layout.addLayout(header)
        body=box(None,False,0,16)
        layout.addLayout(body,1)
        left=box(None,True,0,8)
        body.addLayout(left,3)
        table=self.table=QTableWidget(len(self.sources),4)
        table.setHorizontalHeaderLabels(['',tr('原文件路径'),tr('新文件路径'),tr('匹配度')])
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setTextElideMode(Qt.ElideMiddle)
        table.setWordWrap(False)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(42)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Fixed)
        table.setColumnWidth(0,36)
        table.horizontalHeader().setSectionResizeMode(3,QHeaderView.Fixed)
        table.setColumnWidth(3,max(84,table.fontMetrics().horizontalAdvance(tr('匹配度'))+26))
        table.setShowGrid(False)
        table.setStyleSheet('QTableWidget{background:white;border:1px solid #e3dfef;border-radius:8px;outline:0} QHeaderView::section{background:#f1eef9;color:#54466e;border:0;padding:9px} QTableWidget::item{padding:4px;border-bottom:1px solid #f2eff7} QTableWidget::item:selected{background:#eee7ff;color:#551bbb}')
        left.addWidget(table,1)
        for i,src in enumerate(self.sources):
            for col,value in enumerate(('',str(src),'','')):
                cell=QTableWidgetItem(value)
                cell.setToolTip(value)
                table.setItem(i,col,cell)
            self.row(i,src in scan.defaults)
        left.addWidget(label(tr('原文件路径'),13,'#756888'))
        self.old=self.path_label(left)
        left.addWidget(label(tr('新文件路径'),13,'#756888'))
        self.combo=QComboBox()
        self.combo.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.combo.setMaxVisibleItems(10)
        self.combo.view().setTextElideMode(Qt.ElideMiddle)
        self.combo.currentIndexChanged.connect(self.choose)
        left.addWidget(self.combo)
        self.new=self.path_label(left)
        self.evidence=label('',13,'#5e28bb',True)
        self.evidence.setWordWrap(True)
        left.addWidget(self.evidence)
        self.note=label(tr('相似项请预览后逐项勾选'),13,'#995517')
        self.note.setWordWrap(True)
        left.addWidget(self.note)
        right=box(None,True,0,8)
        body.addLayout(right,2)
        controls=box()
        right.addLayout(controls)
        controls.addWidget(label(tr('文件预览'),15,'#302445',True))
        controls.addStretch()
        controls.addWidget(button('','−',lambda:self.scale(.8)))
        controls.addWidget(button('','+',lambda:self.scale(1.25)))
        self.unlock=button('',tr('输入密码预览'),self.password,'accent')
        controls.addWidget(self.unlock)
        self.unlock.hide()
        self.area=QScrollArea()
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setStyleSheet('QScrollArea{background:#eae7f1;border-radius:10px}')
        self.image=QLabel()
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setTextFormat(Qt.PlainText)
        self.image.setStyleSheet('background:transparent;color:#675782')
        self.area.setWidget(self.image)
        right.addWidget(self.area,1)
        nav=box()
        right.addLayout(nav)
        nav.addStretch()
        self.prev=button('left','',lambda:self.turn(-1))
        self.next=button('right','',lambda:self.turn(1))
        self.counter=label('—')
        for b in (self.prev,self.counter,self.next):nav.addWidget(b)
        nav.addStretch()
        footer=box()
        layout.addLayout(footer)
        self.info=label('',13,'#615478')
        self.info.setWordWrap(True)
        footer.addWidget(self.info,1)
        footer.addWidget(button('',tr('取消'),self.reject,'outline'))
        self.apply_button=button('',tr('确认应用'),self.accept,'primary')
        footer.addWidget(self.apply_button)
        for b in self.findChildren(type(self.apply_button)):b.setAutoDefault(False)
        table.currentCellChanged.connect(self.focus_row)
        table.itemChanged.connect(self.count)
        self.redraw=QTimer(self)
        self.redraw.setSingleShot(True)
        self.redraw.timeout.connect(self.draw)
        self.count()
        if self.sources:table.setCurrentCell(0,1)
        else:self.preview(None)

    def path_label(self,layout):
        field=label('—',13)
        field.setTextInteractionFlags(Qt.TextSelectableByMouse)
        field.setWordWrap(True)
        field.setMinimumHeight(34)
        field.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        layout.addWidget(field)
        return field

    def status(self,src):
        if self.scan.targets[src] and (src,self.scan.targets[src][0]) in self.scan.ratings:return tr('选择相似文件')
        if src not in self.scan.digests:return tr('缺少原文件指纹')
        if not self.scan.targets[src]:return tr('未找到匹配文件')
        return tr('请选择副本（{n}）').format(n=len(self.scan.targets[src]))

    def row(self,i,checked):
        src=self.sources[i]
        dest=self.choices.get(src)
        with QSignalBlocker(self.table):
            check=self.table.item(i,0)
            flags=Qt.ItemIsEnabled|Qt.ItemIsSelectable
            check.setFlags(flags|Qt.ItemIsUserCheckable if dest else Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if checked and dest else Qt.Unchecked)
            rating=self.scan.ratings.get((src,dest))
            score=self.table.item(i,3)
            score.setText(f'{rating[0]}%' if rating else ('100%' if self.scan.targets[src] and (src,self.scan.targets[src][0]) not in self.scan.ratings else '—'))
            score.setTextAlignment(Qt.AlignCenter)
            score.setForeground(QColor('#a85d10' if rating else '#14725a'))
            cell=self.table.item(i,2)
            cell.setText(str(dest) if dest else self.status(src))
            cell.setToolTip(cell.text())
            cell.setForeground(QColor('#32294b' if dest else '#956129'))

    def mark(self,on):
        for i,src in enumerate(self.sources):
            if on and (src,self.choices.get(src)) in self.scan.ratings:continue
            self.row(i,on)
        self.count()

    def selected(self):
        return {p:self.choices[p] for i,p in enumerate(self.sources) if p in self.choices
                and self.table.item(i,0).checkState()==Qt.Checked}

    def count(self):
        chosen=self.selected()
        conflict=len(set(chosen.values()))!=len(chosen)
        self.apply_button.setEnabled(bool(chosen) and not conflict)
        msg=tr('已选 {n} / {total}').format(n=len(chosen),total=len(self.sources))
        if not self.sources:msg=tr('没有失效记录')
        if conflict:msg=tr('同一新路径只能关联一条记录')
        if self.scan.skipped:msg+='   ·   '+tr('无法读取的文件或目录：{n}').format(n=self.scan.skipped)
        self.info.setText(msg)

    def focus_row(self,i,*args):
        if i<0:return
        src=self.sources[i]
        self.old.setText(str(src))
        with QSignalBlocker(self.combo):
            self.combo.clear()
            self.combo.addItem(self.status(src))
            for j,path in enumerate(self.scan.targets[src],1):
                text=f"{j} / {len(self.scan.targets[src])}    ·    {path}"
                rating=self.scan.ratings.get((src,path))
                if rating:text=f'{rating[0]}%   ·   '+text
                if path in self.scan.entries:text=tr('已关联')+' · '+text
                self.combo.addItem(text,path)
                self.combo.setItemData(j,text,Qt.ToolTipRole)
                if path==self.choices.get(src):self.combo.setCurrentIndex(j)
            self.combo.setEnabled(bool(self.scan.targets[src]))
        self.preview(self.choices.get(src))

    def choose(self,index):
        i=self.table.currentRow()
        if i<0:return
        src=self.sources[i]
        path=self.combo.currentData()
        if path and path not in self.scan.entries:self.choices[src]=path
        else:self.choices.pop(src,None)
        self.row(i,(src,path) not in self.scan.ratings)
        self.count()
        self.preview(path)

    def preview(self,path):
        import pymupdf as mu
        self.release()
        self.zoom=1
        self.page=0
        rating=self.scan.ratings.get((self.sources[self.table.currentRow()],path)) if self.sources else None
        fields={'name':tr('文件名'),'image':tr('缩略图'),'pages':tr('页数'),'text':tr('文字内容')}
        self.evidence.setText('    ·    '.join(f'{fields[k]} {v}%' for k,v in rating[1].items()) if rating else (tr('内容完全一致') if path else ''))
        self.note.setVisible(bool(rating))
        self.new.setText(str(path) if path else '—')
        self.new.setToolTip(str(path) if path else '')
        self.unlock.hide()
        self.message('—' if not path else tr('无法预览'))
        if not path:return
        try:
            self.doc=mu.open(str(path))
            if self.doc.needs_pass:
                self.unlock.show()
                self.message(tr('输入密码预览'))
            else:self.draw()
        except Exception:self.release()

    def password(self):
        value,ok=QInputDialog.getText(self,tr('打开加密文件'),tr('请输入打开密码'),QLineEdit.Password)
        if not ok:return
        if not self.doc.authenticate(value):
            self.message(tr('密码不正确，请重试'))
            return
        self.unlock.hide()
        self.draw()

    def message(self,text):
        self.image.clear()
        self.image.setText(text)
        self.image.adjustSize()
        self.prev.setEnabled(False)
        self.next.setEnabled(False)
        self.counter.setText('—')

    def turn(self,step):
        self.page+=step
        self.draw()

    def scale(self,factor):
        self.zoom=max(.5,min(4,self.zoom*factor))
        self.draw()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'redraw'):self.redraw.start(100)

    def draw(self):
        import pymupdf as mu
        if self.doc is None or not self.unlock.isHidden():return
        try:
            pg=self.doc[self.page]
            vp=self.area.viewport()
            dpr=self.devicePixelRatioF()
            z=min((vp.width()-30)/pg.rect.width,(vp.height()-30)/pg.rect.height)
            z=min(max(.01,z*self.zoom*dpr),2800/max(pg.rect.width,pg.rect.height))
            pix=pg.get_pixmap(matrix=mu.Matrix(z,z),colorspace=mu.csRGB,alpha=False)
            image=QImage(pix.samples_mv,pix.width,pix.height,pix.stride,QImage.Format_RGB888)
            bmp=QPixmap.fromImage(image.copy())
            bmp.setDevicePixelRatio(dpr)
            self.image.setPixmap(bmp)
            self.image.adjustSize()
            self.counter.setText(f'{self.page+1} / {len(self.doc)}')
            self.prev.setEnabled(self.page>0)
            self.next.setEnabled(self.page+1<len(self.doc))
            self.area.verticalScrollBar().setValue(0)
        except Exception:self.message(tr('无法预览'))

    def release(self):
        if self.doc is not None:self.doc.close()
        self.doc=None

    def done(self,result):
        self.release()
        super().done(result)
