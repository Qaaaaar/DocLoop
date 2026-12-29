"""模型登记与锁定集回放。先验收验证集并冻结部署决策，再打开测试标签。"""
from runtime import *
import collections,datetime
def paths(v):return [M/v/n for n in ('det.onnx','rec.onnx','ocr.pdparams','det.pt')]
def register(v):
    d=dataset(v);ds=read(R/v/'det_val.json');rs=read(R/v/'rec_val.json')
    assert set(ds)==set(rs)==set(read(D/'plan.json')['val'])
    met={**summary(ds),**stats(rs)};size=sum(f.stat().st_size for f in paths(v)[:2])/1e6
    g=C['gate'];ok=met['map']>=g['map'] and met['exact']>=g['exact'] and size<=g['max_mb']
    record=dict(model=v,dataset=d['version'],dataset_sha=sha(D/'versions'/f'D{v}.json'),code=code_id(),
            config_sha=sha(ROOT/'config/run.json'),init=read(M/'sources.json'),val=met,passed=ok,
            weights={p.name:sha(p) for p in paths(v)},size_mb=size,export=[sha(ROOT/'src/export_rec.py'),sha(ROOT/'src/runtime.py')])
    write(M/v/'model.json',record)
    print(v,met,ok,flush=True);return record
def freeze():
    rows=[register(v) for v in versions()]
    good=[r for r in rows if r['passed'] and r['model'].startswith('F')]
    choice=max(good,key=lambda r:r['val']['map']+r['val']['exact'])['model']
    write(R/'frozen.json',dict(default=choice,rule='max(val.map+val.exact) among passed F',models=rows,
          utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
def verify(v):
    record=read(M/v/'model.json');ds=dataset(v)
    assert record['code']==code_id() and record['config_sha']==sha(ROOT/'config/run.json')
    assert record['dataset_sha']==sha(D/'versions'/f'D{v}.json') and ds['manifest_hash']==digest(ds['samples'])
    assert ds['test_lock']==sha(D/'test.lock.json') and ds['plan']==sha(D/'plan.json')
    for p in paths(v):assert sha(p)==record['weights'][p.name]
    for r in ds['samples']:
        i=r['id'];assert sha(D/'images'/f'{i}.jpg')==r['image_sha'] and sha(D/'train'/f'{i}.json')==r['labels_sha']
    plan=read(D/'plan.json');assert not set(ds['pages'])&set(plan['val']+plan['test'])
    for i,h in read(D/'test.lock.json').items():assert [sha(D/'images'/f'{i}.jpg'),sha(D/'test'/f'{i}.json')]==h

def error_type(ref,pred):
    if ref==pred:return 'correct'
    if ''.join(c for c in ref if c.isdigit())!=''.join(c for c in pred if c.isdigit()):return 'digit'
    if ref.count('.')!=pred.count('.'):return 'decimal'
    return 'other'
def replay(v,output):
    verify(v);p=read(D/'plan.json');pipe=Pipeline(v);ids=p['test']
    det={};recrows=score_rec(pipe.ocr,ids,'test')
    for i in ids:
        boxes=pipe.detect(getim(i));det[i]=page_stats(i,boxes,'test');det[i]['boxes']=boxes
    err=collections.Counter(error_type(t,p) for a in recrows.values() for t,p in a['pairs'])
    row={'model':v,'dataset':'D'+v,**summary(det),**stats(recrows),'errors':dict(err),
         'size_mb':read(M/v/'model.json')['size_mb']}
    write(output/v/'test_detail.json',{'det':det,'rec':recrows});write(output/v/'test.json',row)
    print(json.dumps(row),flush=True)
def bench(v,output,light=False):
    # 整页耗时含两个模型及前后处理，图像解码与磁盘读写在计时外。
    p=read(D/'plan.json');pipe=Pipeline(v,light)
    ims=[getim(i) for i in p['val'][:12]]
    for a in ims[:2]:pipe.predict(a)
    full=[];dt=[];counts=[]
    for a in ims:
        t=time.perf_counter();boxes=pipe.detect(a,C['conf']);dt.append(1000*(time.perf_counter()-t))
        rec(pipe.ocr,[crop(a,b[:4]) for b in boxes]);full.append(1000*(time.perf_counter()-t));counts.append(len(boxes))
    row=dict(model=v,light=light,pages=p['val'][:12],count=counts,ms=full,det_ms=dt,
             p50=float(np.median(full)),p95=float(np.percentile(full,95)),det50=float(np.median(dt)))
    write(output/v/('bench_int8.json' if light else 'bench.json'),row);print(v,row['p50'],row['det50'],flush=True)
if __name__=='__main__':
    mode=sys.argv[1];args=sys.argv[2:]
    if mode=='freeze':freeze()
    elif mode=='register':register(args[0])
    else:
        for v in args or versions():
            if mode=='test':replay(v,R)
            elif mode=='bench':bench(v,R)
            elif mode=='replay':replay(v,ROOT/'replay')
            else:raise ValueError(mode)

