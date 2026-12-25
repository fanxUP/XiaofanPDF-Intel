"""Reconstruct Word tables, reading columns, and editable pictures from PDF geometry."""
from collections import Counter
from dataclasses import dataclass,field
from statistics import median
from io import BytesIO
import re
from docx.shared import Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH as Align, WD_BREAK
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from office_export import grouped,clean
from word_continuous import Item,inside,crop,compact,element,setfont,flatten,join,write_text

@dataclass
class Cell:
    x:int
    y:int
    ex:int
    ey:int
    box:object
    spans:list=field(default_factory=list)
    pics:list=field(default_factory=list)
    bg:str=''

@dataclass
class Grid:
    xs:list
    ys:list
    cells:list
    ruled:bool=True
    def cell(self,x,y):
        a=locate(self.xs,x);b=locate(self.ys,y)
        return self.owners.get((a,b))
    def index(self):
        self.owners={}
        for c in self.cells:
            for y in range(c.y,c.ey):
                for x in range(c.x,c.ex):
                    if (x,y) in self.owners:return False
                    self.owners[x,y]=c
        return True

def locate(edges,v):
    from bisect import bisect_right
    return min(len(edges)-2,max(0,bisect_right(edges,v)-1))

def knots(values,tol=1.6):
    groups=[]
    for v in sorted(values):
        if not groups or v-groups[-1][0]>tol:groups.append([])
        groups[-1].append(v)
    return [median(g) for g in groups]

def rgb(fill):
    if len(fill)==1:fill=fill*3
    if len(fill)==4:fill=[(1-u)*(1-fill[3]) for u in fill[:3]]
    return ''.join('%02X'%round(min(1,max(0,v))*255) for v in fill[:3])

def image_bytes(page,im,r):
    # Keep native pixels for unrotated, uncropped PNG/JPEG assets.
    import pymupdf as mu
    xref=im.get('xref',0);m=im.get('transform')
    if xref and m and m[0]>0 and m[3]>0 and abs(m[1])+abs(m[2])<.01 and abs(mu.Rect(im['bbox']).get_area()-r.get_area())<1:
        try:
            src=page.parent.extract_image(xref)
            if src['ext'] in ('jpeg','png') and not src.get('smask') and src.get('colorspace') in (1,3):
                return src['image']
        except Exception:pass
    return crop(page,r)

def grid_from(table,ss,drawings,p):
    import pymupdf as mu
    boxes=[mu.Rect(c) for c in table.cells if c]
    if not boxes:return
    xs=knots([v for a in boxes for v in (a.x0,a.x1)])
    ys=knots([v for a in boxes for v in (a.y0,a.y1)])
    if not 3<=len(xs)<=64 or len(ys)<3 or len(xs)*len(ys)>24000:return
    grid=Grid(xs,ys,[])
    def near(arr,v):return min(range(len(arr)),key=lambda i:abs(arr[i]-v))
    for b in boxes:
        x,y=near(xs,b.x0),near(ys,b.y0);ex,ey=near(xs,b.x1),near(ys,b.y1)
        if x<ex and y<ey:grid.cells.append(Cell(x,y,ex,ey,b))
    if not grid.index():return
    # Recover missing blank slots without guessing overlapping rectangular merges.
    for y in range(len(ys)-1):
        for x in range(len(xs)-1):
            if (x,y) not in grid.owners:
                c=Cell(x,y,x+1,y+1,mu.Rect(xs[x],ys[y],xs[x+1],ys[y+1]))
                grid.cells.append(c);grid.owners[x,y]=c
    bbox=mu.Rect(table.bbox)
    content=[s for s in ss if inside(s,bbox)]
    if not content:return
    # Use per-character origins only when the extractor combined adjacent cells.
    split=False
    for s in content:
        x,y=s['origin'];y-=s['size']*.3
        a=grid.cell(x+1,y);b=grid.cell(s['bbox'][2]-1,y)
        if a is not b and s['bbox'][2]-x>3:split=True;break
    assigned=[]
    if split:
        raw=p.get_text('rawdict',flags=mu.TEXT_MEDIABOX_CLIP|mu.TEXT_PRESERVE_WHITESPACE)
        for block in raw['blocks']:
            for line in block.get('lines',[]):
                for s in line['spans']:
                    if not inside(s,bbox) or not s.get('alpha',255):continue
                    last=None
                    for ch in s['chars']:
                        r=mu.Rect(ch['bbox']);c=grid.cell((r.x0+r.x1)/2,ch['origin'][1]-s['size']*.3)
                        if c is not last:
                            last=c
                            piece={**s,'origin':ch['origin'],'bbox':tuple(r),'text':''}
                            piece.pop('chars',None);assigned.append((c,piece))
                        piece['text']+=ch['c'];piece['bbox']=tuple(mu.Rect(piece['bbox'])|r)
        if Counter(compact(''.join(s['text'] for c,s in assigned)))!=Counter(compact(''.join(s['text'] for s in content))):assigned=[]
    if not assigned:
        for s in content:
            x,y=s['origin'];assigned.append((grid.cell((x+s['bbox'][2])/2,y-.3*s['size']),s))
    for c,s in assigned:
        if s['text'].strip():c.spans.append(s)
    if sum(bool(c.spans) for c in grid.cells)<2:return
    fills=[(a['rect'],a['fill']) for a in drawings if a.get('fill') and a['rect'].height>3 and a['rect'].intersects(bbox)]
    for c in grid.cells:
        for r,color in reversed(fills):
            if (c.box&r).get_area()>=.85*c.box.get_area():
                c.bg=rgb(color);break
    return grid

def tables(p,ss,drawings,index):
    import pymupdf as mu
    result=[]
    if not drawings:return result
    if not any(a['type'] in ('s','fs') or min(a['rect'].width,a['rect'].height)<2 for a in drawings):return result
    for strategy in ('lines_strict','lines'):
        try:found=p.find_tables(strategy=strategy,snap_tolerance=2.5,join_tolerance=3,intersection_tolerance=4).tables
        except Exception:continue
        for table in sorted(found,key=lambda t:-mu.Rect(t.bbox).get_area()):
            r=mu.Rect(table.bbox)&p.rect
            if not r or any(r.intersects(i.rect) for i in result):continue
            if strategy=='lines' and len(table.cells)<6:continue
            grid=grid_from(table,ss,drawings,p)
            if grid:result.append(Item(index,r,'table',grid))
    return result

def line_item(index,y,gs):
    import pymupdf as mu
    g=flatten(gs);sz=round(max(g,key=lambda s:len(s['text'].strip()))['size'],2)
    r=mu.Rect(g[0]['origin'][0],y-sz,max(s['bbox'][2] for s in g),y)
    return Item(index,r,'line',g,sz,columns=any(s['text']=='\t' for s in g))

def plain_tables(rows,index,width):
    # Require repeated stops, several short fields, and numeric evidence.
    import pymupdf as mu
    out=[];rest=[];i=0
    while i<len(rows):
        y,g=rows[i];sz=g[0][0]['size'];j=i+1
        if 2<=len(g)<=24:
            while j<len(rows):
                yy,gg=rows[j]
                if yy-rows[j-1][0]>sz*3 or len(gg)!=len(g):break
                if not all(abs(a[0]['origin'][0]-b[0]['origin'][0])<sz*.8 or abs(a[-1]['bbox'][2]-b[-1]['bbox'][2])<sz*.65 for a,b in zip(g,gg)):break
                j+=1
        if j-i>=3:
            block=rows[i:j];n=len(g)
            vals=[compact(''.join(s['text'] for s in col)) for _,gs in block for col in gs]
            numeric=sum(bool(re.fullmatch(r'[¥￥$€+\-]?\d[\d.,:/%-]*',t)) for t in vals)
            if numeric>=j-i-1 and (n>=3 or numeric>=len(vals)*.4) and median(map(len,vals))<=12:
                starts=[min(gs[x][0]['origin'][0] for _,gs in block) for x in range(n)]
                ends=[max(gs[x][-1]['bbox'][2] for _,gs in block) for x in range(n)]
                if all(starts[x+1]>ends[x]+3 for x in range(n-1)):
                    xs=[max(0,v-4) for v in starts]+[min(width,max(ends[-1]+6,min(width-starts[0],starts[-1]+median(b-a for a,b in zip(starts,starts[1:]))-4)))]
                    step=median(b[0]-a[0] for a,b in zip(block,block[1:]))
                    ys=[v-sz*.85-step*.2 for v,_ in block];ys.append(ys[-1]+step)
                    grid=Grid(xs,ys,[],False)
                    for a,(_,gs) in enumerate(block):
                        for b,col in enumerate(gs):grid.cells.append(Cell(b,a,b+1,a+1,mu.Rect(xs[b],ys[a],xs[b+1],ys[a+1]),col))
                    grid.index()
                    out.append(Item(index,mu.Rect(xs[0],ys[0],xs[-1],ys[-1]),'table',grid));i=j;continue
        rest.append(rows[i]);i+=1
    return out,rest


def column_blocks(rows,index,w):
    # Split independent lines before comparing baselines; columns can be staggered.
    import pymupdf as mu
    lines=[line_item(index,y,[g]) for y,gs in rows for g in gs]
    active=set();blocks=[]
    if len(lines)<6:return blocks,rows
    starts=[]
    for i in sorted(range(len(lines)),key=lambda j:lines[j].rect.x0):
        a=lines[i]
        if a.rect.width<max(3*a.size,.085*w) or a.rect.width>.53*w:continue
        if not starts or a.rect.x0-lines[starts[-1][0]].rect.x0>max(4,a.size*.62):starts.append([])
        starts[-1].append(i)
    starts=[g for g in starts if len(g)>=3]
    for first in starts:
        for second in starts:
            x0=lines[first[0]].rect.x0;x1=lines[second[0]].rect.x0
            if not w*.19<x1-x0<w*.64:continue
            left=[i for i in first if lines[i].rect.x1<x1-6 and i not in active]
            right=[i for i in second if i not in active]
            if min(len(left),len(right))<3:continue
            seed=sorted(left+right,key=lambda i:lines[i].rect.y1)
            bands=[]
            for i in seed:
                if not bands or lines[i].rect.y1-lines[bands[-1][-1]].rect.y1>3.1*lines[i].size:bands.append([])
                bands[-1].append(i)
            for band in bands:
                a=[i for i in band if i in left];b=[i for i in band if i in right]
                if min(len(a),len(b))<3 or any(i in active for i in band):continue
                em=median(lines[j].size for j in band)
                if min(lines[a[-1]].rect.y1,lines[b[-1]].rect.y1)-max(lines[a[0]].rect.y1,lines[b[0]].rect.y1)<em*1.9:continue
                if median(lines[j].rect.width for j in a)<(x1-x0)*.40:continue
                y0=lines[band[0]].rect.y1-em*.45;y1=lines[band[-1]].rect.y1+em*.45
                ids=[i for i,z in enumerate(lines) if y0<=z.rect.y1<=y1 and i not in active]
                cuts=[x0,x1]
                for group in starts:
                    x=lines[group[0]].rect.x0
                    if x-x1>w*.18 and abs((x-x1)-(x1-x0))<(x1-x0)*.32 and len(set(group)&set(ids))>=3:
                        cuts.append(x);break
                if any(lines[i].rect.x0<x0-1.2*em or any(lines[i].rect.x0<x-1.2*em and lines[i].rect.x1>x-3 for x in cuts[1:]) for i in ids):continue
                cols=[[] for _ in cuts]
                for i in ids:
                    col=max(j for j,x in enumerate(cuts) if lines[i].rect.x0>=x-1.2*em)
                    cols[col].append(lines[i])
                if min(map(len,cols))<3:continue
                if any(len({round(v.rect.y1,1) for v in col})!=len(col) for col in cols):continue
                if any(median(z.rect.width for z in col)<w*.12 for col in cols):continue
                r=mu.Rect(x0,min(lines[j].rect.y0 for j in ids),max(lines[j].rect.x1 for j in ids),y1)
                blocks.append(Item(index,r,'columns',cols,em));active.update(ids)
    rest=[];i=0
    for y,gs in rows:
        g=[g for j,g in enumerate(gs) if i+j not in active];i+=len(gs)
        if g:rest.append((y,g))
    return blocks,rest

def order(p,ss,items,index):
    w=p.rect.width
    rows=grouped(ss)
    inferred,rows=plain_tables(rows,index,w);items.extend(inferred)
    cols,rows=column_blocks(rows,index,w);items.extend(cols)
    # Keep an illustration embedded in the column where it was printed.
    for region in cols:
        for obj in list(items):
            if obj.kind!='image' or obj.rect.y0<region.rect.y0-4 or obj.rect.y1>region.rect.y1+5:continue
            for col in region.data:
                x0=min(z.rect.x0 for z in col);x1=max(z.rect.x1 for z in col)
                if obj.rect.x0<x0-5 or obj.rect.x1>x1+12:continue
                if any(z.rect.intersects(obj.rect) for z in col):continue
                col.append(obj);col.sort(key=lambda z:z.rect.y0);items.remove(obj);break
    body=[line_item(index,y,gs) for y,gs in rows]
    for image in items:
        if image.kind!='image' or not .12*w<image.rect.width<.62*w:continue
        r=image.rect
        adjacent=[a for a in body if r.y0-1<=a.rect.y1<=r.y1+a.size*.5 and (a.rect.x1<r.x0+1 or a.rect.x0>r.x1-1)]
        if len(adjacent)<2:continue
        if not (all(a.rect.x1<r.x0+1 for a in adjacent) or all(a.rect.x0>r.x1-1 for a in adjacent)):continue
        image.kind='wrap';image.data=(image.data,adjacent)
        for a in adjacent:body.remove(a)
    return sorted(items+body,key=lambda a:(a.rect.y0,a.rect.x0))

def original_assets(p,items,index,ss,skip=()):
    import pymupdf as mu
    regions=[it.rect for it in items]
    seen=set()
    for im in p.get_image_info(xrefs=True):
        r=mu.Rect(im['bbox'])&p.rect
        if not r or min(r.width,r.height)<3 or any((r&q).get_area()>.8*r.get_area() for q in skip):continue
        key=tuple(round(x,1) for x in r)
        if key in seen:continue
        seen.add(key)
        if r.get_area()>.78*p.rect.get_area() and ss and sum(inside(s,r) for s in ss)>.75*len(ss):
            if not items:return None
            continue
        parent=next((a for a in items if a.kind=='table' and (a.rect&r).get_area()>=.8*r.get_area()),None)
        if parent:
            c=parent.data.cell((r.x0+r.x1)/2,(r.y0+r.y1)/2)
            if (c.box&r).get_area()>=.75*r.get_area():c.pics.append((r,image_bytes(p,im,r)))
            continue
        if any((r&a).get_area()>.8*r.get_area() for a in regions):continue
        if sum(inside(s,r) for s in ss)>1:continue
        items.append(Item(index,r,'image',image_bytes(p,im,r)));regions.append(r)
    return regions

def native_table(d,it,k,geo,width):
    grid=it.data;xs,ys=grid.xs,grid.ys;nc=len(xs)-1;nr=len(ys)-1
    scale=k*min(1,width/it.rect.width)
    tbl=d.add_table(rows=nr,cols=nc);tbl.autofit=False
    if grid.ruled:tbl.style='Table Grid'
    tbl.alignment=WD_TABLE_ALIGNMENT.CENTER
    props=tbl._tbl.tblPr
    margins=element(props,'tblCellMar')
    for side,v in [('top',1),('bottom',1),('left',2),('right',2)]:element(margins,side,w=v*20,type='dxa')
    for x,col in enumerate(tbl.columns):col.width=Pt((xs[x+1]-xs[x])*scale)
    for y,row in enumerate(tbl.rows):
        row.height=Pt(max(1,(ys[y+1]-ys[y])*scale*.96))
        if y==0 and grid.ruled and any(c.bg or any(s['flags']&16 for s in c.spans) for c in grid.cells if c.y==0) and not any(c.ey>1 for c in grid.cells if c.y==0):
            element(row._tr.get_or_add_trPr(),'tblHeader')
        if ys[y+1]-ys[y]<160:element(row._tr.get_or_add_trPr(),'cantSplit')
        # Grid positions stay stable by editing the raw, unmerged row once.
        from docx.table import _Cell
        for x,tc in enumerate(list(row._tr.tc_lst)):
            c=grid.owners[x,y]
            if x!=c.x:row._tr.remove(tc);continue
            cell=_Cell(tc,tbl);pr=tc.get_or_add_tcPr()
            cw=(xs[c.ex]-xs[c.x])*scale
            cell.width=Pt(cw)
            if c.ex>c.x+1:element(pr,'gridSpan',val=c.ex-c.x)
            if c.ey>c.y+1:element(pr,'vMerge',val='restart' if y==c.y else 'continue')
            if c.bg:element(pr,'shd',fill=c.bg,val='clear')
            cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=cell.paragraphs[0];f=p.paragraph_format
            f.space_before=f.space_after=Pt(0);f.line_spacing=1.0;f.widow_control=False
            if y!=c.y:continue
            if c.spans:
                lo=min(s['origin'][0] for s in c.spans)-c.box.x0
                hi=c.box.x1-max(s['bbox'][2] for s in c.spans)
                if abs(lo-hi)<max(3,c.box.width*.12):p.alignment=Align.CENTER
                elif lo>hi+3:
                    p.alignment=Align.RIGHT;f.right_indent=Pt(max(0,min(cw*.22,hi*scale-2)))
                else:f.left_indent=Pt(max(0,min(cw*.24,lo*scale-2)))
            for j,(_,gs) in enumerate(grouped(c.spans)):
                if j:p.add_run().add_break()
                for gno,g in enumerate(gs):
                    if gno:p.add_run(' ')
                    for s in g:
                        run=p.add_run(clean(s['text']));setfont(run,s,scale)
                        if s['color']==0xffffff and c.bg and c.bg!='FFFFFF':run.font.color.rgb=RGBColor.from_string('FFFFFF')
            for r,data in c.pics:
                if c.spans:p.add_run().add_break()
                p.alignment=Align.CENTER
                sc=min(scale,(cw-5)/r.width,(c.box.height*scale-3)/r.height)
                if sc>0:p.add_run().add_picture(BytesIO(data),width=Pt(r.width*sc),height=Pt(r.height*sc))


def paragraphs_for(lines,geo,sizes):
    parts=[]
    for it in lines:
        if parts and join(parts[-1],it,geo,sizes):parts[-1].append(it)
        else:parts.append([it])
    return parts

def text_band(d,items,geo,sizes,k,before=0,wrap=False,wrap_margin=0):
    w,h=sizes[items[0].page]
    prev=None;first=None
    for part in paragraphs_for(items,geo,sizes):
        p=d.add_paragraph()
        if first is None:first=p
        f=p.paragraph_format;f.space_after=Pt(0);f.widow_control=False
        a=part[0]
        leading=median([b.rect.y1-a0.rect.y1 for a0,b in zip(part,part[1:])]) if len(part)>1 else a.size*1.23
        f.space_before=Pt(max(0,(a.rect.y1-prev.rect.y1-.2*prev.size-.8*leading) if prev else before)*k)
        write_text(p,part,geo,k,w,leading)
        if wrap:
            f.left_indent=f.right_indent=Pt(0)
            # Respect the outside margin when a narrower text band sits beside an image.
            if wrap=='left':f.right_indent=Pt(max(0,geo[2]-wrap_margin-3)*k)
            elif wrap=='right':f.left_indent=Pt(max(0,geo[0]-wrap_margin)*k)
            if p.alignment==Align.CENTER:p.alignment=Align.LEFT
        prev=part[-1]
    return first,p

def start_section(d,widths=None,gaps=None):
    sec=d.add_section(WD_SECTION_START.CONTINUOUS)
    prev=d.paragraphs[-1];f=prev.paragraph_format
    f.line_spacing=Pt(1);f.space_before=f.space_after=Pt(0)
    cols=sec._sectPr.find(qn('w:cols'))
    if cols is None:cols=element(sec._sectPr,'cols')
    cols.clear();cols.set(qn('w:num'),str(len(widths) if widths else 1))
    if widths:
        cols.set(qn('w:equalWidth'),'0')
        for i,v in enumerate(widths):
            element(cols,'col',w=round(v*20),space=round(gaps[i]*20) if i<len(gaps) else 0)
    return sec

def columns(d,it,k,geo,sizes,before):
    l,t,r,b,em=geo;w,h=sizes[it.page]
    starts=[min(v.rect.x0 for v in col) for col in it.data]
    ends=[max(v.rect.x1 for v in col) for col in it.data]
    gaps=[min(28,max(6,starts[i+1]-ends[i]-2)) for i in range(len(starts)-1)]
    widths=[starts[i+1]-starts[i]-gaps[i] for i in range(len(gaps))]+[w-r-starts[-1]]
    widths[0]+=starts[0]-l
    start_section(d,[max(12,v)*k for v in widths],[g*k for g in gaps])
    for i,col in enumerate(it.data):
        box=(l if not i else starts[i],t,w-ends[i],b,em)
        j=0;prev=None
        while j<len(col):
            a=col[j]
            distance=before+max(0,a.rect.y0-it.rect.y0) if prev is None else max(0,a.rect.y0-prev.rect.y1-2)
            if a.kind=='image':
                last=d.add_paragraph();fmt=last.paragraph_format
                last.alignment=Align.CENTER;fmt.space_before=Pt(distance*k);fmt.space_after=Pt(0)
                sc=k*min(1,(widths[i]-3)/a.rect.width)
                fmt.line_spacing=Pt(a.rect.height*sc+2)
                last.add_run().add_picture(BytesIO(a.data),width=Pt(a.rect.width*sc),height=Pt(a.rect.height*sc))
                j+=1
            else:
                start=j
                while j<len(col) and col[j].kind=='line':j+=1
                first,last=text_band(d,col[start:j],box,sizes,k,distance)
            prev=col[j-1]
        if i<len(it.data)-1:
            br=d.add_paragraph();f=br.paragraph_format
            f.space_after=f.space_before=Pt(0);f.line_spacing=Pt(1)
            run=br.add_run();run.font.size=Pt(1);run.add_break(WD_BREAK.COLUMN)
    start_section(d)

def wrapped(d,it,k,geo,sizes,before):
    data,lines=it.data
    l,t,r,b,em=geo;w,h=sizes[it.page]
    left=min(a.rect.x0 for a in lines);right=max(a.rect.x1 for a in lines)
    on_left=it.rect.x1<=left+1
    p,last=text_band(d,lines,(left,t,w-right,b,em),sizes,k,before,'left' if on_left else 'right',r if on_left else l)
    a=it.rect
    shape=p.add_run().add_picture(BytesIO(data),width=Pt(a.width*k),height=Pt(a.height*k))
    # Keep the picture attached to the first paragraph with native square wrapping.
    img=shape._inline;img.tag=qn('wp:anchor')
    for key,val in dict(simplePos=0,relativeHeight=251658240+shape._inline.docPr.id,behindDoc=0,locked=0,layoutInCell=1,allowOverlap=0,distT=0,distB=0,distL=63500,distR=63500).items():img.set(key,str(val))
    if a.x1<=left+1:img.set('distR',str(round(max(4,left-a.x1)*k*12700)))
    if a.x0>=right-1:img.set('distL',str(round(max(4,a.x0-right-4)*k*12700)))
    el=OxmlElement('wp:simplePos');el.set('x','0');el.set('y','0');img.insert(0,el)
    for j,(axis,ref,off) in enumerate([('H','column',max(0,a.x0-l)),('V','paragraph',before)],1):
        pos=OxmlElement('wp:position'+axis);pos.set('relativeFrom',ref)
        offset=OxmlElement('wp:posOffset');offset.text=str(round(off*k*12700));pos.append(offset);img.insert(j,pos)
    wrap=OxmlElement('wp:wrapSquare');wrap.set('wrapText','largest');img.insert(4,wrap)
    # Clear the floating object before the next full-width paragraph, including after edits.
    last.add_run().add_break(WD_BREAK.LINE_CLEAR_ALL)
    last.paragraph_format.space_after=Pt(0)

