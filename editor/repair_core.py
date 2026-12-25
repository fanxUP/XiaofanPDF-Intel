"""One-page offline cleanup. Only the disposable helper opens MuPDF or GPU contexts."""
from io import BytesIO
from pathlib import Path
import json
from PIL import Image,ImageDraw
import numpy as np

def native(data,translucent=False):
    from pypdf import PdfWriter,PdfReader
    from pypdf.generic import NameObject,ArrayObject
    w=PdfWriter()
    pg=w.add_page(PdfReader(BytesIO(data)).pages[0])
    count=0
    if '/Annots' in pg:
        keep=ArrayObject()
        for item in pg['/Annots']:
            if item.get_object().get('/Subtype')=='/Watermark':count+=1
            else:keep.append(item)
        pg[NameObject('/Annots')]=keep
    stream=pg.get_contents()
    if stream is not None:
        resources=pg.get('/Resources',{})
        states=resources.get_object().get('/ExtGState',{}) if resources else {}
        if states:states=states.get_object()
        ops=stream.operations
        spans=[]
        marked=[]
        stack=[]
        alpha=1
        for j,(args,op) in enumerate(ops):
            if op in (b'BDC',b'BMC'):
                props=args[1] if len(args)>1 else {}
                if isinstance(props,str) and resources:
                    props=resources.get_object().get('/Properties',{})
                    if props:props=props.get_object().get(args[1],{})
                    if props:props=props.get_object()
                ismark=bool(args and (args[0]=='/Watermark' or
                    (args[0]=='/Artifact' and isinstance(props,dict) and props.get('/Subtype')=='/Watermark')))
                marked.append((j,ismark))
            elif op==b'EMC' and marked:
                start,yes=marked.pop()
                if yes:spans.append((start,j))
            elif op==b'q':stack.append((j,alpha))
            elif op==b'Q' and stack:
                start,alpha=stack.pop()
            elif op==b'gs' and args and args[0] in states:
                alpha=float(states[args[0]].get_object().get('/ca',alpha))
            elif translucent and 0<alpha<=.4 and stack and op in (b'Do',b'Tj',b'TJ',b"'",b'"'):
                # Opt-in only. Keep all state and path operators, ignore opaque objects.
                spans.append((j,j))
        if spans:
            remove=set()
            for lo,hi in sorted(spans,key=lambda p:(p[0],-p[1])):
                if lo not in remove:
                    remove.update(range(lo,hi+1))
                    count+=1
            stream.operations=[v for j,v in enumerate(ops) if j not in remove]
            pg.replace_contents(stream)
    if not count:return data,0
    out=BytesIO()
    w.write(out)
    return out.getvalue(),count

def mask_for(im,opts):
    import cv2
    h,w=im.shape[:2]
    strokes=opts['strokes']
    mode=opts['mode']
    m=Image.new('L',(w,h),0 if strokes or mode>=2 else 255)
    dr=ImageDraw.Draw(m)
    for kind,width,points in strokes:
        pts=[(min(w-1,int(x*w)),min(h-1,int(y*h))) for x,y in points]
        if kind==0:
            a,b=pts[0],pts[-1]
            dr.rectangle((min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])),fill=255)
        elif kind==2 and len(pts)>2:dr.polygon(pts,fill=255)
        else:
            n=max(1,round(width*min(h,w)))
            dr.line(pts,fill=255,width=n,joint='curve')
            for x,y in (pts[0],pts[-1]):dr.ellipse((x-n//2,y-n//2,x+n//2,y+n//2),fill=255)
    area=np.asarray(m)>0
    gray=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY)
    if opts.get('color') is not None:
        area&=np.max(cv2.absdiff(im,tuple(map(float,opts['color']))+(0.,)),axis=2)<=opts['level']
    elif mode==1:
        area&=(gray>=max(65,220-opts['level']*2))&(gray<251)
        area&=np.ptp(im,axis=2)<38
    if mode==1 and opts['protect']:
        red=(im[:,:,0].astype('int16')-np.maximum(im[:,:,1],im[:,:,2])>40)
        dark=gray<85
        # Keep dark text, small antialiased edges, seal pixels and long table rules.
        keep=cv2.dilate((dark|red).astype('uint8'),np.ones((3,3),np.uint8))
        if mode==1:
            for shape in [(1,max(w//25,15)),(max(h//25,15),1)]:
                rules=cv2.morphologyEx((gray<196).astype('uint8'),cv2.MORPH_OPEN,np.ones(shape,np.uint8))
                keep|=rules-cv2.morphologyEx(rules,cv2.MORPH_OPEN,np.ones((7,7),np.uint8))
        area&=keep==0
    return area.astype('uint8')*255

def crop_bounds(mask,margin=32):
    # Adapted from Sanster/IOPaint iopaint/model/base.py _crop_box (Apache-2.0).
    # Changed for inclusive edge pixels and a boolean mask, no server or torch.
    import cv2
    x,y,w,h=cv2.boundingRect(mask)
    height,width=mask.shape
    l=max(0,min(x-margin,width-w-2*margin))
    t=max(0,min(y-margin,height-h-2*margin))
    return l,t,min(width,l+w+2*margin),min(height,t+h+2*margin)

def source_grid(page,mu,default,opts):
    # Use the embedded pixel grid for full-page images, including rotated scans.
    # Render the composite so previous edits, text and transparency are preserved.
    try:
        rect=page.rect
        images=page.get_image_info()
        for item in images:
            box=mu.Rect(item['bbox'])*page.rotation_matrix
            if any(abs(a-b)>.1 for a,b in zip(rect,box)):continue
            w,h=item['width'],item['height']
            if page.rotation%180:w,h=h,w
            if not (min(w,h)>=32 and max(w,h)<=5000 and w*h<=12000000):continue
            if abs((w*rect.height)/(h*rect.width)-1)>.01:continue
            return mu.Matrix((w-.0005)/rect.width,(h-.0005)/rect.height)
        points=[mu.Point(x*rect.width,y*rect.height) for _,_,pts in opts['strokes'] for x,y in pts]
        for item in images:
            box=mu.Rect(item['bbox'])*page.rotation_matrix
            if not points or box.is_empty or not all(q in box for q in points):continue
            w,h=item['width'],item['height']
            if page.rotation%180:w,h=h,w
            z=min(w/box.width,h/box.height,(11500000/rect.get_area())**.5,5000/max(rect.width,rect.height))
            if z>default.a:return mu.Matrix(z,z)
    except (ValueError,RuntimeError,ZeroDivisionError):pass
    return default

def contexts(mask):
    # IOPaint Crop geometry. Keep neighbouring mask pixels in each input.
    import cv2
    h,w=mask.shape
    if max(h,w)<=800:
        yield 0,0,w,h
        return
    def span(start,size,limit):
        n=min(limit,2*(size//2+128))
        a=min(max(0,start-128),limit-n)
        return a,a+n
    seen=set()
    for c in cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]:
        x,y,cw,ch=cv2.boundingRect(c)
        l,r=span(x,cw,w)
        t,b=span(y,ch,h)
        if (l,t,r,b) not in seen:
            seen.add((l,t,r,b))
            yield l,t,r,b

def repeating_patch(im,mask,factor=1):
    # Require independent agreement on both sides before repeating any detail.
    # Reject gradients, text, sparse edges and irregular neighbouring texture.
    import cv2
    x,y,w,h=cv2.boundingRect(mask)
    if min(w,h)<7 or max(w,h)>560*factor or cv2.countNonZero(mask)<w*h*.38:return None
    if h>w:
        ans=_repeat_horizontal(im.transpose(1,0,2),mask.T,y,x,h,w,factor)
        return None if ans is None else ans.transpose(1,0,2)
    return _repeat_horizontal(im,mask,x,y,w,h,factor)

def _repeat_horizontal(im,mask,x,y,w,h,factor):
    H,W=mask.shape
    pad=min(14*factor,max(6*factor,h//3))
    if y<pad or y+h+pad>H:return None
    room=min(x,W-x-w)-pad
    if room<w+pad*2:return None
    import cv2
    gray=cv2.cvtColor(np.ascontiguousarray(im[y-pad:y+h+pad]),cv2.COLOR_RGB2GRAY)
    l=x-pad;r=x+w+pad
    ring=mask[y-pad:y+h+pad,l:r]==0
    ring[pad:-pad,pad:-pad]=False
    a=gray[:,l:r].astype(np.float32)
    if a[ring].std()<34:return None
    edge=a[:,pad:-pad]
    for band in (edge[:pad],edge[-pad:]):
        if band.std()<30 or np.max(np.count_nonzero(np.diff(band>band.mean(),axis=1),axis=1))<6:return None
    def match(side):
        best=None
        for shift in range(w+pad*2,min(room,w+pad*2+90*factor)+1):
            j=l+shift*side
            v=gray[:,j:j+r-l]
            err=np.mean(np.abs(a[ring]-v[ring]))
            if best is None or err<best[0]:best=err,j
        if best is None or best[0]>a[ring].std()*.35:return None
        j=best[1]+pad
        if mask[y:y+h,j:j+w].any():return None
        return im[y:y+h,j:j+w]
    left=match(-1);right=match(1)
    if left is None or right is None:return None
    err=np.abs(left.astype(np.float32)-right).mean(axis=2)
    if err.mean()>22 or np.mean(err>65)>.09:return None
    u=np.linspace(0,1,w,dtype=np.float32)[None,:,None]
    blend=np.rint(left*(1-u)+right*u).astype(np.uint8) if factor==1 else left
    out=im.copy()
    active=mask[y:y+h,x:x+w]>0
    out[y:y+h,x:x+w][active]=blend[active]
    return out

def inpaint_grid(im,mask,model):
    # All predictions see the original page, not a previous crop's output.
    boxes=list(contexts(mask))
    l=min(v[0] for v in boxes);t=min(v[1] for v in boxes)
    r=max(v[2] for v in boxes);b=max(v[3] for v in boxes)
    out=im[t:b,l:r].copy()
    for x,y,u,v in boxes:
        region=im[y:v,x:u]
        m=mask[y:v,x:u]
        patch=repeating_patch(im,mask) if len(boxes)==1 else None
        if patch is not None:
            model.kind='CPU'
            return (l,t,r,b),patch[t:b,l:r]
        out[y-t:v-t,x-l:u-l]=model.repair(region,m)
    return (l,t,r,b),out

def raster(data,opts,model=None):
    import cv2,pymupdf as mu
    with mu.open(stream=data,filetype='pdf') as doc:
        p=doc[0]
        rect=p.rect
        scale=min(2.5,3200/max(rect.width,rect.height),(4800000/rect.get_area())**.5)
        grid=mu.Matrix(scale,scale)
        if opts['mode']==3:grid=source_grid(p,mu,grid,opts)
        pix=p.get_pixmap(matrix=grid,colorspace=mu.csRGB,alpha=False,annots=False)
        im=np.frombuffer(pix.samples,dtype='uint8').reshape(pix.height,pix.width,3)
        mask=mask_for(im,opts)
        if not mask.any():return data,0
        l,t,r,b=crop_bounds(mask,128 if opts['mode']==3 else 32)
        if opts['mode']==3 and max(mask.shape)<=800:l,t,r,b=0,0,im.shape[1],im.shape[0]
        pure=opts['mode']==3 and getattr(model,'mode',2)==2
        if pure:
            (l,t,r,b),fixed=inpaint_grid(im,mask,model)
        orig=im[t:b,l:r]
        m=mask[t:b,l:r]
        if opts['mode']==1:
            fixed=np.full_like(orig,255)
        elif opts['mode']==2:
            # IOPaint iopaint/model/opencv2.py, adapted for RGB without a server.
            # Refuse a crop with no source pixels to sample.
            if m.all():raise ValueError('Select a smaller region / 请缩小选区')
            flag=cv2.INPAINT_NS if opts.get('ns') else cv2.INPAINT_TELEA
            fixed=cv2.inpaint(orig,m,opts.get('radius',3),flag)
        elif not pure:
            fixed=model.repair(orig,m)
        target=mu.Rect(l*rect.width/pix.width,t*rect.height/pix.height,r*rect.width/pix.width,b*rect.height/pix.height)
        if pure and model.kind=='CPU' and (r-l)*(b-t)<500000:
            # Re-render only the local texture at display resolution for zoomed views.
            z=3
            x0,y0,x1,y1=max(0,l-180),max(0,t-180),min(pix.width,r+180),min(pix.height,b+180)
            clip=mu.Rect(x0/grid.a,y0/grid.d,x1/grid.a,y1/grid.d)
            detail=p.get_pixmap(matrix=mu.Matrix(grid.a*z,grid.d*z),clip=clip,alpha=False,annots=False)
            hi=np.frombuffer(detail.samples,np.uint8).reshape(detail.height,detail.width,3)
            hm=np.zeros(hi.shape[:2],np.uint8)
            a=l*z-detail.x;c=t*z-detail.y
            sl=np.s_[c:c+(b-t)*z,a:a+(r-l)*z]
            if hm[sl].shape==((b-t)*z,(r-l)*z):
                hm[sl]=cv2.resize(m,None,fx=z,fy=z,interpolation=cv2.INTER_NEAREST)
                enhanced=repeating_patch(hi,hm,z)
                if enhanced is not None:
                    orig,m,fixed=hi[sl],hm[sl],enhanced[sl]
                    target=mu.Rect(l/grid.a,t/grid.d,r/grid.a,b/grid.d)
        if not np.any((fixed!=orig)&(m[:,:,None]>0)):return data,0
        # Insert only affected pixels, leave text, vectors and annotations intact.
        # Keep RGB even under fully transparent pixels. PDFium resamples
        # RGB and SMask independently; RGBA PNG zeroes RGB and leaves a dark rim.
        alpha=m
        if opts['mode']>=2 and not (pure and model.kind=='CPU'):
            dist=cv2.distanceTransform(m,cv2.DIST_L2,5)
            # Feather inwards only, with a shorter ramp for narrow strokes.
            ramp=max(1.,min(5.,float(dist.max())*.28))
            u=np.clip(dist/ramp,0.,1.)
            alpha=np.rint(255*u*u*(3-2*u)).astype(np.uint8)
        rgb=np.where((m>0)[:,:,None],fixed,orig)
        buf=BytesIO()
        matte=BytesIO()
        Image.fromarray(rgb).save(buf,format='PNG')
        Image.fromarray(alpha).save(matte,format='PNG')
        if pure:
            # Prevent outward pixel snapping at crop edges during PDF rendering.
            dx=.01*rect.width/pix.width;dy=.01*rect.height/pix.height
            target=mu.Rect(target.x0+dx,target.y0+dy,target.x1-dx,target.y1-dy)
        angle=p.rotation
        p.insert_image(target*p.derotation_matrix,stream=buf.getvalue(),mask=matte.getvalue(),rotate=angle,keep_proportion=False,overlay=True)
        return doc.tobytes(garbage=3,deflate=True),1


import sys,subprocess,tempfile,os

def available():
    return True

def load_mi():
    from mi_engine import Engine
    return Engine()

def worker(folder):
    global cache
    cache=None
    import time,os,ctypes
    base=Path(folder)
    if not (base/'parent').exists():return execute(folder)
    parent=int((base/'parent').read_text())
    try:
        if (base/'warm').exists() and available():
            try:cache=load_mi()
            except Exception:cache=None
        while os.getppid()==parent:
            if (base/'quit').exists():break
            if not (base/'go').exists():
                time.sleep(.025)
                continue
            (base/'go').unlink()
            execute(base/'job')
            (base/'done').touch()
    finally:
        if cache:cache.close()
    return 0

def execute(folder):
    global cache

    import traceback
    root=Path(folder)
    try:
        opts=json.loads((root/'job.json').read_text('utf8'))
        model=None
        if opts['mode']==3:
            if not available():raise RuntimeError('MI-GAN unavailable')
            if cache is None:
                try:cache=load_mi()
                except OSError as e:raise ValueError('请检查 _internal 下的 migan_pipeline_v2.onnx 是否缺失或损坏。 / Cannot start engine. Check permissions and installation.') from e
            model=cache
            model.mode=opts.get("mi_mode",2)
        total=0
        notices={}
        engine=""
        for i in range(opts['count']):
            if model:model.info=''
            data=(root/f'{i}.pdf').read_bytes()
            if opts['mode']==0:
                output,n=native(data,opts['transparent'])
            else:output,n=raster(data,opts,model)
            if model and model.info:
                notices[model.info]=notices.get(model.info,0)+1
            if n:
                if model:engine=model.kind
                (root/f'{i}.out').write_bytes(output)
                total+=n
            (root/'progress').write_text(str(i+1))
        (root/'result.json').write_text(json.dumps([total,engine,notices]),encoding='utf8')
        return 0
    except Exception:
        (root/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        return 1

