"""Find compact, recurring column stops without treating prose columns as cells."""
import re
from statistics import median
from word_regions import Grid,Cell

def fields(p,ocr,occupied):
    import pymupdf as mu
    boxes=[(mu.Rect(*w[:4]),w[4]) for w in p.get_text('words') if w[4].strip()]
    native=[r for r,_ in boxes]
    for s in ocr:
        b=mu.Rect(s['bbox'])
        if not any((r&b).get_area()>.25*b.get_area() for r in native):boxes.append((b,s['text']))
    rows=[]
    for b,s in sorted(boxes,key=lambda item:sum(item[0][1::2])):
        if b.height<3 or b.is_empty or any(b.intersects(r) for r in occupied):continue
        mid=(b.y0+b.y1)/2
        if not rows or mid-rows[-1][0]>.42*b.height:rows.append((mid,[]))
        rows[-1][1].append((b,s))
    result=[]
    for y,line in rows:
        cells=[]
        for b,s in sorted(line,key=lambda item:item[0].x0):
            if cells and b.x0-cells[-1][0].x1<max(5,b.height*.68):
                cells[-1]=(cells[-1][0]|b,cells[-1][1]+s)
            else:cells.append((b,s))
        result.append((y,cells))
    return result

def infer(p,ocr=(),occupied=()):
    import pymupdf as mu
    rows=fields(p,ocr,occupied)
    used=set()
    for seed in sorted(range(len(rows)),key=lambda i:-len(rows[i][1])):
        if seed in used:continue
        y,base=rows[seed];n=len(base)
        if not 2<=n<=24:continue
        size=median(b.height for b,s in base)
        if size<4:continue
        block={seed:dict(enumerate(base))}
        def anchors(b):return b.x0,b.x1,(b.x0+b.x1)*.5
        for direction in (-1,1):
            prev=seed
            for j in range(seed+direction,len(rows) if direction>0 else -1,direction):
                if j in used:break
                top,line=rows[j]
                if not max(2,n//2)<=len(line)<=n or abs(top-rows[prev][0])>size*3.5:break
                slots={}
                for b,s in line:
                    dist,col=min((min(abs(x-z) for x,z in zip(anchors(b),anchors(r))),i) for i,(r,_) in enumerate(base))
                    if col in slots or dist>max(6,size*.74):break
                    slots[col]=(b,s)
                if len(slots)!=len(line):break
                block[j]=slots;prev=j
        m=len(block)
        if m<3 or sum(len(r)==n for r in block.values())<2:continue
        labels=[s for r in block.values() for _,s in r.values()]
        nums=sum(bool(re.search(r'\d',v)) for v in labels)
        if median(map(len,labels))>13 or (n==2 and nums<m-1) or (nums<m-1 and (n<3 or m<4 or max(map(len,labels))>15)):continue
        cols=[[r[i][0] for r in block.values() if i in r] for i in range(n)]
        starts=[min(b.x0 for b in col) for col in cols];ends=[max(b.x1 for b in col) for col in cols]
        if any(l-r<4 for r,l in zip(ends,starts[1:])):continue
        pad=min(7,max(3,size*.4))
        xs=[max(0,starts[0]-pad)]+[(l+r)*.5 for l,r in zip(ends,starts[1:])]+[min(p.rect.width,ends[-1]+pad)]
        ids=sorted(block)
        tops=[min(r.y0 for r,s in block[i].values()) for i in ids]
        bottoms=[max(r.y1 for r,s in block[i].values()) for i in ids]
        if any(t<b-2 for t,b in zip(tops[1:],bottoms)):continue
        ys=[max(0,tops[0]-pad*.65)]+[(t+b)*.5 for t,b in zip(tops[1:],bottoms)]+[min(p.rect.height,bottoms[-1]+pad*.65)]
        rect=mu.Rect(xs[0],ys[0],xs[-1],ys[-1])
        if any(rect.intersects(r) for r in occupied):continue
        if any(rect.intersects(mu.Rect(im['bbox'])) and mu.Rect(im['bbox']).get_area()<rect.get_area()*.75 for im in p.get_image_info()):continue
        used.update(ids)
        grid=Grid(xs,ys,[],False)
        for j in range(m):
            for i in range(n):
                grid.cells.append(Cell(i,j,i+1,j+1,mu.Rect(xs[i],ys[j],xs[i+1],ys[j+1])))
        grid.index()
        yield rect,grid

