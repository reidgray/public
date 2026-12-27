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
def save(fig,name,dpi=120): fig.savefig(out/name,facecolor=fig.get_facecolor(),dpi=dpi);plt.close(fig)
def chart(fig):
    ax=fig.add_axes([.11,.17,.84,.56],facecolor=BG)
    ax.spines[['top','right']].set_visible(False);ax.spines[['bottom','left']].set_color('#a0b4c4')
    ax.grid(axis='y',color='#d4dfe7',linewidth=.7); ax.set_axisbelow(True)
    return ax
# Dark semantic web from the same projection used by the browser demo.
from matplotlib.patches import Ellipse, Circle
from matplotlib.lines import Line2D
g=data["crossGraph"]; lookup={n["id"]:n for n in g["nodes"]}
space="#0c192b"
fig=plt.figure(figsize=(7.2,3.7),facecolor=space,dpi=120)
fig.text(.065,.91,"Semantic neighborhoods",color="#f1f7ff",fontsize=19,weight="bold")
fig.text(.065,.825,"2-D PCA of actual LSI vectors · 9 topics · 4 hotspots",color="#a9c0d4",fontsize=10)
ax=fig.add_axes([.02,.09,.96,.705],facecolor=space)
ax.set_xlim(0,760);ax.set_ylim(380,0);ax.axis("off")
for x in range(40,721,40): ax.plot([x,x],[24,357],color="#294056",alpha=.5,lw=.55,zorder=0)
for y in range(37,358,40): ax.plot([40,720],[y,y],color="#294056",alpha=.5,lw=.55,zorder=0)
ax.plot([296.7,296.7],[24,357],color="#45627a",alpha=.65,lw=.65,zorder=0)
ax.plot([40,720],[192,192],color="#45627a",alpha=.65,lw=.65,zorder=0)
for h in g["hotspots"]:
    # Layer translucent ellipses for an illustrative local concentration glow.
    for scale in np.linspace(1,.18,24):
        ax.add_patch(Ellipse((h["x"],h["y"]),2*h["rx"]*scale,2*h["ry"]*scale,
                             color=h["color"],alpha=.018,zorder=1))
    ax.add_patch(Ellipse((h["x"],h["y"]),1.44*h["rx"],1.44*h["ry"],fill=False,
                         edgecolor=h["color"],alpha=.40,lw=.85,linestyle=(0,(1,4)),zorder=2))
    ax.text(h["x"],h["labelY"],h["name"],color=h["color"],ha="center",va="center",
            fontsize=10,weight="bold",zorder=6)
for e in sorted(g["edges"],key=lambda e:e["kind"]!="scope"):
    a,b=lookup[e["a"]],lookup[e["b"]]
    color={"scope":"#91a6ba","bridge":"#f2cd84","within":a["color"]}[e["kind"]]
    ls={"scope":(0,(5,4)),"bridge":(0,(1,4)),"within":"solid"}[e["kind"]]
    ax.plot([a["x"],b["x"]],[a["y"],b["y"]],color=color,alpha=.54 if e["kind"]=="scope" else .90,
            lw=1 if e["kind"]=="scope" else 1.65,ls=ls,dash_capstyle="round",zorder=3)
for n in g["nodes"]:
    scoped=data["cross"][n["id"]]["version"]!="1" or data["cross"][n["id"]]["locale"]!="en"
    ax.scatter([n["x"]],[n["y"]],s=155,color=n["color"],alpha=.15,linewidths=0,zorder=4)
    ax.scatter([n["x"]],[n["y"]],s=32,facecolor=space if scoped else n["color"],edgecolor=n["color"],lw=1.2,zorder=5)
    ax.text(n["x"]+n["lx"], n["y"]+n["ly"], n["short"],
            ha={"start":"left","middle":"center","end":"right"}[n["anchor"]],va="center",
            color="#e1edf6",fontsize=8.4,zorder=6)
ax.text(717,368,"PC1 →",color="#8099af",ha="right",fontsize=7.5)
ax.text(42,18,"↑ PC2",color="#8099af",fontsize=7.5)
handles=[Line2D([0],[0],color="#53d9e5",lw=1.8,label="Recommended"),
         Line2D([0],[0],color="#f2cd84",lw=2,ls=(0,(1,3)),label="Between hotspots"),
         Line2D([0],[0],color="#91a6ba",lw=1.2,ls=(0,(5,4)),label="Scope-excluded affinity")]
fig.legend(handles=handles,loc="lower center",bbox_to_anchor=(.5,.008),ncol=3,fontsize=8.4,
           labelcolor="#c6d6e5",frameon=False)
save(fig,"smartcrosslinker.png")
b=np.array(data['burst']);x=np.arange(len(b))
fig=plt.figure(figsize=(7.2,4.1),facecolor=BG,dpi=160)
fig.text(.065,.91,'Detect Peak Traffic Activity',fontsize=20,weight='bold')
fig.text(.065,.847,'Statistical-mode synthetic holdout · 280 samples',fontsize=11,color=MUTED)
ax=chart(fig)
ax.set_position([.11,.17,.84,.55])
ax.plot(x,b[:,0],color=BLUE,lw=1.2,label='Signal')
ax.plot(x,b[:,1]+5*b[:,2],color=ORANGE,lw=1.1,ls='--',label='Threshold')
m=b[:,4].astype(bool);ax.scatter(x[m],b[m,0],s=11,color=TEAL,zorder=3,label='Detected')
ax.set_xlabel('Holdout sample');ax.set_ylabel('Requests');fig.legend(*ax.get_legend_handles_labels(),loc='lower left',bbox_to_anchor=(.10,.73),frameon=False,ncols=3,fontsize=9)
save(fig,'burst-detector.png',dpi=160)

# Theme-aware counterpart with identical data, axes, labels and image dimensions.
burst_bg='#1b3047'; burst_fg='#f7fbff'; burst_muted='#d4e2ef'
fig=plt.figure(figsize=(7.2,4.1),facecolor=burst_bg,dpi=160)
fig.text(.065,.91,'Detect Peak Traffic Activity',fontsize=20,weight='bold',color=burst_fg)
fig.text(.065,.847,'Statistical-mode synthetic holdout · 280 samples',fontsize=11,color=burst_muted)
ax=fig.add_axes([.11,.17,.84,.55],facecolor=burst_bg)
ax.spines[['top','right']].set_visible(False)
ax.spines[['bottom','left']].set_color('#9eb7cd')
ax.grid(axis='y',color='#9eb7cd',alpha=.23,linewidth=.7)
ax.set_axisbelow(True)
ax.tick_params(colors=burst_muted)
ax.plot(x,b[:,0],color='#76caff',lw=1.2,label='Signal')
ax.plot(x,b[:,1]+5*b[:,2],color='#ffc76e',lw=1.15,ls='--',label='Threshold')
ax.scatter(x[m],b[m,0],s=13,color='#76f7c8',zorder=3,label='Detected')
ax.set_xlabel('Holdout sample',color=burst_fg)
ax.set_ylabel('Requests',color=burst_fg)
fig.legend(*ax.get_legend_handles_labels(),loc='lower left',bbox_to_anchor=(.10,.73),
           frameon=False,ncols=3,fontsize=9,labelcolor=burst_fg)
save(fig,'burst-detector-dark.png',dpi=160)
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
