"""Local batch benchmark, including DataFrame construction of output."""
from time import perf_counter
import json
import platform
import pandas as pd
import numpy as np
from burst_detector import BurstDetector


def main():
    rng=np.random.default_rng(28)
    history=pd.Series(rng.normal(100,3,1000),index=pd.RangeIndex(1000))
    data=pd.Series(rng.normal(100,3,100000),index=pd.RangeIndex(1000,101000))
    results=[]
    for mode in ("augustine","statistical"):
        times=[]
        for _ in range(3):
            detector=BurstDetector(mode=mode).fit(history)
            t=perf_counter()
            detector.transform(data)
            times.append(perf_counter()-t)
        seconds=float(np.median(times))
        results.append(dict(mode=mode,observations=len(data),median_seconds=seconds,
                            observations_per_second=len(data)/seconds))
    print(json.dumps(dict(python=platform.python_version(),platform=platform.platform(),
                          pandas=pd.__version__,results=results),indent=2))


if __name__=="__main__":
    main()
