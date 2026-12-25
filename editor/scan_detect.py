"""Local worker. Coordinates are always in the displayed orientation."""
from base64 import b64encode
import cv2
from ocr_local import Frame
from ocr_fonts import estimate

def patch(f,s,limit):
    import numpy as np
    x,y,r,b=[round(z) for z in f.pixels(s['bbox'])]
    h=b-y
    if h<7 or r-x<5 or h>f.h*.45:return
    # Sample just beyond the glyphs. Do not fill the entire line with a solid colour.
    pad=max(2,round(h*.09))
    x=max(0,x-pad);r=min(f.w,r+pad)
    y=max(0,y-pad);b=min(f.h,b+pad)
    im=f.im[y:b,x:r]
    bg=np.median(im[::2,::2].reshape(-1,3),axis=0)
    delta=np.max(np.abs(im.astype('int16')-bg.astype('int16')),axis=2).astype('uint8')
    threshold,ink=cv2.threshold(delta,0,255,cv2.THRESH_OTSU)
    if delta.max()<24:return
    # Keep long ruled strokes at the edges of the selection.
    protect=np.zeros_like(ink)
    for kernel in [(1,max(int(h*1.55),int((r-x)*.7))),(max(10,int(h*.97)),1)]:
        if kernel[0]>b-y or kernel[1]>r-x:continue
        bars=cv2.morphologyEx(ink,cv2.MORPH_OPEN,np.ones(kernel,np.uint8))
        if kernel[0]==1:bars[int(.23*(b-y)):int(.77*(b-y)),:]=0
        else:bars[:,pad*2:-pad*2]=0
        protect|=bars
    ink[protect>0]=0
    n,labels,stats,_=cv2.connectedComponentsWithStats(ink)
    keep=np.zeros(n,np.uint8)
    for i,(u,v,w,t,area) in enumerate(stats[1:],1):
        if v+t<=pad or v>=b-y-pad or u+w<=pad or u>=r-x-pad:continue
        if area>=max(2,h*h*.001):keep[i]=255
    ink=keep[labels]
    if not ink.any():return
    u,v,w,t=cv2.boundingRect(ink)
    if not w or not t:return
    pixels=im[(ink>0)&(delta>=max(18,threshold))]
    if not len(pixels):return
    strong=delta>=np.percentile(delta[ink>0],78)
    color=np.median(im[strong & (ink>0)],axis=0)[::-1].round().astype(int).tolist()
    radius=min(5,max(1,round(h*.055)))
    mask=cv2.dilate(ink,np.ones((radius*2+1,)*2,np.uint8))
    mask[protect>0]=0
    if np.mean(mask>0)>.90:return
    restored=cv2.inpaint(im,mask,max(2,radius),cv2.INPAINT_NS)
    # Retain the surrounding pixels to avoid a soft-mask fringe in PDF viewers.
    bounds=f.rect((x+u,y+v,x+u+w,y+v+t))
    return dict(text=s['text'],name=s['font']+('-Bold' if s['flags']&16 else ''),
        pt=s['size'],color=color,confidence=s['confidence'],box=list(bounds),limit=limit,
        rect=list(f.rect((x,y,r,b))),png=b64encode(cv2.imencode('.png',restored)[1]).decode('ascii'))

def separate_cells(frame,cells):
    """A tight column divider often looks like a vertical bar to the recognizer."""
    import pymupdf as mu
    import numpy as np
    from ocr_local import model
    output=[]
    for s in frame.text:
        q=mu.Rect(s['bbox'])
        cuts=[q & (c+(1.2,1,-1.2,-1)) for c in cells if c.y0<(q.y0+q.y1)/2<c.y1 and (c&q).width>max(4,q.height*.45)]
        if s.get('special') or len(cuts)<2:
            output.append(s);continue
        crops=[];boxes=[]
        for part in cuts:
            x,y,r,b=map(round,frame.pixels(part))
            x=max(0,x);y=max(0,y)
            if r-x<4 or b-y<4:continue
            im=frame.im[y:b,x:r]
            if not im.size:continue
            mask=np.max(abs(im.astype(float)-np.median(im.reshape(-1,3),axis=0)),axis=2)>48
            cols=np.flatnonzero(mask.any(axis=0))
            if len(cols)<3:continue
            lo=max(0,int(cols[0])-2);hi=int(cols[-1])+3
            crops.append(im[:,lo:hi].copy());boxes.append((x+lo,y,min(r,x+hi),b))
        if len(crops)<2:
            output.append(s);continue
        recognized,_=model().text_rec(crops)
        for res,box in zip(recognized,boxes):
            text,score=res[:2]
            if text.strip() and score>.4:
                line=frame.span(box,text.strip(),score)
                line['size']=s['size']
                output.append(line)
    frame.text=output

def detect(src):
    import pymupdf as mu
    import numpy as np
    with mu.open(src) as d:
        p=d[0]
        if p.rotation:p.remove_rotation()
        images=[mu.Rect(i['bbox'])&p.rect for i in p.get_image_info()]
        spans=[s for b in p.get_text('dict',flags=mu.TEXT_PRESERVE_WHITESPACE)['blocks']
            for l in b.get('lines',[]) for s in l['spans'] if s['text'].strip(' \u200b') and l['dir'][0]>.99]
        special=[s for s in spans if ('T3' in s['font'] or not s.get('alpha',255)) and not any(ord(c)>65535 for c in s['text'])]
        native=[mu.Rect(s['bbox']) for s in spans if s not in special]
        full=any(r.get_area()>.72*p.rect.get_area() for r in images)
        from grid_edit import geometry
        saved=geometry(p)
        f=Frame(p,p.rect,False,recognize=bool(images or special))
        # Type 3 documents often pair vector outlines with invisible Unicode.
        # Keep that exact text and size even when the OCR detector misses the heading.
        for s in special:
            r=mu.Rect(s['bbox'])
            if any((r.tl+r.br)*.5 in im for im in images) or '\ufffd' in s['text']:continue
            f.text=[a for a in f.text if not (r & mu.Rect(a['bbox'])).get_area()>.35*min(r.get_area(),mu.Rect(a['bbox']).get_area())]
            f.text.append(dict(s,text=s['text'].strip(),confidence=1.,font='MicrosoftYaHei',
                        flags=16 if s['size']>17 else 0,special=True))
        estimate(f)
        grids=f.grids(empty=True)
        if saved:grids=[saved]+[(r,g) for r,g in grids if not r.intersects(saved[0])]
        from grid_infer import infer
        inferred=list(infer(p,f.text,[r for r,g in grids]))
        grids.extend(inferred)
        cells=[c.box for q,g in grids for c in g.cells]
        if cells and images:separate_cells(f,cells)
        result=[]
        for s in f.text:
            q=mu.Rect(s['bbox']);mid=(q.tl+q.br)*.5
            if not s.get('special') and not any(mid in r for r in images):continue
            if any((q&r).get_area()>.20*q.get_area() or mid in r for r in native):continue
            right=min([p.rect.x1]+[c.x1-1 for c in cells if mid in c]+
                [r.x0-1 for r in [mu.Rect(a['bbox']) for a in f.text]+native if r.x0>=q.x1-1 and r.y0<mid.y<r.y1])
            if q.is_empty:continue
            line=patch(f,s,max(q.x1,right))
            if line:
                side=any(abs((r[1]+r[3])*.5-mid.y)<q.height*.55 and (r[2]<q.x0 or r[0]>q.x1) for r in [a['bbox'] for a in f.text]+native)
                line['flow']=bool((full or s.get('special')) and not side and not any(mid in c for c in cells))
                line['special']=s.get('special',False)
                if line['special']:
                    line['name']='MicrosoftYaHei'+('-Bold' if s['size']>=17 else '')
                result.append(line)
        strokes=[mu.Rect(t['bbox']) for t in p.get_texttrace() if t['type']==1] if grids else []
        if d.xref_get_key(p.xref,'XFLayout')[1]=='true':
            # Moved native paragraphs can be inside clipped form objects.
            for s in spans:
                q=mu.Rect(s['bbox'])
                if not s.get('alpha',255) or 'T3' in s['font'] or any((q.tl+q.br)*.5 in c for c in cells):continue
                if any(ord(ch)>65535 for ch in s['text']):continue
                value=s['color']
                result.append(dict(text=s['text'],box=list(q),pt=s['size'],color=[(value>>v)&255 for v in (16,8,0)],
                    confidence=1,name=s['font'].split('+')[-1],limit=p.rect.x1-2,png='',special=True,flow=False))
        for rect,g in grids:
            if not spans and not images and not saved:continue
            safe=[v for i,v in enumerate(g.ys) if not any(c.y<i<c.ey for c in g.cells)]
            sizes=[s['size'] for c in g.cells for s in c.spans]
            for cell in g.cells:
                box=cell.box
                if min(box.width,box.height)<10:continue
                entries=[s for s in result if (mu.Rect(s['box']).tl+mu.Rect(s['box']).br)*.5 in box]
                for s in spans:
                    q=mu.Rect(s['bbox'])
                    if not s.get('alpha',255) or 'T3' in s['font'] or (q.tl+q.br)*.5 not in box:continue
                    if any(ord(ch)>65535 for ch in s['text']):continue
                    font=s['font'].split('+')[-1];rgb=s['color']
                    item=dict(text=s['text'],box=list(q),pt=s['size'],color=[(rgb>>v)&255 for v in (16,8,0)],
                              confidence=1,name=font,limit=box.x1-2,png='',heavy=any((q.tl+q.br)*.5 in t for t in strokes),live=True,flow=False,special=True)
                    entries.append(item);result.append(item)
                if not entries and not cell.spans and not cell.pics and not any(box.intersects(r) for r in native) and not any((box&im).get_area()>.5*box.get_area() and im.get_area()<box.get_area()*1.2 and not saved for im in images):
                    pt=min(12,float(np.median(sizes)) if sizes else 11,box.height*.55)
                    color=[255]*3 if cell.bg and sum(bytes.fromhex(cell.bg))<350 else [25,30,40]
                    entries=[dict(text='',box=list(box+(2,2,-2,-2)),pt=pt,color=color,limit=box.x1-2,
                        confidence=1,name='MicrosoftYaHei',png='',flow=False,special=False)]
                    result.extend(entries)
                for s in entries:
                    s.update(cell=list(box),grid=list(rect),breaks=safe)
                    if not g.ruled:s['plain']=[g.xs,g.ys]
        return result

