"""实连 Label Studio 的回放核验。课程标注作为独立标注提交，不伪称人工操作。"""
from studio import *
from runtime import *
def demo():
    ids=read(D/'plan.json')['batches'][0][:12];pid=project('replay')
    pipe=Pipeline('B0');payload=[];rows=[]
    for i in ids:
        ref=gt(i);im=getim(i);h,w=im.shape[:2]
        tic=time.perf_counter();pred=pipe.predict(im);ms=1000*(time.perf_counter()-tic)
        links=match([b['xyxy']+[b['score']] for b in pred],[b['xyxy'] for b in ref['boxes']])
        tp=sum(k>=0 for k in links);n=len(ref['boxes'])
        exact=sum(k>=0 and b['text']==ref['boxes'][k]['text'] and bool(b['text']) for k,b in zip(links,pred))
        rows.append(dict(id=i,n=n,tp=tp,miss=n-tp,fp=len(pred)-tp,exact=exact,ms=ms))
        payload.append(dict(data=dict(image=f'{WEB}/sample/{i}',key=i,note='历史标注回放 · B0 预测'),predictions=[prediction(pred,w,h,'B0')]))
    memo=STATE/'batch_ids.json'
    if not memo.exists():write(memo,batch(pid,payload))
    taskids=read(memo)
    for i,tid,r in zip(ids,taskids,rows):
        p=gt(i);task=api('GET',f'/api/tasks/{tid}/');r['task']=tid
        assert task['data']['key']==i and task['predictions'][0]['model_version']=='B0'
        if not task['annotations']:
            api('POST',f'/api/tasks/{tid}/annotations/',json={'result':results(p['boxes'],p['width'],p['height'])})
    exported=export(pid,D/'studio')
    for x in exported:
        ref=gt(x['id'])['boxes'];assert len(ref)==len(x['boxes'])
        assert all(np.allclose(b['xyxy'],c['xyxy'],atol=.01) and b['text']==c['text'] for b,c in zip(ref,x['boxes']))
    # 补齐 YAML 指向的独立验证集。
    for i in read(D/'plan.json')['val']:
        p=gt(i,'val');src=D/'images'/f'{i}.jpg';out=D/'validation'
        for k in ['images','labels']:(out/k).mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,out/'images'/src.name)
        labels=['0 '+' '.join(map(str,yolo(b['xyxy'],p['width'],p['height']))) for b in p['boxes']]
        (out/'labels'/f'{i}.txt').write_text('\n'.join(labels))
    write(R/'studio.json',dict(project=pid,origin='historical labels replayed via API',rows=rows,
          miss=sum(a['miss'] for a in rows),n=sum(a['n'] for a in rows),fp=sum(a['fp'] for a in rows),
          exact=sum(a['exact'] for a in rows),median_model_ms=float(np.median([a['ms'] for a in rows]))))
    print(read(R/'studio.json'))
if __name__=='__main__':demo()

