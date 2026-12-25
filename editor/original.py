from languages import ui_text
"""Rewrite PDF text-show operators while preserving the surrounding graphics state."""
import math, re, secrets, string
from ctypes import c_uint
from functools import lru_cache
from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path
import os
from engine import Source, make_pdf

@dataclass
class Run:
    start:int
    end:int
    text:str
    font:str
    name:str
    size:float
    pt:float
    box:tuple
    state:dict
    advance:float
    gaps:dict
    codes:list
    original:"Font"
    matrix:tuple
    color:tuple
    glyphs:list
    endfont:str
    restore:float|None=None

def rawbytes(x):
    from pypdf.generic import TextStringObject
    return x.original_bytes if isinstance(x,TextStringObject) else bytes(x)

def screen_box(bounds,crop,rotation):
    x,y,r,t=crop
    a,b,c,d=bounds
    return {0:(a-x,t-d,c-x,t-b),90:(b-y,a-x,d-y,c-x),
            180:(r-c,b-y,r-a,d-y),270:(t-d,r-c,t-b,r-a)}[rotation%360]

def operators(stream):
    state={'Tc':0.,'Tw':0.,'Tz':100.,'Tr':0.,'Ts':0.}
    stack=[]
    for i,(args,op) in enumerate(stream.operations):
        if op==b'q':stack.append(state.copy())
        elif op==b'Q' and stack:state=stack.pop()
        elif op==b'Tf':state.update(font=str(args[0]),size=float(args[1]))
        elif op in (b'Tc',b'Tw',b'Tz',b'Tr',b'Ts'):state[op.decode()]=float(args[0])
        elif op in (b'Tj',b'TJ',b"'",b'"'):
            if op==b'"':state.update(Tw=float(args[0]),Tc=float(args[1]))
            parts=args[0] if op==b'TJ' else [args[-1]]
            if any(isinstance(v,(str,bytes)) and rawbytes(v) for v in parts):
                yield i,parts,state.copy()

def decode_run(parts,f,st):
    chars=[];codes=[];gaps={};advance=0
    for v in parts:
        if isinstance(v,(str,bytes)):
            data=rawbytes(v)
            if not data:continue
            seq=f.decode(data)
            if not seq or len(data)%len(seq):raise ValueError()
            step=len(data)//len(seq)
            for j,code in enumerate(seq):
                ch=f.get_unicode_characters(code)
                if len(ch)!=1 or len(ch[0])!=1:raise ValueError()
                chars.append(ch[0]);codes.append(data[j*step:(j+1)*step])
            advance+=width(f,seq,st)
        else:
            gaps[len(chars)]=gaps.get(len(chars),0)+float(v)
            advance-=float(v)
    return ''.join(chars),codes,gaps,advance

def width(f,seq,st):
    return f.get_advance(seq,font_size=st['size'],character_spacing=st['Tc'],word_spacing=st['Tw'])/st['size']

def runs(page):
    import pypdfium2.raw as raw
    from pypdf.generic._font import Font
    from pypdf.generic import NameObject
    pg=page.src.reader.pages[page.index]
    stream=pg.get_contents()
    if stream is None:return []
    ops=list(operators(stream))
    if not ops:return []
    p=page.src.doc[page.index]
    tp=p.get_textpage()
    result=[];fonts={}
    try:
        objects=list(p.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT],max_depth=1,textpage=tp))
        if len(objects)!=len(ops):return []
        for (i,parts,st),obj in zip(ops,objects):
            try:
                key=st['font'];size=st['size']
                if size<=0 or st['Tr'] not in (0,1,2) or st['Tz']<=0:continue
                if key not in fonts:
                    res=pg['/Resources']['/Font'][key]
                    if str(res.get('/Encoding','')).endswith('-V') or res.get('/Subtype')=='/Type3':continue
                    fonts[key]=Font.from_font_resource(res)
                f=fonts[key]
                text,codes,gaps,advance=decode_run(parts,f,st)
                if not text or text.split()!=obj.extract().split() or any(ord(k)<32 or k=='�' for k in text):continue
                mat=obj.get_matrix().get();a,b,c,d,x,y=mat
                pt=size*math.hypot(c,d)
                if pt<.1 or not math.isclose(size,obj.get_font_size(),rel_tol=.001):continue
                box=screen_box(obj.get_bounds(),p.get_bbox(),p.get_rotation()+page.rot)
                rgba=[c_uint() for _ in range(4)]
                ok=raw.FPDFPageObj_GetFillColor(obj,*rgba)
                color=tuple(e.value for e in rgba)
                if ok and color[-1]==0:continue
                name=f.name.split('+')[-1]
                run=Run(i,i,text,key,name,size,pt,box,st,advance,gaps,codes,f,mat,color,[(NameObject(key),bs,f) for bs in codes],key)
                gap=join_gap(result[-1],run,stream) if result else None
                if gap is not None:
                    prev=result[-1];offset=len(prev.text)
                    if any(op in (b'Td',b'Tm') for _,op in stream.operations[prev.end+1:i]):
                        prev.restore=advance
                    elif prev.restore is not None:prev.restore+=advance
                    if abs(gap)>.001:
                        prev.gaps[offset]=prev.gaps.get(offset,0)+gap
                        prev.advance-=gap
                    prev.text+=text;prev.codes.extend(codes)
                    prev.end=i;prev.advance+=advance;prev.endfont=key;prev.glyphs.extend(run.glyphs)
                    for k,v in gaps.items():prev.gaps[k+offset]=prev.gaps.get(k+offset,0)+v
                    prev.box=tuple(fn(m,n) for fn,m,n in zip([min,min,max,max],prev.box,box))
                else:result.append(run)
            except (KeyError,ValueError,TypeError,UnicodeError,LookupError,ZeroDivisionError):continue
    finally:
        tp.close();p.close()
    return [r for r in result if r.text.strip()]

def join_gap(prev,run,stream):
    if dict(prev.state,font=None)!=dict(run.state,font=None) or re.sub(r'-[1-9]00$','',prev.name)!=re.sub(r'-[1-9]00$','',run.name) or prev.color!=run.color or run.start-prev.end>5:return
    if any(op not in (b'Tf',b'Tz',b'Td',b'Tm') for _,op in stream.operations[prev.end+1:run.start]):return
    if stream.operations[run.start][1] not in (b'Tj',b'TJ'):return
    a,b,c,d,x,y=prev.matrix
    if any(abs(i-j)>.0001 for i,j in zip(prev.matrix[:4],run.matrix[:4])):return
    dx=run.matrix[4]-x;dy=run.matrix[5]-y
    norm=math.hypot(a,b)
    if norm<.0001 or abs(a*dy-b*dx)/norm>prev.pt*.025:return
    pos=(a*dx+b*dy)/(norm*norm)*1000/prev.size
    gap=prev.advance-pos
    if abs(gap)<300:return gap

def mapping(run):
    f=run.original
    enc=f.encoding
    table={}
    if isinstance(enc,dict):
        for i in range(256):
            key=chr(i)
            if f.character_map and key not in f.character_map:continue
            if not f.character_map and '+' in f.name:continue
            ch=f.character_map.get(key,enc.get(i))
            if ch and len(ch)==1:table.setdefault(ch,bytes([i]))
    elif f.character_map:
        for code,ch in f.character_map.items():
            if len(code)==1 and len(ch)==1:
                try:table.setdefault(ch,code.encode(enc,'surrogatepass'))
                except UnicodeError:pass
    table.update((c,b) for c,(k,b,_) in zip(run.text,run.glyphs) if k==run.font)
    return table

@lru_cache(maxsize=20)
def local_font(filename):
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase import pdfmetrics
    from mac_support import font
    path=font(filename)
    name='xf_'+path.stem
    tt=TTFont(name,str(path))
    pdfmetrics.registerFont(tt)
    return tt

def substitute(run,ch):
    name=run.name.lower().replace(' ','')
    bold='bold' in name or '粗' in name
    italic='italic' in name or 'oblique' in name
    suffix='bi' if bold and italic else 'bd' if bold else 'i' if italic else ''
    candidates=[]
    if '\uac00'<=ch<='\ud7a3':candidates.append('malgunbd.ttf' if bold else 'malgun.ttf')
    if 'yugothic' in name or '\u3040'<=ch<='\u30ff':candidates.extend(['YuGothM.ttc','msgothic.ttc'])
    for terms,filename in [
        (('lucidaconsole',),'lucon.ttf'),(('consolas',),'consola.ttf'),(('simsun','宋体','song','ming'),'simsun.ttc'),
        (('simhei','黑体'),'simhei.ttf'),(('fang','仿宋'),'simfang.ttf'),
        (('kai','楷'),'simkai.ttf'),(('yahei','雅黑'),'msyhbd.ttc' if bold else 'msyh.ttc'),
        (('times','serif'),'times'+suffix+'.ttf'),
        (('arial','helvetica'),'arial'+suffix+'.ttf'),
        (('courier',),'cour'+suffix+'.ttf'),(('calibri',),'calibri'+('b' if suffix=='bd' else suffix)+'.ttf')]:
        if any(k in name for k in terms):candidates.append(filename)
    candidates+=['msyhbd.ttc' if bold else 'msyh.ttc','simsun.ttc','simhei.ttf']
    for filename in candidates:
        try:tt=local_font(filename)
        except Exception:continue
        if tt and tt.face.charToGlyph.get(ord(ch)):return tt
    raise ValueError(ui_text('本机字体无法显示字符 “')+ch+ui_text('”，请改用其他字符。'))

def embed(writer,resources,tt,chars):
    # ReportLab subsets the replacement glyphs and emits a matching ToUnicode map.
    from pypdf import PdfReader
    from pypdf.generic import NameObject
    from pypdf.generic._font import Font
    def draw(c):
        c.setFont(tt.fontName,12);c.drawString(0,10,''.join(chars))
    sample=PdfReader(BytesIO(make_pdf(500,100,draw))).pages[0]
    fonts=resources['/Font']
    result=[];n=0
    for args,op in sample.get_contents().operations:
        if op==b'Tf':ref=args[0]
        if op!=b'Tj':continue
        while '/XF'+str(n) in fonts:n+=1
        key=NameObject('/XF'+str(n))
        source=sample['/Resources']['/Font'][ref]
        # Distinguish each newly embedded subset from existing subsets in the document.
        prefix=''.join(secrets.choice(string.ascii_uppercase) for _ in range(6))
        base=NameObject('/'+prefix+'+'+str(source['/BaseFont']).split('+')[-1].lstrip('/'))
        source[NameObject('/BaseFont')]=base
        source['/FontDescriptor'][NameObject('/FontName')]=base
        fonts[key]=source.indirect_reference.clone(writer)
        f=Font.from_font_resource(source)
        result.extend((key,bytes([byte]),f) for byte in rawbytes(args[0]))
    if len(result)!=len(chars):raise ValueError(ui_text('无法生成可靠的替代字形。'))
    return dict(zip(chars,result))

def rewrite(page,run,new):
    from pypdf import PdfWriter
    from pypdf.generic import NameObject
    from pypdf.generic import ArrayObject
    from pypdf.generic import FloatObject
    from pypdf.generic import ByteStringObject
    import pypdfium2.raw as raw
    if len(new)>3000 or any(ord(c)<32 for c in new):raise ValueError(ui_text('仅支持单行常规文字。'))
    if new==run.text:return page,ui_text('未修改')
    writer=PdfWriter()
    pg=writer.add_page(page.src.reader.pages[page.index])
    stream=pg.get_contents();ops=stream.operations
    table=mapping(run);missing={}
    orig=dict(zip(run.text,run.glyphs))
    enc=str(pg['/Resources']['/Font'][run.font].get('/Encoding',''))
    if enc.startswith('/Uni') and enc.endswith(('-UCS2-H','-UTF16-H')):
        table.update((ch,ch.encode('utf-16-be')) for ch in new if ord(ch)<65536)
    for ch in dict.fromkeys(new):
        if ch not in table and ch not in orig:
            tt=substitute(run,ch)
            missing.setdefault(tt,[]).append(ch)
    fall={}
    for tt,chars in missing.items():fall.update(embed(writer,pg['/Resources'],tt,chars))
    key=NameObject(run.font);st=run.state
    gaps=run.gaps if len(new)==len(run.text) else {}
    chunks=[];advance=0
    for j,ch in enumerate(new):
        if ch in orig:
            k,bs,f=run.glyphs[j] if j<len(run.text) and run.text[j]==ch else orig[ch]
        elif ch in table:
            bs=table[ch]
            k,f=key,run.original
        else:k,bs,f=fall[ch]
        if not chunks or chunks[-1][0]!=k:chunks.append((k,ArrayObject()))
        arr=chunks[-1][1]
        if j in gaps:
            arr.append(FloatObject(gaps[j]));advance-=gaps[j]
        if arr and isinstance(arr[-1],bytes):arr[-1]=ByteStringObject(arr[-1]+bs)
        else:arr.append(ByteStringObject(bs))
        advance+=width(f,f.decode(bs),st)
    if new and len(new) in gaps:
        delta=gaps[len(new)]
        chunks[-1][1].append(FloatObject(delta));advance-=delta
    tz=st['Tz'];size=FloatObject(run.size)
    # Keep the text cursor at its original endpoint so following operators stay fixed.
    ratio=1.
    if new and advance>run.advance+1 and run.advance>0:
        ratio=run.advance/advance
        if ratio<.60:raise ValueError(ui_text('新文字太长，无法在原位置清晰显示。请缩短内容。'))
    replacement=[]
    args,op=ops[run.start]
    if op==b'"':replacement.extend([([args[0]],b'Tw'),([args[1]],b'Tc')])
    if op in (b"'",b'"'):replacement.append(([],b'T*'))
    if ratio!=1:replacement.append(([FloatObject(tz*ratio)],b'Tz'))
    current=key
    for k,arr in chunks:
        if k!=current:replacement.append(([k,size],b'Tf'));current=k
        replacement.append(([arr],b'TJ'))
    if current!=run.endfont:replacement.append(([NameObject(run.endfont),size],b'Tf'))
    if ratio!=1:replacement.append(([FloatObject(tz)],b'Tz'))
    shift=advance*ratio-run.advance
    if run.restore is not None:
        replacement.extend((args,op) for args,op in ops[run.start+1:run.end] if op in (b'Td',b'Tm'))
        shift=-run.restore
    if abs(shift)>.001:replacement.append(([ArrayObject([FloatObject(shift)])],b'TJ'))
    stream.operations=ops[:run.start]+replacement+ops[run.end+1:]
    pg.replace_contents(stream)
    buf=BytesIO();writer.write(buf)
    src=Source(data=buf.getvalue())
    p=src.doc[0];tp=p.get_textpage()
    try:
        actual=''.join(o.extract() for o in p.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT],max_depth=1,textpage=tp))
        if new and ''.join(new.split()) not in ''.join(actual.split()):raise ValueError(ui_text('保存后的字形校验失败，未应用修改。'))
    finally:tp.close();p.close()
    info=ui_text('复用原字体') if not missing else ui_text('缺字补用 ')+ '、'.join(tt.face.name.decode(errors='replace') for tt in missing)
    if ratio<.999:info+=ui_text('   ·   字宽调整为 {0:.0%}').format(ratio)
    return replace(page,src=src,index=0),info

