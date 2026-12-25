"""Collect local inputs across multiple file dialogs before loading anything."""
from pathlib import Path
import re
from design import *
from languages import ui_text as tr

class FileQueue(QDialog):
    def __init__(self,parent,title,filters):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(730,440)
        self.filters=filters
        self.extensions=set(re.findall(r"\*([.][a-zA-Z0-9]+)",filters.lower()))
        self.folder=''
        layout=QVBoxLayout(self)
        layout.setContentsMargins(20,20,20,20)
        row=QHBoxLayout()
        layout.addLayout(row)
        self.items=QListWidget()
        self.items.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.items.setDragDropMode(QAbstractItemView.InternalMove)
        self.items.setDefaultDropAction(Qt.MoveAction)
        self.items.setTextElideMode(Qt.ElideMiddle)
        self.items.setAlternatingRowColors(True)
        row.addWidget(button('folder',tr('追加文件'),self.browse,'accent'))
        row.addWidget(button('',tr('移除'),self.remove,'outline'))
        row.addWidget(button('',tr('清空'),self.clear,'outline'))
        row.addStretch()
        self.count=QLabel()
        row.addWidget(self.count)
        layout.addWidget(self.items)
        footer=QHBoxLayout()
        layout.addLayout(footer)
        footer.addWidget(QLabel(tr('可多次添加不同文件夹的文件，拖动调整顺序。')))
        footer.addStretch()
        footer.addWidget(button('',tr('取消'),self.reject,'outline'))
        self.ok=button('',tr('打开文件'),self.accept,'primary')
        footer.addWidget(self.ok)
        self.refresh()
    def refresh(self):
        self.ok.setEnabled(bool(self.items.count()))
        self.count.setText(str(self.items.count()))
    def paths(self):
        return [self.items.item(i).data(Qt.UserRole) for i in range(self.items.count())]
    def browse(self):
        names=QFileDialog.getOpenFileNames(self,self.windowTitle(),self.folder,self.filters)[0]
        if names:self.folder=str(Path(names[0]).parent)
        seen=set(map(Path,self.paths()))
        for name in names:
            path=Path(name)
            if path in seen or path.suffix.lower() not in self.extensions:continue
            seen.add(path)
            item=QListWidgetItem(f'  {path.name}    ·    {path.parent}',self.items)
            item.setData(Qt.UserRole,str(path))
            item.setSizeHint(QSize(0,38))
            item.setToolTip(str(path))
            item.setFlags(item.flags() & ~Qt.ItemIsDropEnabled)
        self.refresh()
    def remove(self):
        for it in self.items.selectedItems():self.items.takeItem(self.items.row(it))
        self.refresh()
    def clear(self):
        self.items.clear()
        self.refresh()

def collect(parent,title,filters='PDF (*.pdf)'):
    dialog=FileQueue(parent,title,filters)
    result=dialog.paths() if dialog.exec() else []
    dialog.deleteLater()
    return result
