"""Render the measured exploratory three-profile workload screen for the portfolio."""
import json
from pathlib import Path
import argparse
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter
import numpy as np

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--results",type=Path,default=Path("Portfolio/stream-profile-results.json"))
parser.add_argument("--output",type=Path,default=Path("Portfolio/assets/stream-workload-profiles.png"))
args=parser.parse_args()
data=json.loads(args.results.read_text()); rows=data["results"];info=data["experiment"]
profiles=[("light","Light · 0.5 Mbps","#76f7ff"),("mixed","Mixed · 50/50","#ffc76e"),("heavy","Heavy · 8 Mbps","#f7a1b9")]
bg="#1b3047";fg="#f7fbff";muted="#d4e2ef"
fig=plt.figure(figsize=(7.2,4.1),dpi=160,facecolor=bg)
fig.text(.055,.91,"Latency vs. concurrent streams",fontsize=21,weight="bold",color=fg)
fig.text(.055,.847,f'{info["shaped_mbps"]:.0f} Mbps shaped loopback · 3 workload profiles',fontsize=11,color=muted)
ax=fig.add_axes([.13,.29,.82,.44],facecolor=bg)
tiers=info["tiers"];target=info["startup_limit_ms"]
actual_max=max((r["max_startup_ms"] or 0 for r in rows),default=0)
# The marker at the top for an unobserved startup is not assigned a latency value.
top=max(1000,10**(np.ceil(np.log10(max(actual_max,1000))*2)/2))
ax.set_xscale("log",base=2);ax.set_yscale("log");ax.set_xlim(tiers[0]/1.17,tiers[-1]*1.17);ax.set_ylim(5,max(1000,actual_max*1.55))
ax.xaxis.set_major_locator(FixedLocator(tiers));ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_:str(int(x))))
yt=[10,50,100,500,1000,3000,10000];yt=[v for v in yt if v<=max(1000,actual_max*1.55)]
ax.yaxis.set_major_locator(FixedLocator(yt));ax.yaxis.set_major_formatter(FuncFormatter(lambda x,_:f"{int(x):,}"))
ax.set_xlabel("Concurrent virtual clients",color=fg,fontsize=10,labelpad=6)
ax.set_ylabel("Max startup (ms)",color=fg,fontsize=10,labelpad=4)
ax.tick_params(colors=muted,labelsize=9);ax.spines[["top","right"]].set_visible(False)
for spine in ["left","bottom"]:ax.spines[spine].set_color("#9eb7cd")
ax.grid(True,which="major",color="#9eb7cd",alpha=.22,lw=.7)
ax.axhline(target,color="#f1f5fa",ls="--",lw=1.5,alpha=.95)
ax.text(tiers[-1]*1.08,target*1.06,f"{target} ms target",ha="right",va="bottom",color=fg,fontsize=8.7,
        bbox=dict(facecolor=bg,edgecolor="none",pad=1.5))
for profile,label,col in profiles:
 profile_rows=sorted([r for r in rows if r["profile"]==profile],key=lambda r:r["clients"])
 vals=[r["max_startup_ms"] if r["max_startup_ms"] is not None else np.nan for r in profile_rows]
 ax.plot([r["clients"] for r in profile_rows],vals,color=col,lw=2.0)
 for row,v in zip(profile_rows,vals):
  if np.isfinite(v):
   passed=row["startup_playback_target_met"]
   ax.scatter(row["clients"],v,color=col,s=38,marker="o" if passed else "x",
              linewidths=1.8 if not passed else .75,edgecolors=None if not passed else bg,zorder=5)
  else:
   ax.scatter(row["clients"],max(1000,actual_max*1.55)/1.12,color=col,s=50,marker="v",zorder=5)
handles=[Line2D([0],[0],color=c,lw=2.2,label=lab) for _,lab,c in profiles]
fig.legend(handles=handles,loc="upper center",bbox_to_anchor=(.53,.805),ncol=3,frameon=False,fontsize=9.2,labelcolor=fg)
fig.text(.055,.102,"●  Startup + playback target met    ×  Target not met",fontsize=9.8,color=fg,weight="medium")
fig.text(.055,.045,"5-second single-run screen; not qualified production capacity.",fontsize=8.6,color=muted)
args.output.parent.mkdir(parents=True,exist_ok=True)
fig.savefig(args.output,facecolor=bg,dpi=160)
plt.close(fig)
