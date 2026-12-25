"""Create flowing Word body content, inline artwork, real tables and page fields."""
import re, math, unicodedata
from io import BytesIO
from statistics import median
from collections import Counter
from dataclasses import dataclass
from docx import Document
from docx.shared import Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align
from office_export import lines,grouped,style,clean,unreliable
from word_flow import MARKER,separator,STOP
from font07 import tracking

@dataclass
class Item:
    page:int
    rect:object
    kind:str
    data:object
    size:float=0
    heading:bool=False
    columns:bool=False
    @property
    def text(self):return ''.join(s['text'] for s in self.data).strip()

def element(parent,name,**attrs):
    e=OxmlElement('w:'+name)
    for key,val in attrs.items():e.set(qn('w:'+key),str(val))
    parent.append(e);return e

def compact(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))

def inside(s,box):
    import pymupdf as mu
    x,y=s['origin']
    return mu.Point((x+s['bbox'][2])/2,y-.3*s['size']) in box

def crop(p,rect):
    import pymupdf as mu
    k=min(2.5,3600/max(rect.width,rect.height))
    return p.get_pixmap(matrix=mu.Matrix(k,k),clip=rect,alpha=False).tobytes('png')

def flatten(gs):
    ss=[]
    for i,g in enumerate(gs):
        if i:
            gap=g[0]['origin'][0]-ss[-1]['bbox'][2]
            ss.append({**ss[-1],'text':'\t' if gap>g[0]['size']*2.6 else '　'})
        ss.extend(g)
    return ss

def collect(p,index,ocr=None):
    if p.rotation:p.remove_rotation()
    box=p.rect
    rows=lines(p);ss=[s for l,spans in rows for s in spans]
    def whole():return [Item(index,box,'scan',crop(p,box))]
    extra=[];media=[];skip=[]
    if ocr is not None:
        from word_regions import order
        full,extra,media,skip=ocr.read(p,index,ss,bad=unreliable(ss))
        if full:
            if skip:return order(p,extra,media,index) or whole()
            return whole()
    if unreliable(ss) or len(ss)>3000:return whole()
    if not ss and len(p.get_image_info())<2:return whole()
    if any(abs(l['dir'][0]-1)>.002 for l,spans in rows):return whole()
    from word_regions import tables,original_assets,order
    drawings=p.get_drawings()
    items=tables(p,ss,drawings,index)
    regions=original_assets(p,items,index,ss,skip)
    if regions is None:return whole()
    # Retain standalone vector illustrations, never duplicate a table or its text.
    if drawings and len(drawings)<4000:
        try:clusters=p.cluster_drawings(drawings=drawings)
        except Exception:clusters=[]
        for r in clusters:
            r=r&box
            if not r or min(r.width,r.height)<14 or any(r.intersects(a) for a in regions):continue
            if any(inside(s,r) for s in ss):continue
            items.append(Item(index,r,'image',crop(p,r)));regions.append(r)
    remain=[s for s in ss if not any(inside(s,r) for r in regions)]
    return order(p,remain+extra,items+media,index) or whole()

def folios(pages,sizes):
    candidates=[]
    for i,page in enumerate(pages):
        h=sizes[i][1]
        for it in page[-2:]:
            if it.kind!='line' or it.rect.y1<h*.87:continue
            m=re.fullmatch(r'[-—·－]?第?(\d{1,5})(?:页)?[-—·－]?',compact(it.text))
            if m:candidates.append((i,it,m.group(1)))
    if not candidates:return None
    offset,num=Counter(int(v)-i for i,it,v in candidates).most_common(1)[0]
    if num<max(1 if len(pages)==1 else 2,math.ceil(len(pages)*.45)) or offset<1:return None
    selected=[(i,it,v) for i,it,v in candidates if int(v)-i==offset]
    for i,it,v in selected:pages[i].remove(it)
    def placement(i,it):
        x=(it.rect.x0+it.rect.x1)/2/sizes[i][0]
        return Align.LEFT if x<.35 else Align.RIGHT if x>.65 else Align.CENTER
    odd=placement(*selected[0][:2]);even=placement(*selected[min(1,len(selected)-1)][:2])
    if selected[0][0]%2:odd,even=even,odd
    return offset,len(selected[0][2]) if selected[0][2].startswith('0') else 1,odd,even,selected[0][1].size

def footer(d,sec,info,k):
    start,digits,odd,even,sz=info
    d.settings.odd_and_even_pages_header_footer=odd!=even
    if start!=1:element(sec._sectPr,'pgNumType',start=start)
    for ft,align in [(sec.footer,odd)]+([(sec.even_page_footer,even)] if even!=odd else []):
        p=ft.paragraphs[0];p.alignment=align
        p.paragraph_format.space_after=p.paragraph_format.space_before=Pt(0)
        p.paragraph_format.line_spacing=Pt(sz*k*1.22)
        def fr():
            r=p.add_run();r.font.name='Times New Roman';r.font.size=Pt(sz*k);return r
        element(fr()._r,'fldChar',fldCharType='begin')
        instr=element(fr()._r,'instrText');instr.set(qn('xml:space'),'preserve')
        instr.text=' PAGE '+(r'\# "'+'0'*digits+'" ' if digits>1 else '')
        element(fr()._r,'fldChar',fldCharType='separate')
        fr().text=str(start).zfill(digits)
        element(fr()._r,'fldChar',fldCharType='end')

def layout(pages,sizes,numbered):
    w,h=sizes[0]
    body=[it for page in pages for it in page if it.kind=='line']
    em=Counter(round(it.size,1) for it in body).most_common(1)[0][0] if body else 11
    rows=[it for it in body if it.rect.width>.5*w and .75*em<it.size<1.25*em]
    def quant(vals,f,default):return sorted(vals)[int(f*(len(vals)-1))] if vals else default
    left=quant([it.rect.x0 for it in rows],.1,.085*w)
    right=quant([w-it.rect.x1 for it in rows],.1,left)
    if right>left+em*2:right=left
    regions=[it.rect for page in pages for it in page if it.kind in ('columns','wrap','table')]
    for box in regions:
        left=min(left,box.x0);right=min(right,w-box.x1)
    top=quant([p[0].rect.y0 for p in pages if p],.2,.055*h)
    top=max(2,min(top,.085*h))
    left=max(2,min(.17*w,left)-em*.15);right=max(2,min(.17*w,right)-em*.22)
    bottom=max(2,min(.075*h,top))
    if numbered:bottom=max(bottom,numbered[-1]*1.8+4)
    else:
        # A low baseline (e.g. a caption) must still fit above the bottom margin.
        tails=[sizes[i][1]-page[-1].rect.y1 for i,page in enumerate(pages) if page]
        bottom=max(2,min(bottom,quant(tails,.15,bottom+em)-em*1.15))
    for it in body:
        it.heading=it.size>=em*1.15 or bool(re.match(r'^第[一二三四五六七八九十百\d]+章',it.text) and len(it.text)<28)
    return left,top,right,bottom,em

def join(part,b,geo,sizes):
    a=part[-1];l,t,r,bot,em=geo
    if a.kind!='line' or b.kind!='line' or a.heading or b.heading or a.columns or b.columns:return False
    if MARKER.match(b.text) or abs(a.size-b.size)>.19*max(a.size,b.size):return False
    if b.page-a.page>1 or sizes[a.page]!=sizes[b.page]:return False
    w,h=sizes[a.page];size=max(a.size,b.size)
    at_edge=a.rect.x1>=w-r-max(size*3,(w-l-r)*.13)
    if not at_edge:return False
    delta=b.rect.x0-a.rect.x0
    if abs(delta)>size*.55:
        if len(part)>1 or not (-3.1*size<delta<0 or (MARKER.match(a.text) and 0<delta<4*size and b.rect.x0<=l+1.4*size)):return False
    if abs(b.rect.x0-l)>size*1.35 and b.rect.x0>a.rect.x0+size*.5:return False
    if b.page!=a.page:
        if a.rect.y1<h-bot-max(3.5*size,h*.12) or b.rect.y0>t+max(size*3,h*.1):return False
        if STOP.search(a.text) and (a.rect.x1<w-r-size or not re.search('[一-龥]',b.text)):return False
    else:
        dy=(b.rect.y1-a.rect.y1)/size
        if not .86<=dy<=2.04:return False
        if STOP.search(a.text) and (a.rect.x1<w-r-size*1.7 or dy>1.95):return False
        if len(part)>1 and part[-2].page==a.page and b.rect.y1-a.rect.y1>1.27*(a.rect.y1-part[-2].rect.y1):return False
    if a.text.endswith(('：',':')) and a.rect.x1<w-r-size:return False
    return True


def setfont(run,s,k):
    name,size,bold,italic,color=style(s)
    raw=s['font'].lower()
    for tag,face in [('fzss','宋体'),('fzht','黑体'),('fzkt','楷体'),('fzxb','宋体'),('e-b','宋体')]:
        if raw.startswith(tag):name=face;break
    if raw.startswith(('fzht','fzxb')):bold=True
    pt=max(1,round(size*k*2)/2)
    run.font.name=name;run.font.size=Pt(pt);run.bold=bold;run.italic=italic
    run.font.color.rgb=RGBColor.from_string('202020' if color=='FFFFFF' else color)
    run._r.rPr.rFonts.set(qn('w:eastAsia'),name)
    if raw.startswith(('fz','e-b')):
        spacing=(size*k-pt)-.07*k
    else:spacing=tracking(s,name,pt,bold,italic,k)
    if spacing:element(run._r.rPr,'spacing',val=round(spacing*20))

def write_text(p,part,geo,k,w,leading):
    l,t,r,bot,em=geo
    a=part[0]
    fmt=p.paragraph_format
    fmt.line_spacing=Pt(leading*k)
    center=(abs(a.rect.x0+a.rect.x1-w)<max(em*1.5,w*.055) and a.rect.x0>l+em and a.rect.width<w*.86 and len(part)==1)
    if center:p.alignment=Align.CENTER
    else:
        x=part[1].rect.x0 if len(part)>1 else a.rect.x0
        if len(part)==1 and abs(x-l-2*em)<.5*em and not a.heading:x=l
        fmt.left_indent=Pt(max(0,x-l)*k)
        fmt.first_line_indent=Pt((a.rect.x0-x)*k)
        if len(part)>1 and a.rect.x0>=l+em*.65 and x>l+em*.6:
            fmt.right_indent=Pt(max(0,x-r-em*.7)*k)
    if a.heading:fmt.keep_with_next=True
    for flag in ['autoSpaceDE','autoSpaceDN','snapToGrid','adjustRightInd','overflowPunct']:
        element(p._p.get_or_add_pPr(),flag,val='0')
    for i,it in enumerate(part):
        if i and separator(part[i-1].data[-1]['text'],it.data[0]['text']):p.add_run(' ')
        for s in it.data:
            txt=clean(s['text'])
            if txt=='\t':
                if center:txt='　'
                else:fmt.tab_stops.add_tab_stop(Pt(max(1,s['bbox'][2]-l+s['size'])*k))
            elif s['font'].lower().startswith(('fz','e-b')):
                txt=re.sub('[０-９]',lambda m:unicodedata.normalize('NFKC',m.group()),txt)
                txt=re.sub(r'(?<=[，。；：、！？“”]) +','',txt)
                if i==0 and txt.startswith(' ') and s['font'].startswith('FZ'):txt=txt.lstrip()
            if txt:setfont(p.add_run(txt),s,k)

def image_document(images,dst,step,total=None):
    """Fit one picture per A4 sheet, including mixed landscape/portrait sets."""
    from PIL import Image
    from docx.enum.section import WD_ORIENT
    d=Document()
    for i,data in enumerate(images):
        step(i,total if total is not None else len(images))
        with Image.open(BytesIO(data)) as im:
            x,y=im.size
        sec=d.add_section() if i else d.sections[0]
        if i:
            spacer=d.paragraphs[-1].paragraph_format
            spacer.space_before=spacer.space_after=Pt(0)
            spacer.line_spacing=Pt(1)
        w,h=(842,595) if x>y else (595,842)
        sec.orientation=WD_ORIENT.LANDSCAPE if x>y else WD_ORIENT.PORTRAIT
        sec.page_width=Pt(w);sec.page_height=Pt(h)
        sec.left_margin=sec.right_margin=sec.top_margin=sec.bottom_margin=Pt(24)
        sec.header_distance=sec.footer_distance=Pt(0)
        grid=sec._sectPr.find(qn('w:docGrid'))
        if grid is not None:sec._sectPr.remove(grid)
        scale=min((w-50)/x,(h-62)/y)
        p=d.add_paragraph();p.alignment=Align.CENTER
        f=p.paragraph_format;f.space_before=f.space_after=Pt(0)
        f.keep_with_next=f.widow_control=False
        f.line_spacing=1.0
        run=p.add_run();run.font.size=Pt(1)
        anchor=run.add_picture(BytesIO(data),width=Pt(x*scale),height=Pt(y*scale))._inline
        anchor.tag=qn('wp:anchor')
        for key,val in dict(simplePos=0,relativeHeight=i+1,behindDoc=0,locked=0,layoutInCell=1,allowOverlap=1,distT=0,distB=0,distL=0,distR=0).items():
            anchor.set(key,str(val))
        point=OxmlElement('wp:simplePos');point.set('x','0');point.set('y','0');anchor.insert(0,point)
        for n,axis in enumerate('HV',1):
            pos=OxmlElement('wp:position'+axis);pos.set('relativeFrom','page')
            align=OxmlElement('wp:align');align.text='center';pos.append(align);anchor.insert(n,pos)
        anchor.insert(4,OxmlElement('wp:wrapNone'))
    d.save(dst)

def convert_flow(doc,dst,step,ocr=None):
    from word_regions import native_table,columns,wrapped
    d=Document();pages=[];sizes=[]
    for i,p in enumerate(doc):
        step(i,len(doc));pages.append(collect(p,i,ocr));sizes.append((round(p.rect.width,1),round(p.rect.height,1)))
    if all(len(page)==1 and page[0].kind=='scan' for page in pages):
        image_document([page[0].data for page in pages],dst,step)
        return 0
    numbered=folios(pages,sizes)
    geo=layout(pages,sizes,numbered)
    l,t,r,b,em=geo
    parts=[]
    for page in pages:
        for it in page:
            if parts and join(parts[-1],it,geo,sizes):parts[-1].append(it)
            else:parts.append([it])
    previous=None;shape=None;scans=0
    for part in parts:
        it=part[0];w,h=sizes[it.page]
        if shape!=(w,h):
            sec=d.add_section() if shape else d.sections[0]
            k=min(1,1580/max(w,h));sec.page_width=Pt(w*k);sec.page_height=Pt(h*k)
            if l+r>w*.65 or t+b>h*.6:l=t=r=b=min(w,h)*.04;geo=(l,t,r,b,em)
            sec.left_margin=Pt(l*k);sec.right_margin=Pt(r*k);sec.top_margin=Pt(t*k);sec.bottom_margin=Pt(b*k)
            sec.header_distance=Pt(0);sec.footer_distance=Pt(max(1,b*.25)*k)
            grid=sec._sectPr.find(qn('w:docGrid'))
            if grid is not None:sec._sectPr.remove(grid)
            if numbered and not shape:footer(d,sec,numbered,k)
            shape=(w,h);previous=None
        before=max(0,it.rect.y0-(previous.rect.y1+previous.size*.22 if previous and previous.page==it.page else t))
        if previous and previous.page!=it.page:before=min(before,em*1.5)
        if previous and previous.kind=='wrap' and previous.page==it.page:before=max(0,before-em*1.28)
        if it.kind=='table':
            if before>2 and previous and previous.kind=='line':d.paragraphs[-1].paragraph_format.space_after=Pt(before*k)
            native_table(d,it,k,geo,w-l-r);previous=it;continue
        if it.kind=='columns':
            columns(d,it,k,geo,sizes,before);previous=it;continue
        if it.kind=='wrap':
            wrapped(d,it,k,geo,sizes,before);previous=it;continue
        p=d.add_paragraph();f=p.paragraph_format
        f.space_before=f.space_after=Pt(0);f.widow_control=False;f.keep_together=False
        if it.kind in ('image','scan'):
            if it.kind=='scan':scans+=1
            else:f.space_before=Pt(before*k)
            p.alignment=Align.CENTER
            if it.kind=='image' and abs(it.rect.x0+it.rect.x1-w)>w*.10:
                p.alignment=Align.LEFT;f.left_indent=Pt(max(0,min(w-r-it.rect.width-1,it.rect.x0-l))*k)
            ratio=k*min((w-l-r-1)/it.rect.width,(h-t-b-6)/it.rect.height,1)
            f.line_spacing=1.0
            p.style=d.styles["Normal"]
            p.add_run().add_picture(BytesIO(it.data),width=Pt(it.rect.width*ratio),height=Pt(it.rect.height*ratio))
        else:
            dy=[v.rect.y1-u.rect.y1 for u,v in zip(part,part[1:]) if u.page==v.page]
            leading=median(dy) if dy else it.size*1.28
            if previous and previous.page==it.page:
                target=it.rect.y1-previous.rect.y1
                gap=max(0,target-.2*previous.size-.8*leading)
            else:gap=max(0,it.rect.y1-t-.8*leading)
            if previous and previous.page!=it.page and gap>2*em:gap=em
            if previous and previous.kind=='wrap' and previous.page==it.page:gap=max(0,gap-em*1.28)
            f.space_before=Pt(gap*k)
            write_text(p,part,geo,k,w,leading)
        previous=part[-1]
    d.save(dst);return len(pages)-scans

