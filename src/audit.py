"""离线验收。校验历史模型、锁定集、数据分区和同预算分层约束。"""
from evaluate import *
def audit():
    p=read(D/'plan.json');ids=p['train']+p['val']+p['test']
    assert len(set(ids))==len(ids)==253
    assert len({sha(D/'images'/f'{i}.jpg') for i in ids})==len(ids)
    for s in ['train','val','test']:
        for i in p[s]:
            page=gt(i,s)
            assert sha(D/'images'/f'{i}.jpg')==page['sha'] and page['split']==s
            assert all(0<=b['xyxy'][0]<b['xyxy'][2]<=page['width'] and 0<=b['xyxy'][1]<b['xyxy'][3]<=page['height'] for b in page['boxes'])
    for v in versions():
        verify(v);d=dataset(v);r=read(R/v/'test_detail.json');x=read(R/v/'test.json')
        assert set(r['rec'])==set(r['det'])==set(p['test'])
        for k,a in {**summary(r['det']),**stats(r['rec'])}.items():assert abs(a-x[k])<1e-9
        j=int(v[1]);assert (len(d['pages']),d['boxes'],d['ocr'])==(16*(j+1),480+570*j,384*(j+1))
        if j:assert set(d['added'])<=set(p['batches'][j-1])
        assert len(read(R/v/'det_loss.json'))==C['det_steps'] and len(read(R/v/'rec_loss.json'))==C['rec_steps']
        eq=read(R/v/'equivalence.json');assert eq['paddle']==eq['onnx'] and eq['max_abs']<.001
        print(v,'PASS',round(x['map']*100,2),round(x['exact']*100,2))
    assert sha(M/'F3'/'int8.onnx')==read(R/'F3'/'quant.json')['sha']
    print('PASS 253 pages, 7 independent runs, quantized model, split and training budget')
if __name__=='__main__':audit()

