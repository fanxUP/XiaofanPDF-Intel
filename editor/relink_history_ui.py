"""Read-only history of relinks with per-file rollback."""
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog,QTableWidget,QTableWidgetItem,QHeaderView,
    QAbstractItemView,QListWidget,QListWidgetItem,QMessageBox,QSizePolicy)
from design import box,label,button
from languages import ui_text as tr
from recent_relink import undo


def when(timestamp):
    return timestamp[:19].replace('T',' ') if timestamp else tr('旧版记录 · 时间未知')


class HistoryDialog(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel=panel
        self.history=panel.history
        self.journal=self.history.journal
        self.rows=[]
        self.setWindowTitle(tr('关联历史'))
        self.resize(1090,620)
        layout=box(self,True,22,14)
        layout.addWidget(label(tr('关联历史'),21,'#302445',True))
        body=box(None,False,0,16)
        layout.addLayout(body,1)
        self.list=QListWidget()
        self.list.setFixedWidth(248)
        self.list.setStyleSheet('QListWidget{background:#f0ecfa;border:0;border-radius:10px;padding:5px;outline:0} QListWidget::item{padding:12px 9px;border-radius:7px} QListWidget::item:selected{background:white;color:#6022c3}')
        body.addWidget(self.list)
        right=box(None,True,0,9)
        body.addLayout(right,1)
        head=box()
        right.addLayout(head)
        self.time=label('',15,'#372e49',True)
        head.addWidget(self.time)
        head.addStretch()
        head.addWidget(button('',tr('全选'),lambda:self.mark(True),'accent'))
        head.addWidget(button('',tr('取消全选'),lambda:self.mark(False),'accent'))
        t=self.table=QTableWidget(0,5)
        right.addWidget(t,1)
        t.setHorizontalHeaderLabels(['',tr('原文件路径'),tr('新文件路径'),tr('匹配度'),tr('状态')])
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setTextElideMode(Qt.ElideMiddle)
        t.setWordWrap(False)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(42)
        t.setShowGrid(False)
        t.setStyleSheet('QTableWidget{background:white;border:1px solid #e3dfef;border-radius:8px;outline:0} QHeaderView::section{background:#f1eef9;color:#54466e;border:0;padding:9px} QTableWidget::item{padding:4px;border-bottom:1px solid #f2eff7} QTableWidget::item:selected{background:#eee7ff;color:#551bbb}')
        header=t.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        for j in (0,3,4):header.setSectionResizeMode(j,QHeaderView.ResizeToContents)
        self.details=[]
        for title in ('原文件路径','新文件路径'):
            right.addWidget(label(tr(title),12,'#756888'))
            field=label('',13)
            field.setTextInteractionFlags(Qt.TextSelectableByMouse)
            field.setWordWrap(True)
            field.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
            self.details.append(field)
            right.addWidget(field)
        footer=box()
        layout.addLayout(footer)
        self.summary=label('',13,'#625878')
        self.summary.setWordWrap(True)
        footer.addWidget(self.summary,1)
        footer.addWidget(button('',tr('关闭'),self.reject))
        self.batch_button=button('',tr('撤销本批'),lambda:self.restore(True),'outline')
        self.part_button=button('',tr('撤销所选'),lambda:self.restore(False),'primary')
        footer.addWidget(self.batch_button)
        footer.addWidget(self.part_button)
        for b in self.findChildren(type(self.part_button)):b.setAutoDefault(False)
        self.list.currentRowChanged.connect(self.load)
        t.currentCellChanged.connect(self.detail)
        t.itemChanged.connect(self.count)
        self.refresh()

    def refresh(self,selected=None):
        with QSignalBlocker(self.list):
            self.list.clear()
            self.batches=self.journal.batches()
            for key,date,n,done in self.batches:
                item=QListWidgetItem(f'#{key}   {when(date)}\n'+tr('已撤销 {n} / {total}').format(n=done,total=n))
                item.setToolTip(item.text())
                self.list.addItem(item)
        if not self.batches:self.load(-1)
        else:self.list.setCurrentRow(next((i for i,b in enumerate(self.batches) if b[0]==selected),0))

    def load(self,index):
        self.batch=self.batches[index][0] if index>=0 else None
        self.time.setText(when(self.batches[index][1]) if index>=0 else tr('暂无关联记录'))
        self.rows=self.journal.rows(self.batch,self.history.entries) if self.batch else []
        t=self.table
        with QSignalBlocker(t):
            t.setRowCount(0)
            t.setRowCount(len(self.rows))
            for i,row in enumerate(self.rows):
                score=row.get('score')
                values=['',row['old']['path'],row['new'],'—' if score is None else f'{score}%',tr(row['state'])]
                for col,value in enumerate(values):
                    item=QTableWidgetItem(value)
                    item.setToolTip(value)
                    item.setFlags(Qt.ItemIsEnabled|Qt.ItemIsSelectable)
                    if col==0 and row['state']=='可撤销':
                        item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
                        item.setCheckState(Qt.Unchecked)
                    if col==4:
                        item.setForeground(QColor('#168264' if row['state']=='可撤销' else '#88749c' if row['undone'] else '#a26018'))
                        if row['undone']:item.setToolTip(when(row['undone']))
                    if col>=3:item.setTextAlignment(Qt.AlignCenter)
                    t.setItem(i,col,item)
        if self.rows:t.setCurrentCell(0,1)
        else:self.detail(-1)
        self.count()

    def detail(self,i,*args):
        for col,field in enumerate(self.details,1):
            field.setText(self.table.item(i,col).text() if i>=0 else '—')

    def mark(self,on):
        with QSignalBlocker(self.table):
            for i,r in enumerate(self.rows):
                if r['state']=='可撤销':self.table.item(i,0).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.count()

    def keys(self,all_rows):
        return {r['key'] for i,r in enumerate(self.rows) if r['state']=='可撤销' and
                (all_rows or self.table.item(i,0).checkState()==Qt.Checked)}

    def count(self):
        selected=len(self.keys(False))
        total=len(self.keys(True))
        self.summary.setText(tr('已选 {n} / {total}').format(n=selected,total=total)+'  ·  '+tr('只恢复关联记录，不移动 PDF'))
        self.part_button.setEnabled(bool(selected))
        self.batch_button.setEnabled(bool(total))

    def restore(self,all_rows):
        keys=self.keys(all_rows)
        if not keys:return
        text=tr('确认撤销这 {n} 条关联？').format(n=len(keys))
        if QMessageBox.question(self,tr('撤销关联'),text,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        undo(self.panel,self.batch,keys)
        self.refresh(self.batch)
