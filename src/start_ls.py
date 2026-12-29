"""独立启动 Label Studio 服务。凭据只存放在本机私有运行目录。"""
import os,secrets,subprocess,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
state=Path(os.getenv('DOCLOOP_STATE',root/'local')).resolve()
state.mkdir(parents=True,exist_ok=True)
config=state/'login.json'
if not config.exists():
    config.write_text(json.dumps(dict(email='group@docloop.local',password=secrets.token_urlsafe(18),token=secrets.token_hex(20)),indent=2))
creds=json.loads(config.read_text())
env=dict(os.environ,LABEL_STUDIO_BASE_DATA_DIR=str(state/'label-studio'),LABEL_STUDIO_DISABLE_UPDATE_CHECK='true',
         LABEL_STUDIO_DISABLE_ANALYTICS='true',COLLECT_ANALYTICS='false',PYTHONUTF8='1',SSRF_PROTECTION_ENABLED='true')
cli=Path(sys.executable).with_name('label-studio.exe' if os.name=='nt' else 'label-studio')
subprocess.run([str(cli),'start','--no-browser','--internal-host','127.0.0.1','-p','18081',
                '--username',creds['email'],'--password',creds['password'],'--user-token',creds['token'],
                '--enable-legacy-api-token','--log-level','WARNING'],env=env,check=True)

