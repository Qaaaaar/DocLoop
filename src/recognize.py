"""Fine-tune the official PP-OCRv3 CTC branch with a frozen visual backbone.

PaddleOCR v2.7.3 source is retained under vendor/ (Apache-2.0). Only the
training-only SAR branch is omitted. All CTC branch parameters must load.
"""
from pathlib import Path
import os,sys,argparse,json,time,random,hashlib
os.environ['OMP_NUM_THREADS']='4';os.environ['MKL_NUM_THREADS']='4'
os.environ['FLAGS_cpu_num_threads']='4'
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'vendor'))
from core import *
import cv2,numpy as np,paddle
from paddle import nn
from rapidfuzz.distance import Levenshtein
from ppocr.modeling.backbones.rec_mv1_enhance import MobileNetV1Enhance
from ppocr.modeling.necks.rnn import SequenceEncoder
from ppocr.modeling.heads.rec_ctc_head import CTCHead

def charset():
    return ['blank']+(ROOT/'vendor/ppocr/utils/en_dict.txt').read_text(encoding='utf-8').splitlines()+[' ']

class Branch(nn.Layer):
    def __init__(self):
        super().__init__()
        self.ctc_encoder=SequenceEncoder(in_channels=512,encoder_type='svtr',dims=64,depth=2,hidden_dims=120,use_guide=True)
        self.ctc_head=CTCHead(in_channels=64,out_channels=len(charset()),fc_decay=.00001)
    def forward(self,x):return self.ctc_head(self.ctc_encoder(x))

class Recognizer(nn.Layer):
    def __init__(self):
        super().__init__()
        self.backbone=MobileNetV1Enhance(scale=.5,last_conv_stride=[1,2],last_pool_type='avg',last_pool_kernel_size=[2,2])
        self.head=Branch()
    def forward(self,x):return self.head(self.backbone(x))

def load_pretrained(model):
    path=ROOT/'models/en_PP-OCRv3_rec_train/best_accuracy.pdparams'
    state=paddle.load(str(path)); target=model.state_dict();missing=[k for k,v in target.items() if k not in state or list(state[k].shape)!=list(v.shape)]
    if missing:raise ValueError(f'Pretrained parameter mismatch: {missing}')
    model.set_state_dict({k:state[k] for k in target})
    return {'loaded_tensors':len(target),'ignored_training_only_sar_tensors':len(state)-len(target),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def resize(im):
    # Same BGR, aspect ratio padding and [-1,1] normalization as PaddleOCR.
    h,w=im.shape[:2];nw=min(320,int(np.ceil(48*w/h)))
    arr=cv2.resize(im,(nw,48)).astype('float32').transpose(2,0,1)/127.5-1
    out=np.zeros((3,48,320),dtype='float32');out[:,:,:nw]=arr
    return out

def decode(pred):
    chars=charset();out=[]
    for row in pred.argmax(axis=-1):
        last=-1;s=[]
        for idx in row:
            idx=int(idx)
            if idx!=0 and idx!=last:s.append(chars[idx])
            last=idx
        out.append(''.join(s))
    return out

def recmodel(v=None):
    paddle.set_device('cpu');paddle.seed(seed);np.random.seed(seed);random.seed(seed)
    m=Recognizer()
    if v:m.set_state_dict(paddle.load(str(M/v/'ocr.pdparams')))
    else:load_pretrained(m)
    m.eval()
    return m

@paddle.no_grad()
def infer(m,ims):
    if not ims:return []
    return decode(m(paddle.to_tensor(np.stack([resize(a) for a in ims]))).numpy())

def cache_features(m,ids,s):
    # 只在本分区内缓存冻结骨干特征，单页校验码绑定转写索引。
    folder=ROOT/'cache'/s;folder.mkdir(parents=True,exist_ok=True)
    def slot(i):return folder/(i+'-'+sha(D/s/f'{i}.json')[:10]+'.npy')
    missing=[i for i in ids if not slot(i).exists()]
    for j,i in enumerate(missing):
        im=getim(i)
        xs=np.stack([resize(crop(im,b['xyxy'])) for b in items(i,s)])
        with paddle.no_grad():np.save(slot(i),m.backbone(paddle.to_tensor(xs)).numpy().astype('float16'))
        if j%10==0:print('cache',s,j,len(missing),flush=True)
    return np.concatenate([np.load(slot(i)) for i in ids]),[b['text'] for i in ids for b in items(i,s)]

def train(v,ids):
    m=recmodel();x,y=cache_features(m,ids,'train')
    # 固定步数与随机种子，每次从相同权重开始，避免累计训练时长的影响。
    lookup={c:k for k,c in enumerate(charset())}
    lengths=np.array(list(map(len,y)),dtype='int64')
    labels=np.zeros((len(y),max(lengths)),dtype='int32')
    for j,t in enumerate(y):labels[j,:len(t)]=[lookup[c] for c in t]
    m.head.train()
    opt=paddle.optimizer.Adam(learning_rate=C['rec_lr'],parameters=m.head.parameters(),grad_clip=nn.ClipGradByGlobalNorm(5.))
    criterion=nn.CTCLoss(blank=0,reduction='mean');losses=[];rng=np.random.default_rng(seed)
    for step in range(C['rec_steps']):
        b=rng.choice(len(y),C['rec_batch'],replace=False)
        logits=m.head(paddle.to_tensor(x[b].astype('float32')))
        logp=nn.functional.log_softmax(logits,axis=-1).transpose([1,0,2])
        loss=criterion(logp,paddle.to_tensor(labels[b]),paddle.full([len(b)],logits.shape[1],dtype='int64'),paddle.to_tensor(lengths[b]))
        if not np.isfinite(float(loss)):raise ArithmeticError('CTC')
        loss.backward();opt.step();opt.clear_grad();losses.append(float(loss))
        if step%20==0:print(v,'rec',step,losses[-1],flush=True)
    (M/v).mkdir(exist_ok=True);paddle.save(m.state_dict(),str(M/v/'ocr.pdparams'))
    write(R/v/'rec_loss.json',losses)
    return m

if __name__=='__main__':
    v=sys.argv[1]
    train(v,dataset(v)['pages'])
