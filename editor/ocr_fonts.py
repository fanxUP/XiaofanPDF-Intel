"""Compare printed line shapes to installed fonts. Never require a font download."""
from functools import lru_cache
import os,re
from pathlib import Path
from collections import Counter
import cv2
from PIL import ImageFont

@lru_cache(maxsize=2)
def faces(chinese):
    folder=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    files={'SimSun':'simsun.ttc','MicrosoftYaHei':'msyh.ttc','SimHei':'simhei.ttf','KaiTi':'simkai.ttf','FangSong':'simfang.ttf'} if chinese else {'Arial':'arial.ttf','TimesNewRoman':'times.ttf','Calibri':'calibri.ttf'}
    result={}
    for name,file in files.items():
        try:result[name]=ImageFont.truetype(str(__import__('mac_support').font(file)),36)
        except OSError:continue
    return result

def normalize(a,w):
    import numpy as np
    x,y,b,h=cv2.boundingRect(a)
    if h<8 or b<10:return
    m=cv2.resize(a[y:y+h,x:x+b],(w,20),interpolation=cv2.INTER_AREA)
    m=cv2.GaussianBlur(m,(3,3),.7).astype('float32')
    m-=m.mean()
    return m/max(float(np.linalg.norm(m)),1e-6)

def match(a,t,cn):
    import numpy as np
    gray=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY)
    if np.median(gray)>128:gray=255-gray
    _,a=cv2.threshold(gray,0,255,cv2.THRESH_OTSU)
    width=16*len(t)
    ink=normalize(a,width)
    if ink is None:return
    scores={}
    for name,face in faces(cn).items():
        mask=face.getmask(t,mode='L')
        if not all(mask.size):continue
        ref=normalize(np.asarray(mask,dtype=np.uint8).reshape(mask.size[::-1]),width)
        if ref is not None:scores[name]=float((ink*ref).sum())
    if scores and max(scores.values())>.48:return max(scores,key=scores.get)

def estimate(frame):
    from ocr_local import sample
    votes={};tries=Counter()
    def group(s):return (s['font']=='MicrosoftYaHei',bool(s['flags']&16))
    for s in frame.text:
        t=s['text'];key=group(s)
        if tries[key]>=14 or s['confidence']<.88 or not 2<=len(t)<=36:continue
        if not re.fullmatch('[一-鿿，。、《》：；（）]{2,}' if key[0] else '[a-zA-Z][a-zA-Z .]{3,}',t):continue
        a=sample(frame.im,frame.pixels(s['bbox']))
        if min(a.shape[:2])<16:continue
        tries[key]+=1
        name=match(a,t,key[0])
        if name:votes.setdefault(key,Counter())[name]+=1
    for s in frame.text:
        key=group(s)
        if key in votes and s['font'] not in ('Malgun Gothic','Yu Gothic'):s['font']=votes[key].most_common(1)[0][0]

