"""通过 Label Studio 公共 API 登记和验证 DocLoop 预测服务。"""
import hashlib
import io
import re
import threading
import time
from functools import lru_cache
import sys

import numpy as np
import requests
from PIL import Image, ImageOps
from flask import jsonify, request

from studio import API, WEB, STATE, M, D, api, project, read, getim, imread, prediction, sha
from runtime import Pipeline

# 历史对照项目始终使用 B0，复核和新任务使用当前部署版本。
MODES = {'feedback': 'live', 'replay': 'b0', 'prelabel': 'live'}
CONFIG_LOCK = threading.RLock()


def connect(key):
    """可重复执行。只配置本工程的项目，避免改动用户的其他连接。"""
    with CONFIG_LOCK:
        mode = MODES[key]
        pid = project(key)
        url = WEB + '/ml/' + mode
        title = 'DocLoop · YOLO + PaddleOCR ' + ('(B0)' if mode == 'b0' else '(Live)')
        p = api('GET', f'/api/projects/{pid}/')
        if p['title'] != 'DocLoop · ' + key:
            raise ValueError('项目名称与本地清单不符')
        models = api('GET', f'/api/ml/?project={pid}')
        backend = next((m for m in models if m['url'].rstrip('/') == url), None)
        if models and (not backend or len(models) > 1):
            raise ValueError('该项目有其他后端，保留现有连接')
        config = dict(project=pid, title=title, url=url, auth_method='NONE',
                      auto_update=True, is_interactive=False,
                      description='整页算式检测与转写 · '+('锁定基线 B0' if mode=='b0' else '跟随 DocLoop 当前部署版本'))
        if backend is None:
            backend = api('POST','/api/ml/',json=config)
        elif any(backend.get(k) != v for k,v in config.items()):
            backend = api('PATCH',f"/api/ml/{backend['id']}",json=config)
        if backend['state'] != 'CO':
            raise RuntimeError('后端未连接，检查 DocLoop 本机服务')
        # 预标注来源用后端名称，单条 prediction.model_version 才是真实权重版本。
        settings = dict(model_version=title,show_collab_predictions=True,
                        evaluate_predictions_automatically=True)
        if any(p.get(k)!=v for k,v in settings.items()):
            api('PATCH',f'/api/projects/{pid}/',json=settings)
        return dict(project=pid,backend=backend['id'],model=backend['model_version'],
                    connected=True,link=f'{API}/projects/{pid}/data')


@lru_cache(maxsize=1)
def baseline():
    row=read(M/'B0'/'model.json')
    if not row['passed'] or any(sha(M/'B0'/k)!=row['weights'][k] for k in ('rec.onnx','det.onnx')):
        raise ValueError('B0 版本校验失败')
    return Pipeline('B0')


def uploaded(path):
    # 仅向固定的本机标注服务读取其公开上传路径。拒绝外部地址和重定向。
    if not re.fullmatch(r'/data/upload/[0-9]+/[\w.%-]+',path) or '%' in path or '..' in path:
        raise ValueError('只接受本机 Label Studio 图片')
    token=read(STATE/'login.json')['token']
    with requests.get(API+path,headers={'Authorization':'Token '+token},timeout=12,
                      allow_redirects=False,stream=True) as resp:
        if resp.status_code!=200:
            raise ValueError('无法读取平台图片')
        raw=resp.raw.read(14*1024*1024+1,decode_content=True)
    if len(raw)>14*1024*1024:
        raise ValueError('图片超过 14 MB')
    with Image.open(io.BytesIO(raw)) as pic:
        if pic.width*pic.height>25000000:
            raise ValueError('图片像素过多')
        return np.asarray(ImageOps.exif_transpose(pic).convert('RGB'))[:,:,::-1].copy()


def pixel_key(im):
    return hashlib.sha256(im.tobytes()+str(im.shape).encode()).hexdigest()


@lru_cache(maxsize=1)
def reserved():
    plan=read(D/'plan.json')
    return {pixel_key(getim(i)) for i in plan['val']+plan['test']}


def resolve(data, allowed):
    key=str(data.get('key',''))
    image=data.get('image','')
    if not isinstance(image,str):
        raise ValueError('图片地址无效')
    path=image.removeprefix(WEB) if image.startswith(WEB+'/') else image
    if path.startswith(API+'/data/upload/'):
        path=path[len(API):]
    if path.startswith('/data/upload/'):
        im=uploaded(path)
        if pixel_key(im) in reserved():
            raise ValueError('评估图像不可用于预标注')
        return im
    if not key and path.startswith(('/sample/','/asset/')):
        key=path.split('/')[-1]
    if key in allowed and (not path or path=='/sample/'+key):
        return getim(key)
    if re.fullmatch('[0-9a-f]{64}',key) and (not path or path=='/asset/'+key):
        f=STATE/'images'/(key+'.jpg')
        if f.is_file() and key not in reserved():
            return imread(f)
    raise ValueError('图片不在允许的作业库或本机上传记录中')


def install(app,get_live,allowed,snap):
    # 不在回调内争用反馈写锁，防止平台同步时反向请求造成互锁。
    def model(mode):
        return baseline() if mode=='b0' else get_live()

    @app.get('/ml/<any(live,b0):mode>/health')
    def health_ml(mode):
        return {'status':'UP','model_version':'B0' if mode=='b0' else get_live().v}

    @app.post('/ml/<any(live,b0):mode>/setup')
    def setup_ml(mode):
        return {'model_version':model(mode).v}

    @app.get('/ml/<any(live,b0):mode>/versions')
    def versions_ml(mode):
        return {'versions':[model(mode).v]}

    @app.post('/ml/<any(live,b0):mode>/webhook')
    def webhook_ml(mode):
        # 仅接收平台事件，训练和部署仍需独立的审核步骤。
        return {'status':'ok'}

    @app.post('/predict')
    @app.post('/ml/<any(live,b0):mode>/predict')
    def predict_ml(mode='live'):
        tasks=request.get_json().get('tasks')
        if not isinstance(tasks,list) or not tasks:
            return {'error':'需要任务列表'},400
        obj=model(mode)
        output=[]
        try:
            for t in tasks:
                im=resolve(t['data'],allowed)
                boxes=obj.predict(im)
                output.append(prediction(boxes,im.shape[1],im.shape[0],obj.v))
        except (ValueError,KeyError,TypeError,OSError,requests.RequestException) as exc:
            return {'error':str(exc) if type(exc)==ValueError else '无法读取本地图片'},400
        print('Label Studio predict',mode,obj.v,len(output),'tasks',flush=True)
        return jsonify(results=output)

    @app.post('/api/prelabel')
    def send_to_studio():
        body=request.get_json()
        obj=get_live()
        if 'sample' in body:
            sample=body['sample']
            if not isinstance(sample,str) or sample not in allowed:
                return {'error':'请选择作业库中的图片。'},400
            s={'sample':sample,'hash':pixel_key(getim(sample)),'model':body.get('model')}
        else:
            s=snap(body.get('id',''))
        if s['model']!=obj.v:
            return {'error':'模型已切换，请重新识别当前图片。'},409
        key=str(s.get('sample') or s['hash'])
        if key not in allowed and s['hash'] in reserved():
            return {'error':'评估图像不可用于预标注'},400
        src=WEB+('/sample/' if key in allowed else '/asset/')+key
        # 只提交原图。由平台请求 /predict 并把结果保存为预测，不写人工标注。
        uid=s['hash']+'-'+obj.v
        with CONFIG_LOCK:
            try:
                info=connect('prelabel')
                pid=info['project']
                # 单页走 tasks 创建接口，避开本机大批导入时的 SQLite 连接错误。
                # 若平台返回异常，先按同图同版本标识复查，防止请求已落库后重复创建。
                data=dict(image=src,key=key,docloop_id=uid,note='自动预标注 · '+obj.v+' · 请逐框复核')
                for attempt in range(3):
                    try:
                        tasks=api('GET',f'/api/projects/{pid}/export?exportType=JSON&download_all_tasks=true')
                        tid=next((t['id'] for t in tasks if t['data'].get('docloop_id')==uid),None)
                        reused=bool(tid)
                        if not tid:
                            tid=api('POST','/api/tasks/',json={'project':pid,'data':data})['id']
                        task=api('GET',f'/api/tasks/{tid}/')
                        if task.get('predictions') or attempt==2:
                            break
                    except (requests.RequestException,RuntimeError) as err:
                        if attempt==2 or (isinstance(err,RuntimeError) and not str(err).startswith('LS 5')):
                            raise
                    time.sleep(.5*(attempt+1))
                pred=next((p for p in task['predictions'] if p['model_version']==obj.v),None)
                if not pred:
                    return {'error':f'平台任务 #{tid} 已保留，未读到当前版本的预测，请重试。'},502
                return dict(**info,task=tid,reused=reused,
                            boxes=sum(r['type']=='rectanglelabels' for r in pred['result']),
                            texts=sum(r['type']=='textarea' for r in pred['result']))
            except (ValueError,OSError,RuntimeError,requests.RequestException) as exc:
                print('预标注未完成',type(exc).__name__,flush=True)
                return {'error':'标注平台暂不可用或未完成预测，请稍后重试。'},503


if __name__=='__main__':
    if '--startup' in sys.argv:
        # 首次启动标注平台时，等其就绪后再登记。避免阻塞识别网页。
        for attempt in range(60):
            try:
                if requests.get(API+'/health',timeout=2).ok:
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        else:
            raise SystemExit('标注服务尚未就绪，可在启动后重新运行 src/ml_connect.py')
    failed=[]
    for key in MODES:
        for attempt in range(2):
            try:
                print(key,connect(key))
                break
            except (ValueError,OSError,RuntimeError,requests.RequestException) as exc:
                if attempt:
                    failed.append(key)
                    print(key,'未连接',type(exc).__name__)
                else:
                    time.sleep(1)
    if failed:
        raise SystemExit('请核对本机标注服务及项目配置')
