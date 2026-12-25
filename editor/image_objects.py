"""Select and move raster image objects that already belong to a PDF page.

An image placed by another program (for example a scanned contract's seal) is
part of the page content stream.  Small, unrotated images drawn directly by a
page are exposed as ``Page.objects`` marks.  Moving such a mark changes it in
the existing page content stream; it does not flatten or rebuild the page.
"""
from math import isfinite

def multiply(m, n):
    """Compose two PDF affine matrices (``m`` is applied after ``n``)."""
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
    return value.get_object() if hasattr(value, 'get_object') else value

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
    ctm=(1,0,0,1,0,0)
    stack=[]
    for args,op in ops[:stop+1]:
        if op==b'q':
            stack.append(ctm)
        elif op==b'Q':
            if stack:ctm=stack.pop()
        elif op==b'cm':
            try:ctm=multiply(ctm,tuple(float(v) for v in args))
            except (TypeError,ValueError,OverflowError):return None
    return ctm

def page_objects(page):
    """Image objects for which this page offers direct, reliable dragging."""
    if page.rot:
        return ()
    try:
        p=page.src.reader.pages[page.index]
        ops=p.get_contents().operations
        names=_image_names(p)
    except Exception:
        return ()
    if not names:
        return ()
    width,height=page.size()
    found=[]
    for i,(args,op) in enumerate(ops):
        if op!=b'Do' or not args or str(args[0]) not in names:
            continue
        ctm=_ctm_before(ops,i)
        if not ctm:
            continue
        a,b,c,d,e,f=ctm
        # Only axis-aligned placements can be translated by a page-space
        # offset without also solving rotation / mirroring in the content.
        if abs(b)>1e-4 or abs(c)>1e-4 or a<=0 or d<=0:
            continue
        w=a; h=d
        if w<8 or h<8 or not all(isfinite(v) for v in (w,h,e,f)):
            continue
        # The page's own background scan covers the whole page.  Leave it
        # alone; seals, signatures, logos and photos remain selectable.
        if w*h>=width*height*.9:
            continue
        left=e; top=height-(f+h)
        if left+w<0 or top+h<0 or left>width or top>height:
            continue
        from engine import Mark
        found.append(Mark('image-object',(str(args[0]),i,ctm,left,top),left,top,w,h))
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

def apply_objects(pdf_page, objects):
    """Apply the moves of ``image-object`` marks to a pypdf page, in place."""
    from pypdf.generic import FloatObject
    moves=[]
    for mark in objects:
        if getattr(mark,'kind',None)!='image-object':
            continue
        try:
            name,index,ctm,left,top=mark.value
            dx=float(mark.x)-float(left); dy=float(mark.y)-float(top)
            if abs(dx)<.005 and abs(dy)<.005:
                continue
            if not all(isfinite(v) for v in (dx,dy)) or abs(dx)>100000 or abs(dy)>100000:
                continue
            # Mark coordinates use a top-left origin; PDF user space is y-up.
            translation=(1,0,0,1,dx,-dy)
            operand=multiply(multiply(inverse(ctm),translation),ctm)
            moves.append((int(index),name,operand))
        except (TypeError,ValueError,KeyError,OverflowError):
            continue
    if not moves:
        return
    try:
        contents=pdf_page.get_contents()
        if contents is None:return
        ops=contents.operations
        # Insert from the end so earlier recorded operation indices stay valid.
        for index,name,operand in sorted(moves,key=lambda item:item[0],reverse=True):
            if not 0<=index<len(ops):continue
            args,op=ops[index]
            if op!=b'Do' or not args or str(args[0])!=name:continue
            do=(list(args),op)
            ctm_args=[FloatObject(v) for v in operand]
            ops[index:index+1]=[([],b'q'),(ctm_args,b'cm'),do,([],b'Q')]
        pdf_page.replace_contents(contents)
    except Exception:
        # A structurally unusual page simply keeps its original placement.
        return
