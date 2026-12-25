from languages import ui_text
"""Reflow single-column scans. Only cut at horizontal whitespace."""
from statistics import median
from copy import copy
from flow import Paragraph
from scan_edit import (ScanLine,clear_line,cache,key,raw,Source,make_pdf,
    BytesIO,replace,SimpleNamespace,catalog,local_font,substitute)

def paragraph(page,target):
    candidates=sorted((s for s in cache(page)[key(page)] if s.flow),key=lambda s:s.box[1])
    def linked(a,b):
        x,y,r,t=a.box;l,u,v,z=b.box
        size=max(a.pt,b.pt)
        if min(a.pt,b.pt)<size*.79 or not .95*size<u-y<2.15*size:return False
        if not -.65*size<x-l<2.55*size or r-x<5*size or r+size*2<v:return False
        if b.text[:1] in '●•◆■' or (l>x+size and a.text.endswith(('。','！','？','.'))):return False
        if a.text.endswith(('。','！','？','.')) and r<v+size:return False
        return True
    i=j=candidates.index(target)
    while i and linked(candidates[i-1],candidates[i]):i-=1
    while j+1<len(candidates) and linked(candidates[j],candidates[j+1]):j+=1
    return candidates[i:j+1]

def bands(page):
    import pymupdf as mu
    import numpy as np
    w,h=page.rect.width,page.rect.height
    pm=page.get_pixmap(matrix=mu.Matrix(1.6,1.6),colorspace=mu.csGRAY,annots=False)
    a=np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width)
    light=np.percentile(a,85)
    ink=(a<light-26).sum(axis=1)>=max(1,pm.width*.001)
    # Pictures are indivisible even when they contain white stripes.
    composed=page.parent.xref_get_key(page.xref,'XFLayout')[1]=='true'
    for im in page.get_image_info():
        raw_box=mu.Rect(im['bbox']);r=raw_box&page.rect
        if composed and raw_box.height>=h*.75:continue
        if r.height<h*.75 and r.width>w*.14:
            ink[int(r.y0*pm.height/h):int(r.y1*pm.height/h)+1]=True
    y=np.flatnonzero(ink)
    if not len(y):return []
    groups=np.split(y,np.where(np.diff(y)>4)[0]+1)
    return [(max(0,(g[0]-.7)*h/pm.height),min(h,(g[-1]+1.7)*h/pm.height)) for g in groups]

def create(pages,idx,r):
    import pymupdf as mu
    if getattr(r,'cell',None):
        cell=TableCell(pages,idx,r)
        from grid_link import bind_cell
        bind_cell(cell,pages,idx)
        return cell
    if not getattr(r,'flow',False):return ScanLine(pages[idx],r)
    page=pages[idx]
    group=paragraph(page,r)
    with mu.open(stream=raw(page),filetype='pdf') as doc:
        p=doc[0]
        if p.rotation:p.remove_rotation()
        cuts=bands(p)
    # Never move a neighbouring column, table frame or screenshot with a word.
    a,b=group[0].box[1],group[-1].box[3]
    region=[(u,v) for u,v in cuts if v>a+1 and u<b-1]
    if any(not getattr(t,'flow',False) and t not in group and t.box[1]<b-1 and t.box[3]>a+1 for t in cache(page)[key(page)]):
        return ScanLine(page,r)
    if not region or region[0][0]<a-3 or region[-1][1]>b+3:
        return ScanLine(page,r)
    return Body(pages,idx,group,cuts,region)

class Body(ScanLine):
    flowing=True
    def __init__(self,pages,idx,group,cuts,region):
        self.page=pages[idx];self.pages=pages[idx:]
        self.w,self.h=self.page.size()
        self.parts=[];self.positions={};self.text='';self.blank=self.page
        for i,r in enumerate(group):
            if i and self.text[-1].isascii() and r.text[0].isascii() and self.text[-1]!='-':self.text+=' '
            self.positions[i]=len(self.text);self.text+=r.text
            self.parts.append(SimpleNamespace(**dict(vars(r),start=i)))
        self.blank=clear_line(self.page,group)
        self.primary=self.parts[0]
        self.source_pt=self.pt=median(r.pt for r in group)
        self.left=min(r.box[0] for r in group);self.indent=group[0].box[0]-self.left
        self.right=max(r.box[2] for r in group)+.2*self.pt
        if len(group)==1:self.right=max(self.right,self.w-min(self.left,self.w*.1))
        self.right=min(self.w-1,self.right)
        self.top=region[0][0];self.end=region[-1][1]
        self.step=median(b.box[1]-a.box[1] for a,b in zip(group,group[1:])) if len(group)>1 else 1.45*self.pt
        self.step=max(self.step,1.16*self.pt)
        self.cuts=cuts;self.sheets=[];self.plan=None;self.first=0
        self.last_info=ui_text('已更新扫描段落')
    def sheet(self,i):
        import pymupdf as mu
        if i>=len(self.pages):return
        if i<len(self.sheets):return self.sheets[i]
        page=self.pages[i]
        if any(abs(a-b)>.25 for a,b in zip(page.size(),(self.w,self.h))):return
        d=mu.open(stream=raw(self.blank if not i else page),filetype='pdf')
        p=d[0]
        if p.rotation:p.remove_rotation()
        if i and not any((mu.Rect(im['bbox'])&p.rect).get_area()>.7*self.w*self.h for im in p.get_image_info()):return
        cuts=bands(p) if i else [(a,b) for a,b in self.cuts if a>=self.end-.1]
        if i and not cuts:return
        self.sheets.append((d,cuts))
        return d,cuts
    def arrange(self,count):
        margin=min(34,self.h*.047);bottom=self.h-margin
        blocks=[[]];self.plan=[[]];self.first=0
        cursor=self.top
        if self.top>0:blocks[0].append((0,0,self.top,0))
        def advance(height,gap):
            nonlocal cursor
            if cursor+gap+height>bottom and cursor>margin+.1:
                cursor=min(margin,max(0,(self.h-height)/2))
                blocks.append([]);self.plan.append([])
            else:cursor+=gap
            if cursor+height>self.h+.1:raise ValueError(ui_text('对象过高，无法完整移入下一页。'))
            y=cursor;cursor+=height
            return y
        if hasattr(self,'cell'):
            blocks,cursor=self.row_plan(count,margin)
        for n in range(0 if hasattr(self,'cell') else count):
            y=advance(self.pt*1.02,self.step-self.pt*1.02 if n else 0)
            if not n:self.first=len(blocks)-1
            self.plan[-1].append((SimpleNamespace(fresh=True,height=self.pt*1.02,index=n),y))
        used=0
        for i in range(len(self.pages)):
            sheet=self.sheet(i)
            if not sheet:break
            _,cuts=sheet
            if i and len(blocks)==i and cursor>=bottom-self.step:break
            used+=1
            last=self.end
            for j,(a,b) in enumerate(cuts):
                gap=max(0,a-last) if j or not i else max(3,self.step-self.pt)
                if not count and not i and not j and not hasattr(self,'cell'):gap=0
                y=advance(b-a,gap)
                rows=blocks[-1]
                if rows and rows[-1][0]==i and abs(rows[-1][3]-rows[-1][1]-(y-a))<.01 and rows[-1][2]>=self.end-.1:
                    k,u,_,v=rows[-1];rows[-1]=(k,u,b,v)
                else:rows.append((i,a,b,y))
                last=b
            if i and len(blocks)==i+1 and cuts and abs(cursor-cuts[-1][1])<.25:break
        return blocks,used

    def build(self,text):
        from pypdf import PdfReader
        from pypdf import PdfWriter
        import pymupdf as mu
        import numpy as np
        if len(text)>12000:raise ValueError(ui_text('每段最多 12000 字。'))
        from text_style import measure,draw_span
        faces,widths=measure(self,text)
        self.current_widths=widths;self.line_ranges=Paragraph.wrap(self,text,widths)
        if hasattr(self,'grid_binding'):
            from grid_link import update_cell
            return update_cell(self,text,faces,widths)
        self.grid_offset=0
        n=len(self.line_ranges)
        next_top=min([a for a,b in self.cuts if a>=self.end-.1]+[self.h])
        fits=n==1 and self.top+1.14*self.pt<next_top
        if hasattr(self,'cell'):
            self.prepare_cell(widths,faces)
        if (self.fits if hasattr(self,'cell') else n==len(self.parts) and (getattr(self,'resize_ratio',1)==1 or fits)):
            self.plan=[[(SimpleNamespace(fresh=True,height=self.pt,index=i),r.box[1]) for i,r in enumerate(self.parts)]]
            if hasattr(self,'cell'):
                self.plan=[self.entries(0,n,self.cell_y)]
            self.first=0;used=1;background=raw(self.blank)
            moved=None
        else:
            blocks,used=self.arrange(n)
            moved=[[] for _ in blocks]
            # Attach annotations in whitespace to their nearest content band.
            for i in range(used):
                for m in self.pages[i].marks:
                    cy=m.y+m.box()[1]*.5
                    options=[(max(a-cy,cy-b,0),j,y-a) for j,rows in enumerate(blocks) for k,a,b,y in rows if k==i]
                    _,j,dy=min(options,default=(0,min(i,len(blocks)-1),0))
                    moved[j].append(replace(m,y=max(0,min(self.h-m.box()[1],m.y+dy))))
            with mu.open() as out:
                for j,rows in enumerate(blocks):
                    dest=out.new_page(width=self.w,height=self.h)
                    paper=self.sheets[min(j,used-1)][0][0].get_pixmap(matrix=mu.Matrix(.18,.18),annots=False)
                    rgb=np.frombuffer(paper.samples,dtype=np.uint8).reshape(-1,3)
                    tone=np.percentile(rgb,80,axis=0)
                    if tone.min()>145 and tone.min()<253:
                        dest.draw_rect(dest.rect,color=None,fill=tuple(tone/255))
                    for i,a,b,y in rows:
                        d=self.sheets[i][0]
                        clip=mu.Rect(0,a,self.w,b);rect=mu.Rect(0,y,self.w,y+b-a)
                        dest.show_pdf_page(rect,d,0,clip=clip,keep_proportion=False)
                        for link in d[0].get_links():
                            if link['kind']==mu.LINK_URI and link['from'].tl in clip:
                                dest.insert_link(dict(kind=mu.LINK_URI,uri=link['uri'],**{'from':link['from']+(0,y-a,0,y-a)}))

                if hasattr(self,'cell'):self.extend_grid(out)
                background=out.tobytes(garbage=3,deflate=True)
        def draw(c):
            for entries in self.plan:
                for row,y in entries:
                    a,b,indent=self.line_ranges[row.index];x=self.left+indent
                    draw_span(c,text,faces,widths,a,b,x,self.h-y-getattr(row,'em',self.pt)*.85)
                c.showPage()
        layers=PdfReader(BytesIO(make_pdf(self.w,self.h,draw)))
        writer=PdfWriter()
        for j,p in enumerate(PdfReader(BytesIO(background)).pages):
            dst=writer.add_page(p)
            if self.plan[j]:dst.merge_page(layers.pages[j])
        out=BytesIO();writer.write(out)
        src=Source(data=out.getvalue())
        pages=[]
        for j,page in enumerate(src.pages()):
            old=self.pages[min(j,used-1)]
            pages.append(replace(page,marks=old.marks if moved is None else tuple(moved[j]),stamp=old.stamp,folio=old.folio))
        if n:
            areas={j:(entries[0][1],entries[-1][1]+entries[-1][0].height,entries[0][0].index)
                for j,entries in enumerate(self.plan) if entries}
            src.initial_marks=tuple(pg.marks for pg in pages)
            src.font_choices=self.fonts
            saved=copy(self);saved.pages=self.pages[:used];saved.sheets=[]
            src.continuation=(tuple(saved.pages),saved,text,areas,list(self.line_ranges))
        return pages,used


class TableCell(Body):
    """Keep the original scan for all neighbours; extend only the blank ruling."""
    def __init__(self,pages,idx,r):
        import pymupdf as mu
        page=pages[idx]
        self.cell=mu.Rect(r.cell);self.grid=mu.Rect(r.grid)
        group=sorted([a for a in cache(page)[key(page)] if getattr(a,'cell',None)==r.cell],
                     key=lambda a:(round(a.box[3]/3),a.box[0]))
        with mu.open(stream=raw(page),filetype='pdf') as d:
            if d[0].rotation:d[0].remove_rotation()
            cuts=bands(d[0])
        super().__init__(pages,idx,group,cuts,[tuple((self.cell.y0,self.cell.y1))])
        self.pad=min(5,self.cell.height*.16,self.cell.width*.08)
        self.left=self.cell.x0+self.pad;self.right=self.cell.x1-self.pad
        self.indent=0;self.step=self.pt*1.28
        self.center=not r.text or abs((r.box[0]+r.box[2])-(self.cell.x0+self.cell.x1))<max(6,self.cell.width*.18)
        self.top=self.cell.y0+self.pad
        self.end=self.cell.y1-min(3,self.pad*.8)
        # Split the trailing grid only at boundaries not crossed by merged cells.
        tail=max([self.grid.y1+1.5]+[b for a,b in cuts if a<self.grid.y1+1 and b>self.grid.y1-3])
        tail=min(self.h,tail)
        breaks=[self.end]+[v for v in r.breaks if self.cell.y1+1<v<self.grid.y1-1]+[tail]
        self.cuts=list(zip(breaks,breaks[1:]))+[(max(a,tail),b) for a,b in cuts if b>tail+.2]
        self.last_info=ui_text('已更新单元格')
        self.floor=self.end
        if any(getattr(a,'live',False) for a in group) or len(group)>1:
            self.floor=self.clearance()
    def clearance(self):
        # Measure how much of the original row is blank after clearing this cell.
        # Compare full-width stripes, retaining any neighbour text, rules or pictures.
        import pymupdf as mu
        import numpy as np
        with mu.open(stream=raw(self.blank),filetype='pdf') as d:
            p=d[0];y0=self.cell.y0
            pm=p.get_pixmap(matrix=mu.Matrix(2,2),clip=mu.Rect(0,y0,self.w,self.end),annots=False)
            rgb=np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width,3).astype(np.int16)
            if len(rgb)<14:return self.end
            ref=np.median(rgb[-4:],axis=0)
            ink=(np.abs(rgb-ref).max(axis=2)>32).sum(axis=1)
            active=np.flatnonzero(ink>=3)
            bottom=(pm.y+int(active[-1])+1)/2 if len(active) else y0
            return min(self.end,max(y0+self.source_pt*1.7,bottom+5))

    def prepare_cell(self,widths,faces):
        if max(widths,default=0)>self.right-self.left+.1:
            raise ValueError(ui_text('字号超过单元格宽度，请缩小字号。'))
        if self.center:
            self.line_ranges=[(a,b,max(0,(self.right-self.left-sum(widths[a:b]))/2))
                              for a,b,_ in self.line_ranges]
        self.em=[max((faces[i][1] for i in range(a,b)),default=self.source_pt) for a,b,_ in self.line_ranges]
        total=self.height_for(len(self.line_ranges))
        old=self.cell.height
        self.keep=max(self.floor,self.cell.y0+total+self.pad*2-(self.cell.y1-self.end))
        self.shrink=self.end-self.keep>4 and total<old*.83
        self.fits=total+2*self.pad<=old and not self.shrink
        self.cell_y=self.cell.y0+max(self.pad,(self.cell.height-total)*.5)
        self.extras=[]
    def height_for(self,n,first=0):
        return sum(self.em[first:first+n])*1.28-self.em[first+n-1]*.22 if n else 0
    def entries(self,first,count,y):
        entries=[]
        for k in range(first,first+count):
            em=self.em[k]
            entries.append((SimpleNamespace(fresh=True,height=em*1.06,index=k,em=em),y))
            y+=em*1.28
        return entries
    def row_plan(self,count,margin):
        start=self.cell.y0;stop=self.h-margin
        if self.shrink:
            self.first=0
            h=self.keep-start+self.cell.y1-self.end
            self.plan=[self.entries(0,count,start+(h-self.height_for(count))*.5)]
            return [[(0,0,self.keep,0)]],self.keep
        blocks=[[]];self.plan=[[]];self.first=0
        # A bottom border and a continuation row must fit under the final line.
        minimum=self.end-start
        y=start
        height=self.height_for(count)+self.pad*2
        safe_start=any(abs(v-start)<1 for v in self.primary.breaks)
        if safe_start and y+height>stop and height<=stop-margin and start>margin+5:
            cut=start-1
            blocks[0].append((0,0,cut,0));blocks.append([(0,cut,self.end,margin)])
            self.plan.append([]);self.first=1;y=margin+1
        else:
            blocks[0].append((0,0,self.end,0))
        i=0
        while i<count:
            n=0;used=0
            while i+n<count and y+used+self.em[i+n]*1.06+2*self.pad+3<=stop:
                used+=self.em[i+n]*1.28;n+=1
            if not n:raise ValueError(ui_text('行高超出本页可用空间，请减小字号。'))
            self.plan[-1]=self.entries(i,n,y+self.pad)
            bottom=y+self.height_for(n,i)+self.pad*2-(self.cell.y1-self.end)
            edge=y+minimum if i==0 else y
            bottom=max(bottom,edge)
            if bottom>edge:self.extras.append((len(blocks)-1,edge,bottom,i>0,i+n<count))
            i+=n
            if i<count:
                blocks.append([]);self.plan.append([]);y=margin
        return blocks,bottom
    def extend_grid(self,out):
        import pymupdf as mu
        if not self.extras:return
        page=self.sheets[0][0][0]
        l=max(0,self.grid.x0-4);r=min(self.w,self.grid.x1+4)
        # Sample a thin line just above the original horizontal rule, including
        # the vertical strokes, cell fills and paper texture.
        strip=mu.Rect(l,self.end-.55,r,self.end+.1)
        img=page.get_pixmap(matrix=mu.Matrix(4,4),clip=strip,annots=False)
        data=img.tobytes('png')
        for j,y,b,top,bottom in self.extras:
            dest=out[j]
            dest.insert_image(mu.Rect(l,y,r,b),stream=data,keep_proportion=False)
            for edge,show in ((y,top),(b,bottom)):
                if show:dest.draw_line((self.grid.x0,edge),(self.grid.x1,edge),width=.55,color=(.36,.39,.45))


