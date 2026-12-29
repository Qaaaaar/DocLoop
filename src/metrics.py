"""单类 AP50 采用 101 点插值，置信度降序与同页真值一对一匹配。"""
from core import *
def tensor(a):
    z=cv2.resize(a,(C['image'],C['image']))
    return np.ascontiguousarray(z[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/255

def post(raw,w,h,cut=None):
    cut=C['ap_min_conf'] if cut is None else cut
    z=raw[0].T; z=z[z[:,4]>=cut]
    if not len(z):return []
    rects=z[:,:4].copy();rects[:,:2]-=rects[:,2:]/2
    keep=cv2.dnn.NMSBoxes(rects.tolist(),z[:,4].tolist(),float(cut),C['nms'])
    out=[]
    for k in np.array(keep).reshape(-1)[:100]:
        x,y,a,b=rects[k];p=np.clip(np.array([x,y,x+a,y+b])/C['image'],0,1)*[w,h,w,h]
        if min(p[2]-p[0],p[3]-p[1])>=2:out.append([*p.tolist(),float(z[k,4])])
    return out
def match(dets,truth):
    t=np.array(truth);free=np.ones(len(t),bool);pairs=[]
    for d in dets:
        overlap=np.maximum(0,np.minimum(t[:,2:],d[2:4])-np.maximum(t[:,:2],d[:2])).prod(1)
        iou=overlap/((t[:,2:]-t[:,:2]).prod(1)+(d[2]-d[0])*(d[3]-d[1])-overlap)
        k=np.argmax(iou*free)
        if iou[k]*free[k]>=.5:free[k]=False;pairs.append(int(k))
        else:pairs.append(-1)
    return pairs
def page_stats(i,det,s):
    t=[b['xyxy'] for b in gt(i,s)['boxes']];ind=match(det,t)
    statuses=[[d[-1],int(k>=0)] for d,k in zip(det,ind)]
    tp=sum(ok for sc,ok in statuses if sc>=C['conf'])
    return {'n':len(t),'miss':len(t)-tp,'fp':sum(sc>=C['conf'] for sc,_ in statuses)-tp,'tp':tp,'curve':statuses}
def summary(rows):
    n=sum(t['n'] for t in rows.values());tp=sum(t['tp'] for t in rows.values());fp=sum(t['fp'] for t in rows.values())
    curve=sorted([p for t in rows.values() for p in t['curve']],key=lambda p:-p[0])
    cum=np.cumsum([x[1] for x in curve]);rec=cum/n;prec=cum/np.arange(1,len(cum)+1)
    ap=np.mean([prec[rec>=t].max(initial=0) for t in np.linspace(0,1,101)])
    return dict(map=float(ap),miss=n-tp,fp=fp,tp=tp,precision=tp/max(1,tp+fp),recall=tp/n)

