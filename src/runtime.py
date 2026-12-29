"""训练与服务共用解码器，部署时仅需 ONNX Runtime。"""
from metrics import *
from rapidfuzz.distance import Levenshtein
import onnxruntime as ort,time,sys
cv2.setNumThreads(1)
chars=['blank']+(ROOT/'vendor/ppocr/utils/en_dict.txt').read_text(encoding='utf8').splitlines()+[' ']
def engine(path):
    o=ort.SessionOptions();o.intra_op_num_threads=3;o.inter_op_num_threads=1
    o.add_session_config_entry('session.intra_op.allow_spinning','0')
    return ort.InferenceSession(str(path),o,providers=['CPUExecutionProvider'])
def preprocess(im):
    h,w=im.shape[:2];nw=min(320,int(np.ceil(48*w/h)))
    out=np.zeros((3,48,320),np.float32)
    out[:,:,:nw]=cv2.resize(im,(nw,48)).astype('float32').transpose(2,0,1)/127.5-1
    return out
def rec(m,ims):
    out=[]
    for j in range(0,len(ims),16):
        z=m.run(None,{'image':np.stack([preprocess(a) for a in ims[j:j+16]])})[0]
        for row in z:
            seq=row.argmax(1);keep=(seq!=0)&(seq!=np.r_[-1,seq[:-1]])
            out.append((''.join(chars[i] for i in seq[keep]),float(row.max(1)[keep].mean()) if keep.any() else 0.))
    return out
class Pipeline:
    def __init__(self,v,light=False):
        self.v=v;self.det=engine(M/v/('int8.onnx' if light else 'det.onnx'));self.ocr=engine(M/v/'rec.onnx')
    def detect(self,im,cut=None):
        raw=self.det.run(None,{'images':tensor(im)})[0]
        return post(raw,*im.shape[:2][::-1],cut)
    def predict(self,im):
        boxes=self.detect(im,C['conf'])
        texts=rec(self.ocr,[crop(im,b[:4]) for b in boxes])
        return [dict(xyxy=b[:4],score=b[4],text=t,confidence=c) for b,(t,c) in zip(boxes,texts)]
def score_rec(m,ids,s):
    rows={}
    for i in ids:
        im=getim(i);bs=items(i,s);pred=rec(m,[crop(im,b['xyxy']) for b in bs])
        pairs=[(b['text'],p[0]) for b,p in zip(bs,pred)]
        rows[i]={'wrong':sum(t!=p for t,p in pairs),'edits':sum(Levenshtein.distance(t,p) for t,p in pairs),
                 'chars':sum(len(t) for t,p in pairs),'pairs':pairs}
    return rows
def stats(rows):
    return dict(exact=1-sum(x['wrong'] for x in rows.values())/sum(len(x['pairs']) for x in rows.values()),
                cer=sum(x['edits'] for x in rows.values())/sum(x['chars'] for x in rows.values()))
def validate(v):
    m=engine(M/v/'rec.onnx');p=read(D/'plan.json')
    if v in ('B0','F1','F2'):
        write(R/v/'rec_pool.json',score_rec(m,p['batches'][int(v[1])],'train'))
    rows=score_rec(m,p['val'],'val');write(R/v/'rec_val.json',rows);print(v,stats(rows))
if __name__=='__main__':
    for v in sys.argv[1:]:validate(v)

