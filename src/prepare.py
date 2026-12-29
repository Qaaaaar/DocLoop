"""从课程实验3数据包构造固定基准。整页先划分，派生裁剪继承整页集合。"""
from core import *
import zipfile,sys
def prepare(path):
    z=zipfile.ZipFile(path);prefix='submission/data/'
    a=json.loads(z.read(prefix+'annotations_clean.json'))
    valid=set((ROOT/'vendor/ppocr/utils/en_dict.txt').read_text(encoding='utf8').splitlines()+[' '])
    rng=random.Random(seed);groups={30:[],45:[]}; rows={}; seen=set()
    for split,pages in a.items():
        for p in pages:
            assert p['sha256_pixels'] not in seen
            seen.add(p['sha256_pixels'])
            i=Path(p['image']).stem;rows[i]=p
            p['ocr']=[k for k,b in enumerate(p['boxes']) if 0<len(b['text'])<=40 and set(b['text'])<=valid]
            n=len(p['boxes'])
            if split=='train' and n in groups and len(p['ocr'])>=C['ocr_per_page']:
                groups[n].append(i)
    # 模拟单一来源的冷启动与混合来源的后续回流。各批次互斥。
    cold=rng.sample([i for i in groups[30] if rows[i]['width']==600],C['cold'])
    batches=[[] for _ in range(C['rounds'])]
    for n,ls in groups.items():
        ls=[i for i in ls if i not in cold];rng.shuffle(ls)
        for j,batch in enumerate(batches):
            k=C['pool_per_round'][str(n)];batch.extend(ls[j*k:j*k+k])
            assert len(ls[j*k:j*k+k])==k
    plan={'cold':cold,'batches':batches,'reserve':len(a['train'])-len(cold)-sum(map(len,batches))}
    for s in ('val','test'):plan[s]=[Path(p['image']).stem for p in a[s]]
    plan['train']=cold+sum(batches,[])
    assert len(set(plan['train']+plan['val']+plan['test']))==sum(len(plan[k]) for k in ('train','val','test'))
    for split in ('train','val','test'):
        for i in plan[split]:
            p=rows[i]
            im=cv2.imdecode(np.frombuffer(z.read(prefix+f'yolo/raw/images/{split}/{i}.jpg'),np.uint8),1)
            h,w=im.shape[:2];scale=min(1,1280/max(h,w))
            im=cv2.resize(im,(round(w*scale),round(h*scale)),interpolation=cv2.INTER_AREA)
            nh,nw=im.shape[:2];fp=D/'images'/f'{i}.jpg';imwrite(fp,im)
            for b in p['boxes']:
                b['xyxy']=[round(q*t,4) for q,t in zip(b['xyxy'],[nw/w,nh/h]*2)]
            if split=='train':p['ocr']=sorted(random.Random(seed+int(i)).sample(p['ocr'],C['ocr_per_page']))
            p.update(width=nw,height=nh,origin_width=w,origin_height=h,sha=sha(fp),source='course_lab3',split=split)
            write(D/split/f'{i}.json',p)
    write(D/'plan.json',plan)
    write(D/'test.lock.json',{i:[sha(D/'images'/f'{i}.jpg'),sha(D/'test'/f'{i}.json')] for i in plan['test']})
    print({k:(len(plan[k]),sum(len(gt(i,k)['boxes']) for i in plan[k]),sum(len(items(i,k)) for i in plan[k])) for k in ['train','val','test']})
if __name__=='__main__':prepare(sys.argv[1])

