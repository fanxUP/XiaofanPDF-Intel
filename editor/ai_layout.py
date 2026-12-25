"""Local layout signals, document-wide ranking and bounded image sampling."""
from collections import defaultdict
from dataclasses import dataclass
import re

@dataclass
class Region:
    kind:str
    rect:tuple
    area:float

def aligned_rows(words):
    # Multiple repeated wide gaps in consecutive rows suggest a borderless table.
    rows=defaultdict(list)
    for word in words:
        rows[round(word[1]/4)].append(word)
    prev=[]
    for y,row in sorted(rows.items()):
        row.sort()
        starts=[b[0] for a,b in zip(row,row[1:]) if b[0]-a[2]>max(15,a[3]-a[1])]
        if not starts or (prev and (y-prev[-1][0]>12 or
                not any(abs(x-z)<6 for x in starts for z in prev[-1][1]))):
            prev=[]
        if starts:prev.append((y,starts,row))
        if len(prev)>=3 and any(len(cols)>1 or any(re.search(r'\d',w[4]) for w in line)
                                for _,cols,line in prev):
            return True
    return False

def detect(page,images,text):
    import pymupdf as mu
    bounds=page.rect
    regions=[]
    def add(rect,kind,minimum):
        r=(mu.Rect(rect)*page.rotation_matrix)&bounds
        area=r.get_area()/max(1,bounds.get_area())
        if area<minimum or r.width<20 or r.height<14:return
        padded=(r+(-7,-7,7,7))&bounds
        regions.append(Region(kind,(padded.x0/bounds.width,padded.y0/bounds.height,
                                    padded.x1/bounds.width,padded.y1/bounds.height),area))
    for image in images:
        add(image['bbox'],'image',.025 if text else .008)
    if regions and (max(x.area for x in regions)>.72 or
                    (not text and sum(x.area for x in regions)>.62)):
        return Region('scan',(0,0,1,1),1)
    paths=page.get_drawings()
    if paths:
        lines=sum(item[0] in ('l','re') for path in paths for item in path['items'])
        if lines>=4 or len(paths)>=5:
            if len(paths)>600:
                if not text or len(text)<1000:return Region('diagram',(0,0,1,1),1)
            else:
                for r in page.cluster_drawings(drawings=paths):
                    hits=[p for p in paths if r.contains(p['rect'])]
                    n=sum(1 for p in hits for it in p['items'] if it[0] in ('l','re'))
                    if n>=4 or len(hits)>=4:add(r,'grid' if n>=4 else 'diagram',.012)
    if text and not any(r.kind=='grid' for r in regions) and aligned_rows(page.get_text('words')):
        return Region('grid',(0,0,1,1),1)
    if not regions:return None
    main=max(regions,key=lambda r:r.area)
    large=[r for r in regions if r.area>=main.area*.22]
    x,y,a,b=zip(*(r.rect for r in large))
    return Region('grid' if any(r.kind=='grid' for r in large) else main.kind,
                  (min(x),min(y),max(a),max(b)),main.area)

def select(regions,data,query,summary,limit=None):
    if limit is None:limit=8 if summary else 3
    if limit<=0:return []
    texts=dict(data)
    wanted={int(x) for x in re.findall(r'(?:第\s*|page\s*|\bp\.?\s*)(\d+)',query,re.I)}
    terms=set()
    for word in re.findall(r'[^\W_]+',query.casefold()):
        if word.isascii() and len(word)>2:terms.add(word)
        elif not word.isascii():terms.update(word[i:i+2] for i in range(len(word)-1))
    visual=re.search(r'图|表|照片|扫描|趋势|颜色|image|table|chart|diagram|scan|figure|photo|graph',query,re.I)
    def score(i):
        r=regions[i]
        text=texts.get(i,'').casefold()
        hits=sum(t in text for t in terms)
        near=sum(t in texts.get(j,'').casefold() for j in (i-1,i+1) for t in terms)
        return (10000*(i in wanted)+20*hits+2*near+6*(not text)+
                4*(r.kind=='grid')+2*(r.kind=='diagram')+r.area)
    ranked=sorted(regions,key=score,reverse=True)
    if not summary:
        if wanted:
            direct=[i for i in ranked if i in wanted][:limit]
            if direct or not visual:return direct
        if not ranked:return []
        if score(ranked[0])>=20:
            return [i for i in ranked if score(i)>=20][:limit if visual else min(limit,2)]
        if not visual and any(any(t in s.casefold() for t in terms) for _,s in data):
            return []
        return ranked[:limit if visual else 1]
    # Spread the summary budget across the document instead of taking the first pages.
    if len(ranked)<=limit:return ranked
    pages=sorted(ranked)
    selected=ranked[:min(2,limit)]
    slots=limit-len(selected)
    for slot in range(slots):
        group=pages[slot*len(pages)//slots:(slot+1)*len(pages)//slots]
        options=[i for i in group if i not in selected]
        if options:selected.append(max(options,key=score))
    return (selected+[i for i in ranked if i not in selected])[:limit]

def batches(groups,shots,summary):
    # Attach each image once, with its first matching text chunk.
    remaining=dict(shots)
    for group in groups:
        batch=[]
        pics=[]
        for i,s in group:
            if i in remaining:
                if summary and len(pics)>=3:
                    yield batch,pics
                    batch=[];pics=[]
                pics.append(remaining.pop(i))
            batch.append((i,s))
        if not summary:
            pics.extend(remaining.values())
            remaining.clear()
        if batch or pics:yield batch,pics

def plain(content):
    if isinstance(content,str):return content
    return '\n'.join(p['text'] for p in content if p['type']=='text')
