"""仅监听环回地址。预测、路由切换和本地发件箱分离，标注服务停机也可上报。"""
from studio import *
from runtime import *
import uuid,datetime,sqlite3,threading,re
from flask import Flask,request,send_file,send_from_directory,jsonify,abort
from PIL import Image,ImageOps
import io
app=Flask(__name__,static_folder=None);app.config['MAX_CONTENT_LENGTH']=14*1024*1024
LOCK=threading.RLock();priority={'漏检':90,'错框':70,'误检':60,'转写错误':50,'其他':30}
plan=read(D/'plan.json');pool=plan['batches'][0][:12]
restricted={sha(D/'images'/f'{i}.jpg') for i in plan['val']+plan['test']}
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def db():
    con=sqlite3.connect(STATE/'queue.db',timeout=15);con.row_factory=sqlite3.Row
    return con
with db() as c:
    c.executescript("""CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,snap TEXT,hash TEXT,kind TEXT,fix TEXT,priority INT,created TEXT,task INT,done INT DEFAULT 0,votes INT DEFAULT 1);
    CREATE TABLE IF NOT EXISTS votes(snap TEXT,kind TEXT,fix TEXT,created TEXT,PRIMARY KEY(snap,kind));
    CREATE TABLE IF NOT EXISTS times(person TEXT,page TEXT,mode TEXT,seconds REAL,miss INT,n INT,fp INT,created TEXT,PRIMARY KEY(person,page,mode));""")
def available():
    return {p.parent.name:read(p) for p in M.glob('*/model.json')}
def deploy(v,resume=None):
    global live,route
    row=available().get(v)
    if not row or not row['passed']:raise ValueError('验证集未放行')
    if any(sha(M/v/k)!=row['weights'][k] for k in ('rec.onnx','det.onnx')):raise ValueError('模型摘要不符')
    new=Pipeline(v);new.predict(getim(plan['cold'][0]))
    # 先校验及预热，再持锁替换引用。正在执行的请求继续使用原对象。
    with LOCK:
        if resume is not None:
            live=new;route=resume;return route
        old=route['model'] if route else None
        x={'model':v,'previous':old,'deployment':uuid.uuid4().hex[:12],'utc':now(),'dataset':row['dataset']}
        if old==v:return route
        write(STATE/'route.tmp',x);os.replace(STATE/'route.tmp',STATE/'route.json')
        write(STATE/'deployments'/(x['deployment']+'.json'),x);live=new;route=x
        return x
route=None
if (STATE/'route.json').exists():
    saved=read(STATE/'route.json');deploy(saved['model'],saved)
else:deploy(os.getenv('DOCLOOP_VERSION') or read(R/'frozen.json')['default'])
def counts():
    with db() as c:
        r=c.execute('select count(*) n,count(task) sent from reports where done=0').fetchone()
        return dict(pending=r['n'],sent=r['sent'],retry=r['n']-r['sent'])
def snap(sid):
    if not re.fullmatch('[0-9a-f]{32}',sid):abort(400)
    return read(STATE/'snapshots'/f'{sid}.json')
def task_sync():
    with LOCK,db() as c:
        rows=c.execute('select * from reports where done=0 order by priority desc,created').fetchall()
        if not rows:return
        pid=project('feedback')
        for r in rows:
            if r['task']:
                a=api('GET',f"/api/tasks/{r['task']}/")
                if any(not b.get('was_cancelled') for b in a['annotations']):
                    c.execute('update reports set done=1 where id=?',(r['id'],))
                continue
            s=snap(r['snap']);key=s['hash']
            # 发件箱按内容与错误类别建立唯一标识，远端超时后先核对再重发。
            existing=api('GET',f'/api/projects/{pid}/export?exportType=JSON&download_all_tasks=true')
            same=next((x['id'] for x in existing if x['data'].get('event')==r['id'] and x['data'].get('snapshot')==r['snap']),None)
            data={'image':f'{WEB}/asset/{key}','key':key,'event':r['id'],'snapshot':r['snap'],
                  'note':f"{r['kind']} · 优先级 {r['priority']} · 校正 {r['fix'] or '未填'}"}
            tid=same or batch(pid,[dict(data=data,predictions=[prediction(s['boxes'],s['w'],s['h'],s['model'])])])[0]
            c.execute('update reports set task=? where id=?',(tid,r['id']));c.commit()
def syncsafe():
    try:task_sync();return True
    except (OSError,ValueError,RuntimeError,requests.RequestException) as e:
        print('Label Studio 暂不可用',type(e).__name__,flush=True);return False
@app.after_request
def cors(resp):
    if request.path.startswith(('/asset/','/sample/')):resp.headers['Access-Control-Allow-Origin']=API
    return resp
@app.before_request
def local():
    if request.host.split(':')[0] not in ['localhost','127.0.0.1']:abort(403)
    if request.method=='POST' and request.headers.get('Origin') not in (None,WEB,'http://localhost:18080',API):abort(403)
@app.get('/')
def home():return send_from_directory(ROOT/'web','index.html')
@app.get('/study')
def study():return send_from_directory(ROOT/'web','study.html')
@app.get('/sample/<i>')
def sample(i):
    if i not in plan['train']:abort(404)
    return send_file(D/'images'/f'{i}.jpg')
@app.get('/asset/<i>')
def asset(i):
    if not re.fullmatch('[0-9a-f]{64}',i):abort(404)
    return send_from_directory(STATE/'images',i+'.jpg')
@app.get('/api/status')
def status():
    pid=STATE/'feedback_project.json'
    with db() as c:rows=[dict(r) for r in c.execute('select kind,priority,task,votes,done from reports order by created desc limit 8')]
    return jsonify(**route,**counts(),queue=rows,versions={k:r['val'] for k,r in sorted(available().items()) if r['passed']},
        annotation=API+(f"/projects/{read(pid)['id']}/data" if pid.exists() else ''),examples=[pool[j] for j in (1,0,3,4)])
@app.post('/api/deploy')
def switch():
    v=request.json.get('model')
    try:return jsonify(deploy(v))
    except ValueError as e:return {'error':str(e)},400
@app.post('/api/rollback')
def rollback():
    if not route['previous']:return {'error':'暂无前一版本'},409
    return jsonify(deploy(route['previous']))
@app.post('/api/predict')
def recognize():
    if 'image' in request.files:
        raw=request.files['image'].read()
        if hashlib.sha256(raw).hexdigest() in restricted:return {'error':'评估集禁止回流'},400
        try:
            pil=Image.open(io.BytesIO(raw))
            if pil.width*pil.height>25000000:raise ValueError()
            a=np.asarray(ImageOps.exif_transpose(pil).convert('RGB'))[:,:,::-1].copy()
        except Exception:return {'error':'请上传可解码的图像，最多 2500 万像素'},400
    else:
        i=request.json['sample']
        if i not in plan['train']:abort(400)
        raw=(D/'images'/f'{i}.jpg').read_bytes();a=getim(i)
    key=hashlib.sha256(a.tobytes()+str(a.shape).encode()).hexdigest()
    (STATE/'original').mkdir(exist_ok=True);(STATE/'original'/hashlib.sha256(raw).hexdigest()).write_bytes(raw)
    imwrite(STATE/'images'/f'{key}.jpg',a)
    with LOCK:obj=live;meta=route.copy()
    tic=time.perf_counter();out=obj.predict(a)
    x=dict(**meta,hash=key,raw_sha=hashlib.sha256(raw).hexdigest(),id=uuid.uuid4().hex,created=now(),
           w=a.shape[1],h=a.shape[0],boxes=out,ms=round(1000*(time.perf_counter()-tic),1))
    write(STATE/'snapshots'/(x['id']+'.json'),x)
    return jsonify(x)
@app.post('/predict')
def backend():
    # 批量预标注协议只接收受控数据键，绝不抓取任务提供的任意 URL。
    with LOCK:obj=live
    result=[]
    for t in request.json['tasks']:
        key=str(t['data']['key'])
        if key in plan['train']:im=getim(key)
        elif re.fullmatch('[0-9a-f]{64}',key):im=imread(STATE/'images'/f'{key}.jpg')
        else:abort(400)
        result.append(prediction(obj.predict(im),im.shape[1],im.shape[0],obj.v))
    return jsonify(results=result)
@app.get('/health')
def health():return {'status':'UP','model_version':live.v}
@app.post('/setup')
def setup():return {'model_version':live.v}
@app.post('/api/feedback')
def feedback():
    p=request.json;s=snap(p['id']);kind=p['kind'];fix=p.get('fix','').strip()[:120]
    if kind!='正确' and kind not in priority:abort(400)
    eid=digest([s['hash'],kind])
    with LOCK,db() as c:
        new=c.execute('insert or ignore into votes values (?,?,?,?)',(p['id'],kind,fix,now())).rowcount
        if kind!='正确' and new:
            c.execute("""insert into reports(id,snap,hash,kind,fix,priority,created) values(?,?,?,?,?,?,?)
            on conflict(id) do update set votes=votes+1,priority=min(100,priority+3),fix=case when excluded.fix!='' then excluded.fix else fix end,done=0,task=case when done=1 then null else task end,snap=case when done=1 then excluded.snap else snap end""",
            (eid,p['id'],s['hash'],kind,fix,priority[kind],now()))
    ok=syncsafe() if kind!='正确' else True
    with db() as c:r=c.execute('select task from reports where id=?',(eid,)).fetchone()
    return jsonify(synced=ok,task=r['task'] if r else None,duplicate=not new,**counts())
@app.post('/api/sync')
def sync():return jsonify(synced=syncsafe(),**counts())
@app.get('/api/study/<int:j>')
def exercise(j):
    if j>=len(pool):abort(404)
    i=pool[j];mode='pre' if (j+int(request.args.get('group','0')))%2 else 'manual'
    pred=Pipeline('B0').predict(getim(i)) if mode=='pre' else []
    return jsonify(page=i,mode=mode,boxes=pred)
@app.post('/api/study')
def submit():
    a=request.json;i=a['page']
    if i not in pool or a['mode'] not in ('pre','manual') or not a['person'].strip() or not 0<float(a['seconds'])<86400:abort(400)
    t=[b['xyxy'] for b in gt(i)['boxes']];n=len(t);hits=sum(k>=0 for k in match(a['boxes'],t))
    row=[a['person'][:30],i,a['mode'],round(float(a['seconds']),2),n-hits,n,len(a['boxes'])-hits,now()]
    with db() as c:c.execute('insert or ignore into times values (?,?,?,?,?,?,?,?)',row)
    return jsonify(miss=n-hits,n=n)
@app.get('/api/study')
def study_stats():
    with db() as c:
        return jsonify([dict(x) for x in c.execute('select mode,count(*) pages,avg(seconds) sec,sum(miss)*1.0/sum(n) miss from times group by mode')])
if __name__=='__main__':app.run(host='127.0.0.1',port=18080,debug=False,threaded=True)

