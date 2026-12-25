import cv2,numpy as np

def estimate(im,m):
    # Match opposite sides of short edges. A single translucent layer maps
    # background B to t*B+b, where b=(1-t)*ink. Vote over candidate t.
    y,x=np.nonzero(m)
    ok=(y>=5)&(x>=5)&(x<im.shape[1]-5)&(y<im.shape[0]-5)
    y,x=y[ok],x[ok]
    step=max(1,len(y)//38000)
    y,x=y[::step],x[::step]
    if len(y)<50:return
    Y=[];X=[];A=[];B=[]
    for dy,dx in ((3,0),(-3,0),(0,3),(0,-3)):
        a=im[y,x];b=im[y+dy,x+dx]
        good=(np.max(abs(a-b),1)>25)&(np.max(abs(b-im[y+dy+dy//3,x+dx+dx//3]),1)<34)
        Y.append(y[good]);X.append(x[good]);A.append(a[good]);B.append(b[good])
    y,x,a,b=map(np.concatenate,(Y,X,A,B))
    if len(y)<40:return
    best=0;fit=None
    for t in np.arange(.25,.8,.05):
        v=a-b*t
        good=(v.min(1)>-6)&(v.max(1)<255*(1-t)+6)
        if good.sum()<35:continue
        u=v[good]
        for shift in (0,3,6):
            q=np.floor((u+shift+10)/10).astype(np.int32)
            ids=q[:,0]*1024+q[:,1]*32+q[:,2]
            top=np.bincount(ids).argmax()
            select=ids==top
            d=np.median(u[select],0)
            hit=np.max(abs(v-d),1)<8
            if hit.sum()<35:continue
            spread=np.std(b[hit],0).mean()
            score=(1.8 if np.ptp(d)<7 else 1)*hit.sum()*min(1,spread/35)*np.sqrt(1-t)*min(1,np.median(abs(a[hit]-b[hit]).max(1))/65)
            if score>best:best=score;fit=(t,d)
    if fit is None or best<50:return
    t,d=fit
    for eps in (10,7,5):
        hit=np.max(abs(a-b*t-d),1)<eps
        if hit.sum()<30:return
        aa=a[hit];bb=b[hit];delta=bb-bb.mean(0)
        if bb.std(0).mean()<10:return
        t=float((delta*(aa-aa.mean(0))).sum()/np.square(delta).sum())
        if not .18<t<.84:return
        d=np.median(aa-bb*t,0).clip(0,255*(1-t))
    return t,d,y[hit],x[hit]

def recover(x,m):
    im=x.astype('f')
    dist=cv2.distanceTransform(m,cv2.DIST_L2,3)
    r=dist.max()
    params=None
    if r>40:
        params=estimate(im,(dist>r*.51).astype('uint8'))
    if params is None:params=estimate(im,m)
    if params is None:return
    t,d,ys,xs=params
    if len(ys)<max(85,min(12000,np.count_nonzero(m))*.014):return
    ink=d/(1-t)
    # Reject fits dominated by unrelated texture or an inverse estimate
    # whose "watermark" colour is simply the surrounding background.
    ring=(cv2.dilate(m,np.ones((23,23),'uint8'))>0)&(m==0)
    bg=im[ring]
    if ring.sum()>250:
        if np.mean(np.max(abs(bg-ink),axis=1)<25)>.28:return
    if t<.29 and im[ys,xs].std(0).mean()<11:return
    # Proposal from nearest unmarked neighbourhood in multiple directions.
    inv=(im-d)/t
    possible=(inv.min(2)>-16)&(inv.max(2)<271)&(m>0)
    seed=np.zeros(m.shape,'uint8');seed[ys,xs]=1
    score=np.zeros(m.shape,'f');other=score.copy()
    for axis in (0,1):
        for r in (-6,-3,3,6):
            near=np.roll(im,r,axis=axis)
            dif=np.max(abs(near-im),2)
            err=np.max(abs(near*t+d-im),2)
            score+=((dif>12)&(err<np.minimum(20,dif*.42))).astype('f')
            other+=((dif>12)&(np.max(abs(im*t+d-near),2)<np.minimum(20,dif*.42))).astype('f')
    valid=(score>other)&possible
    active=valid & ((score>=2)|(seed>0))
    # Grow high-confidence interiors only through continuous tones.
    for _ in range(2):
        adj=np.zeros_like(active)
        for axis in (0,1):
            for sign in (-1,1):
                adj|=np.roll(active,sign,axis)&(np.max(abs(im-np.roll(im,sign,axis)),2)<12)
        active|=adj&possible&(other==0)&(score>0)
    if active.sum()<max(30,np.count_nonzero(m)*.025):return
    fixed=im.copy()
    fixed[active]=inv[active].clip(0,255)
    # Estimate fractional opacity on antialiased edges by projecting onto the ink ray.
    border=(cv2.dilate(active.astype('uint8'),np.ones((5,5),'uint8'))>0)&~active&(m>0)
    border[:1]=False; border[-1:]=False; border[:,:1]=False; border[:,-1:]=False
    y,z=np.nonzero(border)
    best=np.full(len(y),1e6,'f');pixel=im[y,z];delta=np.zeros_like(pixel)
    for dy,dx in ((0,1),(0,-1),(1,0),(-1,0),(1,1),(-1,1),(1,-1),(-1,-1)):
        a=fixed[(y+dy)%len(m),(z+dx)%m.shape[1]]
        b=fixed[(y-dy)%len(m),(z-dx)%m.shape[1]]
        base=(a+b)/2
        vec=ink-base
        opacity=(((pixel-base)*vec).sum(1)/(np.square(vec).sum(1)+.1)).clip(0,1-t)
        diff=(pixel-base)-opacity[:,None]*vec
        err=np.linalg.norm(diff,axis=1)+np.linalg.norm(a-b,axis=1)*.24
        improve=(err<best)&(err<18)&(np.linalg.norm(pixel-base,axis=1)>err*1.4)
        best[improve]=err[improve]
        delta[improve]=((pixel-ink)*(opacity/(1-opacity))[:,None])[improve]
    fixed[y,z]+=delta
    # Remove residual fringe by projecting marginal pixels along the estimated
    # transparent overlay, never borrowing the neighbour's intensity directly.
    zone=(cv2.dilate(active.astype('uint8'),np.ones((7,7),'uint8'))>0)&(m>0)&~active
    for size in ((5,3) if np.ptp(ink)>25 else ()):
        anchor=cv2.medianBlur(fixed.clip(0,255).astype('uint8'),size).astype('f')
        vec=ink-anchor
        opacity=(((im-anchor)*vec).sum(2)/((vec*vec).sum(2)+.1)).clip(0,1-t)
        residual=np.max(abs(im-anchor-opacity[:,:,None]*vec),2)
        improvement=np.max(abs(im-anchor),2)-residual
        use=zone&(improvement>7)&(residual<np.minimum(22,improvement*.6))&(np.max(abs(fixed-anchor),2)>residual+6)
        fixed[use]=((im[use]-ink*opacity[use,None])/(1-opacity[use,None])).clip(0,255)
    # On locally smooth regions correct over-estimation of opacity too.
    # A median reference constrains only the component aligned with the ink.
    for size in (7,5,3):
        local=cv2.medianBlur(fixed.clip(0,255).astype('uint8'),size).astype('f')
        vec=ink-local
        amt=(((im-local)*vec).sum(2)/((vec*vec).sum(2)+.1)).clip(0,min(.87,1-t+.05))
        proposal=(im-ink*amt[:,:,None])/(1-amt[:,:,None])
        err=np.max(abs(proposal-local),2)
        prior=np.max(abs(fixed-local),2)
        reliable=(err<12)&(prior>err+2)&(amt>.025)
        fixed[reliable&(active|zone)]=proposal[reliable&(active|zone)]
    # A neutral paper/ink page supplies an extra constraint: channel
    # differences on grey glyphs come from the tint, not the brightness.
    if np.ptp(ink)>38 and len(bg)>0 and (bg.min(1)>240).mean()>.65:
        neutral=ink-ink.mean()
        strength=((im-im.mean(2,keepdims=True))*neutral).sum(2)/(neutral@neutral)
        k=strength.clip(0,min(1-t+.04,.88))
        clean=(im-k[:,:,None]*ink)/(1-k[:,:,None])
        gray=clean.mean(2)
        sel=(m>0)&(strength>.015)&(strength<1-t+.12)&(np.ptp(clean,axis=2)<13)
        gray[gray>246]=255
        fixed[sel]=gray[sel,None]
    # Refuse broad inversions that increase severe discontinuities.
    def jumps(a):
        return sum(np.minimum(50,abs(np.diff(a,axis=i))).sum() for i in (0,1))
    if jumps(fixed)>jumps(im)*1.08:return
    return np.uint8(np.clip(np.rint(fixed),0,255)),t,ink,active.sum(),len(ys)
