"""从外部标注平台导出已确认的在线反馈，构造独立增量版并复训。绝不接触测试标签。"""
from studio import *
from evaluate import *
import subprocess,argparse,re
def extend(parent,v):
    if not re.fullmatch('L[1-9][0-9]*',v):raise ValueError('使用新版本 L1、L2 等')
    if (D/'versions'/f'D{v}.json').exists():raise FileExistsError(v)
    base=dataset(parent);prev=read(M/parent/'model.json')
    pack=STATE/'exports'/v;rows=export(project('feedback'),pack)
    known={r['image_sha'] for r in base['samples']}
    # 与基准全量图片比对解码后像素，阻断同一张图转封装后回流。
    def pixel(a):return hashlib.sha256(a.tobytes()+str(a.shape).encode()).hexdigest()
    plan=read(D/'plan.json');blocked={pixel(getim(i)) for i in plan['test']+plan['val']+base['pages']}
    added=[];sample=[]
    for r in sorted(rows,key=lambda x:-x['annotation']):
        i=r['id']
        if not re.fullmatch('[0-9a-f]{64}',i) or i in blocked or i in added or r['sha'] in known:continue
        if not r['boxes'] or not r['ocr']:continue
        if (D/'train'/f'{i}.json').exists():raise ValueError('同键已归档，请从最新父版本继续')
        shutil.copyfile(pack/'images'/f'{i}.jpg',D/'images'/f'{i}.jpg')
        page=dict(**r,split='train',source='online')
        write(D/'train'/f'{i}.json',page)
        added.append(i);known.add(r['sha'])
        sample.append(dict(id=i,image_sha=r['sha'],labels_sha=sha(D/'train'/f'{i}.json'),source='online',
                           boxes=len(r['boxes']),ocr=len(r['ocr'])))
    if not added:raise ValueError('没有新增的可训练页面，请检查重复项、算式框及转写')
    rows=base['samples']+sample;src=dict(base['source']);src['online']+=len(added)
    d=dict(base,version='D'+v,parent='D'+parent,pages=base['pages']+added,added=added,source=src,samples=rows,
           manifest_hash=digest(rows),boxes=sum(r['boxes'] for r in rows),ocr=sum(r['ocr'] for r in rows))
    write(D/'versions'/f'D{v}.json',d);print('归档',v,len(added));return prev
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('parent');ap.add_argument('version');ap.add_argument('--torch',required=True)
    ap.add_argument('--resume',action='store_true');a=ap.parse_args();v=a.version
    if not re.fullmatch('L[1-9][0-9]*',v) or (M/v/'model.json').exists():raise ValueError('版本已登记或名称无效')
    if not a.resume:extend(a.parent,v)
    assert dataset(v)['parent']=='D'+a.parent
    for file in ('detect','recognize','export_rec','runtime'):
        exe=a.torch if file=='detect' else sys.executable
        subprocess.run([exe,str(ROOT/'src'/f'{file}.py'),v],check=True)
    r=register(v);prev=read(M/a.parent/'model.json')
    # 对真实增量还要求验证集两项均不下降超过一个百分点，手动确认后发布。
    r['passed']=r['passed'] and all(r['val'][k]>=prev['val'][k]-.01 for k in ('map','exact'))
    write(M/v/'model.json',r);print('可切换' if r['passed'] else '未过门槛，保留旧版')


