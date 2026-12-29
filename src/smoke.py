"""本地端到端验收。只生成一条标有演示字样的异常任务，不提交人工计时。"""
from studio import *
def get(path):return requests.get(WEB+path,timeout=15).json()
def post(path,**payload):
    r=requests.post(WEB+path,json=payload,timeout=45)
    if r.status_code>=400:raise RuntimeError(str(r.status_code)+r.text[:250])
    return r.json()
def smoke():
    start=get('/api/status');v=start['model']
    new='B0' if v!='B0' else 'F1'
    sw=post('/api/deploy',model=new);assert sw['model']==new
    back=post('/api/rollback');assert back['model']==v
    i=start['examples'][1]
    result=post('/api/predict',sample=i);assert result['model']==v and result['boxes']
    bs=post('/predict',tasks=[{'data':{'key':i}}])['results'][0]
    assert bs['model_version']==v and bs['result']
    p=dict(id=result['id'],kind='转写错误',fix='演示回流，请核对首行')
    a=post('/api/feedback',**p);print(a)
    b=post('/api/feedback',**p);assert a['task']==b['task'] and b['duplicate'] and a['task']
    live=api('GET',f"/api/tasks/{a['task']}/")
    assert live['data']['key']==result['hash'] and live['predictions'][0]['model_version']==v
    assert requests.get(live['data']['image'],timeout=10).status_code==200
    assert post('/api/feedback',id=result['id'],kind='正确')['pending']==b['pending']
    detail=dict(start=v,switch=sw,rollback=back,snapshot=result,first=a,repeat=b,ls_task=live['id'],
                url=live['data']['image'],n_results=len(live['predictions'][0]['result']))
    write(R/'smoke.json',detail);print('OK',v,len(result['boxes']),b)
if __name__=='__main__':smoke()

