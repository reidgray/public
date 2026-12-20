"""Chronological calibration on a separate dataset; evaluate on an untouched holdout."""
from itertools import product
import numpy as np
import pandas as pd
from .detector import BurstDetector
from .core import series
from .diagnostics import stage, trial_count


def metrics(labels, predictions):
    if isinstance(labels, pd.Series) and isinstance(predictions,pd.Series) and not labels.index.equals(predictions.index):
        raise ValueError("Label and prediction indexes must match")
    y, p = np.asarray(labels), np.asarray(predictions)
    if y.ndim != 1 or p.ndim != 1 or len(y) != len(p) or not len(y):
        raise ValueError("Expected equally sized nonempty 1-D labels and predictions")
    if not np.isin(y,[0,1]).all() or not np.isin(p,[0,1]).all():
        raise ValueError("Labels and predictions must be binary")
    y,p = y.astype(bool),p.astype(bool)
    tp, fp = int((y&p).sum()), int((~y&p).sum())
    fn, tn = int((y&~p).sum()),int((~y&~p).sum())
    precision = tp/(tp+fp) if tp+fp else 0.
    recall = tp/(tp+fn) if tp+fn else 0.
    f05 = 1.25*precision*recall/(0.25*precision+recall) if precision+recall else 0.
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=precision,recall=recall,
                f05=f05,false_positive_rate=fp/(fp+tn) if fp+tn else float("nan"))


def calibrate(history, calibration, *, column=1, labels=None,
              mode="augustine", alphas=(.1,.2,.4), betas=(.05,.1,.2),
              multipliers=(1,2,3,5,8,12,15),
              adaptation_policies=("continuous","exclude_bursts"),
              target_fpr=.01, logger=None):
    """Return (best constructor kwargs, ranked trial table).

    No labels means calibration is assumed normal-only. Prefer configurations
    meeting target FPR, then lowest MAE (forecast error), then FPR.
    If none meet target, minimize FPR then MAE; expose target_met in table.
    Labeled calibration maximizes sample-level F0.5 with deterministic tie-breaks.
    """
    return stage(logger, "INFO", "BD-1500", "BD-1501", "BD-4008",
                 _calibrate, history, calibration, column=column, labels=labels, mode=mode,
                 alphas=alphas, betas=betas, multipliers=multipliers,
                 adaptation_policies=adaptation_policies, target_fpr=target_fpr,
                 measure=trial_count)


def _calibrate(history, calibration, *, column, labels, mode, alphas, betas,
               multipliers, adaptation_policies, target_fpr):
    # Deliberately do not attach the logger to each grid-search candidate.
    if not 0 <= target_fpr <= 1:
        raise ValueError("target_fpr must be in [0,1]")
    actual = series(calibration, column)
    if labels is None:
        y = np.zeros(len(actual), dtype=bool)
    else:
        if isinstance(labels,pd.Series) and not labels.index.equals(actual.index):
            raise ValueError("Calibration labels must align to calibration index")
        y = np.asarray(labels)
        metrics(y, np.zeros(len(actual), dtype=bool))
        if not np.any(y == 1) or not np.any(y == 0):
            raise ValueError("Labeled calibration needs both normal and burst samples")
    trials = []
    for a,b,k,policy in product(alphas,betas,multipliers,adaptation_policies):
        config = dict(mode=mode,alpha=a,beta=b,threshold_multiplier=k,adaptation_policy=policy)
        result = BurstDetector(**config).fit(history,column).transform(calibration,column)
        scores = metrics(y,result.burst)
        mae = float(result.residual.abs().mean())
        trials.append(dict(**config, **scores, mae=mae,
                           target_met=scores["false_positive_rate"]<=target_fpr))
    if not trials:
        raise ValueError("Calibration grid is empty")
    def key(row):
        if labels is not None:
            return (-row["f05"],-row["precision"],row["false_positive_rate"],row["mae"])
        if row["target_met"]:
            return (0,row["mae"],row["false_positive_rate"])
        return (1,row["false_positive_rate"],row["mae"])
    trials.sort(key=key)
    names = ("mode","alpha","beta","threshold_multiplier","adaptation_policy")
    return {name:trials[0][name] for name in names}, pd.DataFrame(trials)
