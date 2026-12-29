"""唯一标注服务边界。仅使用公开 HTTP API，不读写 Label Studio 内部文件。"""
import os,requests,shutil
from core import *
STATE=Path(os.getenv('DOCLOOP_STATE',ROOT/'local')).resolve()
STATE.mkdir(exist_ok=True,parents=True)
API=os.getenv('LS_URL','http://127.0.0.1:18081').rstrip('/')
WEB=os.getenv('WEB_URL','http://127.0.0.1:18080').rstrip('/')
XML="""<View><Image name="sheet" value="$image"/>
<RectangleLabels name="expr" toName="sheet" canRotate="false"><Label value="算式" background="#00a58f"/></RectangleLabels>
<TextArea name="transcript" toName="sheet" perRegion="true" editable="true" required="false"/>
<Header value="$note"/></View>"""
def api(method,path,**kw):
    token=os.getenv('LS_TOKEN') or read(STATE/'login.json')['token']
    r=requests.request(method,API+path,headers={'Authorization':'Token '+token},timeout=60,**kw)
    if not r.ok:raise RuntimeError(f'LS {r.status_code}: {r.text[:260]}')
    return r.json() if r.content else None
def project(key):
    path=STATE/f'{key}_project.json'
    if not path.exists():
        p=api('POST','/api/projects/',json={'title':'DocLoop · '+key,'label_config':XML})
        write(path,{'id':p['id']})
    return read(path)['id']
def batch(pid,tasks):
    rep=api('POST',f'/api/projects/{pid}/import?return_task_ids=true',json=tasks)
    if len(rep.get('task_ids',[]))!=len(tasks):raise RuntimeError(str(rep)[:300])
    return rep['task_ids']
def results(boxes,w,h):
    rows=[]
    for j,b in enumerate(boxes):
        x,y,r,s=b['xyxy'];base=dict(id=f'b{j:04d}',to_name='sheet',original_width=w,original_height=h,image_rotation=0)
        rect=dict(x=100*x/w,y=100*y/h,width=100*(r-x)/w,height=100*(s-y)/h,rotation=0)
        rows.append(dict(**base,from_name='expr',type='rectanglelabels',value=dict(**rect,rectanglelabels=['算式'])))
        if b.get('text'):rows.append(dict(**base,from_name='transcript',type='textarea',value=dict(**rect,text=[b['text']])))
    return rows
def prediction(boxes,w,h,v):
    return dict(model_version=v,score=sum(b['score'] for b in boxes)/max(1,len(boxes)),result=results(boxes,w,h))
def parse(result,w,h):
    labels={x['id']:x['value']['text'][0] for x in result if x['type']=='textarea' and x['value'].get('text')}
    out=[]
    for x in result:
        if x['type']!='rectanglelabels':continue
        a=x['value']
        if a.get('rotation',0)!=0:raise ValueError('仅接受水平框')
        x1,y1=a['x']*w/100,a['y']*h/100
        box=[round(float(n),4) for n in [max(x1,0),max(y1,0),min(x1+w*a['width']/100,w),min(y1+h*a['height']/100,h)]]
        if box[2]<=box[0] or box[3]<=box[1]:raise ValueError('框越界')
        out.append(dict(xyxy=box,text=labels.get(x['id'],'')))
    return out
def export(pid,dest):
    # 只接受人工或明确回放的 annotation。predictions 不进入训练集。
    data=api('GET',f'/api/projects/{pid}/export?exportType=JSON')
    rows=[];lines=[];valid=set((ROOT/'vendor/ppocr/utils/en_dict.txt').read_text(encoding='utf8').splitlines()+[' '])
    for task in data:
        done=[a for a in task['annotations'] if not a.get('was_cancelled')]
        if not done:continue
        a=max(done,key=lambda x:x['id']);i=task['data']['key']
        if not i.isalnum():raise ValueError(i)
        if i in read(D/'plan.json')['test']+read(D/'plan.json')['val']:raise ValueError('隔离集')
        src=D/'images'/f'{i}.jpg' if i.isdigit() and i in read(D/'plan.json')['train'] else STATE/'images'/f'{i}.jpg'
        im=imread(src);h,w=im.shape[:2];bs=parse(a['result'],w,h)
        (dest/'labels').mkdir(exist_ok=True,parents=True);(dest/'images').mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,dest/'images'/src.name)
        labs=[];indices=[]
        for j,b in enumerate(bs):
            labs.append('0 '+' '.join(f'{n:.8f}' for n in yolo(b['xyxy'],w,h)))
            t=b['text']
            if 0<len(t)<=40 and set(t)<=valid and not any(c in t for c in '\t\r\n'):
                rel=f'crops/{i}_{j}.png';imwrite(dest/rel,crop(im,b['xyxy']));lines.append(rel+'\t'+t);indices.append(j)
        (dest/'labels'/f'{i}.txt').write_text('\n'.join(labs),encoding='utf8')
        rows.append(dict(id=i,task=task['id'],annotation=a['id'],sha=sha(src),width=w,height=h,boxes=bs,ocr=indices))
    if not rows:raise ValueError('没有已提交的标注')
    (dest/'rec.txt').write_text('\n'.join(lines),encoding='utf8')
    (dest/'data.yaml').write_text('train: images\nval: ../validation/images\nnames: [expression]\n',encoding='utf8')
    write(dest/'manifest.json',dict(project=pid,pages=len(rows),boxes=sum(len(r['boxes']) for r in rows),texts=len(lines),rows=rows))
    return rows

