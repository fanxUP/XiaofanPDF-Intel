"""Geometry-aware editing of native paragraphs and OCR regions."""
import re, html, base64
from dataclasses import dataclass,field
from languages import ui_text as tr

@dataclass
class Unit:
    source:str
    rect:object=None
    size:float=11
    color:int=0
    bold:bool=False
    result:str=''
    lines:list=field(default_factory=list)
    patches:list=field(default_factory=list)
    cell:object=None
    align:str='left'
    serif:bool=False
    tail:object=None
    continuation:bool=False

def join(a,b):
    if not a or not b:return a+b
    space=a[-1].isascii() and b[0].isascii() and a[-1] not in '-/(' and b[0] not in ',.:;)/'
    return a+(' ' if space else '')+b

def units(page,plain,ocr=False):
    import pymupdf as mu
    if page.rotation:page.remove_rotation()
    if any(a.type[0]==mu.PDF_ANNOT_REDACT for a in page.annots()):
        raise ValueError(tr('请先保留原件。'))
    rows=[]
    cells=[]
    if ocr:
        for line in ocr:
            if getattr(line,'cell',None):cells.append(mu.Rect(line.cell))
            if not line.text.strip() or not getattr(line,'png',''):continue
            r=mu.Rect(line.box)
            color=int.from_bytes(bytes(line.color[:3]),'big')
            rows.append(Unit(line.text.strip(),r,float(line.pt),color,'Bold' in line.name,patches=[line]))
    if len(page.get_drawings())>=4:
        from ocr_local import Frame
        for box,g in Frame(page,page.rect,False,recognize=False).grids(empty=True):
            if len(g.cells)>1:cells.extend(c.box for c in g.cells)
    for block in page.get_text('dict',flags=mu.TEXTFLAGS_DICT & ~mu.TEXT_PRESERVE_IMAGES,sort=True)['blocks']:
        for line in block.get('lines',[]):
            spans=line['spans']
            r=mu.Rect(line['bbox']) & page.rect
            text=''.join(s['text'] for s in spans).strip().replace('\uf06c','• ')
            if not text or r.is_empty:continue
            if any(v.patches and v.rect.intersects(r) for v in rows):continue
            main=max(spans,key=lambda s:len(s['text']))
            name=main['font'].lower()
            u=Unit(text,r,main['size'],main['color'],bool(main['flags']&16 or 'simhei' in name),lines=[mu.Rect(r)])
            u.serif=bool(main['flags']&4 and 'simhei' not in name)
            rows.append(u)
    rows.sort(key=lambda u:(round(u.rect.y0/4),u.rect.x0))
    w=page.rect.width
    result=[];owners={}
    for u in rows:
        r=u.rect
        mid=(r.tl+r.br)*.5
        cell=next((mu.Rect(c) for c in cells if mid in c and c.width>5 and c.height>4),None)
        u.cell=cell
        if cell:
            key=tuple(cell)
            v=owners.setdefault(key,u)
            if v is u:
                result.append(u)
                if abs(mid.x-(cell.x0+cell.x1)/2)<4:u.align='center'
                continue
        else:
            if abs(mid.x-w*.5)<6 and r.width<w*.64:u.align='center'
            elif r.x0>w*.44 and r.x1>w*.70:u.align='right'
            v=result[-1] if result else None
            if (not v or v.cell or abs(u.size-v.size)>1.4 or u.color!=v.color
                or u.bold!=v.bold or r.y0-v.rect.y1>1.45*u.size or r.y0<v.rect.y1-.25*u.size
                or v.rect.width<w*.48 or r.x0>v.rect.x0+.8*u.size
                or abs(r.x0-v.rect.x0)>2.6*u.size or v.align!='left'
                or re.search(r'[。！？：；.!?;:]$',v.source) or re.match(r'^[一二三四五六七八九十]+、',u.source)):
                result.append(u);continue
        v.source=join(v.source,u.source)
        v.lines+=u.lines;v.patches+=u.patches;v.rect|=r
    return result

def connect(groups):
    for i,items in groups.items():
        if not items or not groups.get(i+1):continue
        a,b=items[-1],groups[i+1][0]
        if (a.continuation or a.cell or b.cell or not a.rect or not b.rect or a.rect.width<250 or
            abs(a.rect.x0-b.rect.x0)>6 or abs(a.size-b.size)>1 or a.color!=b.color or
            re.search(r'[。！？.!?：:]$',a.source) or b.rect.y0>150 or a.rect.y1<450):continue
        a.tail=b;b.continuation=True

def distribute(groups):
    for items in groups.values():
        for u in items:
            if not u.tail or u.tail.result:continue
            txt=u.result
            n=len(txt)*len(u.source)/(len(u.source)+len(u.tail.source))
            candidates=[m.end() for m in re.finditer(r'\s+|(?<=[，。；、])',txt) if abs(m.end()-n)<len(txt)*.22]
            stops=[k for k in candidates if re.search(r'[.!?。；;]$',txt[:k].rstrip()) and not txt[:k].rstrip().endswith(('Ltd.','Co.','No.'))]
            k=min(stops or candidates,key=lambda x:abs(x-n)) if candidates else round(n)
            u.result=txt[:k].strip();u.tail.result=txt[k:].strip()

def content(u):
    return html.escape(u.result.strip()).replace('\n','<br>')

def css(u,scale):
    return ('body{margin:0;padding:0;font-family:%s;font-size:%.2fpt;line-height:1.17;'
            'text-align:%s;color:#%06x;font-weight:%s;}'%('serif' if u.serif else 'sans-serif',
            u.size*scale,u.align,u.color,'bold' if u.bold else 'normal'))

def measure(u,width,scale):
    import pymupdf as mu
    story=mu.Story(html=content(u),user_css=css(u,scale))
    _,filled=story.place(mu.Rect(0,0,width,100000))
    return filled[3]+1.5

def prepare(page,items):
    import pymupdf as mu
    w,h=page.rect.width,page.rect.height
    obstacles=[d['rect'] for d in page.get_drawings() if d.get('rect') is not None]
    obstacles.extend(mu.Rect(i['bbox']) for i in page.get_image_info() if mu.Rect(i['bbox']).get_area()<.7*w*h)
    bands=[]
    for u in sorted(items,key=lambda u:(u.cell or u.rect).y0):
        r=u.cell or u.rect
        if not bands or r.y0>=bands[-1][1]-.7:
            bands.append([r.y0,r.y1,[]])
        band=bands[-1];band[1]=max(r.y1,band[1]);band[2].append(u)
    for j,(a,b,group) in enumerate(bands):
        for u in group:
            r=u.rect
            if u.cell:
                u.box=u.cell+(2,1,-2,-1)
                continue
            x0,x1=r.x0,r.x1
            if len(group)>1 and r.x0>w*.2:x1=max(x1,w-24)
            elif u.align=='center' and len(group)==1:
                margin=min(x0,w-x1,w*.10)
                x0,x1=margin,w-margin
            elif u.align=='right':x0=min(x0,w*.21)
            else:x1=max(x1,w-min(x0,w*.14))
            for o in obstacles+[v.cell or v.rect for v in group if v is not u]:
                if o.y1<=r.y0 or o.y0>=r.y1:continue
                if o.x0>=r.x1-.25:x1=min(x1,o.x0-2)
                if o.x1<=r.x0+.25:x0=max(x0,o.x1+2)
            u.box=mu.Rect(min(r.x0,x0),r.y0,max(r.x1,x1),r.y1)
        # Allocate blank leading to the current paragraph without crossing rules.
        stop=bands[j+1][0] if j+1<len(bands) else h
        stop=min([stop]+[o.y0 for o in obstacles if o.y0>=b and o.width>15])
        if not any(u.cell for u in group):
            band_end=b+min(max(0,stop-b-3),max(u.size for u in group)*1.6)
            bands[j][1]=band_end
            for u in group:u.box.y1=band_end
    return bands

def clean(page,items):
    import pymupdf as mu
    touched=False
    for u in items:
        if u.result.strip()==u.source.strip() and not getattr(u,"redraw",False):continue
        for r in u.lines+[mu.Rect(l.box) for l in u.patches]:
            cy=(r.y0+r.y1)/2
            page.add_redact_annot(mu.Rect(r.x0+.1,cy-.6,r.x1-.1,cy+.6),fill=False,cross_out=False)
            touched=True
    if touched:page.apply_redactions(images=0,graphics=0)
    for u in items:
        if u.result.strip()!=u.source.strip() or getattr(u,"redraw",False):
            for line in u.patches:
                page.insert_image(mu.Rect(line.rect),stream=base64.b64decode(line.png),keep_proportion=False)

def page_layout(page,items):
    bands=prepare(page,items)
    h=page.rect.height
    for scale in (1,.97,.94):
        growth=0
        for band in bands:
            a,b,group=band[:3]
            table=all(u.cell for u in group)
            ratio=.70 if table else 1
            for u in group:
                if u.result.strip()==u.source.strip() and not table:continue
                size=scale
                needed=measure(u,u.box.width,size)
                if len(group)>1 and not u.cell and not u.patches:
                    while needed>u.rect.height*1.34 and size>.78:
                        size-=.04;needed=measure(u,u.box.width,size)
                if not u.cell and needed>u.box.height and needed<u.box.height*1.10:
                    size*=.94;needed=measure(u,u.box.width,size)
                u.scale=size;u.needed=needed
                if u.cell:
                    ratio=max(ratio,(needed+5)/u.cell.height)
                else:ratio=max(ratio,(needed+u.box.y0-a)/(b-a))
            band[3:]=[max(1,ratio),ratio]
            growth+=(b-a)*max(0,ratio-1)
        deficit=max(0,min(growth,bands[-1][1]+growth-h+8))
        spare=sum((b-a)*(1-r) for a,b,_,_,r in bands if r<1)
        if deficit and spare:
            factor=min(1,deficit/spare)
            for band in bands:
                if band[4]<1:band[3]-=(1-band[4])*factor
        if deficit<=spare:break
    for band in bands:band.pop()
    return bands

def paint(page,group,a,y,ratio):
    import pymupdf as mu
    for u in group:
        if u.result.strip()==u.source.strip() and not getattr(u,"redraw",False):continue
        r=u.box
        top=y+(r.y0-a)*ratio if not u.cell else y+(u.cell.y0-a)*ratio+1
        high=max(u.needed,u.cell.height*ratio-2 if u.cell else r.height*ratio)
        if u.cell:top+=max(0,(high-u.needed)/2)
        rect=mu.Rect(r.x0,top,r.x1,min(page.rect.height,top+u.needed+.25))
        spare,used=page.insert_htmlbox(rect,content(u),css=css(u,u.scale),scale_low=.50)
        if spare<0:raise ValueError(tr('排版空间不足，请缩小处理范围。'))

def fragments(band,available):
    """Continue an unusually tall row or paragraph on subsequent sheets."""
    from copy import copy
    a,b,group,ratio=band
    if (b-a)*ratio<=available:
        yield band
        return
    if any(u.cell and (abs(u.cell.y0-a)>2 or abs(u.cell.y1-b)>2) for u in group):
        raise ValueError(tr('排版空间不足，请缩小处理范围。'))
    pending=[(u,u.result.strip()) for u in group]
    while pending:
        chunk=[];remaining=[];height=0
        for original,text in pending:
            u=copy(original);u.redraw=True
            cap=available-6
            lo,hi=0,len(text)
            while lo<hi:
                mid=(lo+hi+1)//2
                u.result=text[:mid]
                if measure(u,u.box.width,u.scale)<=cap:lo=mid
                else:hi=mid-1
            if not lo:raise ValueError(tr('排版空间不足，请缩小处理范围。'))
            if lo<len(text):
                cut=text.rfind(' ',max(1,lo-28),lo)
                if cut>0:lo=cut
            u.result=text[:lo].rstrip()
            suffix=text[lo:].lstrip()
            if suffix:remaining.append((original,suffix))
            u.needed=measure(u,u.box.width,u.scale)
            height=max(height,u.needed+5)
            chunk.append(u)
        yield a,b,chunk,height/(b-a)
        pending=remaining

def render(raw,groups,progress=None):
    import pymupdf as mu
    distribute(groups)
    with mu.open(stream=raw,filetype='pdf') as orig,mu.open() as out:
        for i,source in enumerate(orig):
            if progress:progress(i+1,len(orig))
            items=groups.get(i+1,[])
            if not items or all(u.source.strip()==u.result.strip() for u in items):
                out.insert_pdf(orig,from_page=i,to_page=i);continue
            with mu.open() as src:
                src.insert_pdf(orig,from_page=i,to_page=i)
                page=src[0]
                if page.rotation:page.remove_rotation()
                if any(not u.rect or not u.result.strip() for u in items):
                    raise ValueError(tr('模型返回的段落不完整，请重试。'))
                bands=page_layout(page,items)
                for a,b,group,ratio in bands:
                    if ratio!=1:
                        for u in group:
                            if u.source.strip()==u.result.strip():
                                u.redraw=True;u.scale=getattr(u,"scale",1);u.needed=measure(u,u.box.width,u.scale)
                clean(page,items)
                if all(band[3]==1 for band in bands):
                    for a,b,group,ratio in bands:paint(page,group,a,a,ratio)
                    out.insert_pdf(src);continue
                w,h=page.rect.width,page.rect.height
                dst=out.new_page(width=w,height=h)
                def slice_page(lo,hi,y,stretch=1):
                    if hi-lo>.01:
                        dst.show_pdf_page(mu.Rect(0,y,w,y+(hi-lo)*stretch),src,0,clip=mu.Rect(0,lo,w,hi),keep_proportion=False)
                y=last=0
                import itertools
                for a,b,group,ratio in itertools.chain.from_iterable(fragments(band,h-52) for band in bands):
                    if a<last-.7:
                        dst=out.new_page(width=w,height=h);y=24;last=a
                    gap=max(0,a-last);needed=(b-a)*ratio
                    if needed>h-16:raise ValueError(tr('排版空间不足，请缩小处理范围。'))
                    if y+gap+needed>h+.01 and last:
                        if gap>1 and y+1<h:
                            slice_page(last,last+1,y);last+=1;gap-=1
                        dst=out.new_page(width=w,height=h);y=min(24,h-needed)
                        gap=min(gap,max(0,h-y-needed))
                    elif not last:gap=min(gap,h-needed)
                    slice_page(a-gap,a,y);y+=gap
                    slice_page(a,b,y,ratio)
                    paint(dst,group,a,y,ratio)
                    y+=needed;last=b
                if h-last>.1:
                    tail=h-last
                    if y+tail>h and any(r.y1>last+2 for r in (d['rect'] for d in page.get_drawings())) and h-y<tail*.6:
                        dst=out.new_page(width=w,height=h);y=min(20,h-tail)
                    if y<h-.1:slice_page(last,h,y,min(1,(h-y)/tail))
        return out.tobytes(garbage=3,deflate=True),[]

