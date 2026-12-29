"""附加评估。每个有效真值只允许与一个真实预测框配对，漏检记为转写失败。"""
from evaluate import *
def e2e(v):
    verify(v);m=engine(M/v/'rec.onnx')
    det=read(R/v/'test_detail.json')['det'];result={}
    for i,d in det.items():
        page=gt(i,'test');a=getim(i);b=[r for r in d['boxes'] if r[4]>=C['conf']]
        link=match(b,[x['xyxy'] for x in page['boxes']]);hits=[(j,k) for j,k in enumerate(link) if k in page['ocr']]
        texts=rec(m,[crop(a,b[j][:4]) for j,k in hits])
        pairs=[(page['boxes'][k]['text'],text[0]) for (j,k),text in zip(hits,texts)]
        result[i]=dict(n=len(page['ocr']),hit=len(hits),correct=sum(t==p for t,p in pairs),pairs=pairs)
    row={k:sum(r[k] for r in result.values()) for k in ('n','hit','correct')};row['exact']=row['correct']/row['n']
    print(v,row,flush=True);write(R/v/'e2e.json',dict(summary=row,rows=result))
if __name__=='__main__':
    for v in sys.argv[1:] or ['B0','F3','R3']:e2e(v)

