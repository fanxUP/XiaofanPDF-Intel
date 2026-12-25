from languages import ui_text
"""Grid geometry in displayed PDF points. Only commit a complete rectangular partition."""
from dataclasses import dataclass,replace
from itertools import accumulate
from copy import deepcopy
from statistics import median
from bisect import bisect_right
from scan_edit import raw,Source
from scan_flow import bands

@dataclass
class Tile:
    x:int
    y:int
    ex:int
    ey:int
    pieces:list
    fill:tuple=(1.,1.,1.)
    def bounds(self):
        return self.x,self.y,self.ex,self.ey
    def intersects(self,b):
        x,y,u,v=b
        return x<self.ex and y<self.ey and u>self.x and v>self.y

def offsets(sizes,start=0):
    return list(accumulate(sizes,initial=start))

class Table:
    def __init__(self,grid,scan):
        import pymupdf as mu
        self.x,self.y=grid.xs[0],grid.ys[0]
        self.box=mu.Rect(self.x,self.y,grid.xs[-1],grid.ys[-1])
        self.sizes=[[b-a for a,b in zip(seq,seq[1:])] for seq in (grid.xs,grid.ys)]
        self.scan=scan;self.tiles=[]
        self.fragments=[tuple(self.box)];self.minimum=self.sizes[1].copy()
        self.header=1;self.link=None;self.ruled=grid.ruled;self.continued=False
        for c in grid.cells:
            bg=tuple(b/255 for b in bytes.fromhex(c.bg or 'ffffff'))
            self.tiles.append(Tile(c.x,c.y,c.ex,c.ey,[(0,0,c.ex-c.x,c.ey-c.y,tuple(c.box))],bg))
        self.check()
    def check(self):
        w,h=map(len,self.sizes)
        if not w or not h or w*h>12000:raise ValueError(ui_text('请至少保留一行一列，表格不超过 12000 格。'))
        self.owners={}
        for t in self.tiles:
            if not (0<=t.x<t.ex<=w and 0<=t.y<t.ey<=h):raise ValueError(ui_text('单元格超出表格。'))
            for y in range(t.y,t.ey):
                for x in range(t.x,t.ex):
                    if (x,y) in self.owners:raise ValueError(ui_text('单元格重叠，已保留原表。'))
                    self.owners[x,y]=t
        if len(self.owners)!=w*h:raise ValueError(ui_text('格线不完整，已保留原表。'))
    def expand(self,a,b):
        x,y=min(a[0],b[0]),min(a[1],b[1]);u,v=max(a[0],b[0])+1,max(a[1],b[1])+1
        while True:
            bounds=x,y,u,v
            for t in self.tiles:
                if t.intersects(bounds):x,y,u,v=min(x,t.x),min(y,t.y),max(u,t.ex),max(v,t.ey)
            if bounds==(x,y,u,v):return bounds
    def resize(self,axis,k,delta,limit):
        sizes=self.sizes[axis]
        if k==0:
            if axis:raise ValueError(ui_text('请拖动该行的下边线。'))
            delta=max(-self.x,min(delta,sizes[0]-14))
            self.x+=delta;sizes[0]-=delta
            return
        delta=max(12-sizes[k-1],delta)
        if axis==0:
            if k<len(sizes):
                delta=min(delta,sizes[k]-14);sizes[k]-=delta
            else:delta=min(delta,limit-self.x-sum(sizes))
        sizes[k-1]+=delta
        if axis:self.minimum[k-1]=sizes[k-1]
    def insert(self,axis,k,split=None):
        sizes=self.sizes[axis]
        value=median(sizes) if split is None else sizes[k-1]/2
        if split is not None:
            if value<10:raise ValueError(ui_text('单元格太小，请先拉宽或拉高。'))
            sizes[k-1]=value
        sizes.insert(k,value)
        if axis:
            if split is not None:self.minimum[k-1]=value
            self.minimum.insert(k,value)
            if k<self.header or (split and k==self.header):self.header+=1
        if not axis and split is None:
            scale=(sum(sizes)-value)/sum(sizes)
            if min(sizes)*scale<9:raise ValueError(ui_text('列宽不足，请先加宽表格。'))
            sizes[:]=[s*scale for s in sizes]
        start,end=('y','ey') if axis else ('x','ex')
        for t in self.tiles:
            lo,hi=getattr(t,start),getattr(t,end)
            if lo>=k:setattr(t,start,lo+1)
            if hi>k or (split is not None and hi==k and t is not split):
                setattr(t,end,hi+1)
        self.fill_gaps(axis)
    def fill_gaps(self,axis):
        used={(x,y) for t in self.tiles for x in range(t.x,t.ex) for y in range(t.y,t.ey)}
        for x in range(len(self.sizes[0])):
            for y in range(len(self.sizes[1])):
                if (x,y) not in used:
                    neighbours=[t.fill for t in self.tiles if (t.x<=x<t.ex and (y==t.ey or y+1==t.y) if axis else t.y<=y<t.ey and (x==t.ex or x+1==t.x))]
                    fill=neighbours[0] if neighbours and all(bg==neighbours[0] for bg in neighbours) else (1.,1.,1.)
                    self.tiles.append(Tile(x,y,x+1,y+1,[],fill))
        self.check()
    def remove(self,axis,i,j):
        sizes=self.sizes[axis]
        if j-i==len(sizes):raise ValueError(ui_text('请至少保留一行一列。'))
        total=sum(sizes);del sizes[i:j]
        if not axis:sizes[:]=[v*total/sum(sizes) for v in sizes]
        def move(k):return k-min(j-i,max(0,k-i))
        if axis:del self.minimum[i:j];self.header=move(self.header)
        for t in self.tiles:
            if axis:t.y,t.ey=move(t.y),move(t.ey)
            else:t.x,t.ex=move(t.x),move(t.ex)
        self.tiles=[t for t in self.tiles if t.x<t.ex and t.y<t.ey]
        self.check()
    def merge(self,selection):
        x,y,u,v=selection
        cells=[t for t in self.tiles if t.intersects(selection)]
        if len(cells)<2:raise ValueError(ui_text('请先拖选相邻单元格。'))
        if any(getattr(t,'fragmented',False) for t in cells):
            raise ValueError(ui_text('请先缩短跨页单元格，避免合并时丢失续页文字。'))
        parts=[]
        for t in sorted(cells,key=lambda t:(t.y,t.x)):
            for i,j,k,l,src in t.pieces:
                parts.append((i+t.x-x,j+t.y-y,k+t.x-x,l+t.y-y,src))
        self.tiles=[t for t in self.tiles if not t.intersects(selection)]
        self.tiles.append(Tile(x,y,u,v,parts,self.owners[x,y].fill));self.check()
    def split(self,selection,axis=None):
        x,y,u,v=selection;t=self.owners[x,y]
        if t.bounds()!=selection:raise ValueError(ui_text('请选择一个单元格。'))
        if axis is not None and (t.ex-t.x,t.ey-t.y)[axis]==1:
            self.insert(axis,(t.ex,t.ey)[axis],t)
            return
        if axis is None and (u-x,v-y)==(1,1):raise ValueError(ui_text('请选择拆为两列或两行。'))
        self.tiles.remove(t)
        for j in range(y,v,v-y if axis==0 else 1):
            for i in range(x,u,u-x if axis==1 else 1):
                ex=u if axis==1 else i+1;ey=v if axis==0 else j+1
                pieces=[(0,0,ex-i,ey-j,src) for a,b,c,d,src in t.pieces if i<=x+a<ex and j<=y+b<ey]
                item=Tile(i,j,ex,ey,pieces,t.fill)
                if i==x and j==y and hasattr(t,'content'):
                    item.content=t.content
                    if hasattr(t,'names'):item.names=t.names
                    item.fragmented=getattr(t,'fragmented',False)
                self.tiles.append(item)
        self.check()

def open_page(pg):
    import pymupdf as mu
    d=mu.open(stream=raw(pg),filetype='pdf')
    if d[0].rotation:d[0].remove_rotation()
    return d

def detect(page):
    import pymupdf as mu
    import numpy as np
    from ocr_local import Frame
    from office_export import lines
    from word_regions import tables
    with open_page(page) as d:
        p=d[0];spans=[s for _,row in lines(p) for s in row]
        saved=geometry(p)
        maps=[Table(saved[1],not spans)] if saved else []
        if saved:
            from grid_link import read_link
            read_link(p,maps[0])
            from cell_flow import read_flow
            try:read_flow(p,maps[0])
            except (ValueError,IndexError,TypeError,KeyError,AttributeError,OverflowError):maps[0].continued=False
        for it in tables(p,spans,p.get_drawings(),0):
            if not any(it.rect.intersects(t.box) for t in maps):maps.append(Table(it.data,False))
        frame=Frame(p,p.rect,False,recognize=False)
        for box,g in frame.grids(empty=True):
            if any(box.intersects(t.box) for t in maps):continue
            if box.width>42 and box.height>22:maps.append(Table(g,True))
        from grid_infer import infer
        from scan_edit import cache,key
        from word_regions import Grid,Cell
        cached=cache(page).get(key(page))
        for s in cached or ():
            if not getattr(s,'plain',None):continue
            xs,ys=s.plain
            if any(mu.Rect(s.grid).intersects(t.box) for t in maps):continue
            g=Grid(xs,ys,[Cell(x,y,x+1,y+1,mu.Rect(a,b,xs[x+1],ys[y+1]))
                          for x,a in enumerate(xs[:-1]) for y,b in enumerate(ys[:-1])],False)
            maps.append(Table(g,not spans))
        ocr=[]
        if not cached and not maps and p.get_image_info():
            from ocr_local import infer as recognize
            import cv2
            for pts,text,conf in recognize(frame.im):
                if conf<.65:continue
                x,y,w,h=cv2.boundingRect(np.array(pts,np.int32))
                ocr.append(frame.span((x,y,x+w,y+h),text,conf))
        for rect,g in infer(p,ocr,[t.box for t in maps]):maps.append(Table(g,not spans))
        return maps

class Region:
    def __init__(self,table,first=0,last=None,y=None):
        import pymupdf as mu
        self.table=table;self.first=first;self.repeat=None
        self.last=len(table.sizes[1]) if last is None else last
        self.xs=offsets(table.sizes[0],table.x)
        self.ys=offsets(table.sizes[1][first:self.last],table.y if y is None else y)
        self.box=mu.Rect(self.xs[0],self.ys[0],self.xs[-1],self.ys[-1])
    def cell(self,x,y):
        return (min(len(self.xs)-2,max(0,bisect_right(self.xs,x)-1)),
                self.first+min(len(self.ys)-2,max(0,bisect_right(self.ys,y)-1)))
    def rect(self,b):
        import pymupdf as mu
        x,y,u,v=b
        return mu.Rect(self.xs[x],self.ys[y-self.first],self.xs[u],self.ys[v-self.first])
    def edge(self,x,y,tol):
        t=self.table.owners[self.cell(x,y)]
        a=self.rect(t.bounds())
        dist,axis,k=min((abs(x-a.x0),0,t.x),(abs(x-a.x1),0,t.ex),
                        (abs(y-a.y0),1,t.y),(abs(y-a.y1),1,t.ey))
        if dist<=tol and (axis==0 or k>self.first):return axis,k

def isolated(doc,clip):
    # Our exported native cells are independent form streams. Copy just the
    # objects inside this cell, avoiding a full-page redaction for every keypress.
    import pymupdf as mu
    import re
    if not hasattr(doc,'cell_forms'):
        doc.cell_forms=None
        p=doc[0]
        if doc.xref_get_key(p.xref,'XFLink')[0]!='string':return
        refs={name:(xref,mu.Rect(box)*p.transformation_matrix) for xref,name,parent,box in p.get_xobjects() if not parent}
        forms=[]
        for ref in p.get_contents():
            data=doc.xref_stream(ref)
            m=re.fullmatch(rb'\s*q\s+/(fzFrm\d+)\s+Do\s+Q\s*',data)
            if m and m[1].decode() in refs:
                name=m[1].decode()
                forms.append((ref,name,*refs[name]))
            elif b' Do' in data or b'BT' in data or b'BI' in data:return
        doc.cell_forms=forms
        doc.cell_data=doc.tobytes()
    if doc.cell_forms is None:return
    hits=[f for f in doc.cell_forms if f[-1].intersects(clip)]
    if not hits or any(not (clip+(-2,-2,2,2)).contains(f[-1]) for f in hits):return
    sub=mu.open(stream=doc.cell_data,filetype='pdf')
    key=sub[0].xref
    sub.xref_set_key(key,'Contents','['+' '.join(f'{ref} 0 R' for ref,*_ in hits)+']')
    sub.xref_set_key(key,'Resources','<</XObject <<'+' '.join(f'/{name} {xref} 0 R' for _,name,xref,_ in hits)+'>>>>')
    return sub

def place_slice(dst,doc,clip,target,has_text):
    import pymupdf as mu
    if clip.is_empty or target.is_empty:return
    if has_text:
        small=isolated(doc,clip)
        if small is not None:
            with small:dst.show_pdf_page(target,small,0,clip=clip,keep_proportion=False)
            return
        # Physically exclude glyphs outside the slice, including deleted cells.
        with mu.open() as sub:
            sub.insert_pdf(doc,from_page=0,to_page=0,links=False,annots=False)
            sub[0].clip_to_rect(clip)
            if sub[0].get_contents():
                dst.show_pdf_page(target,sub,0,clip=clip,keep_proportion=False)
    else:
        dst.show_pdf_page(target,doc,0,clip=clip,keep_proportion=False)

def draw_table(dst,region,docs,flags):
    import pymupdf as mu
    import numpy as np
    table=region.table
    borders=dst.new_shape()
    from grid_wrap import render
    cache={}
    for t in table.tiles:
        if not region.first<=t.y<region.last:continue
        r=region.rect(t.bounds())
        dst.draw_rect(r,color=None,fill=t.fill)
        from cell_flow import layout_for
        layout=layout_for(region,t)
        if getattr(region,'continued',False) and t.y==region.first and (t.x,t.y) not in region.local:
            layout=(0,[],None)
        if layout:render(dst,docs,t,r,layout)
        for a,b,u,v,old in ([] if layout else t.pieces):
            i=old[0] if len(old)==5 else 0
            doc=docs[i];has_text=flags[i];source=doc[0]
            if i not in cache:
                cache[i]=[mu.Rect(s['bbox']) for block in source.get_text('dict',flags=0)['blocks']
                    for line in block.get('lines',[]) for s in line['spans']]
            glyphs=cache[i]
            origin=mu.Rect(old[-4:])
            # Keep the cell's native objects including pictures and embedded glyphs.
            pad=min(min(origin.width,origin.height)*.09,2.1 if table.scan else 1.55)
            crop=origin+(pad,pad,-pad,-pad)
            if len(t.pieces)==1:area=r
            else:
                nx=max(t.ex-t.x,max(k[2] for k in t.pieces))
                ny=max(t.ey-t.y,max(k[3] for k in t.pieces))
                area=mu.Rect(r.x0+r.width*a/nx,r.y0+r.height*b/ny,r.x0+r.width*u/nx,r.y0+r.height*v/ny)
            if crop.width>area.width-1 or crop.height>area.height-1:
                # Consume padding before shrinking glyphs. Keep original-size content
                # aligned with its previous position whenever the column permits it.
                pm=source.get_pixmap(matrix=mu.Matrix(2,2),clip=crop,annots=False)
                samples=np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width,3)
                tone=np.median(samples[::2,::2].reshape(-1,3),axis=0)
                ys,xs=np.where(np.max(np.abs(samples-tone),axis=2)>26)
                if len(xs):
                    ink=mu.Rect((pm.x+xs.min())/2-1,(pm.y+ys.min())/2-1,(pm.x+xs.max()+1)/2+1,(pm.y+ys.max()+1)/2+1)
                    for g in glyphs:
                        if (g.tl+g.br)*.5 in origin:ink|=g
                    ink&=crop
                    def fit(lo,hi,a,b,space):
                        size=min(hi-lo,max(space-1,b-a))
                        new=max(lo,min(hi-size,max(b-size,min(a,(hi+lo-size)*.5))))
                        return new,new+size
                    x0,x1=fit(crop.x0,crop.x1,ink.x0,ink.x1,area.width)
                    y0,y1=fit(crop.y0,crop.y1,ink.y0,ink.y1,area.height)
                    crop=mu.Rect(x0,y0,x1,y1)
            factor=min(1,(area.width-1)/crop.width,(area.height-1)/crop.height)
            if factor<=0:raise ValueError(ui_text('单元格过窄，请加宽后再试。'))
            mid=(area.tl+area.br)*.5
            d=mu.Point(crop.width*factor/2,crop.height*factor/2)
            target=mu.Rect(mid-d,mid+d)
            if not has_text or (not any((g.tl+g.br)*.5 in origin for g in glyphs) and table.scan):
                pm=source.get_pixmap(matrix=mu.Matrix(3,3),clip=crop,annots=False)
                dst.insert_image(target,stream=pm.tobytes('png'),keep_proportion=False)
            else:
                place_slice(dst,doc,crop,target,has_text)
        borders.draw_rect(r)
    if table.ruled:borders.finish(width=.65,color=(.33,.38,.45));borders.commit()

def compose(pages,table):
    import pymupdf as mu
    import numpy as np
    w,h=pages[0].size();margin=min(28,h*.04)
    left,top,right,end=table.box
    dst=mu.open()
    docs=[];slices=[];regions=[]
    def add():
        dst.new_page(width=w,height=h);slices.append([]);regions.append(None)
    def take(i,a,b,y,x=0,r=w):
        if b<=a or r<=x:return
        parts=slices[-1]
        if parts and parts[-1][0]==i and abs((parts[-1][3]-parts[-1][1])-(y-a))<.01 and parts[-1][4:]==(x,r):
            _,a,_,y,_,_=parts.pop()
        parts.append((i,a,b,y,x,r))
    add()
    from grid_link import header_end
    from grid_wrap import prepare
    import uuid,json
    count=len(table.fragments);tail=count-1
    docs=[open_page(pg) for pg in pages[:count]]
    prepare(table,docs)
    heights=table.sizes[1]
    table.header=header_end(table,table.header)
    head=table.header
    repeat=sum(heights[:head])
    start=max(0,top-1.2);end=table.fragments[-1][3];finish=min(h,end+1.2)
    cuts=bands(docs[tail][0])
    if table.scan:
        for a,b in (cuts if not tail else bands(docs[0][0])):
            if a<=top<=b and top-a<7:start=min(start,a)
        for a,b in cuts:
            if a<=end<=b and b-end<7:finish=max(finish,b)
    take(0,0,start,0)
    if not tail:
        take(0,start,finish,start,0,max(0,left-1.3))
        take(0,start,finish,start,min(w,right+1.3),w)
    from cell_flow import paginate
    cursor=paginate(table,h,margin,add,regions)
    head=table.header
    changed=cursor-end+(len(regions)-count)*h
    if abs(changed)<.01:
        take(tail,finish,h,finish)
    else:
        for i in range(tail,len(pages)):
            page=pages[i]
            if i>tail:
                if len(regions)==i and (cursor>h-margin-12 or changed>0):break
                if any(abs(a-b)>.2 for a,b in zip(page.size(),(w,h))):break
                d=open_page(page);cuts=bands(d[0])
                if not cuts:d.close();break
                docs.append(d)
            prev=end if i==tail else None
            for a,b in cuts:
                if i==tail:
                    if b<=finish+.5:continue
                    a=max(finish,a)
                gap=7 if prev is None else max(0,a-prev)
                if cursor+gap+b-a>h-margin and cursor>margin:
                    add();cursor=min(margin,max(0,(h-b+a)/2))
                else:cursor+=gap
                take(i,a,b,cursor)
                cursor+=b-a;prev=b
            if i>tail and len(regions)==i+1 and abs(cursor-cuts[-1][1])<.2:break
    uid=uuid.uuid4().hex;part=0;total=sum(bool(r) for r in regions)
    has_text=[bool(d[0].get_text().strip()) for d in docs]
    marks=[[] for _ in regions]
    for j,parts in enumerate(slices):
        dest=dst[j]
        dst.xref_set_key(dest.xref,'XFLayout','true')
        for i,a,b,y,x,r in parts:
            clip=mu.Rect(x,a,r,b)
            pm=docs[i][0].get_pixmap(clip=clip,annots=False)
            if pm.width and pm.height and np.any(np.frombuffer(pm.samples,np.uint8)<255):
                place_slice(dest,docs[i],clip,mu.Rect(x,y,r,y+b-a),has_text[i])
            for link in docs[i][0].get_links():
                if link['kind']==mu.LINK_URI and link['from'].tl in clip:
                    dest.insert_link({'kind':mu.LINK_URI,'uri':link['uri'],'from':link['from']+(0,y-a,0,y-a)})
        region=regions[j]
        if region:
            items=[];ys=[];mins=[]
            for piece in ([region.repeat,region] if region.repeat else [region]):
                draw_table(dest,piece,docs,has_text)
                shift=len(mins)-piece.first
                mins.extend(min(m,b-a) for m,a,b in zip(table.minimum[piece.first:piece.last],piece.ys,piece.ys[1:]))
                ys.extend(piece.ys[1:] if ys else piece.ys)
                items.extend([c.x,c.y+shift,c.ex,c.ey+shift,''.join('%02x'%round(v*255) for v in c.fill)]
                             for c in table.tiles if piece.first<=c.y<piece.last)
            dst.xref_set_key(dest.xref,'XFGrid',mu.get_pdf_str(json.dumps([region.xs,ys,items])))
            dst.xref_set_key(dest.xref,'XFLink',mu.get_pdf_str(json.dumps([uid,part,total,head,mins])))
            from cell_flow import save_flow
            save_flow(dest,region)
            part+=1
    for i in range(len(docs)):
        for m in pages[i].marks:
            cy=m.y+m.box()[1]/2;cx=m.x+m.box()[0]/2
            options=[(max(0,a-cy,cy-b),j,y-a) for j,parts in enumerate(slices)
                    for k,a,b,y,l,r in parts if k==i and l<=cx<=r]
            _,j,dy=min(options,default=(0,min(i,len(regions)-1),0))
            marks[j].append(replace(m,y=min(h-m.box()[1],max(0,m.y+dy))))
    src=Source(data=dst.tobytes(garbage=4,deflate=True))
    output=[]
    for j,page in enumerate(src.pages()):
        template=pages[min(j,len(docs)-1)]
        output.append(replace(page,marks=tuple(marks[j]),stamp=template.stamp,folio=template.folio))
    src.grid_state=(table,regions,tuple(pages[:len(docs)]),tuple(p.marks for p in output))
    for d in docs:d.close()
    dst.close()
    return output,len(docs)

def geometry(p):
    # The page stores no text here, only the checked cell boundaries.
    import pymupdf as mu
    import json
    from word_regions import Cell,Grid
    try:
        kind,data=p.parent.xref_get_key(p.xref,'XFGrid')
        if kind!='string' or len(data)>600000:return
        xs,ys,items=json.loads(data)
        if not (1<(len(xs)*len(ys))<=24500 and len(items)<=12000):return
        for seq,limit in [(xs,p.rect.width),(ys,p.rect.height)]:
            if not 2<=len(seq)<=1201 or not 0<=seq[0]<seq[-1]<=limit+.1:return
            if not all(b-a>=2 for a,b in zip(seq,seq[1:])):return
        g=Grid(xs,ys,[])
        for x,y,u,v,fill in items:
            if not (0<=x<u<len(xs) and 0<=y<v<len(ys)):return
            if not isinstance(fill,str) or len(fill)!=6:return
            bytes.fromhex(fill)
            g.cells.append(Cell(x,y,u,v,mu.Rect(xs[x],ys[y],xs[u],ys[v]),bg=fill))
        if g.index() and len(g.owners)==(len(xs)-1)*(len(ys)-1):
            return mu.Rect(xs[0],ys[0],xs[-1],ys[-1]),g
    except Exception:return

