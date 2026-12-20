"""Create deterministic synthetic traffic, calibrate, validate, and export results."""
from pathlib import Path
import json

OUT=Path(__file__).parent/"output"


def dataset():
    import numpy as np
    import pandas as pd
    rng=np.random.default_rng(42)
    n=720
    signal=100+0.012*np.arange(n)+3*np.sin(np.arange(n)*2*np.pi/80)+rng.normal(0,2,n)
    labels=np.zeros(n,dtype=bool)
    for start,end,height in [(263,269,28),(315,330,42),(375,380,25),
                             (453,461,35),(518,533,55),(610,614,24),(674,689,42)]:
        signal[start:end]+=height
        labels[start:end]=True
    return pd.DataFrame({"requests":signal,"label":labels},index=pd.date_range(
        "2026-01-01",periods=n,freq="min",tz="UTC",name="timestamp"))


def main(*, logger=None, log_every_n_batches=100):
    from burst_detector import BurstDetector, calibrate, metrics, aggregate_events
    # Import the optional plotting dependency within the protected execution.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    OUT.mkdir(exist_ok=True)
    data=dataset()
    h,c,v=data.iloc[:240],data.iloc[240:440],data.iloc[440:]
    data.to_csv(OUT/"synthetic_signal.csv")
    summary={}
    fig,axes=plt.subplots(2,1,figsize=(13,7),sharex=True,layout="constrained")
    for ax,mode in zip(axes,("augustine","statistical")):
        best,trials=calibrate(h,c,column="requests",labels=c.label,mode=mode,logger=logger)
        trials.to_csv(OUT/f"{mode}_calibration.csv",index=False)
        detector=BurstDetector(**best,logger=logger,log_every_n_batches=log_every_n_batches).fit(h,"requests")
        detector.transform(c,"requests") # replay calibration chronologically; no holdout labels used
        result=detector.transform(v,"requests")
        events=aggregate_events(result,"requests",signal_id="synthetic_requests",logger=logger)
        result.to_csv(OUT/f"{mode}_observations.csv")
        events.to_csv(OUT/f"{mode}_events.csv",index=False)
        summary[mode]={"config":best,"calibration_f05":float(trials.f05.iloc[0]),
                       "holdout_metrics":metrics(v.label,result.burst),
                       "events":len(events)}
        ax.plot(result.index,result.requests,label="Observed traffic",color="#1565a7",linewidth=1.2)
        ax.plot(result.index,result.threshold,label="Detection threshold",color="#c36b15",linewidth=1.1)
        ax.plot(result.index,result.predicted,label="Holt forecast",color="#6e7781",linestyle="--",linewidth=0.9)
        ax.scatter(result.index[result.burst],result.requests[result.burst],s=12,color="#b51d42",label="Detected",zorder=3)
        ax.fill_between(result.index,0,1,where=result.label,transform=ax.get_xaxis_transform(),
                        color="#439d86",alpha=.15,step="mid",label="Injected burst")
        ax.set_title(f"{mode.title()}  |  holdout F0.5 = {summary[mode]['holdout_metrics']['f05']:.3f}")
        ax.set_ylabel("Requests / min (synthetic)")
        ax.grid(alpha=.18)
        ax.legend(loc="upper center",bbox_to_anchor=(0.5,1.0),ncol=5,fontsize=8,frameon=False)
        ax.margins(y=.17)
    axes[-1].set_xlabel("Time (UTC)")
    fig.suptitle("BurstDetector — independent chronological holdout",fontsize=16)
    fig.savefig(OUT/"holdout_comparison.png",dpi=150)
    plt.close(fig)
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print(json.dumps(summary,indent=2,allow_nan=False))


if __name__=="__main__":
    if __package__:
        from ._bootstrap import run
    else:
        from _bootstrap import run
    raise SystemExit(run(main))
