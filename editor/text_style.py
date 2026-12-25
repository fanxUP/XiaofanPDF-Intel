"""PDF text runs with character-level visual overrides."""
from fontbar import Format,catalog
from original import substitute,local_font

def measure(par,text):
    faces=[];widths=[]
    for ch,fmt in zip(text,par.fonts or [None]*len(text)):
        if ch=='\n':
            faces.append(None);widths.append(0);continue
        fmt=fmt or Format()
        r=par.primary
        face=local_font(catalog()[fmt.name]) if fmt.name else None
        if not face or not face.face.charToGlyph.get(ord(ch)):face=substitute(r,ch)
        size=fmt.pt or par.source_pt
        color=fmt.color or tuple(r.color[:3])
        faces.append((face.fontName,size,color,fmt.bold))
        widths.append(face.stringWidth(ch,size))
    return faces,widths

def draw_span(c,text,faces,widths,a,b,x,y):
    while a<b:
        e=a+1
        while e<b and faces[e]==faces[a]:e+=1
        name,size,color,heavy=faces[a]
        c.saveState()
        rgb=[v/255 for v in color]
        c.setFillColorRGB(*rgb)
        obj=c.beginText(x,y);obj.setFont(name,size)
        if heavy:
            c.setStrokeColorRGB(*rgb);c.setLineWidth(size*.035);obj.setTextRenderMode(2)
        obj.textOut(text[a:e]);c.drawText(obj);c.restoreState()
        x+=sum(widths[a:e]);a=e

