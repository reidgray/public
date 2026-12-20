"""Stateless detector and three-port tabular interface."""
from dataclasses import dataclass, asdict
from numbers import Integral
import math
import numpy as np
import pandas as pd
from .filters import Prediction
from .diagnostics import stage, row_count

OUTPUT_COLUMNS = ("smooth", "trend", "predicted", "residual_std", "threshold",
                  "residual", "severity", "excess", "burst", "mode")


def validate_config(mode, multiplier, adaptation_policy=None):
    if mode not in ("augustine", "statistical"):
        raise ValueError("mode must be 'augustine' or 'statistical'")
    if isinstance(multiplier, bool) or not isinstance(multiplier, Integral) or multiplier < 1:
        raise ValueError("threshold_multiplier must be a positive integer")
    if mode == "augustine" and multiplier > 15:
        raise ValueError("Augustine threshold_multiplier must be in 1..15")
    if adaptation_policy is not None and adaptation_policy not in ("continuous", "exclude_bursts"):
        raise ValueError("Unknown adaptation_policy")


def series(data, column=1):
    """Resolve string name or one-based integer column selector, without mutation."""
    if isinstance(data, pd.Series):
        if column != 1 and column != data.name:
            raise KeyError(f"Column not found: {column!r}")
        s = data
    elif isinstance(data, pd.DataFrame):
        if not data.columns.is_unique:
            raise ValueError("Column headings must be unique")
        if isinstance(column, Integral) and not isinstance(column, bool):
            if not 1 <= column <= len(data.columns):
                raise KeyError(f"One-based column index out of range: {column}")
            s = data.iloc[:, column-1]
        elif isinstance(column, str) and column in data.columns:
            s = data[column]
        else:
            raise KeyError(f"Column not found: {column!r}")
    else:
        raise TypeError("Expected a pandas DataFrame or Series")
    if s.empty:
        raise ValueError("No input data found")
    if (not pd.api.types.is_numeric_dtype(s.dtype)
            or pd.api.types.is_bool_dtype(s.dtype)
            or pd.api.types.is_complex_dtype(s.dtype)):
        raise ValueError("Selected column must contain real numeric observations")
    values = s.to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all():
        raise ValueError("Missing or non-finite observations; preprocess upstream")
    return pd.Series(values, index=s.index, name=s.name)


def cadence(index, expected=None, previous=None):
    """Require strictly increasing, evenly spaced numeric or DatetimeIndex."""
    if index.hasnans or not index.is_unique or not index.is_monotonic_increasing:
        raise ValueError("Index must be non-missing, unique, and strictly increasing")
    if not (isinstance(index, pd.DatetimeIndex) or
            (pd.api.types.is_numeric_dtype(index.dtype)
             and not pd.api.types.is_bool_dtype(index.dtype)
             and not pd.api.types.is_complex_dtype(index.dtype))):
        raise ValueError("Use a numeric sample index or DatetimeIndex")
    if not isinstance(index, pd.DatetimeIndex) and not np.isfinite(index.to_numpy()).all():
        raise ValueError("Index must contain finite values")
    diffs = [b-a for a, b in zip(index[:-1], index[1:])]
    if previous is not None:
        try:
            diffs.insert(0, index[0]-previous)
        except (TypeError, ValueError) as e:
            raise ValueError("Index type differs from fitted data") from e
    step = expected if expected is not None else (diffs[0] if diffs else None)
    for d in diffs:
        if isinstance(d, (pd.Timedelta, np.timedelta64)) != isinstance(step, (pd.Timedelta, np.timedelta64)):
            raise ValueError("Index type differs from fitted data")
        equal = d == step if isinstance(d, (pd.Timedelta, np.timedelta64, Integral)) else math.isclose(d, step, rel_tol=1e-9, abs_tol=0)
        if not equal or d <= (pd.Timedelta(0) if isinstance(d, pd.Timedelta) else 0):
            raise ValueError("Inconsistent sampling cadence or noncontiguous batch")
    return step


@dataclass(frozen=True)
class Observation:
    smooth: float
    trend: float
    predicted: float
    residual_std: float
    threshold: float
    residual: float
    severity: float
    excess: float
    burst: bool
    mode: str


def compare(actual: float, prediction: Prediction, residual_std: float,
            *, mode="augustine", threshold_multiplier=3) -> Observation:
    """Pure comparison of one observation with a causal upstream prediction."""
    validate_config(mode, threshold_multiplier)
    s, b, f = prediction.smooth, prediction.trend, prediction.forecast
    if not all(math.isfinite(x) for x in (actual, s, b, f, residual_std)) or residual_std < 0:
        raise ValueError("Inputs must be finite and residual_std nonnegative")
    if mode == "augustine":
        threshold = s + threshold_multiplier * b
        burst = actual >= threshold  # published predicate, including equality
    else:
        threshold = f + threshold_multiplier * residual_std
        burst = actual > threshold  # strict: constant zero-variance baseline is normal
    residual = actual - f
    excess = actual - threshold
    severity = residual / residual_std if residual_std > 0 else math.nan
    if not all(math.isfinite(x) for x in (threshold, residual, excess)) or (residual_std > 0 and not math.isfinite(severity)):
        raise ValueError("Numeric overflow in comparison")
    return Observation(s, b, f, residual_std, threshold, residual, severity, excess, bool(burst), mode)


def append_results(data, observations):
    frame = data.to_frame() if isinstance(data, pd.Series) else data.copy(deep=True)
    overlap = set(frame.columns).intersection(OUTPUT_COLUMNS)
    if overlap:
        raise ValueError(f"Input contains reserved output columns: {sorted(overlap)}")
    result = pd.DataFrame([asdict(o) for o in observations], index=frame.index,
                          columns=OUTPUT_COLUMNS)
    return pd.concat([frame, result], axis=1)


def detect_frames(actual, smoothed, trending, *, actual_column=1,
                  smooth_column=1, trend_column=1, forecast_column=None,
                  residual_std, mode="augustine", threshold_multiplier=3, logger=None):
    """Three ports: all indexes must match; predictions already aligned to target t.

    Upstream filters must supply only information through t-1. If forecast_column
    is omitted, smooth + trend is used for severity and statistical prediction.
    residual_std is a nonnegative scalar or aligned Series (available before t).
    """
    return stage(logger, "DEBUG", "BD-1300", "BD-1301", "BD-4004",
                 _detect_frames, actual, smoothed, trending, actual_column=actual_column,
                 smooth_column=smooth_column, trend_column=trend_column,
                 forecast_column=forecast_column, residual_std=residual_std,
                 mode=mode, threshold_multiplier=threshold_multiplier, measure=row_count)


def _detect_frames(actual, smoothed, trending, *, actual_column, smooth_column,
                   trend_column, forecast_column, residual_std, mode, threshold_multiplier):
    validate_config(mode, threshold_multiplier)
    a, s, b = (series(actual, actual_column), series(smoothed, smooth_column),
               series(trending, trend_column))
    f = series(trending, forecast_column) if forecast_column is not None else s+b
    sd = (series(residual_std, residual_std.name if isinstance(residual_std.name, str) else 1)
          if isinstance(residual_std, pd.Series) else pd.Series(float(residual_std), index=a.index))
    for other in (s, b, f, sd):
        if not a.index.equals(other.index):
            raise ValueError("Input ports must have identical target-time indexes")
    cadence(a.index)
    return append_results(actual, [compare(x, Prediction(y,z,p), t, mode=mode,
                                           threshold_multiplier=threshold_multiplier)
                                   for x,y,z,p,t in zip(a,s,b,f,sd)])
