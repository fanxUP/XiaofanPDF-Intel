from languages import ui_text
"""Page-local paragraph detection, line breaking and PDF text output."""
from original import *
from difflib import SequenceMatcher
from statistics import median
from collections import defaultdict

def nums(*values):
    from pypdf.generic import FloatObject
    return [FloatObject(v) for v in values]

def skip_text(ops,r):
    from pypdf.generic import NameObject
    from pypdf.generic import FloatObject
    from pypdf.generic import ArrayObject
    args,op=ops[r.start]
    new=[]
    if op==b'"':new.extend([([args[0]],b'Tw'),([args[1]],b'Tc')])
    if op in (b"'",b'"'):new.append(([],b'T*'))
    if r.restore is not None:
        new.extend((args,op) for args,op in ops[r.start+1:r.end] if op in (b'Td',b'Tm'))
    if r.endfont!=r.font:new.append(([NameObject(r.endfont),FloatObject(r.size)],b'Tf'))
    move=r.advance if r.restore is None else r.restore
    if move:new.append(([ArrayObject(nums(-move))],b'TJ'))
    return new

@dataclass
class Row:
    parts:list
    left:float
    right:float
    base:float
    pt:float

def family(r):
    return re.sub(r'(-[0-9]+)+$','',r.name).lower()

class Paragraph:
    def __init__(self,page,target,targets):
        self.page=page
        self.target=target
        self.all=targets
        p=page.src.doc[page.index]
        try:
            self.crop=p.get_bbox();self.rotation=(p.get_rotation()+page.rot)%360
            self.obstacles=[]
            for obj in p.get_objects(max_depth=1):
                if obj.type==1:continue
                try:l,t,r,b=screen_box(obj.get_bounds(),self.crop,self.rotation)
                except Exception:continue
                if r-l>1 or b-t>1:self.obstacles.append((l,t,r,b))
        finally:p.close()
        self.obstacles.extend((m.x,m.y,m.x+m.box()[0],m.y+m.box()[1]) for m in page.marks)
        w,h=page.size()
        self.frame=None;self.fonts=()
        self.simple=self.rotation!=0 or not self.horizontal(target)
        self.pt=target.pt
        self.others=[]
        if self.simple:
            l,t,r,b=target.box
            self.rows=[Row([target],l,r,b,target.pt)]
            self.left=l;self.right=min(w,max(r,l+3*self.pt));self.top=t;self.base=b
            self.step=self.pt*1.35;self.limit=h
        else:
            self.find_rows(w,h)
        self.parts=[r for line in self.rows for r in line.parts]
        self.primary=max(self.parts,key=lambda r:len(r.text))
        self.chars=[];self.styles=[];self.origins=[];self.positions={}
        for j,row in enumerate(self.rows):
            previous=None
            for r in row.parts:
                if self.chars and not self.chars[-1].isspace() and not r.text[0].isspace():
                    if (previous is not None and r.matrix[4]-self.crop[0]-previous>r.pt*.20) or (
                        previous is None and self.chars[-1].isascii() and r.text[0].isascii() and self.chars[-1] not in '(-/' and r.text[0].isalnum()):
                        self.chars.append(' ');self.styles.append(r);self.origins.append(None)
                self.positions[r.start]=len(self.chars)
                self.chars.extend(r.text);self.styles.extend([r]*len(r.text));self.origins.extend(r.glyphs)
                previous=r.matrix[4]-self.crop[0]+r.advance*self.factor(r)
        self.text=''.join(self.chars)
        self.indent=self.rows[0].left-self.left
        self.bottom=self.rows[-1].base+.25*self.pt
        self.last_info='';self.displacement=0
    @staticmethod
    def horizontal(r):
        a,b,c,d,*_=r.matrix
        return a>0 and d>0 and abs(b)<.001 and r.state['Tr'] in (0,2)
    def factor(self,r):
        return r.size*r.matrix[0]*r.state['Tz']/100000
    def find_rows(self,w,h):
        x0,_,_,top=self.crop
        candidates=[]
        for r in self.all:
            if self.horizontal(r) and .88<r.pt/self.pt<1.14:
                x=r.matrix[4]-x0
                candidates.append((top-r.matrix[5],x,x+r.advance*self.factor(r),r))
        lines=[]
        for y,x,end,r in sorted(candidates,key=lambda v:(round(v[0],1),v[1])):
            if lines and abs(y-lines[-1].base)<self.pt*.12 and -.3*self.pt<=x-lines[-1].right<=self.pt*.85:
                lines[-1].parts.append(r);lines[-1].right=end
            else:lines.append(Row([r],x,end,y,r.pt))
        i=next(i for i,row in enumerate(lines) if any(r is self.target for r in row.parts))
        frames=[(l,t,r,b) for l,t,r,b in self.obstacles if l<lines[i].left and r>=lines[i].right-2 and t<lines[i].base-self.pt*.6 and b>lines[i].base and (b-t<h*.85 or r-l<w*.81) and r-l>self.pt*6]
        if frames:
            self.frame=max(frames,key=lambda v:v[3]-v[1])
        def linked(a,b):
            step=(b.base-a.base)/self.pt
            if not 1.01<=step<=1.87 or not -.35*self.pt<=a.left-b.left<=2.15*self.pt:return False
            if self.frame:
                l,t,r,bot=self.frame
                if a.base<t or b.base>bot:return False
                if family(a.parts[0])==family(b.parts[0]) and abs(a.left-b.left)<self.pt*.4 and a.right-l>(r-l)*.67:return True
            if a.right-a.left<self.pt*5 or a.right+2.4*self.pt<b.right:return False
            if a.parts[-1].text.rstrip().endswith(('。','！','？','：',':','.','!','?')) and b.left>=a.left-.2*self.pt:return False
            if re.match(r'^(?:[•●▪]|\d+[.、)]\s*)',b.parts[0].text):return False
            return not any(l<a.right and r>a.left and a.base+1<t<b.base-.72*self.pt and btm-t<2 for l,t,r,btm in self.obstacles)
        start=end=i
        while start>0 and linked(lines[start-1],lines[start]):start-=1
        while end+1<len(lines) and linked(lines[end],lines[end+1]):end+=1
        self.rows=lines[start:end+1];self.base=self.rows[0].base
        self.left=min(v.left for v in self.rows)
        self.top=self.base-self.pt*.97
        self.step=median([b.base-a.base for a,b in zip(self.rows,self.rows[1:])]) if end>start else 1.45*self.pt
        oldright=max(v.right for v in self.rows)
        self.right=min(w-2,max(oldright,w-min(self.left,w*.13))) if start==end else min(w-1,oldright+.15*self.pt)
        ids={r.start for row in self.rows for r in row.parts}
        self.others=[r for r in self.all if r.start not in ids]
        self.limit=h-3
        for l,t,r,b in self.obstacles+[r.box for r in self.others]:
            if t<self.base and b>self.top and l>=oldright-.2*self.pt:self.right=min(self.right,l-2)
            if l<self.left+1 and r>oldright-1 and t<self.top and b>=self.base and r<w-1:
                self.right=min(self.right,r-2)
                if b<h-2:self.limit=min(self.limit,b-2)
        if self.frame:
            l,t,r,bot=self.frame
            self.right=r-min(14,max(2,self.left-l))
        self.right=max(oldright,self.right)
    resize_ratio=1
    def prepare(self,writer,pg,text):
        from pypdf.generic import NameObject
        if len(text)>12000 or any(ord(c)<32 and c!='\n' for c in text):raise ValueError(ui_text('请使用常规文字，每段不超过 12000 字。'))
        styles=[None]*len(text);glyphs=[None]*len(text)
        matcher=SequenceMatcher(None,self.text,text,autojunk=max(len(text),len(self.text))>1800)
        for op,i,j,a,b in matcher.get_opcodes():
            if op=='equal':
                styles[a:b]=self.styles[i:j];glyphs[a:b]=self.origins[i:j]
            else:
                for k in range(a,b):
                    styles[k]=self.styles[min(i+k-a,j-1)] if j>i else self.styles[max(0,i-1)]
        tables={};missing=defaultdict(dict);used={}
        for i,(ch,r) in enumerate(zip(text,styles)):
            if ch=='\n':continue
            if self.fonts and self.fonts[i] and self.fonts[i].name:
                from fontbar import catalog
                tt=local_font(catalog()[self.fonts[i].name])
                if tt.face.charToGlyph.get(ord(ch)):
                    missing[tt][ch]=None;used[i]=tt
                    continue
            if glyphs[i]:continue
            if ord(ch)>255 and all(ord(u)<256 for u in r.text):
                r=styles[i]=next((s for s in self.parts if any(ord(c)>255 for c in s.text)),r)
            if r.font not in tables:tables[r.font]=mapping(r)
            bs=tables[r.font].get(ch)
            if bs is not None:glyphs[i]=(NameObject(r.font),bs,r.original)
            else:
                tt=substitute(r,ch);missing[tt][ch]=None;used[i]=tt
        maps={tt:embed(writer,pg['/Resources'],tt,list(chars)) for tt,chars in missing.items()}
        for i,tt in used.items():glyphs[i]=maps[tt][text[i]]
        self.last_info=ui_text('缺字已补用 ')+ '、'.join(tt.face.name.decode(errors='replace') for tt in missing) if missing else ui_text('已保留原字体和字号')
        if self.resize_ratio!=1:self.last_info=ui_text('已调整为 {0:g} pt').format(self.pt)
        if self.fonts:self.last_info=ui_text('已应用所选字体，缺字沿用原字形或匹配本机字体')
        widths=[]
        for ch,r,g in zip(text,styles,glyphs):
            if ch=='\n':widths.append(0);continue
            k,bs,f=g
            widths.append(width(f,f.decode(bs),r.state)*self.factor(r))
        self.formats=self.fonts or [None]*len(text)
        self.scales=[(fmt.pt/r.pt if fmt and fmt.pt else 1)*getattr(self,'fit_scale',1) for fmt,r in zip(self.formats,styles)]
        return styles,glyphs,[w*k for w,k in zip(widths,self.scales)]
    def wrap(self,text,widths):
        lines=[];start=0;indent=self.indent
        while start<len(text):
            i=start;used=0;last=None;span=self.right-self.left-indent
            while i<len(text) and text[i]!='\n':
                if used+widths[i]>span+.05 and i>start:
                    if last and text[i-1].isascii() and text[i].isascii() and text[i].isalnum():i=last
                    if i>start+1 and i<len(text) and text[i] in '，。；：、？！）】》”’.,!?:;':i-=1
                    if i>start+1 and text[i-1] in '（【《“‘(':i-=1
                    break
                used+=widths[i];i+=1
                if text[i-1].isspace() or not text[i-1].isascii():last=i
            lines.append((start,i,indent))
            if i<len(text) and text[i]=='\n':
                start=i+1;indent=self.indent
            else:start=i;indent=0
        return lines
    def shift(self,count):
        delta=(count-len(self.rows))*self.step
        if not delta:return {}
        low=self.bottom
        bounds=[(a,b,c,d) for a,b,c,d in self.obstacles if c>self.left+1 and a<self.right-1 and b>low+.4]
        # Thin underlines end at the baseline and must not travel independently of the words.
        limit=min([self.limit]+[t-1 for l,t,r,b in bounds])
        moving={}
        if delta>0 and low+delta>limit:raise ValueError(ui_text('下方有图形、表格或页边界，无法继续换行。请缩短文字。'))
        for r in sorted(self.others,key=lambda s:s.box[1]):
            l,t,x,b=r.box
            if x<=self.left or l>=self.right or t<self.bottom-.5:continue
            if t>=limit or t>=low+max(0,delta)+self.step*1.5:break
            if t>=low+delta+1 and delta>0:break
            if delta<0 and t+delta<self.top-1:break
            if not self.horizontal(r) or abs(l-self.left)>self.pt*2.5 and not moving or not .85<r.pt/self.pt<1.16:
                if t<low+delta:raise ValueError(ui_text('下方有独立内容，请减少文字以保留原版面。'))
                break
            if b+delta>limit:raise ValueError(ui_text('本页空间不足，请缩短段落。'))
            moving[r.start]=r
            low=max(low,b)
        return {i:(r,delta) for i,r in moving.items()}
    def write(self,text,clear=False,displace=0,collect=False):
        from pypdf import PdfWriter
        from pypdf.generic import NumberObject
        from pypdf.generic import FloatObject
        from pypdf.generic import ByteStringObject
        if text==self.text and not clear and not self.fonts and self.resize_ratio==1:
            self.displacement=0
            return self.page
        if self.simple:return rewrite(self.page,self.target,text)[0]
        # Match small corrections to a single original PDF operator where possible.
        if self.resize_ratio==1 and not self.fonts and not collect and not clear and len(text)==len(self.text) and '\n' not in text:
            first=next((i for i,(a,b) in enumerate(zip(text,self.text)) if a!=b),None)
            if first is not None:
                r=self.styles[first]
                left=self.positions[r.start];right=left+len(r.text)
                if left<=first and self.text[right:]==text[right:] and len(r.text)<3000:
                    before=r.text;after=text[left:right]
                    if all(a==b or (a.isdigit() and b.isdigit()) or (0x4e00<=ord(a)<=0x9fff and 0x4e00<=ord(b)<=0x9fff) for a,b in zip(before,after)):
                        new,info=rewrite(self.page,r,after)
                        if ui_text('字宽调整') not in info:
                            self.last_info=info;self.displacement=0
                            return new
        writer=PdfWriter();pg=writer.add_page(self.page.src.reader.pages[self.page.index])
        stream=pg.get_contents();ops=stream.operations
        styles,glyphs,widths=self.prepare(writer,pg,text)
        lines=self.wrap(text,widths)
        self.current_widths=widths;self.line_ranges=lines
        if collect:shifts={}
        elif clear:shifts=self.shift(len(self.rows)+displace) if displace else {}
        else:
            shifts=self.shift(len(lines))
            self.displacement=len(lines)-len(self.rows) if shifts else 0
        changes=[(r,skip_text(ops,r)) for r in self.parts]
        for r,dy in shifts.values():
            changes.append((r,[(nums(r.state['Ts']-dy/r.matrix[3]),b'Ts')]+ops[r.start:r.end+1]+[(nums(r.state['Ts']),b'Ts')]))
        for r,seq in sorted(changes,key=lambda pair:pair[0].start,reverse=True):
            ops[r.start:r.end+1]=seq
        extra=[]
        if lines:extra=[([],b'q'),([],b'BT'),(nums(0),b'Ts'),([NumberObject(0)],b'Tr')]
        emitted=[]
        for n,(start,end,indent) in enumerate(lines):
            begin=len(extra)
            x=self.crop[0]+self.left+indent
            y=self.crop[3]-self.base-n*self.step
            i=start
            while i<end:
                r=styles[i];k,bs,f=glyphs[i];j=i+1
                while j<end and styles[j] is r and glyphs[j][0]==k and self.formats[i]==self.formats[j]:j+=1
                data=b''.join(g[1] for g in glyphs[i:j])
                a,b,c,d,_,_=r.matrix
                fmt=self.formats[i]
                color=fmt.color if fmt and fmt.color else r.color[:3]
                stroke=fmt.bold if fmt and fmt.bold is not None else r.state['Tr']==2
                size=r.size*self.scales[i]
                rgb=nums(*(v/255 for v in color))
                extra.extend([(rgb,b'rg'),(rgb,b'RG'),(nums(size*.035),b'w'),
                              ([NumberObject(2 if stroke else 0)],b'Tr'),
                              ([k,FloatObject(size)],b'Tf'),(nums(r.state['Tz']),b'Tz'),
                              (nums(r.state['Tc']),b'Tc'),(nums(r.state['Tw']),b'Tw'),
                              (nums(a,b,c,d,x,y),b'Tm'),([ByteStringObject(data)],b'Tj')])
                x+=sum(widths[i:j]);i=j
            if collect:emitted.append(extra[begin:])
        if collect:
            self.line_ranges=lines
            return writer,pg,emitted
        if lines:extra.extend([([],b'ET'),([],b'Q')])
        stream.operations=[([],b'q')]+ops+[([],b'Q')]+extra
        pg.replace_contents(stream)
        buf=BytesIO();writer.write(buf)
        src=Source(data=buf.getvalue())
        if text.strip():
            p=src.doc[0];tp=p.get_textpage()
            try:
                actual=''.join(o.extract() for o in p.get_objects(filter=[1],max_depth=1,textpage=tp))
                if ''.join(text.split()) not in ''.join(actual.split()):raise ValueError(ui_text('字形校验未通过，请更换文字。'))
            finally:tp.close();p.close()
        return replace(self.page,src=src,index=0)

