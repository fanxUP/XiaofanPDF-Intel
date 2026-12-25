"""CPU-only recognition. The three ONNX models are shipped in the app."""
import os,math,re
from statistics import median
from functools import lru_cache
from pathlib import Path
import cv2
from word_regions import Grid,Cell,knots
from word_continuous import Item,inside
from office_export import clean

@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    ort.disable_telemetry_events()
    from rapidocr_onnxruntime import RapidOCR
    cv2.setNumThreads(2)
    from ocr_multi import ROOT,Readers
    threads=min(4,os.cpu_count() or 2)
    engine=RapidOCR(rec_model_path=str(ROOT/'multi.onnx'),intra_op_num_threads=threads,inter_op_num_threads=1,
        det_limit_type='max',det_limit_side_len=1536,max_side_len=3100)
    engine.text_rec=Readers(engine.text_rec,threads)
    return engine

def infer(img):
    result,_=model()(img,use_cls=False,box_thresh=.36,text_score=.45)
    return result or []

def orient(img,raw):
    # Only rotate a complete scan. A single digit or percent sign is not evidence.
    import numpy as np
    if not raw:return img,raw
    boxes=[cv2.boundingRect(np.array(b,dtype=np.int32)) for b,t,c in raw if len(t)>2]
    if len(boxes)>1 and sum(h>w*1.7 for x,y,w,h in boxes)>.65*len(boxes):
        img=cv2.rotate(img,cv2.ROTATE_90_CLOCKWISE);raw=infer(img)
        boxes=[cv2.boundingRect(np.array(b,dtype=np.int32)) for b,t,c in raw if len(t)>2]
    bars=[img[max(y,0):y+h,max(x,0):x+w] for x,y,w,h in boxes if w>3*h and h>5][:14]
    if len(bars)>=2:
        _,cls,_=model().text_cls(bars)
        if sum(str(a)=='180' and score>.88 for a,score in cls)>=len(bars)*.7:
            img=cv2.rotate(img,cv2.ROTATE_180);raw=infer(img)
    return img,raw

def straighten(img):
    import numpy as np
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    edge=cv2.Canny(gray,60,160)
    segments=cv2.HoughLinesP(edge,1,np.pi/900,65,minLineLength=max(90,img.shape[1]//6),maxLineGap=15)
    if segments is None:return img
    angles=[]
    for x,y,r,b in segments.reshape(-1,4):
        angle=math.degrees(math.atan2(b-y,r-x))
        if abs(angle)<6:angles.append(angle)
    if len(angles)<3:return img
    angle=median(angles)
    if abs(angle)<.25 or median(abs(a-angle) for a in angles)>.45:return img
    h,w=img.shape[:2]
    return cv2.warpAffine(img,cv2.getRotationMatrix2D((w/2,h/2),angle,1),(w,h),borderValue=(255,255,255))

def sample(img,rect):
    x,y,r,b=map(int,rect)
    return img[max(0,y):max(0,b),max(0,x):max(0,r)]

def colour(a):
    import numpy as np
    if not a.size:return 0
    pixels=a.reshape(-1,3)
    gry=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY).reshape(-1)
    if np.median(gry)>142:mask=gry<=np.percentile(gry,7)
    else:mask=gry>=np.percentile(gry,93)
    b,g,r=map(int,np.median(pixels[mask],axis=0))
    return (r<<16)+(g<<8)+b

def units(t):
    return sum(1 if ord(ch)>0x2e7f else .53 if ch!=' ' else .29 for ch in t)

class Frame:
    def __init__(self,p,region,correct,recognize=True,fast=False):
        import pymupdf as mu
        import numpy as np
        self.r=region
        k=min(3.2,2900/max(region.width,region.height),math.sqrt(7200000/region.get_area()))
        if fast:k*=0.6
        pm=p.get_pixmap(matrix=mu.Matrix(k,k),clip=region,colorspace=mu.csRGB,alpha=False)
        a=cv2.cvtColor(np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width,3),cv2.COLOR_RGB2BGR)
        if correct:a=straighten(a)
        raw=infer(a) if recognize else []
        if correct:a,raw=orient(a,raw)
        self.im=a;self.h,self.w=a.shape[:2];self.dx=region.width/self.w;self.dy=region.height/self.h
        self.scale=1/self.dy
        self.text=[]
        for pts,t,conf in raw:
            t=re.sub(r'(?<=\d), +(?=\d{3}\b)',',',clean(t).strip())
            if not t or (conf<.72 and len(t)<=2):continue
            x,y,w,h=cv2.boundingRect(np.array(pts,np.int32))
            x=max(0,x);y=max(0,y)
            if min(w,h)<3 or (conf<.82 and h>.09*self.h and len(t)<=3):continue
            self.text.append(self.span((x,y,min(self.w,x+w),min(self.h,y+h)),t,conf))
        if self.text:
            typical=median(s['size'] for s in self.text)
            for s in self.text:
                if abs(s['size']-typical)<typical*.10:s['size']=typical
                if s['size']>typical*1.38 and len(s['text'])<55:s['flags']|=16
    def rect(self,b):
        import pymupdf as mu
        x,y,r,t=b
        return mu.Rect(self.r.x0+x*self.dx,self.r.y0+y*self.dy,self.r.x0+r*self.dx,self.r.y0+t*self.dy)
    def pixels(self,b):
        x,y,r,t=b
        return ((x-self.r.x0)/self.dx,(y-self.r.y0)/self.dy,(r-self.r.x0)/self.dx,(t-self.r.y0)/self.dy)
    def span(self,box,t,confidence):
        b=self.rect(box);a=sample(self.im,box);color=colour(a)
        from ocr_multi import CJK,JA,KO
        cjk=bool(CJK.search(t))
        size=b.height*.81
        if cjk or len(t)>4:size=max(b.height*.62,min(b.height*1.07,b.width/max(units(t),1)))
        size=round(min(110,max(4,size))*2)/2
        return dict(text=t,origin=(b.x0,b.y0+b.height*.845),bbox=tuple(b),color=color,
                    size=size,font='Malgun Gothic' if KO.search(t) else 'Yu Gothic' if JA.search(t) else 'MicrosoftYaHei' if cjk else 'Arial',flags=0,confidence=float(confidence))
    def grids(self,empty=False):
        grids=self.contour_grids(empty,False)
        if empty:
            # Repair only small gaps parallel to a ruling. Keep cell topology
            # from the untouched image unless recovery adds real intersections.
            for rect,grid in self.contour_grids(empty,True):
                clashes=[item for item in grids if rect.intersects(item[0])]
                if clashes and (len(grid.cells)<=sum(len(g.cells) for _,g in clashes) or
                    any((r&rect).get_area()<.91*r.get_area() for r,_ in clashes)):continue
                if not clashes and len(grid.cells)<6:continue
                grids=[item for item in grids if not rect.intersects(item[0])]
                grids.append((rect,grid))
        return grids
    def contour_grids(self,empty,repair):
        import numpy as np
        import pymupdf as mu
        gray=cv2.cvtColor(self.im,cv2.COLOR_BGR2GRAY)
        mask=cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY_INV,35,7)
        # Long parallel strokes and the enclosed islands recover physical cell boundaries.
        length=max(18,min(self.w//18,int(self.scale*19)))
        bars=[cv2.morphologyEx(mask,cv2.MORPH_OPEN,np.ones(s,np.uint8)) for s in ((1,length),(length,1))]
        if repair:
            # Join broken scan lines only after short strokes have been isolated.
            for i in range(2):
                def kernel(k):return np.ones((k,1) if i else (1,k),np.uint8)
                short=cv2.morphologyEx(mask,cv2.MORPH_OPEN,kernel(max(7,int(self.scale*6))))
                joined=cv2.morphologyEx(short,cv2.MORPH_CLOSE,kernel(max(5,int(self.scale*5)//2*2+1)))
                bars[i]|=cv2.morphologyEx(joined,cv2.MORPH_OPEN,kernel(length))
        edges=cv2.morphologyEx(bars[0]|bars[1],cv2.MORPH_CLOSE,np.ones((4,4),np.uint8))
        contours,tree=cv2.findContours(edges,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
        if tree is None:return []
        groups={}
        for i,c in enumerate(contours):
            parent=int(tree.reshape(-1,4)[i,3])
            if parent<0:continue
            x,y,w,h=cv2.boundingRect(c)
            if min(w,h)<max(8,self.scale*5) or cv2.contourArea(c)<.72*w*h:continue
            groups.setdefault(parent,[]).append(self.rect((x,y,x+w,y+h)))
        grids=[]
        for boxes in sorted(groups.values(),key=len,reverse=True):
            if len(boxes)<4 or len(boxes)>6000:continue
            tol=max(3.8,self.dy*6)
            xs=knots([v for b in boxes for v in (b.x0,b.x1)],tol)
            ys=knots([v for b in boxes for v in (b.y0,b.y1)],tol)
            if not 3<=len(xs)<=64 or len(ys)<3 or len(xs)*len(ys)>12000:continue
            bounds=mu.Rect(xs[0],ys[0],xs[-1],ys[-1])
            if any(bounds.intersects(r) for r,_ in grids):continue
            grid=Grid(xs,ys,[])
            near=lambda edges,x:min(range(len(edges)),key=lambda i:abs(edges[i]-x))
            for b in boxes:
                x=near(xs,b.x0);ex=near(xs,b.x1);y=near(ys,b.y0);ey=near(ys,b.y1)
                if ex<=x or ey<=y:continue
                r=mu.Rect(xs[x],ys[y],xs[ex],ys[ey])
                grid.cells.append(Cell(x,y,ex,ey,r))
            if not grid.index():continue
            if len(grid.owners)<(len(xs)-1)*(len(ys)-1)*.82:continue
            for y in range(len(ys)-1):
                for x in range(len(xs)-1):
                    if (x,y) not in grid.owners:
                        c=Cell(x,y,x+1,y+1,mu.Rect(xs[x],ys[y],xs[x+1],ys[y+1]))
                        grid.cells.append(c);grid.owners[x,y]=c
            for s in self.text:
                if inside(s,bounds):
                    b=mu.Rect(s['bbox']);grid.cell((b.x0+b.x1)/2,(b.y0+b.y1)/2).spans.append(s)
            if not empty and sum(bool(c.spans) for c in grid.cells)<2:continue
            for c in grid.cells:
                q=c.box;inset=min(2,q.width*.13,q.height*.13)
                inner=q+(inset,inset,-inset,-inset)
                pic=sample(self.im,self.pixels(inner))
                if not pic.size:continue
                bg=np.median(pic[::2,::2].reshape(-1,3),axis=0)
                if min(bg)<238:c.bg=''.join('%02X'%round(v) for v in bg[::-1])
                if not c.spans and min(q.width,q.height)>28 and np.mean(np.max(np.abs(pic.astype('float32')-bg),axis=2)>50)>.055:
                    c.pics.append((inner,cv2.imencode('.png',pic)[1].tobytes()))
            grids.append((bounds,grid))
        return grids

    def artwork(self,grids,index):
        # Preserve substantial graphics outside the recognized lines and table cells.
        import numpy as np
        gray=cv2.cvtColor(self.im,cv2.COLOR_BGR2GRAY)
        mask=cv2.bitwise_or(cv2.Canny(gray,60,145),cv2.inRange(gray,0,238))
        for r in [q for q,_ in grids]+[s['bbox'] for s in self.text]:
            x,y,u,v=map(int,self.pixels(r))
            cv2.rectangle(mask,(x-6,y-6),(u+6,v+6),0,-1)
        size=max(8,int(self.scale*6))
        mask=cv2.dilate(mask,np.ones((size,size),np.uint8))
        found=[]
        for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h=cv2.boundingRect(c)
            if min(w,h)<30*self.scale or w*h<.008*self.w*self.h:continue
            if w*h>.78*self.w*self.h:continue
            r=self.rect((x,y,x+w,y+h))
            if any(r.intersects(q) for q,_ in grids) or any(inside(s,r) for s in self.text):continue
            found.append(Item(index,r,'image',cv2.imencode('.png',self.im[y:y+h,x:x+w])[1].tobytes()))
        return found




class Reader:
    def __init__(self,fast=False):
        self.fast=bool(fast)
        self.stats=dict(pages=0,lines=0,low=0,empty=0)
    def read(self,p,index,ss,word=True,bad=False):
        import pymupdf as mu
        box=p.rect;area=box.get_area()
        images=sorted([mu.Rect(i['bbox'])&box for i in p.get_image_info()],key=lambda r:-r.get_area())
        full=bad or not ss or (word and images and images[0].get_area()>.8*area and
            sum(inside(s,images[0]) for s in ss)>.8*len(ss))
        spans=[];items=[];used=[]
        for r in ([box] if full else images):
            if not full:
                if r.width<68 or r.height<25 or r.get_area()<area*.009:continue
                if any((r&q).get_area()>.8*r.get_area() for q in used):continue
                if sum(inside(s,r) for s in ss)>2 or (not word and r.get_area()>.8*area and any(s.get('alpha')==0 and inside(s,r) for s in ss)):continue
            f=Frame(p,r,word,fast=self.fast)
            if not full:
                f.text=[s for s in f.text if not any(inside(s,mu.Rect(a['bbox'])) for a in ss)]
            if not f.text or (not full and sum(len(s['text']) for s in f.text)<5):continue
            used.append(r)
            self.stats['lines']+=len(f.text)
            self.stats['low']+=sum(s['confidence']<.85 for s in f.text)
            if not word:
                spans.extend(f.text);continue
            from ocr_fonts import estimate
            estimate(f)
            grids=f.grids()
            items.extend(Item(index,q,'table',g) for q,g in grids)
            items.extend(f.artwork(grids,index))
            baseline=None
            for s in sorted(f.text,key=lambda s:s['origin'][1]):
                if any(inside(s,q) for q,g in grids):continue
                x,y=s['origin']
                if baseline is None or y-baseline>s['size']*.52:baseline=y
                s['origin']=(x,baseline)
                spans.append(s)
        if used:self.stats['pages']+=1
        elif full:self.stats['empty']+=1
        return bool(full),spans,items,used

    def searchable(self,data,dst,step):
        import pymupdf as mu
        with mu.open(stream=data,filetype='pdf') as d:
            ft=mu.Font('cjk')
            layer=mu.open();overlay=[]
            for i,p in enumerate(d):
                step(i,len(d))
                if p.rotation:p.remove_rotation()
                # Include invisible text so re-running OCR cannot stack hidden layers.
                ss=[s for b in p.get_text('dict',flags=mu.TEXT_PRESERVE_WHITESPACE)['blocks']
                    for line in b.get('lines',[]) for s in line['spans'] if s['text'].strip()]
                _,spans,_,_=self.read(p,i,ss,False)
                if not spans:continue
                target=layer.new_page(width=p.rect.width,height=p.rect.height)
                target.insert_font(fontname='XFOcr',fontbuffer=ft.buffer)
                overlay.append(i)
                for s in spans:
                    t=s['text'];b=mu.Rect(s['bbox']);origin=mu.Point(s['origin'])
                    size=b.height*.8
                    sx=b.width/max(ft.text_length(t,fontsize=size),.1)
                    target.insert_text(origin,t,fontname='XFOcr',fontsize=size,render_mode=3,
                        morph=(origin,mu.Matrix(sx,1)))
            if overlay:
                layer.subset_fonts()
                for j,i in enumerate(overlay):
                    d[i].show_pdf_page(d[i].rect,layer,j)
            layer.close()
            d.save(dst,garbage=4,deflate=True)
