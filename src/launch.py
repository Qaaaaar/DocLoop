"""启动本地服务并显示入口。已有正常进程时直接复用。"""
from pathlib import Path
import os,sys,subprocess,time,urllib.request,webbrowser
root=Path(__file__).resolve().parents[1];work=root.parents[3]/'_work' if len(root.parents)>3 else None
local=root/'.venv-ls'/'Scripts'/'python.exe'
if not local.exists() and work and (work/'ls'/'Scripts/python.exe').exists():
    local=work/'ls'/'Scripts/python.exe';os.environ.setdefault('DOCLOOP_STATE',str(work/'state'))
state=Path(os.environ.get('DOCLOOP_STATE',root/'local'));state.mkdir(parents=True,exist_ok=True)
def up(url):
    try:
        with urllib.request.urlopen(url,timeout=2) as r:return r.status==200
    except Exception:return False
def spawn(p,file,*args):
    log=open(state/(file+'.log'),'ab')
    return subprocess.Popen([str(p),'-u',str(root/'src'/f'{file}.py'),*args],stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
if not up('http://127.0.0.1:18081/health') and local.exists():spawn(local,'start_ls')
url='http://127.0.0.1:18080'
if not up(url+'/health'):
    ps=spawn(sys.executable,'server')
    for j in range(60):
        if up(url+'/health'):break
        if ps.poll() is not None:raise SystemExit('服务异常，请查阅 '+str(state/'server.log'))
        time.sleep(.5)
    else:raise SystemExit('启动超时，请查阅 '+str(state/'server.log'))
if local.exists():spawn(sys.executable,'ml_connect','--startup')
print('复核页面',url,'\n本机凭据文件',state/'login.json','\n标注服务首次初始化可能需要一分钟。')
if '--no-browser' not in sys.argv:webbrowser.open(url)

