"""Paginate a logical row at text baselines, preserving real PDF glyphs."""
from types import SimpleNamespace
from itertools import accumulate,groupby
import json,hashlib
from grid_edit import Region

def paginate(table,h,margin,add,regions):
    heights=table.sizes[1];head=table.header
    if head and sum(heights[:head])>h-2*margin-30 and head==1:
        head=table.header=0
    repeat=sum(heights[:head])
    stops=[i for i in range(1,len(heights)+1) if not any(c.y<i<c.ey for c in table.tiles)]
    first=last=0;y=cursor=table.y
    local={};sizes=[];continued=False
    def close():
        if last<=first:return
        reg=Region(table,first,last,y)
        reg.ys=list(accumulate(sizes,initial=y));reg.box.y1=reg.ys[-1]
        reg.local=local;reg.continued=continued
        if first and head:reg.repeat=Region(table,0,head,margin)
        regions[-1]=reg
    def advance(row,cont=False):
        nonlocal first,last,y,cursor,local,sizes,continued
        close();add();first=last=row;local={};sizes=[];continued=cont
        y=cursor=margin+(repeat if row else 0)
    def limit():
        return min(h-.4,max(h-margin,table.fragments[min(len(regions)-1,len(table.fragments)-1)][3]+.1))
    for k in stops:
        start=last;size=sum(heights[start:k])
        if start==0 and head:
            end=next((v for v in stops if v>head),head)
            need=repeat+min(48,sum(heights[head:end]))
            if cursor+need>limit() and cursor>margin:advance(0)
        can_split=k==start+1 and start>=head
        cells=[c for c in table.tiles if c.y==start] if can_split and cursor+size>limit() else []
        flows={};minimum=table.minimum[start]
        for c in cells:
            layout=table.layouts.get((c.x,c.y))
            if layout and layout[2] is not None and layout[1]:
                flows[c.x]=layout
            elif layout:minimum=max(minimum,layout[0]+6)
        if not flows or max(len(z[1]) for z in flows.values())<2:
            if cursor+size>limit() and (last>first or cursor>margin+repeat+.1):
                if start<head:raise ValueError('表头过高，请减少重复行数。')
                advance(start)
            if cursor+size>h-.35:raise ValueError('跨行合并区域或图片超过页高，请先拆分或调小。')
            sizes.extend(heights[start:k]);cursor+=size;last=k
            continue
        pos={x:0 for x in flows};part=0
        while True:
            available=limit()-cursor
            needed=minimum if not part else 12
            chunks={};done=True;nextpos=pos.copy();progress=False
            for x,(_,lines,content) in flows.items():
                i=pos[x];j=i;rows=[];dy=0
                while j<len(lines):
                    a,b,indent,_,pt=lines[j]
                    if dy+pt*1.28+6>available+.01:break
                    rows.append((a,b,indent,dy,pt));dy+=pt*1.28;j+=1
                if j<len(lines):done=False
                if j>i:progress=True
                nextpos[x]=j;needed=max(needed,dy+6)
                chunks[x,start]=(dy,rows,content)
            if not progress or needed>available+.01:
                if part or (first==last and cursor<=margin+repeat+.2):
                    raise ValueError('单行文字或单元格最小高度超过一页。')
                if start==head and first==0 and head:
                    # Move a stranded header together with its first data row.
                    if y<=margin+.1:raise ValueError('表头过高，请减少重复行数。')
                    sizes.clear();last=0;advance(0)
                    sizes.extend(heights[:head]);cursor+=repeat;last=head
                else:advance(start)
                continue
            local.update(chunks)
            sizes.append(needed);cursor+=needed;last=k
            if done:break
            pos=nextpos;part+=1;advance(start,True)
    close()
    return cursor

def layout_for(r,c):
    key=c.x,c.y
    return getattr(r,'local',{}).get(key,r.table.layouts.get(key))

def normalized(s):
    return ''.join(s.split())

def signature(s):
    return hashlib.sha256(normalized(s).encode()).hexdigest()[:20]

def save_flow(dst,r):
    import pymupdf as mu
    records=[]
    for c in r.table.tiles:
        if not r.first<=c.y<r.last:continue
        lay=layout_for(r,c)
        if not lay or lay[2] is None:continue
        _,lines,(text,faces,widths,center)=lay
        if not lines:continue
        a=lines[0][0];b=lines[-1][1]
        if b<len(text) and text[b]=='\n':b+=1
        fragment=text[a:b]
        spaces=[[j,ch] for j,ch in enumerate(fragment) if ch.isspace()]
        styles=[]
        for f,g in groupby(faces[a:b]):
            styles.append([sum(1 for _ in g),list(f[1:]) if f else None])
        records.append([c.x,c.y-r.first+(r.repeat.last if r.repeat else 0),center,signature(fragment),spaces,styles])
    data=[r.table.ruled,getattr(r,'continued',False),records]
    dst.parent.xref_set_key(dst.xref,'XFFlow',mu.get_pdf_str(json.dumps(data,separators=(',',':'))))

def read_flow(p,t):
    import pymupdf as mu
    from original import substitute
    kind,data=p.parent.xref_get_key(p.xref,'XFFlow')
    if kind!='string' or len(data)>2500000:return
    ruled,continued,records=json.loads(data)
    t.ruled=ruled is not False;t.continued=continued is True
    if not records:return
    spans=[s for b in p.get_text('dict',flags=0)['blocks'] for l in b.get('lines',[]) for s in l['spans']]
    for x,y,center,digest,spaces,styles in records:
        c=t.owners[x,y];box=mu.Rect(c.pieces[0][-1])
        source=[s for s in spans if mu.Point(*s['origin']) in box]
        chars=[(ch,s['font'].split('+')[-1]) for s in source for ch in s['text'] if not ch.isspace()]
        if signature(''.join(ch for ch,name in chars))!=digest:
            t.continued=False
            continue
        if len(chars)+len(spaces)>12000:continue
        for j,ch in spaces:
            if len(ch)!=1 or not ch.isspace():raise ValueError
            chars.insert(j,(ch,chars[max(0,j-1)][1] if chars else 'MicrosoftYaHei'))
        faces=[];widths=[];names=[]
        for n,fmt in styles:
            if not 0<n<=len(chars)-len(faces):raise ValueError
            for _ in range(n):
                ch,name=chars[len(faces)];names.append(name)
                if ch=='\n':faces.append(None);widths.append(0);continue
                size,color,bold=fmt
                if not 1<=size<=500 or len(color)!=3 or not all(0<=v<=255 for v in color):raise ValueError
                font=substitute(SimpleNamespace(name=name),ch)
                faces.append((font.fontName,size,tuple(color),bool(bold)))
                widths.append(font.stringWidth(ch,size))
        if len(faces)==len(chars):
            c.content=(''.join(ch for ch,name in chars),faces,widths,bool(center));c.names=names

def combine(master,other):
    if not hasattr(other,'content'):return
    if not hasattr(master,'content'):
        master.content=other.content;master.names=other.names;return
    a,b=master.content,other.content
    master.content=(a[0]+b[0],a[1]+b[1],a[2]+b[2],a[3])
    master.names+=other.names

def restore(editor,c,prefix):
    from copy import copy
    text,faces,widths,center=c.content
    editor.text=text;editor.center=center;editor.parts=[];editor.positions={}
    editor.fragment_offset=prefix
    i=0
    for (face,name),g in groupby(zip(faces,c.names)):
        n=sum(1 for _ in g)
        if face:
            r=copy(editor.primary);r.text=text[i:i+n];r.start=len(editor.parts)
            r.pt=face[1];r.name=name;r.color=face[2];r.heavy=face[3];r.live=True
            editor.positions[r.start]=i;editor.parts.append(r)
        i+=n

