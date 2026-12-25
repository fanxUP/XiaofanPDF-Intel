from languages import ui_text
"""Offline tools. PDF passwords are used in memory only."""
from engine import *
from reportlab.lib.pagesizes import A3,A4,A5,letter
from hashlib import sha256
import math

class PasswordNeeded(Exception):pass
class Cancelled(Exception):pass

class Restricted(Exception):
    def __init__(self,data,secret,rights,signature_view=False):
        self.signature_view=signature_view
        super().__init__('PDF permissions')
        self.data,self.secret,self.rights=data,secret,rights

def _signature_view(reader):
    # Detect signature metadata, not the validity or trust of a signature.
    root=reader.trailer['/Root']
    if root.get('/Perms') and root['/Perms'].get('/DocMDP'):return True
    if not root.get('/AcroForm'):return False
    form=root['/AcroForm']
    if int(form.get('/SigFlags') or 0)&1:return True
    return any(f.get('/FT')=='/Sig' for f in (reader.get_fields() or {}).values())

def read_source(path,secret=None,snapshot=None):
    from pypdf import PdfReader
    from pypdf import PdfWriter
    path=Path(path)
    if path.suffix.lower()!='.pdf':return Source(path)
    data=path.read_bytes() if snapshot is None else snapshot
    raw_size=len(data)
    reader=PdfReader(BytesIO(data))
    raw_hash=sha256(data).hexdigest() if reader.is_encrypted else None
    if reader.is_encrypted:
        from pypdf.constants import UserAccessPermissions
        from pypdf import PasswordType
        # Use the library's normal document authentication, then enforce permissions
        # before any page extraction, editor initialization or conversion.
        auth=reader.decrypt(secret or '')
        if auth==PasswordType.NOT_DECRYPTED:raise PasswordNeeded()
        rights=int(reader.user_access_permissions or 0)
        full=int(UserAccessPermissions.PRINT | UserAccessPermissions.MODIFY |
                 UserAccessPermissions.EXTRACT | UserAccessPermissions.ADD_OR_MODIFY |
                 UserAccessPermissions.FILL_FORM_FIELDS | UserAccessPermissions.ASSEMBLE_DOC |
                 UserAccessPermissions.PRINT_TO_REPRESENTATION)
        if _signature_view(reader):
            raise Restricted(data,secret,rights,signature_view=True)
        if auth!=PasswordType.OWNER_PASSWORD and (rights & full)!=full:
            raise Restricted(data,secret,rights)
        if reader.trailer['/Root'].get('/AcroForm') and reader.get_fields():raise ValueError(ui_text('暂不支持交互表单或数字签名。'))
        w=PdfWriter()
        for pg in reader.pages:w.add_page(pg)
        buf=BytesIO();w.write(buf);data=buf.getvalue()
    elif _signature_view(reader):
        raise Restricted(data,None,-1,signature_view=True)
    src=Source(path,data)
    src.file_identity=(raw_hash or src.content_hash,raw_size)
    return src

class PdfProtection:
    def __init__(self,opening,owner,printing,copying):
        self.opening,self.owner=opening,owner
        self.printing,self.copying=printing,copying
        if not owner.strip() or opening==owner or (opening and not opening.strip()):
            raise ValueError(ui_text('请确认两次密码一致，且不超过 127 字节。'))
        if max(len(v.encode('utf8')) for v in (opening,owner))>127:
            raise ValueError(ui_text('密码过长，请使用不超过 127 个 UTF-8 字节的密码。'))

def protect(data,secret):
    from pypdf import PdfWriter,PdfReader,PasswordType
    from pypdf.constants import UserAccessPermissions as U
    if not secret:return data
    options=secret if isinstance(secret,PdfProtection) else None
    opening=options.opening if options else secret
    if len(opening.encode('utf-8'))>127:raise ValueError(ui_text('密码过长，请使用不超过 127 个 UTF-8 字节的密码。'))
    writer=PdfWriter(clone_from=BytesIO(data))
    if options:
        rights=U(-1) & ~(U.PRINT|U.PRINT_TO_REPRESENTATION|U.MODIFY|U.EXTRACT|U.ADD_OR_MODIFY|U.FILL_FORM_FIELDS|U.ASSEMBLE_DOC|U.R1|U.R2)
        if options.printing:rights|=U.PRINT|U.PRINT_TO_REPRESENTATION
        if options.copying:rights|=U.EXTRACT
        writer.encrypt(opening,owner_password=options.owner,permissions_flag=rights,algorithm='AES-256')
    else:writer.encrypt(opening,algorithm='AES-256')
    resultbuf=BytesIO()
    writer.write(resultbuf)
    result=resultbuf.getvalue()
    reader=PdfReader(BytesIO(result))
    error=ui_text('密码校验失败，未写入文件。')
    if not reader.is_encrypted or not reader.decrypt(opening) or len(reader.pages)!=len(writer.pages):
        raise ValueError(error)
    if options:
        if (reader.user_access_permissions!=rights or
            reader.decrypt(options.owner)!=PasswordType.OWNER_PASSWORD):
            raise ValueError(error)
    return result

def outdir(root,name):
    path=Path(root)/name
    for i in range(10000):
        d=path if not i else path.with_name(f'{name}_{i}')
        try:d.mkdir();return d
        except FileExistsError:continue
    raise ValueError(ui_text('请更换保存位置。'))

@dataclass(frozen=True)
class Watermark:
    text:str=''
    image:bytes=b''
    scale:int=38
    angle:int=30
    alpha:int=22
    pos:int=4
    color:str='#535e76'
    face:str='simhei.ttf'
    center:tuple|None=None
    def bounds(self,w,h):
        from reportlab.pdfgen.canvas import Canvas
        return self.draw(Canvas(BytesIO(),pagesize=(w,h)),w,h,measure=True)
    def draw(self,c,w,h,measure=False):
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfbase import pdfmetrics
        from original import local_font
        c.saveState()
        dim=w*self.scale/100
        if self.image:
            img=ImageReader(BytesIO(self.image));iw,ih=img.getSize()
            ratio=min(dim/iw,h*.8/ih);dx,dy=iw*ratio,ih*ratio
        else:
            if not self.text.strip():raise ValueError(ui_text('请输入水印文字。'))
            name=local_font(self.face).fontName
            fs=min(dim/pdfmetrics.stringWidth(self.text,name,1),h*.22)
            if fs<2:raise ValueError(ui_text('水印文字过长。'))
            c.setFont(name,fs);c.setFillColor(self.color)
            dx,dy=pdfmetrics.stringWidth(self.text,name,fs),fs
        c.addLiteral('/Artifact <</Type /Pagination /Subtype /Watermark>> BDC')
        c.setFillAlpha(self.alpha/100)
        a=math.radians(self.angle)
        bx=abs(dx*math.cos(a))+abs(dy*math.sin(a))
        by=abs(dx*math.sin(a))+abs(dy*math.cos(a))
        shrink=min(1,w*.94/bx,h*.94/by)
        bx*=shrink;by*=shrink
        def single(x,y):
            c.saveState();c.translate(x,y);c.rotate(self.angle);c.scale(shrink,shrink)
            if self.image:c.drawImage(img,-dx/2,-dy/2,dx,dy,mask='auto')
            else:c.drawCentredString(0,-dy*.32,self.text)
            c.restoreState()
        if self.pos==9:
            nx=max(1,min(12,int(w/(bx+w*.035))));ny=max(1,min(18,int(h/(by+h*.04))))
            for j in range(ny):
                for i in range(nx):single((i+.5)*w/nx,(j+.5)*h/ny)
        else:
            x=[bx/2+.03*w,w/2,.97*w-bx/2][self.pos%3]
            y=[.97*h-by/2,h/2,by/2+.03*h][self.pos//3]
            if self.center is not None:
                x=max(bx/2,min(w-bx/2,self.center[0]*w))
                y=max(by/2,min(h-by/2,(1-self.center[1])*h))
            if not measure:single(x,y)
        c.addLiteral('EMC')
        c.restoreState()
        if self.pos!=9:return x/w,1-y/h,bx/(2*w),by/(2*h)

@dataclass(frozen=True)
class Folio:
    first:int=1
    template:str='{n} / {total}'
    size:int=11
    face:str='simhei.ttf'
    pos:int=4
    text:str=''
    def draw(self,c,w,h):
        from reportlab.pdfbase import pdfmetrics
        from original import local_font
        face=local_font(self.face).fontName
        c.saveState();c.setFillColor('#28324b');c.setFont(face,self.size)
        width=pdfmetrics.stringWidth(self.text,face,self.size)
        if width+30>w or h<self.size+26:raise ValueError(ui_text('页面尺寸过小，请缩小页码字号。'))
        c.drawString([15,(w-width)/2,w-width-15][self.pos%3],h-15-self.size if self.pos<3 else 15,self.text)
        c.restoreState()

def renumber(pages):
    n=sum(p.folio is not None for p in pages)
    result=[];i=0
    for p in pages:
        f=p.folio
        if f:
            text=f.template.format(n=i+f.first,total=n+f.first-1);i+=1
            if text!=f.text:p=replace(p,folio=replace(f,text=text))
        result.append(p)
    return result

def turn(p,angle):
    for _ in range((angle%360)//90):p=p.turn()
    return p

def trim_box(page):
    im=render(page,min(2,1400/max(page.size())))
    mask=im.convert('L').point(lambda i:255 if i<240 else 0)
    bounds=mask.getbbox()
    if not bounds:return (0,0,1,1)
    l,t,r,b=bounds
    return max(0,l/im.width-.012),max(0,t/im.height-.012),min(1,r/im.width+.012),min(1,b/im.height+.012)

def crop(page,box):
    from pypdf import PdfWriter
    from pypdf.generic import RectangleObject
    l,t,r,b=box
    w,h=page.size()
    if not (0<=l<r<=1 and 0<=t<b<=1) or min((r-l)*w,(b-t)*h)<4:raise ValueError(ui_text('裁剪区域太小，请重新框选。'))
    writer=PdfWriter()
    pg=writer.add_page(page.src.reader.pages[page.index])
    if page.rot:pg.rotate(page.rot)
    a,d,x,y=map(float,pg.cropbox)
    for _ in range((pg.rotation%360)//90):l,t,r,b=t,1-r,b,1-l
    pg.cropbox=RectangleObject((a+l*(x-a),y-b*(y-d),a+r*(x-a),y-t*(y-d)))
    buf=BytesIO();writer.write(buf)
    left,top=box[:2]
    marks=tuple(replace(m,x=m.x-left*w,y=m.y-top*h) for m in page.marks)
    return replace(page,src=Source(data=buf.getvalue()),index=0,rot=0,marks=marks,objects=())

def photos(paths,paper,mode,margin,fit=0):
    from reportlab.lib.utils import ImageReader
    for path in paths:
        data,w,h=image_data(path)
        a,b=[A4,A3,A5,letter,(w*.75,h*.75)][paper]
        if (a>b)!=(w>h if mode==0 else mode==2):a,b=b,a
        inset=margin*72/25.4
        scale=min((a-2*inset)/w,(b-2*inset)/h)
        if scale<=0:raise ValueError(ui_text('页边距太大，请减小。'))
        if fit==1:scale=max((a-2*inset)/w,(b-2*inset)/h)
        if fit==2:scale=min(.75,scale)
        def draw(c):
            mask=c.beginPath();mask.rect(inset,inset,a-2*inset,b-2*inset);c.clipPath(mask,stroke=0)
            c.drawImage(ImageReader(BytesIO(data)),(a-scale*w)/2,(b-scale*h)/2,scale*w,scale*h,mask='auto')
        yield Source(path,make_pdf(a,b,draw)).pages()[0]

def parts(pages,mode,value,secret,poll=None):
    if mode==0:
        groups=[range(i,min(i+value,len(pages))) for i in range(0,len(pages),value)]
    elif mode==1:
        groups=[ranges(v,len(pages)) for v in value.replace('，',',').split(',')]
    else:
        limit=int(value*1024*1024);i=0
        while i<len(pages):
            lo=i+1;hi=len(pages);best=None
            while lo<=hi:
                if poll:poll(i)
                j=(lo+hi)//2
                data=protect(export(pages[i:j]),secret)
                if len(data)<=limit:best=(j,data);lo=j+1
                else:hi=j-1
            if not best:raise ValueError(ui_text('第 {0} 页单独导出也超过限制，请提高大小上限。').format(i + 1))
            j,data=best;yield i+1,j,data;i=j
        return
    for ids in groups:yield ids[0]+1,ids[-1]+1,protect(export([pages[j] for j in ids]),secret)

def embedded(page,seen):
    for item in page.src.reader.pages[page.index].images:
        data=item.data;key=sha256(data).digest()
        if key in seen:continue
        seen.add(key)
        ext=Path(item.name).suffix.lower()
        if ext not in ('.jpg','.jpeg','.jp2','.png','.tif','.tiff','.bmp','.webp'):
            buf=BytesIO();item.image.convert('RGBA').save(buf,'PNG');data=buf.getvalue();ext='.png'
        yield ext,data
