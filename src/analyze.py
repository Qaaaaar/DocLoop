"""基于同一页的预测结果计算成对重采样区间和选样归因，不再训练或改变阈值。"""
from evaluate import *
import csv
def run():
    p=read(D/'plan.json');ids=p['test'];n=len(ids)
    rng=np.random.default_rng(seed)
    # 各次重采样为每页赋整数权重，两组共享抽样。相同检测分数保持原有次序。
    weights=rng.multinomial(n,np.ones(n)/n,size=2000)
    def boot(v):
        d=read(R/v/'test_detail.json');a=d['det'];b=d['rec']
        labels=np.array([a[i]['n'] for i in ids])
        counts=np.array([len(b[i]['pairs']) for i in ids]);bad=np.array([b[i]['wrong'] for i in ids])
        acc=1-(weights@bad)/(weights@counts)
        events=sorted([(s,k,j) for j,i in enumerate(ids) for s,k in a[i]['curve']],key=lambda t:-t[0])
        tp=np.array([e[1] for e in events]);pg=np.array([e[2] for e in events])
        maps=[]
        for w in weights:
            wt=w[pg];keep=wt>0;tot=np.cumsum(wt[keep]);hit=np.cumsum(wt[keep]*tp[keep])
            prec=np.maximum.accumulate((hit/tot)[::-1])[::-1]
            idx=np.searchsorted(hit/(labels@w),np.linspace(0,1,101))
            maps.append(np.r_[prec,0][idx].mean())
        return np.stack([maps,acc])
    dif=boot('F3')-boot('R3')
    res={'paired_95':np.percentile(dif,[2.5,97.5],axis=1).T.tolist()}
    rows=[]
    for v in versions():
        d=dataset(v);a=read(R/v/'test.json');t=read(R/v/'bench.json');j=int(v[1])
        prev=(v[0]+str(j-1)) if j>1 else 'B0';base=read(R/prev/'test.json')
        record=dict(model=v,dataset=d['version'],pages=len(d['pages']),boxes=d['boxes'],texts=d['ocr'],
                    map=a['map'],delta_map=a['map']-base['map'],exact=a['exact'],delta_exact=a['exact']-base['exact'],
                    cer=a['cer'],miss=a['miss'],fp=a['fp'],**a['errors'],p50_ms=t['p50'],p95_ms=t['p95'],size_mb=a['size_mb'])
        rows.append(record)
        if j:
            ranks=read(R/f'F{j}'/'ranking.json')
            vals=[ranks[i] for i in d['added']]
            res[v]={k:sum(x[k] for x in vals) for k in ('miss','fp','wrong','edits','chars')}
            res[v]['overlap']=len(set(dataset('F'+str(j))['added'])&set(dataset('R'+str(j))['added']))
    def condition(i):
        gray=cv2.cvtColor(getim(i),cv2.COLOR_BGR2GRAY)
        return [float(gray.mean()),gt(i)['origin_width']]
    for name,ls in [('cold',p['cold']),('pool',sum(p['batches'],[]))]:
        vals=np.array([condition(i) for i in ls]);res[name]=dict(bright=np.percentile(vals[:,0],[0,50,100]).tolist(),nw=len(set(vals[:,1])),width=[min(vals[:,1]),max(vals[:,1])])
    write(R/'analysis.json',res);write(R/'ledger.json',rows)
    with (R/'ledger.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.DictWriter(f,fieldnames=rows[0]);out.writeheader();out.writerows(rows)
    print(res)
if __name__=='__main__':run()

