"""Render common OOXML charts from embedded cache or workbook ranges."""
from xml.etree import ElementTree as ET
from PySide6.QtGui import QPainter,QImage,QFont,QColor,QPen
from PySide6.QtCore import QPointF,QRectF,Qt
from math import isfinite
COLORS=['#4472c4','#ed7d31','#a5a5a5','#ffc000','#5b9bd5','#70ad47']
def render_chart(xml,refs=None):
    root=ET.fromstring(xml)
    for e in root.iter():e.tag=e.tag.split('}')[-1]
    title=''.join(x.text or '' for x in root.findall('.//chart/title//t'))
    series=[]
    def read(node):
        if node is None:return []
        f=node.findtext('.//f')
        if f and refs:
            try:return refs(f)
            except (KeyError,ValueError,TypeError,ArithmeticError,IndexError):pass
        pts=node.findall('.//pt')
        if not pts:return [x.text for x in node.findall('v')]
        result=[]
        for pt in pts:
            i=int(pt.get('idx',len(result)))
            if not 0<=i<5000:continue
            if i>=len(result):result.extend([None]*(i+1-len(result)))
            result[i]=pt.findtext('v')
        return result
    labels=[]
    for chart in root.findall('.//plotArea/*'):
        for ser in chart.findall('ser'):
            vals=read(ser.find('val')) or read(ser.find('yVal'))
            if not vals:continue
            if not labels:labels=read(ser.find('cat'))
            name=(read(ser.find('tx')) or [''])[0]
            color=ser.find('.//solidFill/srgbClr')
            color='#'+color.get('val','') if color is not None else COLORS[len(series)%6]
            nums=[]
            for x in vals:
                try:v=float(x)
                except (TypeError,ValueError):v=None
                nums.append(v if v is not None and isfinite(v) else None)
            series.append((chart.tag,str(name or ''),nums,color))
    img=QImage(1200,660,QImage.Format_ARGB32);img.fill(Qt.white)
    p=QPainter(img);p.setRenderHint(QPainter.Antialiasing)
    def text(x,y,w,h,t,size=22):
        f=QFont('Arial');f.setPixelSize(size);p.setFont(f);p.setPen(QColor('#353c48'))
        p.drawText(QRectF(x,y,w,h),Qt.AlignCenter,str(t))
    try:
        text(10,5,1180,60,title,32)
        nums=[v for _,_,vs,_ in series for v in vs if v is not None]
        if not nums:
            text(50,200,1100,180,'Chart data unavailable')
            return img
        hi=max(0,max(nums));lo=min(0,min(nums))
        y=lambda n:536-(n-lo)*450/(hi-lo or 1)
        count=max(len(item[2]) for item in series)
        step=1050/count
        if series[0][0] in ('pieChart','pie3DChart','doughnutChart'):
            vals=series[0][2];total=sum(abs(v or 0) for v in vals) or 1
            angle=90*16
            for i,v in enumerate(vals):
                span=-round(abs(v or 0)/total*5760)
                p.setBrush(QColor(COLORS[i%6]));p.setPen(Qt.white)
                p.drawPie(QRectF(130,78,510,510),angle,span);angle+=span
                if i<14:
                    p.fillRect(QRectF(710,108+i*35,22,22),QColor(COLORS[i%6]))
                    text(740,100+i*35,420,35,f'{labels[i] if i<len(labels) else i+1}   {abs(v or 0)/total:.1%}')
            return img
        for j in range(6):
            v=lo+(hi-lo)*j/5
            p.setPen(QColor('#d6dbe5'));p.drawLine(QPointF(116,y(v)),QPointF(1166,y(v)))
            text(0,y(v)-18,110,36,f'{v:.4g}')
        for i in range(0,count,max(1,(count+10)//11)):
            text(116+(i+.5)*step-56,545,112,42,labels[i] if i<len(labels) else i+1,19)
        for j,(kind,name,vals,color) in enumerate(series):
            size=1050/len(series);x=115+j*size
            if name:
                p.fillRect(QRectF(x,610,24,24),QColor(color));text(x+26,597,size-28,48,name)
            last=None
            for i,v in enumerate(vals):
                if v is None:last=None;continue
                center=116+(i+.5)*step
                if kind in ('lineChart','scatterChart','line3DChart'):
                    pt=QPointF(center,y(v));p.setPen(QPen(QColor(color),5))
                    if last is not None:p.drawLine(last,pt)
                    p.setBrush(QColor(color));p.drawEllipse(pt,6,6);last=pt
                else:
                    bw=step*.75/len(series)
                    p.fillRect(QRectF(center-step*.375+j*bw,min(y(0),y(v)),bw,abs(y(0)-y(v))),QColor(color))
        return img
    finally:p.end()

