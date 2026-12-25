"""Visual page selection. All page indexes in this module are zero based."""
from PySide6.QtWidgets import (QWidget,QDialog,QListWidget,QListView,QListWidgetItem,
    QAbstractItemView,QVBoxLayout,QHBoxLayout,QLabel,QScrollArea,QDialogButtonBox)
from PySide6.QtCore import Qt,QTimer,QSize,Signal,QItemSelectionModel
from PySide6.QtGui import QIcon,QPixmap
from design import button
from engine import render
from languages import ui_text as tr

def compact(ids):
    out=[]
    for i in ids:
        if out and i==out[-1][1]+1:out[-1][1]=i
        else:out.append([i,i])
    return ','.join(str(a+1) if a==b else f'{a+1}-{b+1}' for a,b in out)

class Tiles(QListWidget):
    # Keep press, move and release in the same Qt selection state machine.
    # If focus was lost outside the window, end a stale drag before hovering.
    def mouseMoveEvent(self,event):
        if self.state()==QAbstractItemView.State.DragSelectingState and not event.buttons() & Qt.LeftButton:
            from PySide6.QtGui import QMouseEvent
            from PySide6.QtCore import QEvent
            super().mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease,
                event.position(),event.globalPosition(),Qt.LeftButton,event.buttons(),event.modifiers()))
            return
        super().mouseMoveEvent(event)

class PageGrid(QWidget):
    rotated=Signal()
    changed=Signal(list)
    def __init__(self,pages,angles=None):
        super().__init__()
        self.original=list(pages)
        self.pages=list(pages)
        self.angles=angles.copy() if angles is not None else {}
        self.uncertain=set()
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();layout.addLayout(row)
        self.count=QLabel();row.addWidget(self.count,1)
        row.addWidget(button('',tr('全部页面'),lambda:self.pick(list(range(len(pages)))),'outline'))
        row.addWidget(button('',tr('清空'),lambda:self.pick([]),'outline'))
        row.addWidget(button('',tr('文件预览'),self.zoom,'outline'))
        self.tools=QHBoxLayout()
        layout.addLayout(self.tools)
        if angles is not None:
            for name,angle in [('自动方向',None),('向左旋转 90°',270),('向右旋转 90°',90),('还原',0)]:
                self.tools.addWidget(button('',tr(name),lambda a=angle:self.rotate(a),'outline'))
        g=self.grid=Tiles()
        g.setViewMode(QListView.IconMode);g.setMovement(QListView.Static);g.setResizeMode(QListView.Adjust)
        g.setIconSize(QSize(112,136));g.setGridSize(QSize(150,179));g.setMinimumHeight(192)
        g.setMouseTracking(True)
        g.setSelectionMode(QAbstractItemView.MultiSelection)
        g.setStyleSheet("QListWidget{background:#f5f4fb;border:0;border-radius:10px} QListWidget::item{padding:6px;border:2px solid transparent;border-radius:8px} QListWidget::item:selected{background:#e6dfff;color:#5126ba;border-color:#8051ed}")
        layout.addWidget(g,1)
        for i in range(len(pages)):
            item=QListWidgetItem(str(i+1),g)
            item.setSizeHint(QSize(149,178))
            item.setTextAlignment(Qt.AlignCenter)
        g.itemSelectionChanged.connect(self.edited)
        self.timer=QTimer(self);self.timer.timeout.connect(self.thumb)
        self.i=0
        self.update_pages(self.angles,False)
    def ids(self):
        return sorted(self.grid.row(it) for it in self.grid.selectedItems())
    def rotate(self,angle):
        ids=self.ids()
        if not ids:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self,tr('页面范围'),tr('请选中需要处理的页面。'))
            return
        if angle is None:
            if not self.detect(ids):return
        else:
            self.uncertain.difference_update(ids)
            for i in ids:self.angles[i]=(self.angles.get(i,0)+angle)%360 if angle else 0
            self.update_pages(ids)
        self.set_groups([ids])
        self.rotated.emit()
    def detect(self,ids):
        from office_ui import process
        from engine import export
        from pdfops import Cancelled
        from pathlib import Path
        import tempfile
        try:
            with tempfile.TemporaryDirectory(prefix='XFOrientation-') as tmp:
                root=Path(tmp)
                (root/'input.pdf').write_bytes(export([self.pages[i] for i in ids]))
                result=process(self,root,dict(kind='orient',importing=False))
            values=dict(zip(ids,result['angles'],strict=True))
        except Cancelled:return False
        except Exception as exc:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self,tr('自动方向'),str(exc))
            return False
        self.uncertain.difference_update(ids)
        for i,delta in values.items():
            if delta is None:self.uncertain.add(i)
            else:self.angles[i]=(self.angles.get(i,0)+delta)%360
        self.update_pages(ids)
        return True
    def update_pages(self,ids,refresh=True):
        from pdfops import turn
        for i in ids:
            self.pages[i]=turn(self.original[i],self.angles.get(i,0))
            if refresh and i<self.i:self.draw_thumb(i)
    def showEvent(self,e):
        super().showEvent(e)
        if self.i<len(self.pages):self.timer.start(12)
    def hideEvent(self,e):
        self.timer.stop();super().hideEvent(e)
    def thumb(self):
        if self.i>=len(self.pages):self.timer.stop();return
        i=self.i;self.i+=1
        self.draw_thumb(i)
    def draw_thumb(self,i):
        try:
            p=self.pages[i]
            self.grid.item(i).setIcon(QIcon(QPixmap.fromImage(render(p,215/max(p.size())).toqimage())))
        except Exception:self.grid.item(i).setToolTip(tr('无法生成预览'))
    def zoom(self):
        from repair_ui import Canvas,large_dialog
        i=max(0,self.grid.currentRow())
        d=QDialog(self);d.setWindowTitle(f'{i+1} / {len(self.pages)}');large_dialog(d)
        layout=QVBoxLayout(d)
        view=Canvas()
        view.kind=-1
        layout.addLayout(view.toolbar(d))
        view.hand.setChecked(True)
        layout.addWidget(view,1)
        try:view.show_page(self.pages[i],True)
        except Exception:
            view.hide()
            layout.addWidget(QLabel(tr('无法生成预览')))
        d.exec()
    def pick(self,ids):
        self.set_groups([ids]);self.changed.emit(ids)
    def edited(self):
        g=self.grid
        ids=sorted(g.row(it) for it in g.selectedItems())
        self.changed.emit(ids)
    def set_groups(self,groups):
        membership={}
        for n,ids in enumerate(groups,1):
            for i in ids:membership.setdefault(i,[]).append(n)
        g=self.grid;g.blockSignals(True)
        try:
            for i in range(g.count()):
                it=g.item(i);nums=membership.get(i,[])
                it.setSelected(bool(nums))
                tag='   #'+','.join(map(str,nums)) if len(groups)>1 and nums else ''
                angle=self.angles.get(i)
                suffix='  ?' if i in self.uncertain else f'  ↻{angle}°' if angle else ''
                it.setText(('✓ ' if nums else '')+str(i+1)+tag+suffix)
                it.setToolTip(tr('未确定，保持原样') if i in self.uncertain else it.text())
        finally:g.blockSignals(False)
        self.count.setText(tr('已选 {0} / {1} 页').format(len(membership),len(self.pages)))
        if self.uncertain:self.count.setToolTip('? '+tr('未确定，保持原样'))

def choose_pages(parent,pages,initial,angles=None):
    d=QDialog(parent);d.resize(820,570);d.setWindowTitle(tr('页面范围'))
    l=QVBoxLayout(d);grid=PageGrid(pages,angles);l.addWidget(grid)
    ok=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
    l.addWidget(ok);ok.accepted.connect(d.accept);ok.rejected.connect(d.reject)
    result=list(initial)
    def change(ids):
        result[:]=ids;grid.set_groups([ids]);ok.button(QDialogButtonBox.Ok).setEnabled(bool(ids))
    grid.changed.connect(change);change(initial)
    if initial:
        grid.grid.setCurrentRow(initial[0],QItemSelectionModel.NoUpdate)
        grid.grid.scrollToItem(grid.grid.item(initial[0]))
    accepted=d.exec()
    if accepted and angles is not None:angles.update(grid.angles)
    d.deleteLater()
    return result if accepted else None
