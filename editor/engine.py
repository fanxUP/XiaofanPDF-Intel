from languages import ui_text
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
import os

def font(sample=False):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from languages import code
    key='SampleUI_'+code if sample else 'CN'
    if key not in pdfmetrics.getRegisteredFontNames():

        from mac_support import font as native
        pdfmetrics.registerFont(TTFont(key,str(native('msyh.ttc'))))
    return key

def image_data(path):
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im.thumbnail((5000,5000))
        img=ImageOps.exif_transpose(im).convert('RGBA')
        buf=BytesIO()
        img.save(buf,'PNG')
        return buf.getvalue(),img.width,img.height

def make_pdf(w,h,paint):
    from reportlab.pdfgen.canvas import Canvas
    buf=BytesIO()
    c=Canvas(buf,pagesize=(w,h))
    paint(c)
    c.save()
    return buf.getvalue()

def sample_pdf(width,height,paint):
    from languages import code
    if code!='ar':return make_pdf(width,height,paint)
    # ReportLab draws in glyph order. Use pre-shaped labels only for built-in examples.
    import json
    from pathlib import Path
    labels=json.loads((Path(__file__).parent/'locales/ar_sample.json').read_text('utf8'))
    def render(c):
        draw=c.drawString
        c.drawString=lambda x,y,text:draw(x,y,labels.get(text,text))
        paint(c)
    return make_pdf(width,height,render)

def demo():
    from languages import code
    def paint(c):
        for i,(title,lines) in enumerate([
            (ui_text('从这份文件开始试试'), [ui_text('单击这句话，就可以直接在页面上输入。'),ui_text('选中文字后可换字体，输入时自动跨页排版。'),ui_text('按 Ctrl + P 预览、选择页码或合并打印。')]),
            (ui_text('整理你的页面'), [ui_text('拖动左侧缩略图，调整页面顺序。'),ui_text('点击「追加」合并其他 PDF 或图片。'),ui_text('在「导出」中提取页面、拆分文件或导出图片。')])]):
            if code=='ar' and i==0:lines.insert(0,'Xiaofan PDF   /   2026')
            c.setFillColorRGB(.33,.29,.87)
            c.roundRect(49,722,44,44,12,fill=1,stroke=0)
            c.setFont('Helvetica-Bold',16); c.setFillColorRGB(1,1,1); c.drawString(62,738,'0'+str(i+1))
            c.setFillColorRGB(.15,.16,.28); c.setFont(font(True),28); c.drawString(49,657,title)
            c.setFont(font(True),14)
            for j,line in enumerate(lines):
                c.setFont(font(True),min(14,14*497/max(c.stringWidth(line,font(True),14),1)))
                c.drawString(49,597-j*37,line)
            c.setFillColorRGB(.96,.96,1); c.roundRect(49,163,497,301,14,fill=1,stroke=0)
            c.setFillColorRGB(.39,.37,.72); c.setFont(font(True),12)
            c.drawString(68,431,ui_text('自由练习区')); c.drawString(49,61,ui_text('小范 PDF 编辑器     /     示例文档'))
            c.showPage()
    return sample_pdf(595,842,paint)

class Source:
    def __init__(self,path=None,data=None):
        from reportlab.lib.utils import ImageReader
        from pypdf import PdfReader
        import pypdfium2 as pdf
        self.path=Path(path).resolve() if path else None
        if data is None:
            if self.path.suffix.lower()=='.pdf': data=self.path.read_bytes()
            else:
                b,w,h=image_data(path)
                scale=min(595/w,842/h)
                data=make_pdf(w*scale,h*scale,lambda c:c.drawImage(ImageReader(BytesIO(b)),0,0,w*scale,h*scale,mask='auto'))
        from hashlib import sha256
        self.content_hash=sha256(data).hexdigest()
        self.data=data
        self.reader=PdfReader(BytesIO(data))
        if self.reader.is_encrypted: raise ValueError(ui_text('暂不支持加密 PDF，请先使用已解密的副本。'))
        if self.reader.trailer['/Root'].get('/AcroForm') and self.reader.get_fields():
            raise ValueError(ui_text('暂不支持交互表单或数字签名文件，请先使用普通 PDF 副本。'))
        self.doc=pdf.PdfDocument(data)
        if not len(self.doc) or len(self.doc)!=len(self.reader.pages): raise ValueError(ui_text('文件页数异常。'))
    def pages(self):
        return [Page(self,i) for i in range(len(self.doc))]

@dataclass(frozen=True)
class Mark:
    kind:str
    value:object
    x:float
    y:float
    w:float
    h:float
    size:int=16
    color:str='#20243b'
    angle:int=0
    def box(self):
        if self.angle%90==0:
            return (self.h,self.w) if self.angle%180 else (self.w,self.h)
        import math
        a=math.radians(self.angle)
        c=abs(math.cos(a));s=abs(math.sin(a))
        return (self.w*c+self.h*s,self.w*s+self.h*c)

@dataclass(frozen=True)
class Page:
    src:Source
    index:int
    rot:int=0
    marks:tuple=()
    stamp:object=None
    folio:object=None
    objects:tuple=()
    def size(self):
        w,h=self.src.doc.get_page_size(self.index)
        return (h,w) if self.rot%180 else (w,h)
    def turn(self):
        h=self.size()[1]
        return replace(self,rot=(self.rot+90)%360,marks=tuple(replace(m,x=h-m.y-m.box()[1],y=m.x,angle=(m.angle+90)%360) for m in self.marks),objects=())

def overlay(c,marks,h):
    from reportlab.lib.utils import ImageReader
    for m in marks:
        c.saveState()
        w1,h1=m.box()
        c.translate(m.x+w1/2,h-m.y-h1/2)
        c.rotate(-m.angle)
        c.translate(-m.w/2,-m.h/2)
        if m.kind=='text':
            c.setFont(font(),m.size); c.setFillColor(m.color)
            for i,line in enumerate(m.value.split('\n')):
                c.drawString(0,m.h-m.size*(1+i*1.3),line)
        elif m.kind in ('pen','picture'):c.drawImage(ImageReader(BytesIO(m.value)),0,0,m.w,m.h,mask='auto')
        else:
            from review import draw
            draw(c,m)
        c.restoreState()

def export(pages):
    from pypdf import PdfWriter
    from pypdf import PdfReader
    from pypdf import Transformation
    writer=PdfWriter()
    for item in pages:
        p=writer.add_page(item.src.reader.pages[item.index])
        if item.rot: p.rotate(item.rot)
        if item.objects and not item.rot:
            from image_objects import apply_objects
            apply_objects(p,item.objects,item.size()[1])
        if item.marks or item.stamp or item.folio:
            # A copied page may share a Contents reference with another page.
            # Give merge_transformed_page its own dictionary slot before editing.
            from pypdf.generic import NameObject
            stream=p.get_contents()
            if stream is not None:p[NameObject('/Contents')]=stream
            w,h=item.size()
            def draw(c):
                overlay(c,item.marks,h)
                if item.stamp:item.stamp.draw(c,w,h)
                if item.folio:item.folio.draw(c,w,h)
                c.showPage()
            layer=PdfReader(BytesIO(make_pdf(w,h,draw))).pages[0]
            x,y,r,t=map(float,p.cropbox)
            tr={0:(1,0,0,1,x,y),90:(0,1,-1,0,r,y),180:(-1,0,0,-1,r,t),270:(0,-1,1,0,x,t)}[p.rotation%360]
            p.merge_transformed_page(layer,Transformation(tr))
    out=BytesIO()
    writer.write(out)
    return out.getvalue()

def render(page,scale):
    import pypdfium2 as pdf
    layered=bool(page.marks or page.stamp or page.folio or page.objects)
    doc=pdf.PdfDocument(export([page])) if layered else page.src.doc
    p=doc[0 if layered else page.index]
    try:
        w,h=page.size()
        scale=min(scale,6000/max(w,h), (18000000/(w*h))**.5)
        return p.render(scale=scale,rotation=0 if layered else page.rot).to_pil().convert('RGB')
    finally:
        p.close()
        if layered: doc.close()

def save(path,data):
    with NamedTemporaryFile(dir=Path(path).parent,delete=False) as tmp:
        name=tmp.name
        try: tmp.write(data)
        except Exception:
            tmp.close(); os.unlink(name); raise
    try: os.replace(name,path)
    finally: Path(name).unlink(missing_ok=True)

def ranges(s,n):
    result=[]
    for part in s.replace('，',',').split(','):
        a,sep,b=part.strip().partition('-')
        if not a.strip().isdigit() or (sep and not b.strip().isdigit()): raise ValueError(ui_text('请输入页码，例如 1,3-5'))
        x,y=int(a),int(b) if sep else int(a)
        if not 1<=x<=y<=n: raise ValueError(ui_text('页码超出范围或顺序有误。'))
        result.extend(range(x-1,y))
    return list(dict.fromkeys(result))


# Preserve the historical module exports for external callers.
def __getattr__(name):
    if name=='PdfWriter':
        from pypdf import PdfWriter
        return PdfWriter
    if name=='PdfReader':
        from pypdf import PdfReader
        return PdfReader
    if name=='Transformation':
        from pypdf import Transformation
        return Transformation
    if name=='pdf':
        import pypdfium2 as pdf
        return pdf
    if name=='Canvas':
        from reportlab.pdfgen.canvas import Canvas
        return Canvas
    if name=='pdfmetrics':
        from reportlab.pdfbase import pdfmetrics
        return pdfmetrics
    if name=='TTFont':
        from reportlab.pdfbase.ttfonts import TTFont
        return TTFont
    if name=='ImageReader':
        from reportlab.lib.utils import ImageReader
        return ImageReader
    raise AttributeError(name)
