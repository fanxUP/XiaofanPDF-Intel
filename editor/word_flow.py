"""PDF baseline groups to editable Word paragraphs. Coordinates are points."""
from dataclasses import dataclass
from statistics import median
import re

MARKER=re.compile(r'^(?:[•●○▪◆◇★‣➤◦·]|[-–—*]\s+|[（(](?:\d{1,4}|[一二三四五六七八九十]+)[)）]|(?:\d{1,4}|[一二三四五六七八九十百]+)[、)）]|(?:\d{1,3}|[a-zA-Z])\.(?!\d)|第[一二三四五六七八九十百\d]+[章条节部分])')
STOP=re.compile(r'[。！？!?；;：:][”’」』）》】"\']*$|[.]["”’\']*$')

@dataclass
class Row:
    y:float
    groups:list
    left:float
    right:float
    size:float
    text:str
    bold:bool
    label:bool
    edge:float=0
    @classmethod
    def make(cls,y,groups):
        ss=[s for g in groups for s in g]
        t=''.join(s['text'] for s in ss).strip()
        main=max(ss,key=lambda s:len(s['text'].strip()))
        return cls(y,groups,ss[0]['origin'][0],max(s['bbox'][2] for s in ss),
                   main['size'],t,bool(main['flags']&16),bool(MARKER.match(t)))

def continues(part,b):
    a=part[-1];start=part[0];em=max(a.size,b.size)
    if len(a.groups)!=1 or len(b.groups)!=1 or b.label:return False
    dy=(b.y-a.y)/em
    if not .87<=dy<=1.88 or min(a.size,b.size)<.83*em:return False
    if len(part)>1:
        leading=(a.y-start.y)/(len(part)-1)
        if b.y-a.y>leading*1.23:return False
    dx=(b.left-a.left)/em
    if abs(dx)>.55:
        if len(part)>1:return False
        # A first-line indent or a hanging list item.
        if not (-3.1<=dx<0 or (start.label and 0<dx<=4)):return False
    if a.bold!=b.bold and (a.bold or len(b.text)<24):return False
    width=max(1,a.edge-a.left)
    fill=(a.right-a.left)/width
    if fill<.72 or (fill<.84 and dy>1.58):return False
    if STOP.search(a.text) and (fill<.95 or dy>1.6 or dx<-.55):return False
    if a.text.endswith(('：',':')) or (a.bold and fill<.93):return False
    if dy>1.74 and (fill<.92 or STOP.search(a.text)):return False
    return True

def separator(a,b):
    if not a or not b or a[-1].isspace() or b[0].isspace():return ''
    if a.endswith(('-','‑','/','\\','_','(','[','“','‘')):return ''
    if b[0] in ',.;:!?)]}”’、。，：；？！）】':return ''
    if a[-1].isascii() and b[0].isascii():return ' '
    return ''

def paragraphs(rows,width):
    rows=[Row.make(y,g) for y,g in rows]
    # Estimate the text column from rows sharing a left margin and type size.
    buckets={}
    for r in rows:
        if len(r.groups)==1:
            key=round(r.left/5),round(r.size/2)
            buckets[key]=max(buckets.get(key,0),r.right)
    parts=[]
    for r in rows:
        x,z=round(r.left/5),round(r.size/2)
        edge=max(buckets.get((x+i,z+j),0) for i in (-1,0,1) for j in (-1,0,1))
        normal=width-min(r.left,width*.16)
        if edge<normal*.62 and len(rows)>1 and edge>width*.32:normal=edge
        r.edge=min(width,max(r.right,edge,normal if edge<normal*.88 else 0))
        if not parts or not continues(parts[-1],r):parts.append([])
        parts[-1].append(r)
    for part in parts:
        start=part[0];n=len(part)
        if n==1:
            # Give short paragraphs a real right margin when users add more text.
            edge=min(width,max(start.edge,start.right+start.size*1.5))
            yield start.y,start.groups,start.left,0,width-edge,0,1
            continue
        runs=[];size=median(r.size for r in part)
        for r in part:
            ss=r.groups[0]
            if runs and separator(runs[-1]['text'],ss[0]['text']):
                # Keep the space separate so the width correction of the preceding run is unchanged.
                a=runs[-1]
                runs.append({**a,'text':' '})
            runs.extend(ss)
        left=median(r.left for r in part[1:])
        leading=(part[-1].y-start.y)/(n-1)
        edge=max(r.edge for r in part)
        symmetric=width-min(left,width*.2)
        if abs(symmetric-edge)<size*1.3:edge=symmetric
        edge=min(width,edge+size*.28)
        yield start.y,[runs],left,start.left-left,width-edge,leading,n

