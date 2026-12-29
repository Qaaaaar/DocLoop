"""从交付的 DocLoop 目录生成可直接双击的离线网页。仅打包过程需要 Python 标准库。"""
from pathlib import Path
import json,sys,base64,gzip,hashlib,tarfile
here=Path(__file__).resolve().parent
project=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else here.parent
out=Path(sys.argv[2]) if len(sys.argv)>2 else here/'DocLoop-离线版.html'
D=project/'data'
def read(p): return json.loads(p.read_text('utf-8-sig'))
def sha(b):return hashlib.sha256(b).hexdigest()
def serial(x): return json.dumps(x,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
def blob(f,key,raw,compress=True):
    data=gzip.compress(raw,compresslevel=5,mtime=0) if compress else raw
    f.write(f'<script type="application/octet-stream" id="b-{key}">'.encode()+base64.b64encode(data)+b'</script>\n')
def generate():
    cfg=read(project/'config/run.json')
    plan=read(D/'plan.json'); lock=read(D/'test.lock.json')
    pool=plan['batches'][0][:12]
    assert set(pool)<=set(plan['train']) and not set(pool)&set(plan['val']+plan['test'])
    assert set(lock)==set(plan['test']) and len(lock)==59
    defs={'cfg':cfg,'models':{},'pool':pool,'examples':[pool[j] for j in (1,0,3,4)],
          'chars':['']+(project/'vendor/ppocr/utils/en_dict.txt').read_text('utf-8').splitlines()+[' '],
          'truth':{},'reference':read(project/'results/B0/test.json'),'default':read(project/'results/frozen.json')['default'],
          'locked':[], 'lockSHA':sha((D/'test.lock.json').read_bytes())}
    with (here/'pack.bin').open('wb') as f:
        # 读取 npm 发布包中的固定版本，运行时绝不请求 CDN。
        tgz=here/'ort.tgz'
        assert sha(tgz.read_bytes())=='e293551f9d36d003e293d0f2937fee7b3dfdcef76d71d1449b55e2d4157c7aea'
        with tarfile.open(tgz) as z:
            for key,name in [('ort','ort.wasm.min.js'),('glue','ort-wasm-simd-threaded.mjs'),('wasm','ort-wasm-simd-threaded.wasm')]:
                blob(f,key,z.extractfile('package/dist/'+name).read())
        licenses=['ONNX Runtime Web 1.22.0   https://github.com/microsoft/onnxruntime', (here/'LICENSE').read_text('utf8'),(here/'ThirdPartyNotices.txt').read_text('utf8'),
                 'Ultralytics YOLOv8n   https://github.com/ultralytics/ultralytics',(here/'LICENSE-Ultralytics.txt').read_text('utf8'),
                 'PaddleOCR PP-OCRv3   https://github.com/PaddlePaddle/PaddleOCR',(project/'vendor/LICENSE-PaddleOCR').read_text('utf8')]
        blob(f,'licenses','\n\n'.join(licenses).encode())
        # 保存基准权重和不同的二进制块，浏览器逐字节恢复原 ONNX，再比对登记摘要。
        bases={}; chunk=32768
        for v in ('F3','B0','F1','R1','F2','R2','R3'):
            path=project/'models'/v;m=read(path/'model.json')
            assert m['model']==v and m['passed'] and m['dataset_sha']==sha((D/'versions'/('D'+v+'.json')).read_bytes())
            assert m['config_sha']==sha((project/'config/run.json').read_bytes())
            rec={k:m[k] for k in ('dataset','dataset_sha','config_sha','code','model','weights','val')}
            for kind in ('det','rec'):
                a=(path/(kind+'.onnx')).read_bytes()
                assert sha(a)==m['weights'][kind+'.onnx']
                runs=[];blocks=[]
                if v=='F3': bases[kind]=a
                assert len(a)==len(bases[kind])
                for x in range(0,len(a),chunk):
                    b=a[x:x+chunk]
                    if v=='F3' or b!=bases[kind][x:x+chunk]:
                        if runs and sum(runs[-1])==x:runs[-1][1]+=len(b)
                        else:runs.append([x,len(b)])
                        blocks.append(b)
                rec[kind]=runs;blob(f,v+kind,b''.join(blocks))
            defs['models'][v]=rec
        for i in pool:
            blob(f,'sample'+i,(D/'images'/f'{i}.jpg').read_bytes(),False)
            defs['truth'][i]=[b['xyxy'] for b in read(D/'train'/f'{i}.json')['boxes']]
        # 评估图像、标签与画框实验分开保存。只有重放才加载测试标签。
        for split in ['test','val']:
            for i in plan[split]:
                image=(D/'images'/f'{i}.jpg').read_bytes()
                defs['locked'].append(sha(image))
                if split=='test':
                    label=(D/'test'/f'{i}.json').read_bytes()
                    assert lock[i]==[sha(image),sha(label)]
                    blob(f,'t'+i,image,False);blob(f,'g'+i,label)
        blob(f,'lock',(D/'test.lock.json').read_bytes())
        defs['testIDs']=plan['test']
        (here/'config.cache').write_text(serial(defs),'utf8')
if '--fast' not in sys.argv or not (here/'config.cache').exists():generate()
with out.open('wb') as f:
    f.write((here/'layout.html').read_bytes())
    f.write(b'<script type="application/json" id="manifest">'+(here/'config.cache').read_bytes()+b'</script>\n')
    f.write(b'<script type="text/plain" id="engine">'+(here/'engine.js').read_bytes()+b'</script>\n')
    with (here/'pack.bin').open('rb') as source:
        while part:=source.read(2**20): f.write(part)
    f.write(b'<script>\n'+b'\n'.join((here/n).read_bytes() for n in ['bridge.js','ui.js','editor.js','start.js'])+b'\n</script></body></html>')
print(out,out.stat().st_size)
