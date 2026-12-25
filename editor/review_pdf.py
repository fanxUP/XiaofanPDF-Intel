"""Portable stamp appearances for Save As. Printing uses the normal flattened overlay."""
from dataclasses import replace
from io import BytesIO
import base64,binascii,json,math,re
from engine import Source,Mark,make_pdf,overlay,export
from review import TOOLS
from languages import ui_text

# These are picture marks that were also inserted by the editor. Keep them as
# editable annotations on Save As so a reopened file can still select and move
# them, like the text and review marks above. Other inserted marks (for
# example added text) are still flattened into the page as before.
PERSIST = frozenset(('picture','pen'))

def stored_value(mark):
    return base64.b64encode(mark.value).decode('ascii') if mark.kind in PERSIST else mark.value

def N(value):
    from pypdf.generic import NameObject
    from pypdf.generic import NameObject
    return NameObject(value)
def array(vals):
    from pypdf.generic import ArrayObject
    from pypdf.generic import FloatObject
    return ArrayObject(FloatObject(v) for v in vals)

def save_reviews(pages):
    from pypdf import PdfWriter
    from pypdf import PdfReader
    from pypdf.generic import DecodedStreamObject
    from pypdf.generic import DictionaryObject
    from pypdf.generic import NumberObject
    from pypdf.generic import TextStringObject
    from pypdf.generic import ArrayObject
    if not any(m.kind in TOOLS or m.kind in PERSIST for pg in pages for m in pg.marks):return export(pages)
    raw=export([replace(pg,marks=tuple(m for m in pg.marks if m.kind not in TOOLS and m.kind not in PERSIST)) for pg in pages])
    writer=PdfWriter(clone_from=BytesIO(raw))
    # Each appearance has its own resources. Keep the originating readers alive
    # until all font and alpha resources have been cloned.
    readers=[]
    for pg,p in zip(pages,writer.pages):
        x,y,r,t=map(float,p.cropbox)
        rot=p.rotation%360
        a,b,c,d,l,h={0:(1,0,0,1,x,y),90:(0,1,-1,0,r,y),180:(-1,0,0,-1,r,t),270:(0,-1,1,0,x,t)}[rot]
        for m in pg.marks:
            if m.kind not in TOOLS and m.kind not in PERSIST:continue
            w,ht=m.box()
            def paint(canvas):
                overlay(canvas,[replace(m,x=0,y=0)],ht);canvas.showPage()
            doc=PdfReader(BytesIO(make_pdf(w,ht,paint)));readers.append(doc)
            layer=doc.pages[0]
            form=DecodedStreamObject();form.set_data(layer.get_contents().get_data())
            form.update({N('/Type'):N('/XObject'),N('/Subtype'):N('/Form'),N('/BBox'):array([0,0,w,ht]),
                N('/Matrix'):array([a,b,c,d,0,0]),N('/Resources'):layer['/Resources'].clone(writer)})
            u=m.x;v=pg.size()[1]-m.y-ht
            left=a*u+c*v+l;bottom=b*u+d*v+h
            right=left+a*w+c*ht;top=bottom+b*w+d*ht
            bounds=[min(left,right),min(bottom,top),max(left,right),max(bottom,top)]
            values=[rot,bounds,m.kind,stored_value(m),m.x,m.y,m.w,m.h,m.size,m.color,m.angle]
            caption=m.value if m.kind=='note' else TOOLS[m.kind] if m.kind in TOOLS else ui_text('签名') if m.kind=='pen' else ui_text('图片')
            stamp=DictionaryObject({N('/Type'):N('/Annot'),N('/Subtype'):N('/Stamp'),N('/F'):NumberObject(4),
                N('/Rect'):array(bounds),N('/AP'):DictionaryObject({N('/N'):writer._add_object(form)}),
                N('/Contents'):TextStringObject(caption),
                N('/XFReview'):TextStringObject(json.dumps(values,separators=(',',':')))})
            if '/Annots' not in p:p[N('/Annots')]=ArrayObject()
            p['/Annots'].get_object().append(writer._add_object(stamp))
    buf=BytesIO();writer.write(buf);return buf.getvalue()

def read_mark(annot,page):
    try:
        s=annot.get('/XFReview')
        if annot.get('/Subtype')!='/Stamp' or not isinstance(s,str) or len(s)>30000000:return
        rot,bounds,k,val,x,y,w,h,size,color,angle=json.loads(s)
        if rot!=page.rotation%360 or len(bounds)!=4 or len(annot['/Rect'])!=4:return
        if any(not abs(a-float(b))<.02 for a,b in zip(bounds,annot['/Rect'])):return
        if (k not in TOOLS and k not in PERSIST) or type(size)!=int or not 1<=size<=150 or not isinstance(angle,(int,float)) or not 0<=angle<360:return
        if not re.fullmatch('#[0-9a-fA-F]{6}',color):return
        if not all(math.isfinite(v) and abs(v)<100000 for v in (x,y,w,h)) or min(w,h)<=0:return
        if k in PERSIST:
            if not isinstance(val,str) or not val or len(val)>20000000:return
            val=base64.b64decode(val,validate=True)
            if not val:return
        elif k=='note':
            if not isinstance(val,str) or val!=annot.get('/Contents') or len(val)>30000:return
        elif k!='highlight':
            if not isinstance(val,list) or not 2<=len(val)<=60000:return
            if any(not (0<=u<=w+.1 and 0<=v<=h+.1) for u,v in val):return
            val=tuple(map(tuple,val))
        else:val=()
        return Mark(k,val,x,y,w,h,size,color,angle)
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,binascii.Error):return

def restore_reviews(src):
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject
    restored={}
    for i,p in enumerate(src.reader.pages):
        if not p.get('/Annots'):continue
        for j,ref in enumerate(p['/Annots'].get_object() or []):
            ob=ref.get_object()
            if not isinstance(ob,dict):continue
            m=read_mark(ob,p)
            if m:restored.setdefault(i,{})[j]=m
    if not restored:return src.pages()
    writer=PdfWriter()
    for i,page in enumerate(src.reader.pages):
        pg=writer.add_page(page)
        if i in restored:
            pg[N('/Annots')]=ArrayObject(a for j,a in enumerate(pg['/Annots'].get_object()) if j not in restored[i])
    buf=BytesIO();writer.write(buf)
    clean=Source(src.path,buf.getvalue())
    return [replace(pg,marks=tuple(restored.get(i,{}).values())) for i,pg in enumerate(clean.pages())]
