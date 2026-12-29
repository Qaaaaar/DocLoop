"""用 YOLOv8n 原权重初始化单类网络，冻结特征层，按版本独立微调 Detect 头。"""
from core import *
import sys,os,time
os.environ['YOLO_OFFLINE']='true'
import torch
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel
from ultralytics.utils.loss import v8DetectionLoss
from ultralytics.cfg import get_cfg
from metrics import *
torch.set_num_threads(4);cv2.setNumThreads(1)
def init():
    torch.manual_seed(seed);np.random.seed(seed);random.seed(seed)
    src=YOLO(str(M/'yolov8n.pt')).model
    net=DetectionModel(src.yaml.copy(),ch=3,nc=1,verbose=False)
    net.load(src,verbose=False);net.args=get_cfg();net.names={0:'expression'}
    net.eval().requires_grad_(False);net.model[-1].requires_grad_(True)
    net.model[-1].dfl.requires_grad_(False)
    return net
@torch.no_grad()
def features(net,im):
    saved=[];x=torch.from_numpy(tensor(im))
    for layer in net.model[:-1]:
        if layer.f!=-1:x=saved[layer.f] if isinstance(layer.f,int) else [x if i==-1 else saved[i] for i in layer.f]
        x=layer(x);saved.append(x)
    return [saved[i] for i in net.model[-1].f]
def train(v,ids):
    net=init();head=net.model[-1];head.train()
    fs=[];boxes=[]
    for i in ids:
        p=gt(i);assert p['split']=='train'
        fs.append(features(net,getim(i)))
        boxes.append(torch.tensor([yolo(b['xyxy'],p['width'],p['height']) for b in p['boxes']]))
    criterion=v8DetectionLoss(net)
    opt=torch.optim.AdamW(head.parameters(),lr=C['det_lr'])
    rng=np.random.default_rng(seed);log=[]
    for step in range(C['det_steps']):
        b=rng.choice(len(ids),C['det_batch'],replace=False)
        x=[torch.cat([fs[j][k] for j in b]) for k in range(3)]
        idx=torch.cat([torch.full((len(boxes[j]),),i,dtype=torch.float32) for i,j in enumerate(b)])
        batch={'batch_idx':idx,'cls':torch.zeros_like(idx),'bboxes':torch.cat([boxes[j] for j in b])}
        opt.zero_grad();loss,detail=criterion(head(x),batch);loss.sum().backward()
        torch.nn.utils.clip_grad_norm_(head.parameters(),10);opt.step()
        log.append(detail.tolist())
        if step%20==0:print(v,step,log[-1],flush=True)
    (M/v).mkdir(exist_ok=True);net.eval()
    torch.save(net.state_dict(),M/v/'det.pt');write(R/v/'det_loss.json',log)
    return net

def load(v):
    net=init();net.load_state_dict(torch.load(M/v/'det.pt',map_location='cpu',weights_only=True));return net.eval()

@torch.no_grad()
def predict(net,ids,s):
    out={}
    for i in ids:
        im=getim(i);raw=net(torch.from_numpy(tensor(im)))[0].numpy()
        out[i]=page_stats(i,post(raw,*im.shape[:2][::-1]),s)
    print(s,summary(out));return out

def export(net,v):
    # 融合卷积与 BN，导出固定输入的纯检测图，NMS 保持在宿主端。
    net.eval().fuse(verbose=False);head=net.model[-1];head.export=True;head.format='onnx'
    x=torch.zeros(1,3,C['image'],C['image']);net(x)
    torch.onnx.export(net,x,str(M/v/'det.onnx'),opset_version=17,input_names=['images'],output_names=['output'],dynamo=False)

if __name__=='__main__':
    v=sys.argv[1];plan=read(D/'plan.json')
    if len(sys.argv)>2:net=load(v)
    else:
        net=train(v,plan['cold'] if v=='B0' else dataset(v)['pages'])
        val=predict(net,plan['val'],'val');write(R/v/'det_val.json',val)
        if v in ('B0','F1','F2'):write(R/v/'det_pool.json',predict(net,plan['batches'][int(v[1])],'train'))
    export(net,v)

