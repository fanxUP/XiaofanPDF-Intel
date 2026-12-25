"""Reflow real glyphs at source point size. For scans use lossless ink strips."""
from types import SimpleNamespace
from flow import Paragraph
from original import substitute
from engine import make_pdf
from text_style import draw_span

def text_layout(content,width):
    text,faces,widths,center=content
    if max(widths,default=0)>width+.1:raise ValueError('列宽不足以放下一个字，请稍微拉宽。')
    rows=Paragraph.wrap(SimpleNamespace(indent=0,left=0,right=width),text,widths)
    lines=[];height=0
    for a,b,_ in rows:
        size=max((f[1] for f in faces[a:b] if f),default=10)
        x=max(0,(width-sum(widths[a:b]))/2) if center else 0
        lines.append((a,b,x,height,size))
        height+=size*1.28
    return height,lines,content

def native(spans,rect):
    text='';faces=[];widths=[]
    for s in sorted(spans,key=lambda s:(round(s['origin'][1]/3),s['origin'][0])):
        run=SimpleNamespace(name=s['font'])
        color=tuple(s['color'].to_bytes(3,'big'))
        size=s['size']
        for ch in s['text']:
            font=substitute(run,ch)
            if not font.face.charToGlyph.get(ord(ch)) and not ch.isspace():return
            faces.append((font.fontName,size,color,False))
            widths.append(font.stringWidth(ch,size));text+=ch
    center=abs(min(s['bbox'][0] for s in spans)+max(s['bbox'][2] for s in spans)-rect.x0-rect.x1)<rect.width*.13
    return text,faces,widths,center

def strips(p,rect,width):
    # Slice only through blank gutters. Never cut a glyph, stamp or picture in half.
    import pymupdf as mu
    import numpy as np
    pm=p.get_pixmap(matrix=mu.Matrix(3,3),clip=rect+(2,2,-2,-2),annots=False)
    if min(pm.width,pm.height)<5:return
    image=np.frombuffer(pm.samples,np.uint8).reshape(pm.height,pm.width,3)
    mask=np.max(abs(image.astype(float)-np.median(image[::3,::3].reshape(-1,3),axis=0)),axis=2)>60
    if mask.mean()>.43:return
    def runs(arr):
        edges=np.flatnonzero(np.diff(np.r_[False,arr,False]))
        return list(zip(edges[::2],edges[1::2]))
    lines=[];y=x=line_height=0
    for a,b in runs(mask.any(axis=1)):
        if b-a<3 or b-a>150:return
        cols=runs(mask[a:b].any(axis=0))
        i=0
        while i<len(cols):
            left=cols[i][0];j=i
            while j<len(cols) and cols[j][1]-left<=(width-x)*3:j+=1
            if j==i:
                if not x:return
                y+=line_height+3;x=line_height=0;continue
            r=cols[j-1][1]
            lines.append((mu.Rect((pm.x+left)/3,(pm.y+a)/3,(pm.x+r)/3,(pm.y+b)/3),y,x))
            x+=(r-left)/3+1;line_height=max(line_height,(b-a)/3);i=j
            if i<len(cols):y+=line_height+3;x=line_height=0
    if lines:return y+line_height+3,lines,None

def prepare(table,docs):
    import pymupdf as mu
    table.sizes[1]=table.minimum.copy()
    table.layouts={}
    index={}
    for c in table.tiles:
        width=sum(table.sizes[0][c.x:c.ex])-6
        if width<1:raise ValueError('请加宽表格。')
        key=c.x,c.y
        if getattr(c,'content',None) is not None:
            layout=text_layout(c.content,width)
        elif len(c.pieces)==1:
            src=c.pieces[0][-1]
            i=src[0] if len(src)==5 else 0
            rect=mu.Rect(src[-4:])
            if abs(rect.width-width-6)<.25 and sum(table.sizes[1][c.y:c.ey])>=rect.height-.25:continue
            p=docs[i][0]
            if i not in index:
                index[i]=([(mu.Rect(s['bbox']),s) for b in p.get_text('dict',flags=0)['blocks']
                           for l in b.get('lines',[]) for s in l['spans'] if s['text'].strip()],
                           [mu.Rect(a['bbox']) for a in p.get_image_info()])
            glyphs,images=index[i]
            spans=[s for r,s in glyphs if (r.tl+r.br)*.5 in rect]
            layout=None
            if spans:
                box=mu.Rect(spans[0]['bbox'])
                for s in spans:box|=mu.Rect(s['bbox'])
                if box.width<=width+3 and box.height<=sum(table.sizes[1][c.y:c.ey])-1 and (width+6<=rect.width or box.height<1.6*spans[0]['size']):continue
                if any((img&rect).get_area()>.03*rect.get_area() and img.get_area()<rect.get_area()*1.1 for img in images):continue
                content=native(spans,rect)
                if content:layout=text_layout(content,width)
            elif (width+6<rect.width-.25 or (width+6>rect.width+.25 and rect.height>sum(table.sizes[1][c.y:c.ey])+.2)) and any(r.intersects(rect) for r in images):
                layout=strips(p,rect,width)
            if not layout:continue
        else:continue
        table.layouts[key]=layout
        table.sizes[1][c.ey-1]+=max(0,layout[0]+6-sum(table.sizes[1][c.y:c.ey]))

def render(dst,docs,cell,r,layout):
    import pymupdf as mu
    height,lines,content=layout
    if not lines:return
    y0=(r.height-height)/2
    if content:
        def paint(canvas):
            for a,b,x,y,size in lines:
                draw_span(canvas,*content[:3],a,b,x+3,r.height-y0-y-size)
            canvas.showPage()
        with mu.open(stream=make_pdf(r.width,r.height,paint),filetype='pdf') as layer:
            dst.show_pdf_page(r,layer,0,keep_proportion=False)
    else:
        src=cell.pieces[0][-1]
        p=docs[src[0] if len(src)==5 else 0][0]
        for box,y,dx in lines:
            pm=p.get_pixmap(matrix=mu.Matrix(3,3),clip=box)
            x=r.x0+3+dx;top=r.y0+y0+y
            dst.insert_image(mu.Rect(x,top,x+box.width,top+box.height),stream=pm.tobytes('png'),keep_proportion=False)

