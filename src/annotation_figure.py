"""按实际任务顺序绘制报告图 4。图中差额保留正负号，便于黑白打印。"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle
from annotation_study import ROOT, load_pairs


def draw():
    rows = load_pairs()
    font = fm.FontProperties(fname="C:/Windows/Fonts/msyh.ttc")
    plt.rcParams.update({"font.family":font.get_name(), "axes.unicode_minus":False})
    ink, teal, orange, slate = "#153B41","#00745C","#B34D1B","#416B85"
    fig, ax = plt.subplots(figsize=(10.0,4.91))
    fig.subplots_adjust(left=0,right=1,top=1,bottom=0)
    ax.set(xlim=(0,1000),ylim=(14.1,0))
    ax.set_axis_off()

    def label(x,y,s,c=ink,weight="normal",ha="center",size=13):
        ax.text(x,y,s,ha=ha,va="center",fontsize=size,fontweight=weight,color=c)

    # 使用透明背景，保留行分隔线、数值、误差条及计时中断标记。
    ax.plot([0,1000],[1.24,1.24],lw=1,color="#95ABA9")
    for x,t in [(46,"图号"),(164,"手工（秒）"),(300,"校正（秒）"),(467,"手工减校正（秒）"),
                (660,"漏检"),(749,"误检"),(891,"B0 初始错误合计")]:
        label(x,.61,t,weight="bold",size=12.7)
    for k,pair in enumerate(rows):
        y=k+1.74
        if k:
            ax.plot([0,1000],[y-.5,y-.5],lw=.55,color="#CBDDD8",zorder=0)
        label(46,y,pair["id"]+("*" if pair["interrupted"] else ""),weight="bold")
        for x,m in [(194,"manual"),(331,"pre")]:
            label(x,y,f'{pair[m]["seconds"]:.2f}',ha="right")
        label(517,y,f'{pair["saved"]:+.2f}',teal if pair["saved"]>0 else orange,"bold","right")
        label(660,y,str(pair["b0"]["miss"]))
        label(749,y,str(pair["b0"]["fp"]))
        width=pair["errors"]*3.03
        if width:
            ax.add_patch(Rectangle((801,y-.25),width,.5,color=slate,linewidth=0))
        label(811+width,y,str(pair["errors"]),slate,"bold","left",12.2)

    ax.plot([0,1000],[13.24,13.24],lw=1,color="#95ABA9")
    ax.plot([595,595],[.13,13.24],lw=.85,color="#CBDDD8")
    label(11,13.72,"正值表示校正更快，负值表示手工更快。",ha="left",size=12)
    label(989,13.72,"* 236 号图的校正计时含中断。",orange,ha="right",size=12)
    dest=ROOT/"results/figures"
    dest.mkdir(exist_ok=True)
    fig.savefig(dest/"annotation.png",dpi=240,transparent=True)
    plt.close(fig)


if __name__=="__main__":
    draw()

