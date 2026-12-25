"""Map compact PDF font names to installed Windows families and measure Latin advances."""
import os,re,mac_support
from pathlib import Path
from functools import lru_cache
from PIL import ImageFont
def key(name):return re.sub(r'[\s,_-]','',name.lower())

@lru_cache(maxsize=1)
def registry():
    return {key(name):(name,path) for name,path in mac_support.fonts().items()}

def family(name,flags,text):
    n=key(name)
    n=re.sub(r'(bold|italic|regular|oblique|mt)+$','',n)
    fonts=registry()
    if n in fonts:return fonts[n][0]
    if n.startswith('opensans'):return 'Helvetica Neue'
    if flags&8:return 'Consolas'
    if any('\u3400'<=c<='\u9fff' for c in text):return '宋体' if flags&4 else '微软雅黑'
    return 'Times New Roman' if flags&4 else 'Arial'

@lru_cache(maxsize=80)
def metrics(name,bold,italic):
    lookup=registry();n=key(name)
    item=lookup.get(n+('bold' if bold else '')+('italic' if italic else '')) or lookup.get(n)
    if item:
        try:return ImageFont.truetype(item[1],200)
        except Exception:return None

def tracking(s,name,size,bold,italic,ratio):
    text=s['text']
    if len(text)<3:return 0
    if not text.isascii():
        if all(ord(c)>0x2E7F for c in text):
            difference=(s['bbox'][2]-s['bbox'][0])*ratio/len(text)-size
            if abs(difference)<=size*.28:return round(difference,2)
        return 0
    if name in ('宋体','新宋体') and text.isdigit():
        return round((s['bbox'][2]-s['bbox'][0])*ratio/len(text)-size*.5,2)
    ft=metrics(name,bold,italic)
    if not ft:return 0
    desired=(s['bbox'][2]-s['bbox'][0])*ratio
    actual=ft.getlength(text)*size/200
    delta=(desired-actual)/len(text)
    return round(delta,2) if abs(delta)<size*.22 else 0

