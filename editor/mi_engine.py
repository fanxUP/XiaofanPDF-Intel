from pathlib import Path
import sys,os,time,hashlib
import numpy as np
import cv2
from restore import recover
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
MODEL=ROOT/'migan_pipeline_v2.onnx'
if not getattr(sys,'frozen',False) and not MODEL.exists():MODEL=Path(__file__).parent/'x64/_internal/migan_pipeline_v2.onnx'
DIGEST='6f1f3530a1a2324b19752018ce756088b07973cda8d7d890034ace5c8a48c40b'

class Engine:
    kind='MI-GAN'
    info=''
    mode=2
    def __init__(self):
        if not MODEL.is_file() or hashlib.sha256(MODEL.read_bytes()).hexdigest()!=DIGEST:
            raise OSError('MI-GAN model missing or damaged')
        import onnxruntime as ort
        self.ort=ort
        self.accel=False
        self.session=None
        if 'DmlExecutionProvider' in ort.get_available_providers() and not os.getenv('XF_MI_CPU'):
            try:
                s=self.create(True)
                if s.get_providers()[0]!='DmlExecutionProvider':return
                probe=np.full((256,256,3),155,'uint8')
                mask=np.zeros((256,256),'uint8');mask[90:155,100:158]=255
                self.call(s,probe,mask)
                t=time.monotonic()
                v=self.call(s,probe,mask)
                if time.monotonic()-t<.16 and abs(float(v[120:140,115:135].mean())-155)<20:
                    self.session=s;self.accel=True
            except Exception:pass
    def create(self,dml):
        o=self.ort.SessionOptions();o.intra_op_num_threads=4 if dml else 6
        o.enable_mem_pattern=not dml
        return self.ort.InferenceSession(str(MODEL),o,providers=['DmlExecutionProvider','CPUExecutionProvider'] if dml else ['CPUExecutionProvider'])
    def close(self):self.session=None
    def call(self,s,x,m):
        return s.run(None,{'image':np.ascontiguousarray(x.transpose(2,0,1)[None]),'mask':(255-m)[None,None]})[0][0].transpose(1,2,0)
    def tile(self,x,m):
        if self.session is None:self.session=self.create(False)
        try:y=self.call(self.session,x,m)
        except Exception:
            if not self.accel:raise
            self.accel=False
            self.session=self.create(False)
            y=self.call(self.session,x,m)
        self.kind='MI-GAN · '+('GPU' if self.accel else 'CPU')
        return y
    def predict(self,x,m):
        b,c,w,h=cv2.boundingRect(m)
        if max(w,h)<=490:
            return self.tile(x,m)
        # Smooth overlap with real context, no stretching of disconnected strokes.
        acc=np.zeros(x.shape,'f');weight=np.zeros(m.shape,'f')
        for y in range(c,c+h,320):
            for z in range(b,b+w,320):
                i,j=max(0,y-96),max(0,z-96)
                mask=m[i:y+416,j:z+416]
                if not m[y:y+320,z:z+320].any() or mask.all():continue
                dst=self.tile(x[i:y+416,j:z+416],mask)
                def ramp(n,start):
                    a=np.arange(n)+start
                    return np.clip(np.minimum(a+64,384-a)/64,0,1).astype('f')
                mix=np.outer(ramp(len(mask),i-y),ramp(mask.shape[1],j-z))
                acc[i:y+416,j:z+416]+=mix[:,:,None]*dst
                weight[i:y+416,j:z+416]+=mix
        missing=(m>0)&(weight==0)
        out=self.tile(x,m).copy() if missing.any() else x.copy()
        ok=(m>0)&~missing
        out[ok]=np.clip(np.rint(acc[ok]/weight[ok,None]),0,255)
        return out
    def repair(self,x,m):
        m=np.uint8(m>0)*255
        if not m.any():return x.copy()
        self.info=''
        if m.all():
            self.info='full'
            return x.copy()
        # Wire values: 2 pure MI-GAN, 0 automatic, 1 inverse only.
        if self.mode in (0,1):
            l,t,w,h=cv2.boundingRect(m)
            region=np.s_[max(0,t-24):t+h+24,max(0,l-24):l+w+24]
            mask=m[region]
            est=None
            if max(w,h)<=1400 and mask.size<1050000:
                try:est=recover(x[region],mask)
                except (ValueError,ArithmeticError,cv2.error):pass
            if est is not None and np.any(est[0][mask>0]!=x[region][mask>0]):
                out=x.copy()
                out[region][mask>0]=est[0][mask>0]
                self.kind='α ≈ '+str(round(100*(1-est[1])))+'% · CPU'
                return out
            if self.mode==1:
                self.info='uncertain'
                return x.copy()
            self.info='fallback'
        y=self.predict(x,m)
        tight=protect_texture(x,m,y)
        if tight is not None:
            y=self.predict(x,tight)
            m=tight
        out=x.copy();out[m>0]=y[m>0]
        return out

def protect_texture(x,m,y):
    # A broad selection on a nearly single-colour texture can make the
    # network invent unrelated objects. Retry only the colour outliers.
    if cv2.countNonZero(m)<4096 or m.size>1500000:return None
    ring=(cv2.dilate(m,np.ones((21,21),np.uint8))>0)&(m==0)
    if ring.sum()<512:return None
    def chroma(a):
        return a[:,[0,2]].astype(np.int16)-a[:,1:2]
    c=chroma(x[ring])
    mid=np.median(c,axis=0).astype(np.int16)
    spread=np.percentile(np.max(np.abs(c-mid),axis=1),90)
    if spread>35:return None
    sel=m>0
    bad=np.abs(chroma(y[sel])-mid).max(axis=1)>max(60,spread*2)
    if bad.mean()<.025:return None
    odd=np.abs(chroma(x[sel])-mid).max(axis=1)>max(32,spread*1.6)
    # Preserve bright neutral rules continuing into the selection.
    if np.abs(mid).max()>45:
        white=(x.min(axis=2)>165)&(np.ptp(x,axis=2)<42)
        _,labels=cv2.connectedComponents(white.astype(np.uint8))
        through=np.unique(labels[ring&white])
        odd &= ~np.isin(labels[sel],through)
    if not .005<odd.mean()<.38:return None
    tight=np.zeros_like(m)
    tight[sel]=odd.astype(np.uint8)*255
    tight=cv2.dilate(tight,np.ones((5,5),np.uint8))&m
    if np.abs(mid).max()>45:
        tight[np.isin(labels,through)]=0
    if not tight.any() or cv2.countNonZero(tight)>.6*sel.sum():return None
    return tight



