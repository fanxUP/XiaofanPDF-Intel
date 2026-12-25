"""Read-only, offline guide. Each locale contains plain text and local illustrations."""
import json
from html import escape
from manual_search import build_index, matches
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QLineEdit, QListWidget, QPushButton
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtGui import QImage, QShortcut, QKeySequence, QTextDocument
from PySide6.QtWidgets import QDialog, QLabel, QComboBox, QTextBrowser
from design import button, box
import languages as lang
from languages import ui_text as tr

ROOT = Path(__file__).resolve().parent / 'manual' / 'illustrated'


class Guide(QDialog):
    def __init__(self, owner, editor=None):
        super().__init__(owner)
        self.language = lang.code
        self.base = ROOT / self.language
        self.chapters = json.loads((self.base / 'topics.json').read_text('utf8'))
        self.setWindowTitle(tr('使用帮助') + '   /   ' + lang.LANGS[self.language])
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        area = owner.screen().availableGeometry()
        self.resize(min(890, int(area.width()*.92)), min(940, int(area.height()*.89)))
        main = box(self, True, 8)
        row = box(gap=4)
        main.addLayout(row)
        self.topics = QComboBox()
        self.topics.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.topics.setMinimumContentsLength(8)
        self.topics.addItem('01    ' + tr('目录'))
        for i, chapter in enumerate(self.chapters, 2):
            self.topics.addItem(f'{i:02}    ' + chapter[0])
        self.topics.activated.connect(self.go)
        self.prev = button('left','',lambda:self.go(self.index-1),tip='PgUp')
        self.nxt = button('right','',lambda:self.go(self.index+1),tip='PgDn')
        row.addWidget(button('grid',tr('目录'),lambda:self.go(0),'accent'))
        row.addWidget(self.prev)
        row.addWidget(self.topics,1)
        row.addWidget(self.nxt)
        self.zoom = 100
        self.percent = QLabel()
        row.addWidget(button('minus','',lambda:self.change(-25)))
        row.addWidget(self.percent)
        row.addWidget(button('plus','',lambda:self.change(25)))
        self.setup_search(main)
        if editor is owner:
            import onboarding
            def replay():
                self.hide()
                onboarding.offer(owner,force=True)
            self.intro=button('',onboarding.words()[0],replay,'outline')
            self.search_row.addWidget(self.intro)
        from walkthrough import Actions
        self.actions = Actions(self,editor or owner)
        main.addWidget(self.actions)
        self.paper = QTextBrowser()
        self.paper.setOpenLinks(False)
        self.paper.setOpenExternalLinks(False)
        self.paper.anchorClicked.connect(self.follow)
        self.paper.setStyleSheet('QTextBrowser{background:white;border:1px solid #e4e6f2;border-radius:8px;}')
        self.paper.document().setDocumentMargin(24)
        self.paper.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        main.addWidget(self.paper,1)
        for key,fn in [('PgUp',self.prev.click),('PgDown',self.nxt.click),
                       ('Home',lambda:self.go(0)),('F1',lambda:self.go(0))]:
            QShortcut(QKeySequence(key),self,activated=fn)
        for control in self.findChildren(QPushButton):
            control.setAutoDefault(False)
        self.reflow = QTimer(self)
        self.reflow.setSingleShot(True)
        self.reflow.timeout.connect(self.refresh)
        self.go(0)

    def setup_search(self, main):
        self.search_index = build_index(self.chapters)
        self.hit = None
        self.hits = []
        row = self.search_row = box(gap=6)
        main.addLayout(row)
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(tr('搜索使用手册')+'    Ctrl + F')
        self.query.setAccessibleName(tr('搜索使用手册'))
        row.addWidget(self.query,1)
        self.results_btn = button('find',tr('搜索结果'),self.toggle_results,'accent')
        row.addWidget(self.results_btn)
        self.results_btn.hide()
        self.results = QListWidget()
        self.results.setAccessibleName(tr('搜索结果'))
        self.results.setMaximumHeight(168)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setTextElideMode(Qt.ElideRight)
        self.results.setStyleSheet('QListWidget{background:white;border:1px solid #dedff0;border-radius:6px;} QListWidget::item{padding:6px;color:#273455} QListWidget::item:selected{background:#eceaff;color:#453ca7}')
        main.addWidget(self.results)
        self.results.hide()
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.search)
        self.query.textChanged.connect(lambda s:self.delay.start(120) if s else self.search())
        self.query.returnPressed.connect(self.next_hit)
        self.results.itemClicked.connect(self.pick)
        self.results.itemActivated.connect(self.pick)
        QShortcut(QKeySequence('Ctrl+F'),self,activated=self.focus_search)
        QShortcut(QKeySequence('F3'),self,activated=self.next_hit)
        QShortcut(QKeySequence('Shift+F3'),self,activated=lambda:self.next_hit(-1))
        QShortcut(QKeySequence('Down'),self.query,context=Qt.WidgetShortcut,activated=self.list_focus)

    def focus_search(self):
        self.query.setFocus()
        self.query.selectAll()
        if self.hits:
            self.results.show()

    def list_focus(self):
        if self.delay.isActive():
            self.search()
        if self.hits:
            self.results.show()
            self.results.setCurrentRow(max(0,self.results.currentRow()))
            self.results.setFocus()

    def toggle_results(self):
        if self.hits:
            self.results.setVisible(self.results.isHidden())
        else:
            self.focus_search()

    def search(self):
        self.delay.stop()
        if self.hit:
            self.hit = None
            self.refresh()
        query = self.query.text().strip()
        self.results.clear()
        self.hits = list(matches(self.search_index,query))
        self.hits.sort(key=lambda hit:hit[1]!=0)
        for n,j,left,right,text in self.hits:
            title = self.chapters[n-1][0]
            snippet = ('…' if left>16 else '') + text[max(0,left-16):right+42]
            if right+42<len(text):
                snippet+='…'
            prefix = title if len(title)<=32 else title[:30]+'…'
            self.results.addItem(f'{n+1:02}   {prefix}   /   {snippet}' if j else f'{n+1:02}   {title}')
            self.results.item(self.results.count()-1).setToolTip(title+'\n'+text)
        self.results_btn.setText(tr('搜索结果')+f'  {len(self.hits)}' if self.hits else tr('没有匹配结果'))
        self.results_btn.setVisible(bool(query))
        self.results.setVisible(bool(self.hits))

    def next_hit(self, direction=1):
        if self.delay.isActive():
            self.search()
        if not self.hits:
            self.focus_search()
            return
        row = self.results.currentRow()
        row = (row+direction)%len(self.hits) if row>=0 else (0 if direction>0 else len(self.hits)-1)
        self.pick(self.results.item(row))

    def pick(self, item):
        row = self.results.row(item)
        if row < 0:
            return
        self.results.setCurrentRow(row)
        self.hit = self.hits[row]
        self.results_btn.setText(tr('搜索结果')+f'  {row+1}/{len(self.hits)}')
        self.results.hide()
        self.go(self.hit[0],keep=True)
        self.paper.setFocus()

    def field_html(self, text):
        self.field_no += 1
        if self.hit and self.hit[1] == self.field_no:
            _,_,a,b,_ = self.hit
            return (escape(text[:a])+'<span style="background-color:#ffe183;color:#302451;">'
                    +escape(text[a:b])+'</span>'+escape(text[b:]))
        return escape(text)

    def reveal_hit(self):
        block = self.paper.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                fragment = it.fragment()
                if fragment.charFormat().background().color().name() == '#ffe183':
                    cursor = QTextCursor(self.paper.document())
                    cursor.setPosition(fragment.position())
                    bar = self.paper.verticalScrollBar()
                    bar.setValue(bar.value()+self.paper.cursorRect(cursor).top()-self.paper.viewport().height()//3)
                    return
                it += 1
            block = block.next()

    def open_topic(self, topic):
        self.query.clear()
        self.go(topic)


    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,'reflow'):
            self.reflow.start(80)

    def follow(self, url):
        if url.scheme() == 'topic' and url.path().isdigit():
            self.go(int(url.path()))

    def change(self, delta):
        self.zoom = max(75, min(200, self.zoom + delta))
        self.refresh()

    def refresh(self):
        bar = self.paper.verticalScrollBar()
        fraction = bar.value()/max(1,bar.maximum())
        self.go(self.index,keep=True)
        if not self.hit:
            bar.setValue(round(fraction*bar.maximum()))

    def go(self, i, keep=False):
        if not 0 <= i <= len(self.chapters):
            return
        if not keep:
            self.hit = None
            self.results.hide()
        self.field_no = -1
        self.index = i
        self.actions.populate(i)
        self.topics.setCurrentIndex(i)
        self.topics.setToolTip(self.topics.currentText())
        self.prev.setEnabled(i>0)
        self.nxt.setEnabled(i<len(self.chapters))
        self.percent.setText(f'{self.zoom}%')
        width = max(220,self.paper.viewport().width()-60)
        size = round(16*self.zoom/100)
        title = self.chapters[i-1][0] if i else tr('小范 PDF 编辑器')+'   /   '+tr('使用帮助')
        html = [f'<style>body{{color:#25304b;font-size:{size}px}}'
                'p{margin:8px 0 12px;line-height:135%} h1{font-size:145%;color:#202748}'
                'h2{font-size:115%;margin:18px 0 6px}a{color:#5247d7;text-decoration:none}'
                'td{vertical-align:middle}</style><body>',
                '<p style="color:#747e94">1.9.0　/　'+escape(lang.LANGS[self.language])+'</p>',
                '<h1>'+self.field_html(title)+'</h1>']
        if i==0:
            html.append('<p><a href="topic:20">V1.9.0 · '+escape(self.chapters[19][0])+'</a></p>')
            for n,(heading,_) in enumerate(self.chapters,1):
                html.append(f'<p><a href="topic:{n}">{n+1:02}　{escape(heading)}</a></p>')
        else:
            steps=0
            for kind,*data in self.chapters[i-1][1]:
                text=self.field_html(data[-1]) if kind!='=' else ''
                steps=steps+1 if kind=='>' else 0
                if kind=='@':
                    name=data[0]
                    img=QImage(str(self.base / (name+'.webp')))
                    if not img.isNull():
                        url=QUrl('figure:'+name)
                        self.paper.document().addResource(QTextDocument.ImageResource,url,img)
                        w=min(width,round(img.width()*self.zoom/125))
                        html.append(f'<p align="center"><img src="{url.toString()}" width="{w}" height="{round(w*img.height()/img.width())}"></p>')
                    html.append(f'<p align="center" style="color:#576580;font-size:90%">{text}</p>')
                elif kind=='+':
                    html.append('<h2>'+text+'</h2>')
                elif kind=='=':
                    html.append('<table cellspacing="0" cellpadding="9" width="100%">')
                    for j,(key,value) in enumerate(data):
                        bg='#ebeafd' if j==0 else ('#f5f6fb' if j%2 else '#fcfcff')
                        if width<size*32:
                            html.append(f'<tr bgcolor="{bg}"><td><b>{self.field_html(key)}</b><br>{self.field_html(value)}</td></tr>')
                        else:
                            html.append(f'<tr bgcolor="{bg}"><td width="29%"><b>{self.field_html(key)}</b></td><td>{self.field_html(value)}</td></tr>')
                    html.append('</table>')
                elif kind=='!':
                    html.append(f'<p style="color:#5145ad"><b>◆</b>　{text}</p>')
                elif steps:
                    html.append(f'<p><b style="color:#5145ad">{steps}. </b>{text}</p>')
                else:
                    html.append('<p>'+text+'</p>')
            html.append('<p><a href="topic:0">↑　'+tr('目录')+'</a></p>')
        self.paper.setHtml(''.join(html).replace('<body>', '<body dir="rtl">' if self.language=='ar' else '<body>')+'</body>')
        self.paper.verticalScrollBar().setValue(0)
        if self.hit:
            self.reveal_hit()




