from languages import ui_text
"""Reconstruct a logical table without embedding source pages or hidden text."""
import json
from copy import deepcopy
from grid_edit import detect, Region, offsets, open_page

def maps(page):
    store=page.src.__dict__.setdefault('grid_maps',{})
    key=page.index,page.rot
    if key not in store:store[key]=detect(page)
    return store[key]

def read_link(p,t):
    try:
        kind,value=p.parent.xref_get_key(p.xref,'XFLink')
        if kind!='string' or len(value)>40000:return
        uid,num,count,head,mins=json.loads(value)
        if not isinstance(uid,str) or len(uid)!=32 or any(type(i)!=int for i in (num,count,head)):return
        if not (0<=num<count<=12000 and 0<=head<=len(t.sizes[1])):return
        if len(mins)!=len(t.sizes[1]) or not all(2<=a<=b+.1 for a,b in zip(mins,t.sizes[1])):return
        if any(c.y<head<c.ey for c in t.tiles):return
        t.link=(uid,num,count);t.header=head;t.minimum=mins
    except (TypeError,ValueError,KeyError,OverflowError):pass

def aligned(a,b):
    return len(a.sizes[0])==len(b.sizes[0]) and all(abs(x-y)<3.5 for x,y in zip(offsets(a.sizes[0],a.x),offsets(b.sizes[0],b.x)))

def clear(pg,t,before):
    import pymupdf as mu
    import numpy as np
    key='above' if before else 'below'
    if hasattr(t,key):return getattr(t,key)
    with open_page(pg) as doc:
        p=doc[0];r=p.rect
        clip=mu.Rect(0,0,r.width,t.y-2) if before else mu.Rect(0,t.box.y1+2,r.width,r.height)
        def empty(box):
            if box.is_empty:return True
            pm=p.get_pixmap(clip=box,colorspace=mu.csGRAY)
            a=np.frombuffer(pm.samples,np.uint8)
            return not len(a) or np.count_nonzero(a<min(215,np.median(a)-32))<5
        ok=empty(clip) and empty(mu.Rect(0,t.y,t.x-2,t.box.y1)) and empty(mu.Rect(t.box.x1+2,t.y,r.width,t.box.y1))
    setattr(t,key,ok)
    return ok

def continuation(p,a,q,b):
    if any(abs(i-j)>.2 for i,j in zip(p.size(),q.size())) or not aligned(a,b):return False
    if a.link or b.link:
        if not (a.link and b.link and a.link[0]==b.link[0] and a.link[1]+1==b.link[1] and a.link[2]==b.link[2] and a.header==b.header):return False
    elif a.ruled!=b.ruled or a.box.y1<p.size()[1]*.78 or b.y>q.size()[1]*.22:return False
    return clear(p,a,False) and clear(q,b,True)

def header_end(t,n):
    while n:
        k=max([n]+[c.ey for c in t.tiles if c.y<n<c.ey])
        if k==n:break
        n=k
    return n

def duplicate(p,a,q,b):
    import pymupdf as mu
    import numpy as np
    if a.link:return a.header
    with open_page(p) as d,open_page(q) as e:
        match=0
        for n in range(min(5,len(a.sizes[1]),len(b.sizes[1])-1)):
            boxes=[]
            for t in (a,b):
                top=t.y+sum(t.sizes[1][:n])
                boxes.append(mu.Rect(t.x+2,top+2,t.box.x1-2,top+t.sizes[1][n]-2))
            if abs(boxes[0].height-boxes[1].height)>3:break
            def label(doc,r):return ''.join(doc[0].get_text(clip=r).split())
            s,z=label(d,boxes[0]),label(e,boxes[1])
            if s or z:
                if not s or s!=z:break
            else:
                import cv2
                def mask(doc,r):
                    pm=doc[0].get_pixmap(clip=r,colorspace=mu.csGRAY)
                    arr=cv2.resize(np.frombuffer(pm.samples,np.uint8).reshape(pm.height,pm.width),(400,32))
                    return abs(arr.astype(float)-np.median(arr))>55
                x,y=mask(d,boxes[0]),mask(e,boxes[1])
                if x.sum()<80 or (x^y).sum()>.18*(x|y).sum():break
                cuts=[round(400*(v-a.x)/a.box.width) for v in offsets(a.sizes[0],a.x)]
                if any((x[:,l+3:r-3]^y[:,l+3:r-3]).sum()>.26*max(8,(x[:,l+3:r-3]|y[:,l+3:r-3]).sum()) for l,r in zip(cuts,cuts[1:])):break
            if header_end(a,n+1)==header_end(b,n+1)==n+1:match=n+1
        return match

def linked(pages,idx,local):
    start=end=idx;parts=[local]
    while start and (parts[0].link or parts[0].y<=pages[start].size()[1]*.22):
        item=next((t for t in maps(pages[start-1]) if continuation(pages[start-1],t,pages[start],parts[0])),None)
        if not item:break
        start-=1;parts.insert(0,item)
    while end+1<len(pages) and (parts[-1].link or parts[-1].box.y1>=pages[end].size()[1]*.78):
        item=next((t for t in maps(pages[end+1]) if continuation(pages[end],parts[-1],pages[end+1],t)),None)
        if not item:break
        end+=1;parts.append(item)
    if len(parts)==1:return Region(local)
    t=deepcopy(parts[0]);t.fragments=[tuple(k.box) for k in parts]
    for c in t.tiles:c.pieces=[(*s[:-1],(0,*s[-1])) for s in c.pieces]
    spans=[(0,len(t.sizes[1]),0)]
    prefixes={}
    for i,b in enumerate(parts[1:],1):
        skip=duplicate(pages[start],parts[0],pages[start+i],b)
        if skip>=len(b.sizes[1]):return Region(local)
        if skip:t.header=skip
        join=int(bool(b.continued and b.link and parts[i-1].link))
        first=len(t.sizes[1])-join
        if join:
            from cell_flow import combine
            for cell in b.tiles:
                if cell.y!=skip:continue
                master=next(c for c in t.tiles if c.y==first and c.x==cell.x)
                if i==idx-start:prefixes[cell.x]=len(master.content[0]) if hasattr(master,'content') else 0
                combine(master,cell)
                if hasattr(master,'content'):master.fragmented=True
        t.sizes[1].extend(b.sizes[1][skip+join:]);t.minimum.extend(b.minimum[skip+join:])
        for c in deepcopy(b.tiles):
            if c.y<skip+join:continue
            c.y+=first-skip;c.ey+=first-skip
            c.pieces=[(*s[:-1],(i,*s[-1])) for s in c.pieces];t.tiles.append(c)
        spans.append((first,len(t.sizes[1]),skip))
    t.check()
    first,last,skip=spans[idx-start]
    r=Region(t,first,last,local.y+sum(local.sizes[1][:skip]))
    r.start=start;r.prefixes=prefixes
    r.ys=offsets(local.sizes[1][skip:],r.ys[0]);r.box.y1=r.ys[-1]
    if skip:r.repeat=Region(t,0,skip,local.y)
    return r


def bind_cell(editor,pages,idx):
    # Map an on-page OCR/native cell to its master row, including a header copy.
    for t in maps(pages[idx]):
        if not t.box.contains((editor.cell.tl+editor.cell.br)*.5):continue
        r=linked(pages,idx,t)
        if r.repeat and editor.cell.y0<r.ys[0]-1:
            piece=r.repeat
        else:piece=r
        c=r.table.owners[piece.cell(*((editor.cell.tl+editor.cell.br)*.5))]
        if any(abs(u-v)>4 for u,v in zip(editor.cell,piece.rect(c.bounds()))):return
        start=getattr(r,'start',idx)
        if t.continued and c.y==r.first and not hasattr(c,'content') and not editor.text:
            raise ValueError(ui_text('该格内容在本行起始页，请在起始页编辑。'))
        if hasattr(c,'names') and c.content[0]:
            from cell_flow import restore
            restore(editor,c,getattr(r,'prefixes',{}).get(c.x,0) if c.y==r.first else 0)
        editor.grid_binding=(pages[start:],r.table,c.x,c.y,idx-start,bool(piece is r.repeat))
        return

def update_cell(editor,text,faces,widths):
    from grid_edit import compose
    from types import SimpleNamespace
    pages,original,x,y,offset,copy_header=editor.grid_binding
    t=deepcopy(original)
    c=t.owners[x,y]
    c.content=(text,faces,widths,editor.center)
    result,used=compose(pages,t)
    regions=result[0].src.grid_state[1]
    at=next(i for i,r in enumerate(regions) if r and r.first<=y<r.last)
    if copy_header and offset<len(regions) and regions[offset] and regions[offset].repeat:
        at=offset;reg=regions[at].repeat
    else:reg=regions[at]
    from cell_flow import layout_for
    editor.line_ranges=[];editor.plan=[[] for pg in result]
    for i,piece in enumerate(regions):
        if not piece:continue
        if copy_header and reg is not regions[at]:
            if i!=at:continue
            piece=reg
        if not piece.first<=y<piece.last:continue
        height,rows,_=layout_for(piece,c)
        box=piece.rect(c.bounds());top=box.y0+(box.height-height)*.5
        editor.left=box.x0+3;editor.right=box.x1-3
        for a,b,indent,dy,em in rows:
            entry=SimpleNamespace(fresh=True,height=em*1.06,index=len(editor.line_ranges))
            editor.plan[i].append((entry,top+dy));editor.line_ranges.append((a,b,indent))
    editor.first=at;editor.grid_offset=offset
    return result,used

