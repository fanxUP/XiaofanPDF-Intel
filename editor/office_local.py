"""Local OOXML renderer. No Office automation, external resources or macros."""
from html import escape
from office_chart import render_chart
from office_formula import WorkbookValues,display
import re
from PySide6.QtCore import QSize
from PySide6.QtGui import QPen

def crop(im,l,t,r,b):
    x,y=int(l*im.width()),int(t*im.height())
    w,h=int((1-l-r)*im.width()),int((1-t-b)*im.height())
    if min(l,t,r,b)>=0 and w>0 and h>0:return im.copy(x,y,w,h)
    return im

from pathlib import Path
from PySide6.QtCore import Qt,QSizeF,QRectF,QMarginsF,QUrl
from PySide6.QtGui import (QGuiApplication,QPdfWriter,QPageSize,QPainter,QColor,
                           QFont,QImage,QTextDocument,QTextOption,QFontMetricsF)

def image(data):
    im=QImage.fromData(data)
    if im.isNull():raise ValueError("Unsupported embedded image")
    return im

def rgb(c,default):
    try:
        value=QColor('#'+str(c.rgb)[-6:])
        if value.isValid():return value.name()
    except (AttributeError,ValueError,TypeError):pass
    return default

class Pages:
    def __init__(self,path,w,h):
        if min(w,h)<48 or max(w,h)>14400:raise ValueError("Invalid page dimensions")
        self.pdf=QPdfWriter(str(path))
        self.pdf.setResolution(72)
        self.pdf.setPageSize(QPageSize(QSizeF(w,h),QPageSize.Point))
        self.pdf.setPageMargins(QMarginsF(0,0,0,0))
        self.p=QPainter(self.pdf)
        if not self.p.isActive():raise IOError(str(path))
        self.p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.n=0
    def resize(self,w,h):
        self.pdf.setPageSize(QPageSize(QSizeF(w,h),QPageSize.Point))
    def page(self):
        if self.n>=3000:raise ValueError("Too many pages")
        if self.n and not self.pdf.newPage():raise IOError("PDF write failed")
        self.n+=1
    def close(self):
        self.p.end()
        self.pdf=None

def word(src,dest):
    from docx import Document
    from docx.table import Table
    from docx.oxml.ns import qn
    d=Document(src)
    sec=d.sections[0]
    w,h=[x.pt if x else y for x,y in [(sec.page_width,595),(sec.page_height,842)]]
    left,right,top,bottom=[x.pt if x is not None else 54 for x in
                           (sec.left_margin,sec.right_margin,sec.top_margin,sec.bottom_margin)]
    width,height=w-left-right,h-top-bottom
    if min(width,height)<30:raise ValueError("Invalid margins")
    doc=QTextDocument()
    doc.setDocumentMargin(0)
    doc.setDefaultStyleSheet('p{margin:0 0 6px 0;font-size:11px}td{padding:3px}table{border-collapse:collapse}')
    def para(p,limit):
        title=p.style.name if p.style else ''
        size={'Title':26,'Heading 1':20,'Heading 2':16,'Heading 3':14}.get(title,11)
        align={1:'center',2:'right',3:'justify'}.get(p.alignment,'left')
        parts=[]
        for r in p.iter_inner_content():
            for run in getattr(r,'runs',[r]):
                f=run.font
                style=f'font-size:{f.size.pt if f.size else size}px;color:{rgb(f.color,"#161616")};'
                if f.name:style+='font-family:'+escape(f.name)+';'
                if f.bold or size>11:style+='font-weight:bold;'
                if f.italic:style+='font-style:italic;'
                if f.underline:style+='text-decoration:underline;'
                for el in run._r:
                    if el.tag==qn('w:t'):parts.append('<span style="'+style+'">'+escape(el.text or '')+'</span>')
                    if el.tag==qn('w:tab'):parts.append('&nbsp;'*4)
                    if el.tag==qn('w:br'):
                        parts.append('</p><p style="page-break-before:always">' if el.get(qn('w:type'))=='page' else '<br>')
                    if el.tag=='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}drawing':
                        for blip in el.xpath('.//a:blip')+el.xpath('.//*[local-name()="chart"]'):
                            part=p.part.related_parts[blip.get(qn('r:embed')) or blip.get(qn('r:id'))]
                            if blip.tag.endswith('}chart'):im=render_chart(part.blob)
                            else:
                                im=image(part.blob)
                                for cr in el.xpath('.//a:srcRect'):
                                    im=crop(im,*(float(cr.get(k,0))/100000 for k in 'ltrb'))
                            ext=el.xpath('.//wp:extent')
                            iw,ih=(float(ext[0].get('cx'))/12700,float(ext[0].get('cy'))/12700) if ext else (im.width(),im.height())
                            factor=min(1,limit/max(iw,1),(height-18)/max(ih,1))
                            url=QUrl('local:'+str(im.cacheKey()))
                            resources.append(url)
                            doc.addResource(QTextDocument.ImageResource,url,im)
                            parts.append(f'<img src="{url.toString()}" width="{int(iw*factor)}" height="{int(ih*factor)}">')
        br='page-break-before:always;' if p.paragraph_format.page_break_before else ''
        pf=p.paragraph_format
        for key,attr in [('margin-left','left_indent'),('margin-right','right_indent'),('text-indent','first_line_indent'),('margin-top','space_before'),('margin-bottom','space_after')]:
            val=getattr(pf,attr)
            if val is not None:br+=f'{key}:{val.pt}px;'
        return f'<p style="{br}text-align:{align}">'+(''.join(parts) or '&nbsp;')+'</p>'
    def table(item,limit):
        grid=[list(row.cells) for row in item.rows]
        widths=[c.width.pt if c.width else 60 for c in item.columns]
        total=sum(widths) or 1
        limit=min(total,limit)
        rows=[]
        for i,cells in enumerate(grid):
            html=[]
            for j,c in enumerate(cells):
                if j and c._tc is cells[j-1]._tc:continue
                if i and j<len(grid[i-1]) and c._tc is grid[i-1][j]._tc:continue
                rs=cs=1
                while j+cs<len(cells) and c._tc is cells[j+cs]._tc:cs+=1
                while i+rs<len(grid) and j<len(grid[i+rs]) and c._tc is grid[i+rs][j]._tc:rs+=1
                cw=max(10,limit*sum(widths[j:j+cs])/total-7)
                sh=c._tc.xpath('./w:tcPr/w:shd')
                color=sh[0].get(qn('w:fill'),'') if sh else ''
                bg=f' bgcolor="#{color}"' if re.fullmatch('[0-9a-fA-F]{6}',color) else ''
                content=''.join(table(b,cw) if isinstance(b,Table) else para(b,cw) for b in c.iter_inner_content())
                html.append(f'<td rowspan="{rs}" colspan="{cs}" width="{int(cw)}"{bg}>'+content+'</td>')
            rows.append('<tr>'+''.join(html)+'</tr>')
        return '<table border="1" cellspacing="0">'+''.join(rows)+'</table>'
    def block(container):
        return ''.join(table(item,width) if isinstance(item,Table) else para(item,width) for item in container.iter_inner_content())
    def margin(container,top_y,space,index):
        if not container._has_definition or space<3:return
        from copy import deepcopy
        def field_value(instr):
            key=(instr or '').strip().split(' ')[0].upper()
            return {'PAGE':str(index+1),'NUMPAGES':str(doc.pageCount())}.get(key)
        clone=deepcopy(container._element)
        for simple in clone.xpath('.//w:fldSimple'):
            v=field_value(simple.get(qn('w:instr')))
            if v:
                from docx.oxml import OxmlElement
                run=OxmlElement('w:r');node=OxmlElement('w:t');node.text=v;run.append(node)
                simple.getparent().replace(simple,run)
        for para_node in clone.xpath('.//w:p'):
            pending=False
            for run in list(para_node.xpath('./w:r')):
                fields=run.xpath('./w:instrText')
                if fields:
                    v=field_value(''.join(f.text or '' for f in fields))
                    if v:
                        run.clear_content();run.add_t(v);pending=True
                elif pending:
                    if run.xpath('./w:fldChar[@w:fldCharType="end"]'):pending=False
                    else:para_node.remove(run)
        from docx.blkcntnr import BlockItemContainer
        body=block(BlockItemContainer(clone,container))
        md=QTextDocument()
        md.setDocumentMargin(0);md.setDefaultStyleSheet('p{margin:0;font-size:10px}')
        for url in resources:md.addResource(QTextDocument.ImageResource,url,doc.resource(QTextDocument.ImageResource,url))
        md.setHtml(body);md.setTextWidth(width)
        factor=min(1,space/max(1,md.size().height()))
        out.p.save();out.p.translate(left,top_y);out.p.scale(factor,factor)
        md.drawContents(out.p);out.p.restore()
    resources=[]
    blocks=[block(d)]
    doc.setHtml(''.join(blocks))
    doc.setPageSize(QSizeF(width,height))
    out=Pages(dest,w,h)
    try:
        for i in range(doc.pageCount()):
            out.page()
            prefix='first_page_' if i==0 and sec.different_first_page_header_footer else 'even_page_' if i%2 and d.settings.odd_and_even_pages_header_footer else ''
            hd=min(top*.65,sec.header_distance.pt if sec.header_distance else 16)
            fd=min(bottom*.65,sec.footer_distance.pt if sec.footer_distance else 16)
            margin(getattr(sec,prefix+'header'),hd,top-hd,i)
            margin(getattr(sec,prefix+'footer'),h-bottom+2,bottom-fd,i)
            out.p.save()
            out.p.translate(left,top-i*height)
            clip=QRectF(0,i*height,width,height)
            out.p.setClipRect(clip)
            doc.drawContents(out.p,clip)
            out.p.restore()
    finally:out.close()

def groups(sizes,space,merges=()):
    from bisect import bisect_right
    from itertools import accumulate
    pos=list(accumulate(sizes,initial=0))
    blocked={}
    for i,k in merges:
        if k-i<=1 or k>len(sizes) or pos[k]-pos[i]>space:continue
        for j in range(i+1,k):blocked[j]=min(i,blocked.get(j,i))
    start=0
    while start<len(sizes):
        end=max(start+1,bisect_right(pos,pos[start]+space+1e-6)-1)
        while end in blocked and blocked[end]>start:end=blocked[end]
        yield start,end
        start=end

def excel(src,dest,fit):
    import openpyxl
    from openpyxl.utils import get_column_letter
    wb=openpyxl.load_workbook(src,keep_links=False)
    values=openpyxl.load_workbook(src,data_only=True,keep_links=False)
    calc=WorkbookValues(wb,values)
    def paper(s):
        pw,ph={'1':(612,792),'5':(612,1008),'8':(842,1191),'9':(595,842),'11':(420,595)}.get(str(s.page_setup.paperSize),(595,842))
        return (ph,pw) if s.page_setup.orientation=='landscape' else (pw,ph)
    visible=[s for s in wb if s.sheet_state=='visible']
    if not visible:raise ValueError("No visible sheets")
    out=Pages(dest,*paper(visible[0]))
    try:
        for s in wb:
            if s.sheet_state!='visible':continue
            pw,ph=paper(s)
            if out.n:out.resize(pw,ph)
            pm=s.page_margins
            left,right,top,bottom=[max(0,min(144,(v if v is not None else .5)*72)) for v in (pm.left,pm.right,pm.top,pm.bottom)]
            aw,ah=pw-left-right,ph-top-bottom
            if s.max_row*s.max_column>1000000:raise ValueError("Sheet too large")
            spans={}
            for rng in s.merged_cells.ranges:
                spans[rng.min_row-1,rng.min_col-1]=(rng.max_row,rng.max_col)
            pictures=[]
            maxcol,maxrow=s.max_column,s.max_row
            for pic in [*s._images,*s._charts]:
                anchor=getattr(pic.anchor,'_from',None)
                if anchor is None:continue
                if not hasattr(pic,'_data'):
                    from openpyxl.xml.functions import tostring
                    im=render_chart(tostring(pic._write()),lambda ref:calc.refs(s,ref))
                    iw,ih=pic.width*72/2.54,pic.height*72/2.54
                else:
                    im=image(pic._data());iw,ih=pic.width*.75,pic.height*.75
                ext=getattr(pic.anchor,'ext',None)
                if ext:iw,ih=ext.cx/12700,ext.cy/12700
                x,y=anchor.col,anchor.row
                maxcol=max(maxcol,x+1);maxrow=max(maxrow,y+1)
                pictures.append((x,y,im,iw,ih,anchor,getattr(pic.anchor,"to",None)))
            if maxrow*maxcol>1000000:raise ValueError("Image outside sheet")
            widths=[]
            for i in range(1,maxcol+1):
                dim=s.column_dimensions.get(get_column_letter(i))
                widths.append(0 if dim and dim.hidden else min(aw,max(24,(dim.width if dim else 14)*5.6)))
            for ix,iy,im,iw,ih,anchor,end in pictures:
                if end:
                    if end.col>16384:raise ValueError('Image anchor')
                    while len(widths)<=end.col:widths.append(65)
                    iw=sum(widths[ix:end.col])+end.colOff/12700-anchor.colOff/12700
                while sum(widths[ix:])+1<min(aw,iw)+anchor.colOff/12700:
                    if len(widths)>16384:raise ValueError('Image size')
                    widths.append(min(65,iw+anchor.colOff/12700-sum(widths[ix:])))
            maxcol=len(widths)
            if maxcol*maxrow>1000000:raise ValueError("Sheet too large")
            scale=min(1,aw/max(1,sum(widths))) if fit or s.page_setup.fitToWidth==1 else (s.page_setup.scale or 100)/100
            heights=[]
            rows=[]
            for j,row in enumerate(s.iter_rows(max_row=maxrow,max_col=maxcol),1):
                dim=s.row_dimensions.get(j)
                height=(dim.height if dim else None) or 18
                data=[]
                for c,width in zip(row,widths):
                    v=calc.value(s,c)
                    text=display(v,c.number_format)
                    span=spans.get((j-1,len(data)))
                    if span:width=sum(widths[len(data):span[1]])
                    font=QFont(c.font.name or 'Arial')
                    font.setPixelSize(int(c.font.sz or 11));font.setBold(bool(c.font.bold))
                    font.setItalic(bool(c.font.italic))
                    if text and width and (not span or span[0]==j):
                        height=max(height,QFontMetricsF(font,out.pdf).boundingRect(QRectF(0,0,width-6,10000),int(Qt.TextWrapAnywhere),text).height()+6)
                    align={'center':Qt.AlignHCenter,'right':Qt.AlignRight,'left':Qt.AlignLeft}.get(c.alignment.horizontal,Qt.AlignRight if isinstance(v,(int,float)) else Qt.AlignLeft)
                    vertical={'top':Qt.AlignTop,'center':Qt.AlignVCenter}.get(c.alignment.vertical,Qt.AlignBottom)
                    data.append((text,font,align|vertical,c.border,rgb(c.font.color,'#222222'),rgb(c.fill.fgColor,'white') if c.fill.patternType=='solid' else 'white'))
                heights.append(0 if dim and dim.hidden else min(ah,height))
                rows.append(data)
            for ix,iy,im,iw,ih,anchor,end in pictures:
                target=min(ah,ih)+anchor.rowOff/12700
                if end:target=0
                while sum(heights[iy:])+1<target or (end and len(heights)<=end.row):
                    if len(heights)>maxrow+250:raise ValueError("Image height")
                    heights.append(18)
            def head(part,index):
                f=QFont('Arial');f.setPixelSize(10);out.p.setFont(f);out.p.setPen(Qt.black)
                for side,align in [('left',Qt.AlignLeft),('center',Qt.AlignHCenter),('right',Qt.AlignRight)]:
                    t=getattr(part,side).text or ''
                    t=t.replace('&N',str(len(cols)*len(bands))).replace('&P',str(out.n)).replace('&A',s.title).replace('&F',Path(src).name)
                    out.p.drawText(QRectF(left,index,aw,22),align|Qt.AlignVCenter,t)
            cols=list(groups(widths,aw/scale,[(i,end[1]) for (j,i),end in spans.items()]))
            bands=list(groups(heights,ah/scale,[(j,end[0]) for (j,i),end in spans.items()]))
            for a,b in cols:
                for u,v in bands:
                    out.page()
                    head(s.oddHeader,max(1,top/2-10));head(s.oddFooter,ph-bottom/2-10)
                    p=out.p;p.save();p.translate(left,top);p.scale(scale,scale)
                    y=0
                    for j in range(u,v):
                        if j>=len(rows):break
                        if not heights[j]:continue
                        x=0
                        for i in range(a,b):
                            if not widths[i]:continue
                            if isinstance(s._cells.get((j+1,i+1)),openpyxl.cell.cell.MergedCell):
                                x+=widths[i];continue
                            text,font,align,border,fg,bg=rows[j][i]
                            lastrow,lastcol=spans.get((j,i),(j+1,i+1))
                            r=QRectF(x,y,sum(widths[i:min(b,lastcol)]),sum(heights[j:min(v,lastrow)]))
                            p.fillRect(r,QColor(bg))
                            for edge,l,rp in [('top',r.topLeft(),r.topRight()),('bottom',r.bottomLeft(),r.bottomRight()),('left',r.topLeft(),r.bottomLeft()),('right',r.topRight(),r.bottomRight())]:
                                side=getattr(border,edge,None)
                                if side and side.style:
                                    p.setPen(QPen(QColor(rgb(side.color,'#333333')),1.5 if side.style in ('thick','medium') else .65))
                                    p.drawLine(l,rp)
                            p.setPen(QColor(fg));p.setFont(font)
                            p.drawText(r.adjusted(3,1,-3,-1),int(align)|int(Qt.TextWrapAnywhere),text)
                            x+=widths[i]
                        y+=heights[j]
                    for ix,iy,im,iw,ih,anchor,end in pictures:
                        if a<=ix<b and u<=iy<v:
                            x=sum(widths[a:ix])+anchor.colOff/12700;y=sum(heights[u:iy])+anchor.rowOff/12700
                            if end:
                                iw=sum(widths[ix:end.col])+(end.colOff-anchor.colOff)/12700
                                ih=sum(heights[iy:end.row])+(end.rowOff-anchor.rowOff)/12700
                            factor=min(1,(aw/scale-x)/max(iw,1),(ah/scale-y)/max(ih,1))
                            if factor>0:p.drawImage(QRectF(x,y,iw*factor,ih*factor),im)
                    p.restore()
        if not out.n:raise ValueError("No visible cells")
    finally:out.close()

def slides(src,dest):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    deck=Presentation(src)
    w,h=deck.slide_width.pt,deck.slide_height.pt
    out=Pages(dest,w,h)
    p=out.p
    def shapes(items):
        for obj in items:
            if obj.left is None or obj.top is None:continue
            x,y,b,t=[a.pt for a in (obj.left,obj.top,obj.width,obj.height)]
            r=QRectF(x,y,b,t)
            if obj.shape_type==MSO_SHAPE_TYPE.GROUP:
                tr=obj._element.grpSpPr.xfrm
                p.save();p.translate(x,y);p.scale(b/(tr.chExt.cx.pt or b),t/(tr.chExt.cy.pt or t));p.translate(-tr.chOff.x.pt,-tr.chOff.y.pt)
                shapes(obj.shapes);p.restore()
            elif obj.has_chart:
                p.drawImage(r,render_chart(obj.chart.part.blob))
            elif hasattr(obj,'image'):
                im=crop(image(obj.image.blob),obj.crop_left,obj.crop_top,obj.crop_right,obj.crop_bottom)
                p.save();p.translate(r.center());p.rotate(obj.rotation or 0)
                p.drawImage(QRectF(-b/2,-t/2,b,t),im);p.restore()
            elif obj.has_table:
                for ri,row in enumerate(obj.table.rows):
                    xx=x
                    for ci,(cell,col) in enumerate(zip(row.cells,obj.table.columns)):
                        if cell.is_spanned:
                            xx+=col.width.pt;continue
                        rect=QRectF(xx,y,sum(obj.table.columns[k].width.pt for k in range(ci,ci+cell.span_width)),sum(obj.table.rows[k].height.pt for k in range(ri,ri+cell.span_height)))
                        if cell.fill.type==1:p.fillRect(rect,QColor(rgb(cell.fill.fore_color,'white')))
                        f=QFont('Arial');f.setPixelSize(13);p.setFont(f)
                        p.setPen(QColor('#777777'));p.drawRect(rect);p.setPen(Qt.black)
                        p.drawText(rect.adjusted(3,2,-3,-2),int(Qt.TextWordWrap),cell.text)
                        xx+=col.width.pt
                    y+=row.height.pt
            elif obj.has_text_frame:
                if obj.fill.type==1:p.fillRect(r,QColor(rgb(obj.fill.fore_color,'white')))
                if not obj.text:continue
                default=32 if obj==slide.shapes.title else 18
                font=QFont('Arial')
                if obj.text_frame.paragraphs[0].runs:
                    f=obj.text_frame.paragraphs[0].runs[0].font
                    if f.size:default=f.size.pt
                    if f.name:font.setFamily(f.name)
                    font.setBold(bool(f.bold));p.setPen(QColor(rgb(f.color,'#111111')))
                else:p.setPen(Qt.black)
                flags=int(Qt.AlignVCenter)|int(Qt.TextWordWrap)|int(Qt.TextWrapAnywhere)
                if obj==slide.shapes.title:flags|=int(Qt.AlignHCenter)
                for size in range(max(5,int(default)),3,-1):
                    font.setPixelSize(size);p.setFont(font)
                    if p.boundingRect(r,flags,obj.text).height()<=t:break
                p.drawText(r,flags,obj.text)
    try:
        for slide in deck.slides:
            if slide._element.get('show')=='0':continue
            out.page()
            if slide.background.fill.type==1:p.fillRect(QRectF(0,0,w,h),QColor(rgb(slide.background.fill.fore_color,'white')))
            shapes(slide.shapes)
        if not out.n:raise ValueError("No visible slides")
    finally:out.close()

def render(src,dest,fit):
    app=QGuiApplication.instance() or QGuiApplication(['Xiaofan'])
    ext=Path(src).suffix.lower()
    if ext=='.xlsx':excel(src,dest,fit)
    elif ext=='.pptx':slides(src,dest)
    elif ext=='.docx':word(src,dest)
    else:raise ValueError("DOC / XLS / PPT → Microsoft Office, WPS Office, LibreOffice")
