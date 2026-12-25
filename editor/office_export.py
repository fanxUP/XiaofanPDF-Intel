from languages import ui_text
"""Offline reconstruction of fixed-layout pages in OOXML."""
import re,math
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from font07 import family,tracking

def clean(t):return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]','',t)

def font(s):
    name=s['font'].split('+')[-1]
    if name in ('Malgun Gothic','Yu Gothic'):return name
    n=name.lower()
    for token,out in [('nsimsun','新宋体'),('simsun','宋体'),('simhei','黑体'),('msyh','微软雅黑'),('yahei','微软雅黑'),('kaiti','楷体'),('fangsong','仿宋'),('timesnewroman','Times New Roman'),('helvetica','Arial'),('arial','Arial'),('courier','Courier New'),('calibri','Calibri'),('dengxian','等线'),('segoeui','Helvetica Neue')]:
        if token in n:return out
    return family(name,s['flags'],s['text'])

def lines(page):
    import pymupdf as mu
    rows=[]
    for block in page.get_text('dict',flags=mu.TEXT_PRESERVE_WHITESPACE | mu.TEXT_MEDIABOX_CLIP,sort=True)['blocks']:
        for line in block.get('lines',[]):
            spans=[s for s in line['spans'] if s.get('alpha',255) and clean(s['text']).strip() and mu.Rect(s['bbox']).intersects(page.rect)]
            if spans:rows.append((line,spans))
    return rows

def unreliable(spans):
    return any(re.search(r'[\ufffd\ufffe\uffff\x00-\x08\x0b\x0c\x0e-\x1f\ue000-\uf8ff]|\(cid:\d+\)',s['text']) for s in spans)

def grouped(spans):
    # Recover reading order from physical baselines, independent of font switches.
    rows=[]
    for s in sorted(spans,key=lambda a:(a['origin'][1],a['origin'][0])):
        y=s['origin'][1]
        if not rows or y-rows[-1][0]>max(1.2,min(s['size'],rows[-1][1][0]['size'])*.23):
            rows.append((y,[]))
        rows[-1][1].append(s)
    result=[]
    for y,items in rows:
        groups=[]
        for s in sorted(items,key=lambda a:a['origin'][0]):
            if not groups or s['origin'][0]-groups[-1][-1]['bbox'][2]>max(8,s['size']*1.1):groups.append([])
            g=groups[-1]
            if g and g[-1]['text']==s['text'] and abs(g[-1]['origin'][0]-s['origin'][0])<.4:continue
            if g and not g[-1]['text'][-1].isspace() and not s['text'][0].isspace() and s['origin'][0]-g[-1]['bbox'][2]>.2*s['size']:
                g[-1]={**g[-1],'text':g[-1]['text']+' '}
            g.append(s)
        result.append((y,groups))
    return result

def png(page):
    import pymupdf as mu
    scale=min(2.5,4200/max(page.rect.width,page.rect.height),math.sqrt(14000000/page.rect.get_area()))
    return page.get_pixmap(matrix=mu.Matrix(scale,scale),alpha=False).tobytes('png')

def layers(page,editable):
    import pymupdf as mu
    if not editable:return png(page),[]
    if page.rotation:page.remove_rotation()
    rows=lines(page)
    spans=[s for l,ss in rows for s in ss]
    if not spans or unreliable(spans) or len(spans)>2500 or any(abs(l['dir'][0]-1)>.001 for l,ss in rows) or any('\ufffd' in s['text'] or s['size']<1 or s['size']>300 for s in spans):
        return png(page),[]
    # Keep images and vector shapes. Never apply someone else's pending redactions.
    if any(a.type[0]==mu.PDF_ANNOT_REDACT for a in page.annots()):return png(page),[]
    for l,ss in rows:page.add_redact_annot(l['bbox'],fill=False,cross_out=False)
    page.apply_redactions(images=0,graphics=0,text=0)
    return png(page),spans

def style(s):
    return font(s),s['size'],bool(s['flags']&16),bool(s['flags']&2),f"{s['color']&0xffffff:06X}"

def ppt(doc,dst,editable,step):
    from pptx import Presentation
    from pptx.util import Pt
    from pptx.dml.color import RGBColor
    from pptx.oxml.xmlchemy import OxmlElement
    from pptx.enum.text import MSO_ANCHOR,MSO_AUTO_SIZE
    deck=Presentation()
    w,h=doc[0].rect.width,doc[0].rect.height
    ratio=min(1,4031/max(w,h));w=max(72,w*ratio);h=max(72,h*ratio)
    deck.slide_width=Pt(w);deck.slide_height=Pt(h)
    count=0
    for i,p in enumerate(doc):
        step(i,len(doc));slide=deck.slides.add_slide(deck.slide_layouts[6])
        data,spans=layers(p,editable);count+=bool(spans)
        k=min(w/p.rect.width,h/p.rect.height);x=(w-p.rect.width*k)/2;y=(h-p.rect.height*k)/2
        slide.shapes.add_picture(BytesIO(data),Pt(x),Pt(y),Pt(p.rect.width*k),Pt(p.rect.height*k))
        for base,groups in grouped(spans):
            for g in groups:
                size=max(1,max(s['size'] for s in g)*k)
                x0=g[0]['origin'][0];left=x+x0*k
                t=slide.shapes.add_textbox(Pt(left),Pt(y+base*k-size*.915),Pt(max(1,(g[-1]['bbox'][2]-x0)*k+2)),Pt(size*1.25))
                f=t.text_frame;f.auto_size=MSO_AUTO_SIZE.NONE;f.word_wrap=False;f.vertical_anchor=MSO_ANCHOR.TOP
                f.margin_left=f.margin_right=f.margin_top=f.margin_bottom=0
                par=f.paragraphs[0];par.space_before=par.space_after=Pt(0);par.line_spacing=Pt(size*1.21)
                for s in g:
                    name,size,bold,italic,color=style(s);size=max(1,size*k)
                    run=par.add_run();run.text=clean(s['text'])
                    ft=run.font;ft.name=name;ft.size=Pt(size);ft.bold=bold;ft.italic=italic;ft.color.rgb=RGBColor.from_string(color)
                    space=tracking(s,name,size,bold,italic,k)
                    if space:run._r.get_or_add_rPr().set('spc',str(round(space*100)))
                    east=OxmlElement('a:ea');east.set('typeface',name);run._r.get_or_add_rPr().append(east)
    deck.save(dst);return count

def word(doc,dst,editable,step):
    from docx import Document
    from docx.shared import Pt,RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    d=Document();count=0
    d.styles['Normal'].font.size=Pt(10.5)
    def tiny(par):
        fmt=par.paragraph_format;fmt.space_after=fmt.space_before=Pt(0);fmt.line_spacing=Pt(1)
    for i,p in enumerate(doc):
        step(i,len(doc));data,spans=layers(p,editable);count+=bool(spans)
        sec=d.add_section() if i else d.sections[0]
        if i:tiny(d.paragraphs[-1])
        k=min(1,1583/max(p.rect.width,p.rect.height))
        sec.page_width=Pt(p.rect.width*k);sec.page_height=Pt(p.rect.height*k)
        sec.left_margin=sec.right_margin=sec.top_margin=sec.bottom_margin=sec.header_distance=sec.footer_distance=Pt(0)
        grid=sec._sectPr.find(qn('w:docGrid'))
        if grid is not None:sec._sectPr.remove(grid)
        par=d.add_paragraph();tiny(par)
        img=par.add_run().add_picture(BytesIO(data),width=sec.page_width,height=sec.page_height)._inline
        img.tag=qn('wp:anchor')
        for key,val in dict(simplePos=0,relativeHeight=0,behindDoc=1,locked=0,layoutInCell=1,allowOverlap=1,distT=0,distB=0,distL=0,distR=0).items():img.set(key,str(val))
        el=OxmlElement('wp:simplePos');el.set('x','0');el.set('y','0');img.insert(0,el)
        for j,axis in enumerate('HV',1):
            pos=OxmlElement('wp:position'+axis);pos.set('relativeFrom','page')
            offset=OxmlElement('wp:posOffset');offset.text='0';pos.append(offset);img.insert(j,pos)
        img.insert(4,OxmlElement('wp:wrapNone'))
        from word_flow import paragraphs
        bottom=1
        for base,groups,left,indent,right,step_y,nlines in paragraphs(grouped(spans),p.rect.width):
            text=d.add_paragraph()
            tiny(text)
            fmt=text.paragraph_format
            fmt.widow_control=False;fmt.keep_with_next=False;fmt.keep_together=False
            fmt.left_indent=Pt(max(0,left*k))
            fmt.first_line_indent=Pt(indent*k)
            fmt.right_indent=Pt(max(0,right*k))
            size=max(s['size'] for g in groups for s in g)*k
            target=round((base*k+.245*size)*20)/20
            height=min(size*1.25,max(size*1.04,target-bottom))
            if nlines>1:
                height=round(step_y*k*20)/20
                target=round((base*k+.2*height)*20)/20
            fmt.line_spacing=Pt(height)
            gap=max(0,target-bottom-round(height*20)/20)
            fmt.space_before=Pt(gap)
            bottom+=round(height*20)/20*nlines+round(gap*20)/20
            props=text._p.get_or_add_pPr()
            for flag in ['autoSpaceDE','autoSpaceDN','snapToGrid','adjustRightInd','overflowPunct']:
                el=OxmlElement('w:'+flag);el.set(qn('w:val'),'0');props.append(el)
            for no,g in enumerate(groups):
                if no:
                    fmt.tab_stops.add_tab_stop(Pt(g[0]['origin'][0]*k))
                    text.add_run().add_tab()
                for s in g:
                    name,size,bold,italic,color=style(s);size=max(1,size*k)
                    r=text.add_run(clean(s['text']));r.font.name=name;r.font.size=Pt(round(size*2)/2)
                    space=tracking(s,name,round(size*2)/2,bold,italic,k)
                    if space:
                        el=OxmlElement('w:spacing');el.set(qn('w:val'),str(round(space*20)));r._r.rPr.append(el)
                    r.bold=bold;r.italic=italic;r.font.color.rgb=RGBColor.from_string(color)
                    r._r.rPr.rFonts.set(qn('w:eastAsia'),name)
    d.save(dst);return count


def cell_value(cell,t):
    t=clean(t.strip())[:32767]
    if re.fullmatch(r'-?(?:0|[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)(?:\.\d+)?%?',t) and len(re.sub(r'\D','',t))<=15:
        pct=t.endswith('%');v=t.rstrip('%').replace(',','')
        cell.value=float(v)/100 if pct else float(v) if '.' in v else int(v)
        cell.number_format=('#,##0' if ',' in t else '0')+('.'+'0'*len(v.split('.')[1]) if '.' in v else '')+('%' if pct else '')
    else:
        cell.value=t;cell.data_type='s'

def table_sheet(ws,p,ocr=None):
    import pymupdf as mu
    from openpyxl.styles import Font,Alignment,Border,Side,PatternFill
    from openpyxl.utils import get_column_letter
    if p.rotation:p.remove_rotation()
    rows=lines(p)
    spans=[s for l,ss in rows for s in ss]
    scanned=[]
    if ocr is not None and (not spans or unreliable(spans) or p.get_image_info()):
        full,extra,media,_=ocr.read(p,p.number,spans,bad=unreliable(spans))
        if full:spans=[]
        spans.extend(extra)
        for item in media:
            if item.kind!='table':continue
            for c in item.data.cells:
                text=' '.join(s['text'] for s in sorted(c.spans,key=lambda s:(s['origin'][1],s['origin'][0])))
                scanned.append((mu.Rect(c.box),text,c.spans[0] if c.spans else None,True))
    if not spans and not any(t for _,t,_,_ in scanned):return False
    if unreliable(spans):return False
    try:tables=p.find_tables(strategy='lines_strict').tables
    except Exception:tables=[]
    # Each record stores the displayed rectangle, text, dominant style, and whether it is a ruled cell.
    default=next((s for _,_,s,_ in scanned if s),None)
    entries=[(r,t,s or default,b) for r,t,s,b in scanned if s or default];used=set()
    for table in tables:
        if table.row_count<2 or table.col_count<2:continue
        if any(r.intersects(mu.Rect(table.bbox)) for r,_,_,_ in scanned):continue
        values=table.extract()
        for j,row in enumerate(table.rows):
            for n,rect in enumerate(row.cells):
                if not rect:continue
                area=mu.Rect(rect);inside=[s for s in spans if mu.Rect(s['bbox']).intersects(area)]
                text=values[j][n] or ' '.join(s['text'] for s in inside if mu.Rect(s['bbox']).tl in area or area.contains(mu.Rect(s['bbox'])))
                entries.append((area,text,inside[0] if inside else (spans[0] if spans else default),True))
        used.update(id(s) for s in spans if mu.Point((s['bbox'][0]+s['bbox'][2])/2,(s['bbox'][1]+s['bbox'][3])/2) in mu.Rect(table.bbox))
    for _,groups in grouped([s for s in spans if id(s) not in used]):
        ss=[s for g in groups for s in g]
        group=[]
        for s in ss:
            if id(s) in used:continue
            if group and s['bbox'][0]-group[-1]['bbox'][2]>s['size']*.8:
                entries.append((mu.Rect(group[0]['bbox'])|mu.Rect(group[-1]['bbox']),''.join(k['text'] for k in group),group[0],False));group=[]
            group.append(s)
        if group:entries.append((mu.Rect(group[0]['bbox'])|mu.Rect(group[-1]['bbox']),''.join(k['text'] for k in group),group[0],False))
    if not entries or not any(t.strip() for r,t,s,b in entries):return False
    def cluster(xs,delta):
        arr=[]
        for x in sorted(xs):
            if not arr or x-arr[-1]>delta:arr.append(x)
        return arr
    xs=cluster([0,p.rect.width]+[r.x0 for r,t,s,b in entries]+[r.x1 for r,t,s,b in entries if b],4)
    ys=cluster([0,p.rect.height]+[r.y0 for r,t,s,b in entries]+[r.y1 for r,t,s,b in entries if b],3)
    def ix(a,x):return min(range(len(a)),key=lambda i:abs(a[i]-x))+1
    for i,(a,b) in enumerate(zip(xs,xs[1:]),1):ws.column_dimensions[get_column_letter(i)].width=min(255,max(1,(b-a)/5.1))
    for i,(a,b) in enumerate(zip(ys,ys[1:]),1):ws.row_dimensions[i].height=min(409,max(5,b-a))
    side=Side(style='thin',color='A0A7B1')
    taken=set()
    for r,t,s,ruled in sorted(entries,key=lambda v:(not v[3],v[0].y0,v[0].x0)):
        a=ix(xs,r.x0);b=ix(ys,r.y0)
        if (a,b) in taken:
            other=ws.cell(b,a)
            if other.__class__.__name__!='MergedCell' and t.strip():cell_value(other,str(other.value or '')+' '+t)
            continue
        c=ws.cell(b,a);cell_value(c,t)
        name,size,bold,italic,color=style(s)
        if int(color,16)>0xf0f0f0:color='202536'
        if not ruled:
            dim=ws.row_dimensions[b];dim.height=min(409,max(dim.height or 0,size*1.45))
        c.font=Font(name=name,size=min(size,100),bold=bold,italic=italic,color=color)
        c.alignment=Alignment(vertical='center' if ruled else 'top',horizontal='right' if c.data_type=='n' else 'left',wrap_text='\n' in t,shrink_to_fit=ruled and '\n' not in t)
        if ruled:
            c.border=Border(left=side,right=side,top=side,bottom=side)
            x2=max(a,ix(xs,r.x1)-1);y2=max(b,ix(ys,r.y1)-1)
            if (a,b)!=(x2,y2):
                ws.merge_cells(start_row=b,start_column=a,end_row=y2,end_column=x2)
                taken.update((x,y) for x in range(a,x2+1) for y in range(b,y2+1))
        taken.add((a,b))
    return True

def excel(doc,dst,editable,step,ocr=None):
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image
    from openpyxl.worksheet.page import PageMargins
    wb=Workbook();wb.remove(wb.active);count=0
    for i,p in enumerate(doc):
        step(i,len(doc));ws=wb.create_sheet(ui_text('第 %d 页')%(i+1))
        ws.sheet_view.showGridLines=False
        ws.page_setup.orientation='landscape' if p.rect.width>p.rect.height else 'portrait'
        ws.page_setup.paperSize=ws.PAPERSIZE_A4;ws.sheet_properties.pageSetUpPr.fitToPage=True
        ws.page_setup.fitToWidth=1;ws.page_setup.fitToHeight=1
        ws.page_margins=PageMargins(left=.12,right=.12,top=.12,bottom=.12,header=0,footer=0)
        if editable and table_sheet(ws,p,ocr):count+=1
        else:
            img=Image(BytesIO(png(p)));img.width=p.rect.width*4/3;img.height=p.rect.height*4/3
            ws.add_image(img,'A1')
    wb.save(dst);return count

def convert(data,dst,kind,editable,step,fixed=False,ocr=None):
    import pymupdf as mu
    with mu.open(stream=data,filetype='pdf') as doc:
        n=len(doc)
        if kind=='word' and editable and not fixed:
            from word_continuous import convert_flow
            count=convert_flow(doc,dst,step,ocr)
        elif kind=='excel':count=excel(doc,dst,editable,step,ocr)
        elif kind=='word' and not editable:
            from word_continuous import image_document
            image_document((png(p) for p in doc),dst,step,len(doc))
            count=0
        else:count={'word':word,'ppt':ppt}[kind](doc,dst,editable,step)
    with ZipFile(dst) as z:
        if z.testzip() or '[Content_Types].xml' not in z.namelist():raise ValueError(ui_text('输出文件校验失败。'))
    return n-count if editable else 0


