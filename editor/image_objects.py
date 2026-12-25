"""Select and edit raster image objects that already belong to a PDF page.

An image placed by another program (for example a scanned contract's seal) is
part of the page content stream.  Small images drawn directly by a page are
exposed as ``Page.objects`` marks.  Editing such a mark changes the existing
page content stream; it does not rebuild the page or re-encode the image.

Coordinates in a Mark are page coordinates with a top-left origin.  ``angle``
uses the same clockwise screen-angle convention as engine.overlay().
"""
from math import isfinite,radians,degrees,hypot,atan2,cos,sin
from dataclasses import replace

# The eight handles use local (-1,0,1) axes; (0,0) is the centre / body.
HANDLES=(('nw',-1,-1),('n',0,-1),('ne',1,-1),('e',1,0),
         ('se',1,1),('s',0,1),('sw',-1,1),('w',-1,0))

def multiply(m, n):
    """Compose two PDF affine matrices (``m`` after ``n``)."""
    a,b,c,d,e,f=m
    A,B,C,D,E,F=n
    return (a*A+c*B, b*A+d*B, a*C+c*D, b*C+d*D, a*E+c*F+e, b*E+d*F+f)

def inverse(m):
    a,b,c,d,e,f=m
    det=a*d-b*c
    if abs(det)<1e-12:
        raise ValueError('singular image matrix')
    A=d/det; B=-b/det; C=-c/det; D=a/det
    return (A,B,C,D,-(A*e+C*f),-(B*e+D*f))

def _resolved(value):
    return value.get_object() if hasattr(value,'get_object') else value

def _image_names(page):
    """Resource names which are image XObjects directly on this page."""
    try:
        resources=_resolved(page['/Resources'])
        xobjects=_resolved(resources.get('/XObject') or {})
        return {str(name) for name,ref in xobjects.items()
                if str(_resolved(ref).get('/Subtype'))=='/Image'}
    except Exception:
        return set()

def _ctm_before(ops, stop):
    """Current user-space CTM immediately before operation ``stop``."""
    ctm=(1,0,0,1,0,0); stack=[]
    for args,op in ops[:stop+1]:
        if op==b'q':
            stack.append(ctm)
        elif op==b'Q':
            if stack:ctm=stack.pop()
        elif op==b'cm':
            try:ctm=multiply(ctm,tuple(float(v) for v in args))
            except (TypeError,ValueError,OverflowError):return None
    return ctm

def centre(mark):
    w,h=mark.box()
    return mark.x+w/2,mark.y+h/2

def axes(mark):
    a=radians(mark.angle)
    return (cos(a),sin(a)),(-sin(a),cos(a))

def _box_for(w,h,angle):
    if angle%90==0:
        return (h,w) if angle%180 else (w,h)
    a=radians(angle); c=abs(cos(a)); s=abs(sin(a))
    return (w*c+h*s,w*s+h*c)

def from_ctm(ctm,height):
    """Return (left,top,w,h,angle) for an orthogonal, non-mirrored CTM."""
    a,b,c,d,e,f=ctm
    det=a*d-b*c
    w=hypot(a,b); h=hypot(c,d)
    if det<=0 or w<1e-6 or h<1e-6 or not all(isfinite(v) for v in (a,b,c,d,e,f)):
        return None
    if abs(a*c+b*d)>max(w*h*1e-3,1e-5):
        return None
    angle=degrees(atan2(-b,a))%360
    r=radians(angle)
    # The second axis must be the rotated local-y axis.
    if abs(c-h*sin(r))>max(w*h*1e-3,1e-3) or abs(d-h*cos(r))>max(w*h*1e-3,1e-3):
        return None
    xs=(e,e+a,e+c,e+a+c); ys=(f,f+b,f+d,f+b+d)
    x=min(xs); top=height-max(ys)
    bw=max(xs)-x; bh=max(ys)-min(ys)
    # Guard against a CTM whose skew survived the orthogonality check.
    exp_w,exp_h=_box_for(w,h,angle)
    if abs(bw-exp_w)>max(1e-3,w*1e-3) or abs(bh-exp_h)>max(1e-3,h*1e-3):
        return None
    return x,top,w,h,angle

def to_ctm(mark,height):
    """PDF image CTM for the current (possibly rotated) mark geometry."""
    a=mark.angle%360; r=radians(a); c=cos(r); s=sin(r)
    A=mark.w*c; B=-mark.w*s
    C=mark.h*s; D=mark.h*c
    cx,cy=centre(mark)
    e=cx-(A+C)/2
    f=(height-cy)-(B+D)/2
    return (A,B,C,D,e,f)

def page_objects(page):
    """Image objects for which this page offers reliable direct editing."""
    if page.rot:
        return ()
    try:
        p=page.src.reader.pages[page.index]
        ops=p.get_contents().operations
        names=_image_names(p)
    except Exception:
        return ()
    if not names:return ()
    width,height=page.size(); found=[]
    for i,(args,op) in enumerate(ops):
        if op!=b'Do' or not args or str(args[0]) not in names:continue
        ctm=_ctm_before(ops,i)
        if not ctm:continue
        geometry=from_ctm(ctm,height)
        if not geometry:continue
        left,top,w,h,angle=geometry
        if w<8 or h<8 or w*h>=width*height*.9:continue
        if left+w<0 or top+h<0 or left>width or top>height:continue
        from engine import Mark
        found.append(Mark('image-object',(str(args[0]),i,ctm),left,top,w,h,angle=angle))
    return tuple(found)

def attach_objects(pages):
    """Add selectable image objects to freshly loaded pages (idempotent)."""
    from dataclasses import replace
    result=[]
    for page in pages:
        current=getattr(page,'objects',())
        if not current:
            current=page_objects(page)
        result.append(replace(page,objects=tuple(current)) if current else page)
    return result

def image_png(page,mark):
    """PNG bytes for an image mark or for a page image XObject (with alpha)."""
    if mark.kind in ('picture','pen'):
        return mark.value
    if mark.kind!='image-object':
        raise ValueError('not an image object')
    name=mark.value[0]
    p=page.src.reader.pages[page.index]
    resources=_resolved(p['/Resources'])
    xobjects=_resolved(resources['/XObject'])
    # DictionaryObject.__getitem__ resolves indirect values; keep the raw
    # IndirectObject from items() so its PDF xref is available.
    ref=next((ref for key,ref in xobjects.items() if str(key)==name),None)
    xref=getattr(ref,'idnum',None)
    if not isinstance(xref,int):
        raise ValueError('image reference unavailable')
    import pymupdf as mu
    from PIL import Image
    from io import BytesIO
    with mu.open(stream=page.src.data,filetype='pdf') as doc:
        info=doc.extract_image(xref)
        im=Image.open(BytesIO(info['image'])).convert('RGBA')
        if info.get('smask'):
            mask=mu.Pixmap(doc,int(info['smask']))
            alpha=Image.frombytes('L',(mask.width,mask.height),mask.samples)
            if alpha.size!=im.size:alpha=alpha.resize(im.size)
            im.putalpha(alpha)
        out=BytesIO();im.save(out,'PNG')
        return out.getvalue()

def rotate_mark(mark,angle,centre_=None):
    """Return ``mark`` at ``angle`` degrees, keeping its centre fixed."""
    cx,cy=centre_ or centre(mark)
    new=replace(mark,angle=float(angle)%360)
    bw,bh=new.box()
    return replace(new,x=cx-bw/2,y=cy-bh/2)

def resize_mark(mark,handle,px,py,keep_ratio=False):
    """Resize from handle (name like 'se' or 'e') to page point (px,py)."""
    if handle not in {name for name,_,_ in HANDLES}:return mark
    hx,hy=next((x,y) for name,x,y in HANDLES if name==handle)
    bw,bh=mark.box(); cx=mark.x+bw/2; cy=mark.y+bh/2
    ux,uy=axes(mark)
    lx=(px-cx)*ux[0]+(py-cy)*ux[1]
    ly=(px-cx)*uy[0]+(py-cy)*uy[1]
    if hx and hy and keep_ratio:
        s=max((hx*lx+mark.w/2)/max(mark.w,1e-9),(hy*ly+mark.h/2)/max(mark.h,1e-9))
        s=max(s,8/max(mark.w,1e-9),8/max(mark.h,1e-9))
        nw=mark.w*s; nh=mark.h*s
    else:
        nw=max(8,hx*lx+mark.w/2) if hx else mark.w
        nh=max(8,hy*ly+mark.h/2) if hy else mark.h
    dx=hx*(nw-mark.w)/2 if hx else 0
    dy=hy*(nh-mark.h)/2 if hy else 0
    ncx=cx+ux[0]*dx+uy[0]*dy; ncy=cy+ux[1]*dx+uy[1]*dy
    nbw,nbh=_box_for(nw,nh,mark.angle)
    return replace(mark,w=nw,h=nh,x=ncx-nbw/2,y=ncy-nbh/2)

def handle_points(mark,rotate_pad=0):
    """Page-coordinate points for the eight handles plus optional rotation."""
    cx,cy=centre(mark); ux,uy=axes(mark)
    points={}
    for name,hx,hy in HANDLES:
        points[name]=(cx+ux[0]*hx*mark.w/2+uy[0]*hy*mark.h/2,
                      cy+ux[1]*hx*mark.w/2+uy[1]*hy*mark.h/2)
    if rotate_pad:
        points['rot']=(cx-uy[0]*(mark.h/2+rotate_pad),
                       cy-uy[1]*(mark.h/2+rotate_pad))
    return points

def hit_handle(mark,x,y,scale):
    """Name of the handle under page point (x,y), or None."""
    tol=max(9/max(scale,1e-6),.6)
    for name,(hx,hy) in handle_points(mark,27/max(scale,1e-6)).items():
        if hypot(x-hx,y-hy)<=tol:return name
    return None

def hit_image(mark,x,y):
    """Whether a page point lies in the (possibly rotated) image rectangle."""
    cx,cy=centre(mark); ux,uy=axes(mark)
    dx=x-cx; dy=y-cy
    lx=dx*ux[0]+dy*ux[1]; ly=dx*uy[0]+dy*uy[1]
    return abs(lx)<=mark.w/2 and abs(ly)<=mark.h/2

def apply_objects(pdf_page,objects,height=None):
    """Apply object geometry to a pypdf page's content stream, in place."""
    from pypdf.generic import FloatObject
    if height is None:
        try:height=float(pdf_page.cropbox.height)
        except Exception:return
    actions=[]
    for mark in objects:
        kind=getattr(mark,'kind',None)
        if kind not in ('image-object','image-object-deleted'):continue
        try:
            name,index,ctm=mark.value[:3]
            index=int(index)
            if kind=='image-object-deleted':
                actions.append((index,name,None,None));continue
            desired=to_ctm(mark,height)
            # Skip floating-point noise if the mark still matches the source.
            if all(abs(a-b)<=1e-4*max(1,abs(a),abs(b)) for a,b in zip(desired,ctm)):
                continue
            operand=multiply(inverse(ctm),desired)
            actions.append((index,name,operand,FloatObject))
        except (TypeError,ValueError,KeyError,OverflowError):
            continue
    if not actions:return
    try:
        contents=pdf_page.get_contents()
        if contents is None:return
        ops=contents.operations
        # Insert/remove from the end so recorded operation indices stay valid.
        for index,name,operand,_ in sorted(actions,key=lambda item:item[0],reverse=True):
            if not 0<=index<len(ops):continue
            args,op=ops[index]
            if op!=b'Do' or not args or str(args[0])!=name:continue
            if operand is None:
                ops[index:index+1]=[]
            else:
                ops[index:index+1]=[([],b'q'),
                    ([FloatObject(v) for v in operand],b'cm'),(list(args),op),([],b'Q')]
        pdf_page.replace_contents(contents)
    except Exception:
        # A structurally unusual page simply keeps its original placement.
        return
