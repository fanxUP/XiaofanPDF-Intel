from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *
from PySide6.QtSvg import QSvgRenderer

paths={
'mail':'M2 4H22V20H2Z M2 5L12 13L22 5',
'heart':'M12 21 3.7 12.6C-1.8 6.9 5.9-.5 12 5.8 18.1-.5 25.8 6.9 20.3 12.6Z',
'external':'M14 3h7v7M21 3 10 14M10 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-5',
'pin':'M14 3l7 7-3 1-4 4-1 5-9-9 5-1 4-4zM9 15l-6 6',
'help':'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4 2.83Q12 12.3 12 14 M12 17v.1',
'history':'M3 10a9 9 0 1 1 1 7 M3 4v6h6 M12 7v5l4 2',
'ai':'M10 3L12.6 10 20 13 12.6 15.5 10 22 7.4 15.5 1 13 7.4 10Z M19 2v6 M16 5h6',
'find':'M16 16l5 5 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0',
'review':'M4 4h16v13H9l-5 4z M8 9h8 M8 13h5',
'office':'M3 7h17l-4-4 M21 17H4l4 4 M3 11v2 M21 11v2',
'grid':'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
'crop':'M6 3v15h15M3 6h15v15',
'stamp':'M4 21h16M3 17v-2q0-3 6-3l1-2a4 4 0 1 1 4 0l1 2q6 0 6 3v2z',
'lock':'M4 10h16v11H4zM7 10V7a5 5 0 0 1 10 0v3M12 14v3',
'unlock':'M4 10h16v11H4zM7 10V7a5 5 0 0 1 10 0M12 14v3',
'number':'M10 3L6 21M18 3l-4 18M4 9h17M3 15h17',
'camera':'M3 7h4l2-3h6l2 3h4v13H3zM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
'zip':'M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M8 8l8 8M16 8l-8 8',
'printer':'M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6zM16 11.5h1',
'folder':'M3 17V5h7l2 3h9v3M3 19l3-8h16l-3 8z',
'plus':'M5 12h14M12 5v14',
'save':'M4 4h13l3 3v13H4zM8 4v6h8V4M8 20v-6h8v6',
'export':'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
'text':'M4 7V4h16v3M12 4v16m-4 0h8',
'picture':'M3 4h18v16H3zM3 16l5-5 4 4 3-3 6 6M16 8h.1',
'pen':'M3 18l1-5L16 1l4 4L8 17zM13 4l4 4M3 21h18',
'undo':'M9 5l-6 6 6 6M3 11h11q7 0 7 8',
'redo':'M15 5l6 6-6 6M21 11H10q-7 0-7 8',
'rotate':'M20 10a8 8 0 1 0-1.3 6M20 4v6h-6',
'trash':'M3 6h18M6 6l1 15h10l1-15M9 6V3h6v3M10 10v7M14 10v7',
'safe':'M12 3l8 3v6q0 5-8 9-8-4-8-9V6zM9 12l2 2 4-4',
'merge':'M4 3h11v4M4 3v14h4M9 8h11v13H9zM12 14h5m-2.5-2.5v5',
'split':'M4 5h6v14H4zM14 5h6v14h-6',
'home':'M3 11l9-8 9 8M5 9v12h5v-7h4v7h5V9',
'fit':'M4 6v12M20 6v12M7 12h10m-3-3 3 3-3 3M10 9l-3 3 3 3',
'minus':'M5 12h14',
'left':'M15 5l-7 7 7 7',
'right':'M9 5l7 7-7 7',
'cursor':'M5 3l15 9-7 1-4 7z',
'copy':'M8 8h12v13H8zM4 16V4h11',
'play':'M6 4l13 8-13 8z',
'blank':'M5 3h10l4 4v14H5zM12 10v7M8.5 13.5h7'
}
logo="""<defs>
<linearGradient id="violet" x1="0.23" y1="0" x2="0.79" y2="1">
<stop offset="0" stop-color="#8940ff"/><stop offset=".48" stop-color="#5720c2"/><stop offset="1" stop-color="#2d0986"/></linearGradient>
<linearGradient id="ribbon" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#ffffff"/><stop offset=".24" stop-color="#f2ecff"/><stop offset=".48" stop-color="#9677cb"/><stop offset=".76" stop-color="#f7f3ff"/><stop offset="1" stop-color="#ffffff"/></linearGradient>
<linearGradient id="pencil" x1="0" y1="0" x2=".6" y2="1">
<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#f5f1ff"/></linearGradient>
</defs><rect width="48" height="48" rx="11" fill="url(#violet)"/>
<path fill="url(#ribbon)" d="M6.7 8.6H17.5Q18.6 8.6 19.3 9.4L37.6 32.8L31.5 37.9Z"/>
<path fill="#26076c" opacity=".18" d="M6 40.6L30.7 12L36.5 17.2L18.2 39Q17 40.6 15 40.6Z"/>
<path fill="url(#pencil)" d="M6.2 39.2L30.9 10.8L36.9 16L18.4 37.7Q17 39.2 15.2 39.2ZM31.8 9.9L33.2 8.2Q35 6.1 37.2 7.9L39 9.5Q41.2 11.5 39.1 13.9L37.7 15.2ZM32.4 38.6L38.3 33.7L40 41Z"/>"""
art="""<g transform="rotate(12 154 95)"><rect x="111" y="23" width="114" height="145" rx="14" fill="#b897ff"/></g>
<g transform="rotate(-12 148 96)"><rect x="91" y="22" width="114" height="145" rx="14" fill="#e2d3ff"/></g>
<rect x="98" y="22" width="114" height="146" rx="14" fill="white"/>
<path d="M122 131H188M122 143H164" stroke="#d6c3ff" stroke-width="5" stroke-linecap="round"/>
<g transform="translate(119 41) scale(1.5)">"""+logo+"""</g>
<path fill="#d7baff" d="M54 77l4 12 12 4-12 4-4 12-4-12-12-4 12-4zM248 22l3 9 9 3-9 3-3 9-3-9-9-3 9-3z"/>"""

from functools import lru_cache
def svg(body,w,h=0,v=24):
    return QPixmap(_cached_svg(body,w,h,v))

@lru_cache(maxsize=192)
def _cached_svg(body,w,h,v):
    h=h or w
    pm=QPixmap(w*2,h*2); pm.fill(Qt.transparent)
    p=QPainter(pm)
    QSvgRenderer(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v} {v*h/w}">{body}</svg>'.encode()).render(p)
    p.end();pm.setDevicePixelRatio(2)
    return pm

def icon(key,color='#48516a',size=18):
    return QIcon(svg(f'<path d="{paths[key]}" stroke="{color}" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',size))

def button(name,txt,fn,kind='',tip=''):
    b=QPushButton(txt)
    b.setObjectName(kind)
    if name: b.setIcon(icon(name,'white' if kind=='primary' else '#6826cd' if kind=='accent' else '#49536d'))
    b.setIconSize(QSize(18,18))
    if not txt: b.setFixedSize(34,34)
    if tip:b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda:fn())
    return b

def label(text,size=14,color='#25304b',bold=False):
    l=QLabel(text);l.setTextFormat(Qt.PlainText)
    l.setStyleSheet(f'background: transparent;color:{color};font-size:{size}px;font-weight:{600 if bold else 400}')
    return l

def box(parent=None,vert=False,margin=0,gap=6):
    b=(QVBoxLayout if vert else QHBoxLayout)(parent)
    b.setContentsMargins(*((margin,)*4 if isinstance(margin,int) else margin)); b.setSpacing(gap)
    return b
def bar(lyt,style='',vert=False,margin=0,gap=6):
    w=QFrame();w.setStyleSheet('QFrame#section{'+style+'}');w.setObjectName('section');lyt.addWidget(w)
    return box(w,vert,margin,gap)

style="""
*{font-family:'PingFang SC';font-size:14px;color:#302643}
QMainWindow,QDialog{background:#f8f7fc}
QPushButton{background:transparent;border:none;padding:8px 10px;border-radius:7px;font-weight:500}
QPushButton:hover,QPushButton:checked{background:#eee6ff;color:#5420af}
QPushButton:disabled{color:#afb4c5}
QPushButton#primary{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #813bf4,stop:1 #4b12b3);color:white;font-weight:600;padding:9px 17px}
QPushButton#primary:hover{background:#4610aa}
QPushButton#accent{color:#6124c5}
QPushButton#outline{background:white;border:1px solid #e0e2ee}
QPushButton#outline:hover{border-color:#8c81fa}
QScrollArea{border:none;background:#ebe9f2}
QListWidget{border:none;background:white;outline:0}
QListWidget::item{border:2px solid transparent;border-radius:8px;padding:6px;margin:3px 10px;color:#717991}
QListWidget::item:selected{border-color:#7734de;background:#f2ebff;color:#5614ba}
QListWidget::item:hover{background:#f4f4ff}
QTextEdit,QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox{background:white;border:1px solid #dfe1ed;border-radius:6px;padding:6px}
QMenu{background:white;border:1px solid #e2e3ee;padding:5px}
QMenu::item{padding:8px 24px;border-radius:4px}
QMenu::item:selected{background:#f2eaff}
QScrollBar:vertical{width:11px;background:transparent}
QScrollBar::handle:vertical{background:#c6bed8;border-radius:4px;min-height:28px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
"""

style+='''
QLineEdit:focus,QTextEdit:focus,QDoubleSpinBox:focus,QComboBox:focus{border:1px solid #8645ee;selection-background-color:#6321c7}
QPushButton#primary:disabled{background:#ded4ef;color:#766391}
QPushButton#heroOpen{background:white;color:#441496;font-weight:600;border-radius:10px}
QPushButton#heroOpen:hover{background:#f0e7ff}
QPushButton#heroDemo{background:rgba(255,255,255,24);border:1px solid rgba(255,255,255,105);color:white;border-radius:10px}
QPushButton#heroDemo:hover{background:rgba(255,255,255,50)}
'''
