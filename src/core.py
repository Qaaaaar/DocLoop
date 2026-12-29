"""统一的数据契约、路径和摘要。训练入口只取 train 或 val 元数据。"""
from pathlib import Path
import hashlib, json, math, random
import cv2, numpy as np
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'data'; R=ROOT/'results'; M=ROOT/'models'
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def write(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(o):return hashlib.sha256(json.dumps(o,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
C=read(ROOT/'config/run.json'); seed=C['seed']
def imread(p):return cv2.imdecode(np.fromfile(str(p),np.uint8),1)
def imwrite(p,a):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    cv2.imencode(p.suffix,a)[1].tofile(str(p))
def getim(i):return imread(D/'images'/f'{i}.jpg')
def crop(a,b):
    x,y,r,s=b
    return a[max(0,int(y)):math.ceil(s),max(0,int(x)):math.ceil(r)]
def yolo(b,w,h):
    x,y,r,s=b
    return [(x+r)/2/w,(y+s)/2/h,(r-x)/w,(s-y)/h]
def gt(i,split='train'):return read(D/split/f'{i}.json')
def items(i,split='train'):
    page=gt(i,split)
    return [page['boxes'][k] for k in page['ocr']]
def versions():return ['B0','F1','R1','F2','R2','F3','R3']
def dataset(v):return read(D/'versions'/f'D{v}.json')
def code_id():
    names=['core','prepare','detect','recognize','select_data','metrics']
    return digest({k:sha(ROOT/'src'/f'{k}.py') for k in names})

