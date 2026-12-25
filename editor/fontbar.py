from languages import ui_text
"""Keep original text glyphs until the user explicitly chooses a different face."""
import os,re,mac_support
from pathlib import Path
from functools import lru_cache
from design import *
from original import local_font

OVERRIDE=QTextFormat.UserProperty+17
ORIGINAL=QTextFormat.UserProperty+18
POINTS=QTextFormat.UserProperty+19
INK=POINTS+1
HEAVY=POINTS+2
from typing import NamedTuple
class Format(NamedTuple):
    name:str=''
    pt:float=0
    color:tuple=()
    bold:object=None

def read_format(cf):
    color=cf.property(INK)
    return Format(cf.property(OVERRIDE) or '',cf.property(POINTS) or 0,
                  QColor(color).getRgb()[:3] if color else (),cf.property(HEAVY))

def change(cf,style,z):
    if style.name:
        cf.setFontFamilies([qface(style.name)]);cf.setProperty(OVERRIDE,style.name)
    if style.pt:
        cf.setProperty(QTextFormat.FontPixelSize,max(3,round(style.pt*z)))
        cf.setProperty(POINTS,style.pt)
    if style.color:
        cf.setForeground(QColor(*style.color));cf.setProperty(INK,QColor(*style.color).name())
    if style.bold is not None:
        cf.setFontWeight(QFont.Bold if style.bold else QFont.Normal);cf.setProperty(HEAVY,style.bold)
    return cf


@lru_cache(maxsize=1)
def catalog():
    return mac_support.fonts()

def qface(name):
    return {'微软雅黑':'Microsoft YaHei','微软雅黑 粗体':'Microsoft YaHei','仿宋':'FangSong','楷体':'KaiTi','宋体':'SimSun','黑体':'SimHei'}.get(name,re.sub(' (Bold|Italic|Regular).*','',name))

def overrides(ed):
    values=[None]*len(ed.content())
    block=ed.document().begin()
    while block.isValid():
        it=block.begin()
        while not it.atEnd():
            frag=it.fragment()
            name=read_format(frag.charFormat())
            if any(name) or name.bold is False:
                start=frag.position();end=min(len(values),start+frag.length())
                values[start:end]=[name]*max(0,end-start)
            it+=1
        block=block.next()
    return tuple(values) if any(values) else ()

class FontBar(QWidget):
    def __init__(self,win):
        super().__init__();self.w=win
        row=box(self,False,0,7)
        self.origin=label('',12,'#565f77')
        self.origin.setFixedWidth(75);row.addWidget(self.origin)
        self.choice=QComboBox();self.choice.setFixedWidth(136)
        self.choice.addItem(ui_text('保留原字体'),'')
        self.choice.addItems(list(catalog()))
        self.choice.setToolTip(ui_text('选中文字后切换字体，未选择时应用于当前段落'))
        self.choice.setMaxVisibleItems(16)
        self.choice.activated.connect(self.apply)
        row.addWidget(self.choice)
        self.sizebox=QDoubleSpinBox();self.sizebox.setDecimals(1);self.sizebox.setRange(2,180)
        self.sizebox.setSuffix(' pt');self.sizebox.setFixedWidth(94);self.sizebox.setSingleStep(.5)
        self.sizebox.setKeyboardTracking(False);self.sizebox.setToolTip(ui_text('字号（磅） · 优先调整选区，未选中时调整整段'))
        self.sizebox.valueChanged.connect(self.resize_text);row.addWidget(self.sizebox)
        self.bold=QPushButton('B');self.bold.setCheckable(True);self.bold.setFixedSize(32,30)
        self.bold.setStyleSheet('QPushButton{font:bold 16px Arial;border-radius:5px} QPushButton:checked{background:#e7e4ff;color:#5545dc} QPushButton:hover{background:#edeaff}')
        self.bold.setToolTip(ui_text('加粗  Ctrl+B'));self.bold.clicked.connect(self.weight);row.addWidget(self.bold)
        self.ink=QPushButton('A');self.ink.setToolTip(ui_text('文字颜色'));self.ink.setFixedSize(32,30)
        self.ink.clicked.connect(self.pick_color);row.addWidget(self.ink)
    def modify(self,style):
        ed=self.w.inline
        if not ed or ed.par.simple:return
        old=ed.textCursor();c=QTextCursor(old)
        if not c.hasSelection():c.select(QTextCursor.Document)
        c.beginEditBlock()
        c.mergeCharFormat(change(QTextCharFormat(),style,ed.paper.sx))
        c.endEditBlock()
        ed.setTextCursor(old);ed.validate();self.sync()
    def resize_text(self,pt):self.modify(Format(pt=pt))
    def weight(self,on):
        self.modify(Format(bold=on))
        if self.w.inline:self.w.inline.setFocus()
    def pick_color(self):
        ed=self.w.inline
        if not ed:return
        color=QColorDialog.getColor(ed.textCursor().charFormat().foreground().color(),self,ui_text('文字颜色'))
        if color.isValid():self.modify(Format(color=color.getRgb()[:3]))
        ed.setFocus()
    def sync(self):
        ed=self.w.inline
        if not ed:return
        cursor=ed.textCursor()
        cf=cursor.charFormat()
        name=cf.property(ORIGINAL) or ed.par.primary.name
        info=ui_text('原字体  {0}  ·  {1:.1f} pt').format(name,ed.par.pt)
        self.origin.setText(self.origin.fontMetrics().elidedText(name,Qt.ElideRight,73))
        self.origin.setToolTip(info+ui_text('\n保持原字体时，缺失字形自动匹配本机字体。'))
        selected=cf.property(OVERRIDE)
        self.choice.setCurrentIndex(max(0,self.choice.findText(selected or '')))
        self.choice.setEnabled(not ed.par.simple)
        self.sizebox.setEnabled(not ed.par.simple)
        self.bold.setEnabled(not ed.par.simple);self.ink.setEnabled(not ed.par.simple)
        self.bold.setChecked(cf.fontWeight()>=QFont.Bold)
        color=cf.foreground().color().name()
        self.ink.setStyleSheet('QPushButton{font:bold 16px Arial;border-bottom:4px solid '+color+';background:#f5f6fb;border-radius:4px}')
        with QSignalBlocker(self.sizebox):self.sizebox.setValue(cf.property(POINTS) or ed.base_pt)
    def apply(self,index):
        ed=self.w.inline
        if not ed:return
        name=self.choice.itemText(index) if index else ''
        if name:
            try:local_font(catalog()[name])
            except Exception:
                self.w.hint.setText(ui_text('此字体不支持嵌入，请换用其他字体。'));self.sync();return
        old=ed.textCursor()
        c=QTextCursor(old)
        if not c.hasSelection():c.select(QTextCursor.Document)
        start,end=c.selectionStart(),c.selectionEnd()
        c.beginEditBlock()
        try:
            for lo,hi,cf in fragments(ed.document(),start,end):
                orig=cf.property(ORIGINAL) or ed.par.primary.name
                from inline_ui import face
                f=cf.font()
                f.setFamily(qface(name) if name else face(orig))
                f.setBold(bool(cf.property(HEAVY)) if cf.hasProperty(HEAVY) else 'bold' in (name or orig).lower() or '粗体' in name)
                f.setItalic('italic' in (name or orig).lower())
                cf.setFont(f);cf.setProperty(OVERRIDE,name)
                c.setPosition(lo);c.setPosition(hi,QTextCursor.KeepAnchor);c.setCharFormat(cf)
        finally:c.endEditBlock()
        ed.setTextCursor(old);ed.setFocus()
        ed.validate();self.sync()
def fragments(doc,start,end):
    result=[];block=doc.findBlock(start)
    while block.isValid() and block.position()<end:
        it=block.begin()
        while not it.atEnd():
            frag=it.fragment();a=frag.position()
            lo=max(a,start);hi=min(end,a+frag.length())
            if hi>lo:result.append((lo,hi,frag.charFormat()))
            it+=1
        block=block.next()
    return result

