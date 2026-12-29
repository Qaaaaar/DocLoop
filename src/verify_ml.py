"""只读验收：让 Label Studio 调用后端的测试接口，不创建人工标注。"""
import time
import requests
from studio import WEB, STATE, read, api


def active():
    return requests.get(WEB+'/health',timeout=5).json()['model_version']


def check():
    for key in ['feedback','replay','prelabel']:
        pid = read(STATE/(key+'_project.json'))['id']
        p = api('GET',f'/api/projects/{pid}/')
        live = active()
        models = api('GET',f'/api/ml/?project={pid}')
        mode = 'b0' if key=='replay' else 'live'
        model = next(m for m in models if m['url']==WEB+'/ml/'+mode)
        version = 'B0' if mode=='b0' else live
        if mode=='live' and active()!=live:
            raise RuntimeError('检查期间发生模型切换')
        if not (model['state']=='CO' and model['model_version']==version and
                p['model_version']==model['title'] and p['show_collab_predictions'] and
                p['evaluate_predictions_automatically']):
            raise RuntimeError(key+' 未启用当前后端，请检查项目设置')
        print(key, 'Connected',version,'项目',pid,'任务',p['task_number'],'含已提交标注的任务',p['num_tasks_with_annotations'])
        if p['task_number']:
            response = api('POST',f"/api/ml/{model['id']}/predict/test?random=true",json={})
            if mode=='live' and active()!=live:
                raise RuntimeError('检查期间发生模型切换')
            pred = response['response'][0]
            boxes = {v['id'] for v in pred['result'] if v['type']=='rectanglelabels'}
            texts = {v['id'] for v in pred['result'] if v['type']=='textarea'}
            if response['status']!=200 or pred['model_version']!=version or not texts <= boxes:
                raise RuntimeError('平台回调结果与当前模型或区域绑定不一致')
            print('  平台回调测试通过，任务',response['task']['id'],'检测框',len(boxes),'转写',len(texts))


if __name__=='__main__':
    for i in range(3):
        try:
            check()
            break
        except RuntimeError as err:
            if i==2 or not str(err).startswith(('LS 5','检查期间发生模型切换')):
                raise
            time.sleep(1)
