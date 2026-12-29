"""在全新目录按三元组复训或只评估。任何命令都不覆盖提交包内权重。"""
from core import *
import argparse,subprocess,sys,shutil,os
def run():
    ap=argparse.ArgumentParser();ap.add_argument('version',choices=versions()+['all'])
    ap.add_argument('--torch',required=True,help='PyTorch 环境 python 路径')
    ap.add_argument('--out',required=True,type=Path,help='尚不存在的目录')
    a=ap.parse_args();dest=a.out.resolve();dest.mkdir(parents=True,exist_ok=False)
    for k in ['src','vendor','config','data']:shutil.copytree(ROOT/k,dest/k,ignore=shutil.ignore_patterns('__pycache__'))
    (dest/'models').mkdir();(dest/'results').mkdir()
    for k,info in read(M/'sources.json').items():
        assert sha(M/k)==info['sha256']
        (dest/'models'/k).parent.mkdir(exist_ok=True);shutil.copyfile(M/k,dest/'models'/k)
    shutil.copyfile(M/'sources.json',dest/'models/sources.json')
    def step(file,*args):
        exe=a.torch if file=='detect' else sys.executable
        subprocess.run([exe,str(dest/'src'/f'{file}.py'),*args],check=True)
    vs=versions() if a.version=='all' else [a.version]
    for v in vs:
        card=read(M/v/'model.json')
        assert code_id()==card['code'] and sha(ROOT/'config/run.json')==card['config_sha']
        if a.version=='all':step('select_data',v)
        assert sha(dest/'data/versions'/f'D{v}.json')==card['dataset_sha']
        for r in dataset(v)['samples']:
            i=r['id'];assert sha(D/'images'/f'{i}.jpg')==r['image_sha'] and sha(D/'train'/f'{i}.json')==r['labels_sha']
        for file in ('detect','recognize','export_rec','runtime'):step(file,v)
        step('evaluate','register',v)
    # 所有选择、训练完成之后才运行评估。
    if a.version=='all':step('evaluate','freeze')
    for v in vs:
        step('evaluate','replay',v)
        card=read(M/v/'model.json');new=read(dest/'models'/v/'model.json')
        y=read(dest/'replay'/v/'test.json');x=read(R/v/'test.json')
        write(dest/'replay'/v/'audit.json',dict(weights_identical=card['weights']==new['weights'],
               original=x,repeat=y,detail_identical=sha(R/v/'test_detail.json')==sha(dest/'replay'/v/'test_detail.json')))
if __name__=='__main__':run()

