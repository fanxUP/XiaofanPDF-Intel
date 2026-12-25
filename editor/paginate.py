from languages import ui_text
"""Redistribute vertical bands without rasterizing the text or underlying artwork."""
from dataclasses import dataclass,field
from collections import defaultdict
from ctypes import c_uint
from io import BytesIO
from flow import nums,screen_box,operators,rawbytes,Source,replace
from engine import export

def N(value):
    from pypdf.generic import NameObject
    from pypdf.generic import NameObject
    return NameObject(value)
PATH={b'f',b'f*',b'F',b'S',b's',b'B',b'B*',b'b',b'b*'}
DRAW=PATH|{b'Do',b'sh',b'INLINE IMAGE'}
TEXT={b'Tj',b'TJ',b"'",b'"'}
SAFE=('此处含有复杂图层，无法安全跨页。可尝试分段修改。')

@dataclass
class Piece:
    top:float
    bottom:float
    src:int
    body:list=field(default_factory=list)
    graphics:list=field(default_factory=list)
    marks:list=field(default_factory=list)
    links:list=field(default_factory=list)
    frame:list=field(default_factory=list)
    fresh:bool=False
    space:float=0
    @property
    def height(self):return self.bottom-self.top

def absolute(obj,parts,st):
    # PDFium has resolved the current transformation matrix and text origin.
    import pypdfium2.raw as raw
    from pypdf.generic import ArrayObject
    from pypdf.generic import ByteStringObject
    from pypdf.generic import FloatObject
    from pypdf.generic import NumberObject
    matrix=obj.get_matrix().get()
    color=[c_uint() for _ in range(4)]
    if not raw.FPDFPageObj_GetFillColor(obj,*color):raise ValueError(ui_text(SAFE))
    if st['Tr'] not in (0,3) or color[3].value!=255:raise ValueError(ui_text(SAFE))
    arr=ArrayObject([ByteStringObject(rawbytes(v)) if isinstance(v,(str,bytes)) else v for v in parts])
    return [(nums(*(v.value/255 for v in color[:3])),b'rg'),
            ([N(st['font']),FloatObject(st['size'])],b'Tf'),([NumberObject(int(st['Tr']))],b'Tr'),
            (nums(st['Tc']),b'Tc'),(nums(st['Tw']),b'Tw'),(nums(100),b'Tz'),
            (nums(0),b'Ts'),(nums(*matrix),b'Tm'),([arr],b'TJ')]

class Sheet:
    def __init__(self,page,index,par=None):
        self.page=page;self.index=index
        self.w,self.h=page.size()
        self.pg=page.src.reader.pages[page.index]
        self.ops=self.pg.get_contents().operations if self.pg.get('/Contents') else []
        self.resources=self.pg['/Resources']
        self.fixed=[];self.boxes=[];self.pieces=[]
        self.draw=set();self.links=[]
        self.selected=set()
        self.skip=set()
        if par:
            self.skip={i for r in par.parts for i in range(r.start,r.end+1)}
            self.limit=(min(r.box[1] for r in par.parts),max(r.box[3] for r in par.parts))
        pg=page.src.doc[page.index]
        try:
            if page.rot or pg.get_rotation() or max(abs(a-b) for a,b in zip(pg.get_bbox(),(0,0,self.w,self.h)))>.1:
                raise ValueError(ui_text('旋转或裁切页面保留独立版式。'))
            objs=list(pg.get_objects(max_depth=1))
            txt=[o for o in objs if o.type==1]
            shapes=[o for o in objs if o.type!=1]
            items=list(operators(self.pg.get_contents())) if self.ops else []
            draw=[i for i,(_,op) in enumerate(self.ops) if op in DRAW]
            if len(items)!=len(txt) or len(draw)!=len(shapes):raise ValueError(ui_text(SAFE))
            for obj,(i,parts,st) in zip(txt,items):
                if i in self.skip:continue
                l,b,r,t=obj.get_bounds()
                if par and r==l and b==t and self.limit[0]<=self.h-b<=self.limit[1]:continue
                if b>self.h+1 or t<0:raise ValueError(ui_text(SAFE))
                pt=abs(obj.get_matrix().d*obj.get_font_size())
                y=self.h-obj.get_matrix().f
                self.pieces.append(Piece(min(self.h-t,y-.7*pt),max(self.h-b,y+.07*pt),index,body=[(i,absolute(obj,parts,st))]))
            for i,o in zip(draw,shapes):
                self.draw.add(i)
                x,t,r,b=screen_box(o.get_bounds(),pg.get_bbox(),0)
                item=Piece(t,b,index,graphics=[i])
                if b-t>self.h*.86 and r-x>self.w*.81:
                    self.fixed.append(item);continue
                if par and par.frame:
                    L,T,R,B=par.frame
                    if abs(t-T)<max(10,(B-T)*.13) and abs(b-B)<max(10,(B-T)*.13) and abs(x-L)<12 and abs(r-R)<12:
                        self.boxes.append(i);continue
                if par and b-t<1.8 and any(abs(t-(self.h-z.matrix[5]))<2.2 and x>=z.box[0]-4 and r<=z.box[2]+5 for z in par.parts):
                    self.selected.add(i)
                self.pieces.append(item)
        finally:pg.close()
        for v in self.pg.get('/Annots',[]):
            a=v.get_object()
            if a.get('/Subtype')!='/Link' or '/QuadPoints' in a:raise ValueError(ui_text('带签章或批注的页面暂不移动，请先保留副本。'))
            x,y,r,t=map(float,a['/Rect'])
            self.links.append((self.h-(y+t)*.5,a))
        for m in page.marks:
            self.pieces.append(Piece(m.y,m.y+m.box()[1],index,marks=[m]))
        self.pieces.sort(key=lambda b:b.top)
    def bands(self):
        result=[]
        for obj in self.pieces:
            obj=replace(obj,body=obj.body.copy(),graphics=obj.graphics.copy(),links=[],marks=obj.marks.copy())
            if result and obj.top<=result[-1].bottom+.55:
                prev=result[-1]
                prev.bottom=max(prev.bottom,obj.bottom);prev.body.extend(obj.body);prev.graphics.extend(obj.graphics);prev.marks.extend(obj.marks)
            else:result.append(obj)
        for row in result:
            row.body=[cmd for _,commands in sorted(row.body,key=lambda item:item[0]) for cmd in commands]
        for center,link in self.links:
            if result:min(result,key=lambda b:max(b.top-center,center-b.bottom,0)).links.append(link)
        return result
    def artwork(self,selected):
        # Strip text from the artwork layer. Non-selected paths end with n so clips still work.
        out=[];text=False
        for i,(args,op) in enumerate(self.ops):
            if op==b'BT':text=True;continue
            if op==b'ET':text=False;continue
            if text:continue
            if i in self.draw and i not in selected:
                if op in PATH:out.append(([],b'n'))
                continue
            out.append((args,op))
        return out

def replacement(par,lines,sheet):
    if not lines:return []
    top=par.base-par.pt*.82;bottom=par.rows[-1].base+par.pt*.2
    oldtop,oldbottom=sheet.limit
    cap=par.frame if sheet.boxes else None
    padding=max(0,top-cap[1]) if cap else 0
    foot=max(0,cap[3]-bottom) if cap else 0
    result=[]
    for n,ops in enumerate(lines):
        row=Piece(top+n*par.step,top+n*par.step+par.pt*1.02,0,body=ops,fresh=True)
        row.space=par.step-row.height if n else 0
        result.append(row)
    if cap:
        for row in result:row.frame=(cap,sheet.boxes,padding,foot)
    return result

def block_key(row):
    return (row.src,bool(row.fresh))

def arrange(sheets,par,rows):
    w,h=par.page.size()
    initial=sheets[0]
    oldtop,oldbottom=initial.limit
    if initial.boxes:_,oldtop,_,oldbottom=par.frame
    else:
        oldtop=par.base-.82*par.pt;oldbottom=par.rows[-1].base+.20*par.pt
    before=[];sequence=[]
    margin=min(38,h*.05)
    top=margin;bottom=h-margin
    previous=None
    for i,s in enumerate(sheets):
        items=s.bands()
        if not i:
            before=[item for item in items if item.bottom<=oldtop+1]
            after=[item for item in items if item.top>=oldbottom-1]
            side=[item for item in items if item not in before and item not in after]
            if side:
                # Independent neighboring items would be overwritten by a full-width paragraph.
                if any(b.body or b.height>2 for b in side):raise ValueError(ui_text('段落旁有独立内容，无法安全地整行移动。'))
                before.extend(side)
            sequence.extend(rows)
            if rows:rows[0].space=oldtop-(before[-1].bottom if before else 0)
            previous=oldbottom
            items=after
        elif not items:break
        if i and items:
            top=min(top,max(12,items[0].top))
        for j,item in enumerate(items):
            if i and not j:
                gap=min(11,max(2,par.step-par.pt))
            else:gap=max(0,item.top-previous)
            item.space=gap
            if not sequence and not i:
                item.space+=oldtop-(before[-1].bottom if before else 0)
            sequence.append(item);previous=item.bottom
    output=[[(b,b.top) for b in before]]
    cursor=before[-1].bottom if before else 0
    frame_first=True
    for j,row in enumerate(sequence):
        frame=row.frame
        pad=frame[2] if frame and frame_first else 0
        foot=frame[3] if frame else 0
        y=cursor+row.space+pad
        if row.height+pad+foot>bottom-top+.1:raise ValueError(ui_text('页面包含超高的整块对象，无法拆分。'))
        if y+row.height+foot>bottom+.1 and output[-1]:
            output.append([]);y=top+(frame[2] if frame else 0)
        output[-1].append((row,y))
        cursor=y+row.height
        if frame:
            frame_first=False
            if j+1==len(sequence) or not sequence[j+1].frame:cursor+=foot
    return output

class Composer:
    def __init__(self,sheets,resources):
        from pypdf import PdfWriter
        self.sheets=sheets;self.writer=PdfWriter()
        self.resources=resources
        self.w,self.h=sheets[0].page.size()
        self.fresh_pages=[];self.overlays=[]
    def page(self,number,entries,blank=False):
        from pypdf.generic import DictionaryObject
        from pypdf.generic import ArrayObject
        from pypdf.generic import NameObject
        import pypdfium2.raw as raw
        from pypdf.generic import ContentStream
        page=self.writer.add_blank_page(self.w,self.h)
        self.overlays.append(tuple(replace(m,y=m.y+y-b.top) for b,y in entries for m in b.marks))
        resources=DictionaryObject();page[N('/Resources')]=resources
        ops=[];annots=ArrayObject()
        names={}
        def layer(src,commands,dy=0,scale=1):
            if src not in names:
                rename={}
                res=self.resources if src==0 else self.sheets[src].resources
                for kind in res:
                    if kind=='/ProcSet':continue
                    group=res[kind]
                    if not isinstance(group,DictionaryObject):continue
                    if kind not in resources:resources[N(kind)]=DictionaryObject()
                    for k,v in group.items():
                        key=N('/P'+str(src)+'_'+str(k)[1:]) if len(self.sheets)>1 else k
                        resources[kind][key]=v.clone(self.writer)
                        rename[k]=key
                names[src]=rename
            ops.extend([([],b'q'),(nums(1,0,0,scale,0,dy),b'cm')])
            mapping=names[src]
            for args,op in commands:
                if isinstance(args,list):args=[mapping.get(v,v) if isinstance(v,NameObject) else v for v in args]
                ops.append((args,op))
            ops.append(([],b'Q'))
        fixed=self.sheets[min(number,len(self.sheets)-1)]
        if fixed.fixed:layer(fixed.index,fixed.artwork({i for b in fixed.fixed for i in b.graphics}))
        grouped=defaultdict(set)
        for b,y in entries:
            if b.graphics:grouped[b.src,round(b.top-y,4)].update(b.graphics)
            for a in b.links:
                clone=DictionaryObject()
                for k,v in a.items():
                    if k not in ('/P','/Rect'):clone[k]=v.clone(self.writer)
                x,t,r,u=map(float,a['/Rect'])
                clone[N('/Rect')]=ArrayObject(nums(x,t+b.top-y,r,u+b.top-y))
                annots.append(self.writer._add_object(clone))
        if annots:page[N('/Annots')]=annots
        for (src,dy),selected in grouped.items():
            layer(src,self.sheets[src].artwork(selected),dy)
        framed=[(b,y) for b,y in entries if b.frame]
        if framed:
            (l,t,r,d),selection,pad,foot=framed[0][0].frame
            y1=framed[0][1]-pad;y2=framed[-1][1]+framed[-1][0].height+foot
            scale=(y2-y1)/(d-t)
            if scale>1.35 or scale<.72:
                # Repaint the panel at its new height with a constant-width border.
                source=self.sheets[0]
                rgb=(.97,.97,.97)
                pg=source.page.src.doc[source.page.index]
                try:
                    graphics=[o for o in pg.get_objects(max_depth=1) if o.type!=1]
                    col=[c_uint() for _ in range(4)]
                    for i,o in zip(sorted(source.draw),graphics):
                        if i in selection and source.ops[i][1] in (b'f',b'f*',b'B') and raw.FPDFPageObj_GetFillColor(o,*col):
                            rgb=tuple(v.value/255 for v in col[:3]);break
                finally:pg.close()
                layer(0,[(nums(*rgb),b'rg'),(nums(.86,.88,.91),b'RG'),(nums(.65),b'w'),
                         (nums(l+1,self.h-y2+1,r-l-2,y2-y1-2),b're'),([],b'B')])
            else:layer(0,self.sheets[0].artwork(set(selection)),self.h-y1-scale*(self.h-t),scale)
        if any(b.fresh for b,y in entries):self.fresh_pages.append(number)
        for b,y in entries:
            if not b.body or (blank and b.fresh):continue
            layer(b.src,[([],b'BT')]+b.body+[([],b'ET')],b.top-y)
        stream=ContentStream(None,self.writer);stream.operations=ops;stream.get_data()
        page.replace_contents(stream.flate_encode())
    def result(self):
        buf=BytesIO();self.writer.write(buf)
        return [replace(pg,marks=marks) for pg,marks in zip(Source(data=buf.getvalue()).pages(),self.overlays)]

class Layout:
    def __init__(self,pages,idx,par):
        self.pages=pages;self.idx=idx;self.par=par
        self.sheets=[];self.blank=None;self.plan=None;self.first=0
    def load(self):
        if self.sheets:return
        data=[]
        for i,page in enumerate(self.pages[self.idx:]):
            if page.rot or max(abs(a-b) for a,b in zip(page.size(),self.par.page.size()))>.1:break
            try:s=Sheet(page,i,self.par if not i else None)
            except Exception:
                if not i:raise
                break
            if i and not s.pieces:break
            data.append(s)
        if not data:raise ValueError(ui_text(SAFE))
        self.sheets=data
    def build(self,text):
        self.compact=None
        try:
            return self.normal(text)
        except ValueError as original:
            p=self.par
            if (p.simple or not text.strip() or p.rotation or
                    str(original) not in (ui_text(SAFE),ui_text('带签章或批注的页面暂不移动，请先保留副本。'),
                    ui_text('段落旁有独立内容，无法安全地整行移动。'),ui_text('页面包含超高的整块对象，无法拆分。'))):
                raise
            # Reuse the original PDF operators. Never shift a neighbouring table
            # or draw through another line if the band compositor rejects it.
            import copy
            local=copy.copy(p)
            low=min([p.limit]+[t-1 for l,t,r,b in p.obstacles+[o.box for o in p.others]
                               if l<p.right and r>p.left and t>p.base+.2*p.pt and t>=p.bottom-.1*p.pt])
            # PDFium returns tight ink bounds. Reserve the following line's
            # ascenders and leading, including larger headings above a table.
            for run in p.others:
                l,t,r,b=run.box
                if l<p.right and r>p.left and t>=p.bottom-.1*p.pt:
                    low=min(low,t-.4*run.pt-1)
            for scale in (1,.96,.92,.88,.84,.80,.76,.72):
                local.fit_scale=scale
                local.step=min(p.step,1.16*p.pt)*scale
                if local.step<1.06*p.pt*scale:local.step=1.06*p.pt*scale
                try:
                    _,_,lines=local.write(text,collect=True)
                    if p.base+(len(lines)-1)*local.step+.29*p.pt*scale>low:continue
                    if any(sum(local.current_widths[a:b])+indent>p.right-p.left+.1 for a,b,indent in local.line_ranges):continue
                    # Geometry was checked above. Suppress implicit displacement.
                    local.shift=lambda count:{}
                    result=local.write(text)
                except ValueError:break
                self.plan=None;self.first=0;self.blank=None
                self.compact=scale
                return [result],1
            raise original
    def normal(self,text):
        self.blank=None;self.plan=None;self.first=0
        p=self.par
        if p.resize_ratio==1 and text==p.text and not p.fonts:return [p.page],1
        if p.simple:return [p.write(text)],1
        if p.resize_ratio==1 and not p.fonts and len(text)==len(p.text) and '\n' not in text:
            try:
                result=p.write(text)
                if not p.displacement:return [result],1
            except ValueError:pass
        writer,pg,lines=p.write(text,collect=True)
        if len(lines)==len(p.rows):
            return [p.write(text)],1
        if not lines and not self.pages[self.idx+1:] and not p.others:
            return [p.write('',clear=True)],1
        self.load()
        plan=arrange(self.sheets,p,replacement(p,lines,self.sheets[0]))
        composer=Composer(self.sheets,pg['/Resources'])
        for n,entries in enumerate(plan):composer.page(n,entries)
        pages=composer.result()
        for i,generated in enumerate(pages):
            template=self.sheets[min(i,len(self.sheets)-1)].page
            pages[i]=replace(generated,stamp=template.stamp,folio=template.folio)
        self.first=composer.fresh_pages[0] if composer.fresh_pages else 0
        self.plan=plan
        if len(composer.fresh_pages)>1:
            # Only resume if every page in this span is still present, in order, and unmodified.
            areas={};pos=0
            for n in composer.fresh_pages:
                group=[(row,y) for row,y in plan[n] if row.fresh]
                areas[n]=(group[0][1],group[-1][1]+group[-1][0].height,pos)
                pos+=len(group)
            pages[0].src.font_choices=p.fonts
            pages[0].src.initial_marks=tuple(pg.marks for pg in pages)
            pages[0].src.continuation=(tuple(self.pages[self.idx:self.idx+len(self.sheets)]),p,text,areas,list(p.line_ranges))
        ghost=Composer(self.sheets,pg['/Resources'])
        ghost.page(0,plan[0],True)
        self.blank=replace(ghost.result()[0],stamp=pages[0].stamp,folio=pages[0].folio)
        return pages,len(self.sheets)





