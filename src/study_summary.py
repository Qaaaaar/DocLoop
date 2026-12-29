"""检查两名匿名标注员是否完成全部相反条件，并生成实测汇总。"""
import sqlite3,sys
from studio import *
def summary(a,b):
    if a==b:raise ValueError('请使用两个不同编号')
    con=sqlite3.connect(f"file:{(STATE/'queue.db').as_posix()}?mode=ro",uri=True);con.row_factory=sqlite3.Row
    rows=list(con.execute('select * from times where person in (?,?)',(a,b)));con.close()
    ids=read(D/'plan.json')['batches'][0][:12]
    for i in ids:
        data=[r for r in rows if r['page']==i]
        if len(data)!=2 or {x['mode'] for x in data}!={'pre','manual'} or {x['person'] for x in data}!={a,b}:
            raise ValueError(f'页面 {i} 的两种标注条件尚未配对，不能估算人工时间')
    if any(sum(x['mode']=='pre' and x['person']==p for x in rows)!=6 for p in [a,b]):
        raise ValueError('两人均应完成六页预标注校正')
    result={}
    for mode in ['pre','manual']:
        sub=[r for r in rows if r['mode']==mode]
        result[mode]=dict(pages=len(sub),seconds_per_page=sum(r['seconds'] for r in sub)/len(sub),
                          missing_rate=sum(r['miss'] for r in sub)/sum(r['n'] for r in sub),extra_boxes=sum(r['fp'] for r in sub))
    write(STATE/'study_summary.json',result);return result
if __name__=='__main__':print(summary(*sys.argv[1:]))

