"""候选批次只从训练母集取。F 使用历史真值模拟错误反馈，R 为同页数同框数的分层随机对照。"""
from core import *
import sys
def build(v,plan):
    t=int(v[1]);prev=('B0' if t==1 else v[0]+str(t-1)) if t else None
    old=dataset(prev)['pages'] if prev else []
    picked=[];log={}
    if not t:picked=plan['cold']
    else:
        pool=plan['batches'][t-1]
        if v[0]=='F':
            det=read(R/prev/'det_pool.json');rec=read(R/prev/'rec_pool.json')
            for i in pool:
                a,b=det[i],rec[i]
                # 漏检、字符编辑比例和误检率都按页归一化，避免大页总是优先。
                f=[a['miss']/a['n'],min(1,b['edits']/b['chars']),min(1,a['fp']/a['n'])]
                log[i]=dict(miss=a['miss'],fp=a['fp'],wrong=b['wrong'],edits=b['edits'],chars=b['chars'],
                            score=sum(x*y for x,y in zip(f,C['feedback_weights'])))
        for n,q in C['quota'].items():
            ls=[i for i in pool if len(gt(i)['boxes'])==int(n)]
            if v[0]=='R':random.Random(seed+t*100+int(n)).shuffle(ls)
            else:ls.sort(key=lambda i:-log[i]['score'])
            picked.extend(ls[:q])
    ids=old+picked;assert len(ids)==len(set(ids)) and set(ids)<=set(plan['train'])
    assert not set(ids)&set(plan['test']+plan['val'])
    rows=[dict(id=i,image_sha=gt(i)['sha'],labels_sha=sha(D/'train'/f'{i}.json'),source='course_lab3',
               boxes=len(gt(i)['boxes']),ocr=len(items(i))) for i in ids]
    out=dict(version='D'+v,parent=('D'+prev if prev else None),pages=ids,added=picked,
             source={'course':len(ids),'self':0,'public':0,'online':0},samples=rows,
             boxes=sum(x['boxes'] for x in rows),ocr=sum(x['ocr'] for x in rows),
             manifest_hash=digest(rows),test_lock=sha(D/'test.lock.json'),plan=sha(D/'plan.json'))
    assert out['boxes']==480+570*t and out['ocr']==384*(1+t)
    write(D/'versions'/f'D{v}.json',out)
    if log:write(R/v/'ranking.json',log)
    print(v,len(ids),out['boxes'],out['ocr'],picked)
if __name__=='__main__':
    for v in sys.argv[1:]:build(v,read(D/'plan.json'))

