"""Clockwise corrections for visible page content. Uncertain pages stay put."""
from collections import Counter
import math

def correction(page):
    import pymupdf as mu
    votes=Counter()
    for block in page.get_text('dict',flags=0)['blocks']:
        for line in block.get('lines',[]):
            if line.get('wmode'):continue
            n=sum(sum(c.isalnum() for c in span['text']) for span in line['spans'] if span.get('alpha',255))
            if n<3:continue
            x,y=line['dir']
            angle=math.degrees(math.atan2(y,x))
            direction=round(angle/90)*90
            if abs(angle-direction)<8:votes[(-direction-page.rotation)%360]+=n
    if votes:
        angle,n=votes.most_common(1)[0]
        if n>=6 and n>=sum(votes.values())*.75:return angle
    import numpy as np
    from ocr_local import model
    scale=min(3,1500/max(page.rect.width,page.rect.height))
    pix=page.get_pixmap(matrix=mu.Matrix(scale,scale),alpha=False,colorspace=mu.csRGB)
    image=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3)[:,:,::-1].copy()
    engine=model()
    boxes,_=engine.text_det(image)
    if boxes is None:return None
    bars=[]
    for pts in boxes:
        x,y=np.maximum(0,pts.min(axis=0).astype(int))
        r,b=pts.max(axis=0).astype(int)
        if min(r-x,b-y)>=7 and max(r-x,b-y)>=2.2*min(r-x,b-y):
            bars.append((image[y:b,x:r],b-y>r-x))
    if not bars:return None
    vertical=sum(v for _,v in bars)
    if max(vertical,len(bars)-vertical)<.72*len(bars):return None
    sideways=vertical>len(bars)/2
    lines=[np.rot90(a,-1).copy() if sideways else a.copy() for a,v in bars if v==sideways][:24]
    _,labels,_=engine.text_cls(lines)
    votes=Counter(int(a) for a,score in labels if score>.9)
    if votes:
        angle,n=votes.most_common(1)[0]
        if n>=2 and n>=.75*len(lines):return int((angle+90*sideways)%360)
    # Sparse scans: compare actual readings of the same crops both ways.
    sample=sorted(lines,key=lambda a:a.shape[1],reverse=True)[:6]
    scores=[]
    for oriented in (sample,[np.rot90(a,2).copy() for a in sample]):
        results,_=engine.text_rec(oriented,False)
        scores.append(sum(min(30,sum(c.isalpha() for c in text))*float(conf)**3
                          for text,conf,*_ in results if conf>.6))
    if max(scores)>=5 and max(scores)>1.7*min(scores):
        return int(90*sideways+180*(scores[1]>scores[0]))
    return None
