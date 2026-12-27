import json, re, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
data=json.loads(re.search(r'<script id="project-data" type="application/json">(.*?)</script>', (root/'index.html').read_text(), re.S).group(1))
out=root/'assets'
BG='#f2f6fa'; DARK='#152e46'; MUTED='#52677a'; BLUE='#176da0'; TEAL='#147e75'; ORANGE='#bc670c'
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':12,'text.color':DARK,'axes.labelcolor':MUTED,'xtick.color':MUTED,'ytick.color':MUTED})
def base(title,sub):
    fig=plt.figure(figsize=(7.2,3.7),facecolor=BG,dpi=120)
    fig.text(.065,.9,title,fontsize=19,weight='bold')
    fig.text(.065,.81,sub,fontsize=10,color=MUTED)
    return fig
def save(fig,name): fig.savefig(out/name,facecolor=BG,dpi=120);plt.close(fig)
def chart(fig):
    ax=fig.add_axes([.11,.17,.84,.56],facecolor=BG)
    ax.spines[['top','right']].set_visible(False);ax.spines[['bottom','left']].set_color('#a0b4c4')
    ax.grid(axis='y',color='#d4dfe7',linewidth=.7); ax.set_axisbelow(True)
    return ax
s=data['cross']['/docs/v1/reverse-proxy']
fig=base('Find related documentation','Actual hybrid rankings · SSH reverse proxy')
ax=fig.add_axes([.065,.12,.88,.62],facecolor=BG)
ax.set_xlim(0,1);ax.set_ylim(-.15,3);ax.axis('off')
for i,d in enumerate(s['related']):
    y=2.55-i
    ax.text(0,y,d['title'],fontsize=12,weight='medium',va='center')
    ax.barh(y-.38,1,height=.18,color='#dee7ee')
    ax.barh(y-.38,d['score'],height=.18,color=TEAL)
    ax.text(.98,y,f"{d['score']:.3f}",ha='right',va='center',fontsize=12,weight='bold')
save(fig,'smartcrosslinker.png')
b=np.array(data['burst']);x=np.arange(len(b))
fig=base('Detect unusually high activity','Actual statistical-mode synthetic holdout · 280 samples')
ax=chart(fig);ax.plot(x,b[:,0],color=BLUE,lw=1.2,label='Signal')
ax.plot(x,b[:,1]+5*b[:,2],color=ORANGE,lw=1.1,ls='--',label='Threshold')
m=b[:,4].astype(bool);ax.scatter(x[m],b[m,0],s=11,color=TEAL,zorder=3,label='Detected')
ax.set_xlabel('Holdout sample');ax.set_ylabel('Requests');fig.legend(*ax.get_legend_handles_labels(),loc='lower left',bbox_to_anchor=(.10,.73),frameon=False,ncols=3,fontsize=9)
save(fig,'burst-detector.png')
fig=base('Compare measured throughput','Measured loopback payload · two runs per mode')
ax=chart(fig);a=np.array(data['bench'])
ax.plot(a[:,0],a[:,1],color=MUTED,ls='--',lw=1.2,label='Nominal demand')
ax.plot(a[:,0],np.mean(a[:,2:4],axis=1),color=BLUE,marker='o',lw=2,label='Progressive')
ax.plot(a[:,0],np.mean(a[:,4:6],axis=1),color=TEAL,marker='s',lw=2,label='Byte range')
ax.set_xlabel('Concurrent virtual clients');ax.set_ylabel('Payload (Mbps)');ax.legend(loc='upper left',frameon=False,fontsize=9)
save(fig,'stream-tester.png')
fig=base('Control diagnostic volume','Default profile behavior · illustrative records')
ax=fig.add_axes([.065,.10,.88,.64],facecolor=BG);ax.axis('off');ax.set_xlim(0,1);ax.set_ylim(0,1)
for i,(name,desc,col) in enumerate([('DEVELOPMENT','DEBUG and above · console + file',BLUE),('STANDARD','INFO and above · stderr',TEAL),('PRODUCTION','CRITICAL only · console + file',ORANGE),('FATAL_ONLY','CRITICAL only · stderr, no disk',DARK)]):
    y=.87-i*.23
    ax.text(.02,y,name,weight='bold',color=col,fontsize=11)
    ax.text(.02,y-.105,desc,fontsize=10,color=MUTED)
save(fig,'logger.png')
