from pathlib import Path
import json,sys,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch,Rectangle
from matplotlib import font_manager as fm
font=fm.FontProperties(fname='C:/Windows/Fonts/msyh.ttc')
plt.rcParams.update({'font.family':font.get_name(),'font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#B7C6C5','xtick.color':'#365257','ytick.color':'#365257','text.color':'#18383C','axes.labelcolor':'#18383C','axes.titleweight':'bold','axes.titlesize':12})
dark='#173b40';teal='#007963';orange='#BF5A23';slate='#40667C';soft='#DDEDDF';gray='#90AAA9'
root=Path(__file__).resolve().parents[1];out=root/'results/figures';out.mkdir(exist_ok=True)
ledger=json.loads((root/'results/ledger.json').read_text(encoding='utf8'))
rec={x['model']:x for x in ledger}
def save(f,name):
    f.savefig(out/(name+'.png'),dpi=240,bbox_inches='tight',pad_inches=.07,facecolor='white');plt.close(f)
def canvas(h):
    f=plt.figure(figsize=(9,h));ax=f.add_axes([0,0,1,1]);ax.set_xlim(0,900);ax.set_ylim(h*100,0);ax.set_axis_off();return f,ax
def box(x,y,w,h,s,t,fc='#E5F2EE',ec=teal):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0,rounding_size=8',linewidth=1.25,facecolor=fc,edgecolor=ec))
    ax.text(x+w/2,y+h*.31,s,ha='center',va='center',size=13.4,weight='bold',color=ec)
    ax.text(x+w/2,y+h*.71,t,ha='center',va='center',size=11.7,color=dark)
def arrow(a,b,c=teal):
    ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=15,color=c,lw=1.7,shrinkA=1,shrinkB=1))
f,ax=canvas(3.32)
for j,(s,t) in enumerate([('01  作业复核端','原图 → 错误类型、改文'),('02  Flask 服务','识别快照 → 去重、排队'),('03  Label Studio','预标注 → 已确认标注')]):
    c=orange if j==2 else teal
    box(8+321*j,44,240,84,s,t,'#FFF2E6' if j==2 else '#E5F2EE',c)
for j,(s,t) in enumerate([('06  在线版本路由','预热 → 切换或回滚'),('05  两阶段模型训练','数据快照 → 权重、验证分'),('04  数据资产库','标注 JSON → 清单及标签')]):
    box(8+321*j,205,240,84,s,t,'#EDF3F7',slate)
ax.text(8,20,'交互与校正',weight='bold',color=teal,size=12)
ax.text(892,20,'外部服务边界 · 仅公开 API',ha='right',color=orange,size=12)
for j,x in enumerate([248,569]):
    arrow((x+2,86),(x+79,86));arrow((x+79,248),(x+2,248),slate)
    ax.text(x+40,71,['反馈','导入'][j],ha='center',color=teal,size=11)
    ax.text(x+40,235,['准入','选样'][j],ha='center',color=slate,size=11)
arrow((770,130),(770,203),orange);arrow((128,203),(128,130),slate)
ax.text(785,169,'导出',color=orange,va='center');ax.text(143,169,'预测',color=slate,va='center')
ax.text(450,166,'按部署号追溯模型、数据和预测',ha='center',va='center',size=12,weight='bold')
ax.text(8,318,'离线训练及发布',weight='bold',color=slate,size=12)
ax.text(892,318,'锁定测试集只连接独立评估入口',ha='right',size=11.5,color=slate);save(f,'arch')
f,ax=canvas(3.0)
box(4,101,165,80,'课程原图','581 页')
for k,(s,t) in enumerate([('训练母集 464 页','按整页去重分流'),('验证集 58 页','准入与版本选择'),('测试集 59 页','冻结后独立评估')]):
    y=6+103*k;box(236,y,202,75,s,t,'#E8F3EF' if not k else '#F0F4F6',teal if not k else slate)
    arrow((170,140),(234,y+37),teal if not k else slate)
box(506,6,389,75,'16 页冷启动  +  120 页候选','另 328 页保留，不参加本轮训练')
arrow((439,43),(505,43));arrow((697,82),(697,117))
for x,s,t,c in [(501,'反馈组 F','每轮按错误分排序',teal),(713,'随机组 R','每轮分层随机抽取',orange)]:
    box(x,146,182,71,s,t,'#E8F3EF' if c==teal else '#FFF1E5',c)
    arrow((697,116),(x+91,145),c)
    arrow((x+91,218),(x+91,244),c)
ax.text(696,264,'两组每轮各增 16 页、570 框、384 条转写',ha='center',size=11.6,color=dark,weight='bold')
ax.text(696,288,'累计训练页数  16 → 32 → 48 → 64',ha='center',size=11.6,color=dark)
save(f,'flow')
def grid(ax):
    ax.set_axisbelow(True);ax.grid(axis='y',color='#dbe6e5',linewidth=.75);ax.tick_params(length=0,pad=7)
f,axes=plt.subplots(1,2,figsize=(9,3.25),layout='constrained')
for ax,key,title,lim in zip(axes,['map','exact'],['算式检测  mAP@0.5（%）','整式准确率（%）'],[(69,102),(59.5,70.5)]):
    grid(ax);ax.set_title(title,loc='left',pad=12);ax.set_ylim(*lim);ax.set_xticks(range(4),['基线','首轮','二轮','三轮']);ax.set_xlim(-.22,3.23)
    for prefix,color,label,shape in [('F',teal,'反馈选样','o'),('R',orange,'随机补样','s')]:
        vals=[rec['B0'][key]*100]+[rec[prefix+str(j)][key]*100 for j in range(1,4)]
        ax.plot(vals,color=color,marker=shape,lw=2.2,ls='-' if prefix=='F' else '--',label=label,ms=6)
        for j,v in enumerate(vals):
            if j==0 and prefix=='R':continue
            higher=prefix=='F' if key=='map' or j<=1 else prefix=='R'
            ax.annotate(f'{v:.2f}',(j,v),xytext=((8 if not j else (9 if j==1 and prefix=='R' else 0)), -16 if j==0 else (8 if higher else -16)),textcoords='offset points',ha='center',color=color,fontsize=10.5)
    ax.legend(frameon=False,loc='lower right',fontsize=10)
save(f,'curve')
f,axes=plt.subplots(1,2,figsize=(9,3.18),layout='constrained')
names=['B0','F1','F2','F3','R3']
for ax,fields,cols,labs,title,top in [(axes[0],['miss','fp'],[teal,orange],['漏检','误检'],'检测错误（框）',1140),(axes[1],['digit','decimal','other'],[slate,orange,'#79BCAF'],['数字','小数点','其余'],'整式错误（条）',990)]:
    grid(ax);b=np.zeros(len(names));ax.set_title(title,loc='left',pad=8)
    for k,col,lab in zip(fields,cols,labs):
        vals=np.array([rec[v][k] for v in names]);ax.bar(names,vals,.56,bottom=b,color=col,label=lab);b+=vals
    for j,y in enumerate(b):ax.text(j,y+24,int(y),ha='center',size=11,weight='bold')
    ax.legend(frameon=False,ncol=len(fields),loc='upper right',fontsize=10,columnspacing=.8,handlelength=1.1);ax.set_ylim(0,top)
save(f,'errors')
f,axes=plt.subplots(1,2,figsize=(9,3.45),layout='constrained')
ax=axes[0];grid(ax);ax.set_title('整页耗时与整式准确率',loc='left')
for v,x in rec.items():
    c=teal if v.startswith('F') else orange if v.startswith('R') else slate
    ax.scatter(x['p50_ms'],x['exact']*100,c=c,s=50,marker='s' if v.startswith('R') else 'o')
    ax.annotate(v,(x['p50_ms'],x['exact']*100),xytext=(5,-12 if v in ('R1','F3') else 6),textcoords='offset points',color=c,weight='bold')
ax.set(xlabel='整页 P50（ms）',ylabel='整式准确率（%）',ylim=(60.5,69.4),xlim=(425,545))
ax=axes[1];grid(ax);ax.set_title('部署文件体积（MB）',loc='left')
x=np.arange(2);det=[12.151366,5.569882];o=8.844492
ax.bar(x,det,color=teal,width=.54,label='检测');ax.bar(x,[o,o],bottom=det,color='#95B3C0',width=.54,label='识别')
for j,d in enumerate(det):
    ax.text(j,d*.5,f'{d:.2f}',ha='center',va='center',color='white',weight='bold')
    ax.text(j,d+o*.5,f'{o:.2f}',ha='center',va='center',color=dark)
    ax.text(j,d+o+.7,f'{d+o:.2f}',ha='center',weight='bold')
ax.set_xticks(x,['全精度','部分卷积 INT8']);ax.set_ylim(0,27);ax.legend(ncol=2,frameon=False,loc='upper right',fontsize=10);save(f,'trade')

