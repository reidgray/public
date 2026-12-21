# API and data contract

Public API from burst_detector. All examples assume one numeric measurement per regularly spaced interval; numeric or datetime index is the time key. Use a Series or DataFrame. A string selector means exact column name; an integer selector is **one-based** (1 is the first column). Select a numeric dtype, not strings containing numbers. Nonempty inputs must contain finite real numbers. A collision with a reserved result column is an error. Extra input columns are preserved.

## BurstDetector

BurstDetector(mode="augustine", alpha=0.2, beta=0.1, threshold_multiplier=3, adaptation_policy="continuous", filter_factory=None, logger=None, log_every_n_batches=100)

Defaults are engineering starting points, not paper-derived optimal values. Constructor checks mode, coefficients, and multiplier (positive integer, at most 15 in Augustine mode). fit(historical_data, column=1) resets and initializes state and returns self. transform(incoming_data, column=1) consumes the next strictly contiguous chronological batch and returns a new DataFrame with one result per observation. A one-row chunk is valid. A new model per signal is required. Fit must precede transform; transform is stateful (not a scikit-learn pure transform).

A custom zero-argument factory must return a fresh filter implementing the structural IFilter protocol: initialize(first: float), predict() -> Prediction, update(actual: float). Prediction is immutable and has smooth, trend and forecast components. Predict is required to be non-mutating; update must be causal. Factory owns filter coefficients. Custom implementations are responsible for sensible numerical behavior. The default filter uses separate EWMA and Holt recurrences.

## Stateless comparison

compare(actual, prediction, residual_std, *, mode="augustine", threshold_multiplier=3) returns an immutable Observation with the fields below. Inputs must be finite; residual_std nonnegative. An undefined severity is NaN. The caller must supply a prior-only residual SD and prediction.

detect_frames(actual, smoothed, trending, *, actual_column=1, smooth_column=1, trend_column=1, forecast_column=None, residual_std, mode="augustine", threshold_multiplier=3, logger=None): accepts three tabular inputs with identical regular target-time indexes. The smoothed and trend columns at target t must already be computed from observations through t−1. No internal shifting, training, or adaptation. A scalar or aligned numeric Series supplies residual SD. Optional forecast_column selects an independent one-step forecast from the trending table; otherwise smooth+trend is used. To reproduce the built-in Holt statistical forecast, supply its level+trend explicitly. Input actual table is returned with the following columns appended.

| Field | Type | Meaning |
|---|---|---|
| smooth | float | Single smoothing estimate |
| trend | float | Signed trend input |
| predicted | float | One-step forecast for residuals/statistical mode |
| residual_std | float | Prior forecast-error sample SD |
| threshold | float | Selected mode's decision threshold |
| residual | float | Actual minus predicted |
| severity | float | Residual divided by prior residual SD; NaN if undefined |
| excess | float | Actual minus threshold |
| burst | bool | Detection flag |
| mode | str | augustine or statistical |

NaN severity is serialized as an empty CSV field. Callers producing strict JSON should map missing values to null.

## Event aggregation

aggregate_events(rows, actual_column=1, *, max_gap=0, signal_id=None, logger=None): stateless batch convenience, returning a new table. EventAggregator(max_gap=0, signal_id=None, *, logger=None, log_every_n_batches=100) supports incremental consume(rows, actual_column=1) and flush(). Multiple consume calls must form a regular, contiguous stream in one detection mode. Empty event outputs preserve column names. Flush terminates aggregation. The detector itself is independent of event grouping.

| Field | Meaning |
|---|---|
| signal_id | User-supplied signal identity, optional |
| event_type | "burst" |
| start, end | First and last flagged sample timestamps (inclusive) |
| peak_time, peak_value | Timestamp/value of maximum actual (first tie) |
| peak_severity | Maximum defined standardized residual among flagged samples |
| sample_count | Number of flagged samples |
| gap_count | Number of bridged normal samples |
| mean_value | Mean actual over flagged samples only |
| mode | Detection mode |

## Calibration

calibrate(history, calibration, *, column=1, labels=None, mode="augustine", alphas=(.1,.2,.4), betas=(.05,.1,.2), multipliers=(1,2,3,5,8,12,15), adaptation_policies=("continuous","exclude_bursts"), target_fpr=.01, logger=None) returns (best constructor kwargs, ranked DataFrame). Every candidate refits history, then processes calibration without looking at its future or labels for decisions. Labeled calibration maximizes sample-level F0.5, then precision, then minimizes false-positive rate and mean absolute residual. Both classes must be represented. Without labels, all calibration observations are assumed normal. Prefer candidates meeting target FPR, lowest MAE then FPR; if none meet target, minimize FPR then MAE. Exact ties preserve grid enumeration order. Trial table includes parameters, sample confusion counts, precision, recall, F0.5, FPR, MAE and target_met. An unseen chronological validation set is required for credible accuracy estimates.

metrics(labels,predictions) accepts aligned Series or equally sized 1-D binary arrays. Reports TP, FP, FN, TN, precision, recall, F0.5, false_positive_rate. Precision/recall with zero denominator return zero; FPR without any normals is NaN. Metrics are sample-level rather than event-level.

## Error handling

- ValueError: bad shape/content, empty input, unsupported numeric data, invalid configuration, missing or irregular times, reserved column collisions.
- KeyError: unmatched selector or missing event input field.
- RuntimeError: uninitialized detector/filter or consumed closed aggregator.
- TypeError: unsupported table type.

These exceptions correspond to the original specification's error categories in idiomatic Python. There is no direct DLL runner compatibility or implicit network I/O. Library diagnostics are opt-in; when no logger is provided, the methods do not emit logs.


## Logging

create_logger(**options) returns an independent GlidePhaseLogger instance with the trusted BurstDetector event catalog. Inject it using the optional keyword-only logger argument. log_every_n_batches is a positive integer (default 100) for DEBUG tracing of adaptive transform and streaming consume calls. When DEBUG is enabled, each instance records the first attempted batch then every Nth interval (1, 101, 201, ... for N=100); failures bypass sampling. Fit resets the detector sampling counter. Calibration emits stage-level events only, not per trial. compare and metrics remain pure/diagnostic-free.

No application method owns or closes the supplied logger. It may open lazily at the first enabled event. Expected or unexpected API exceptions are logged as fixed ERROR events when enabled and then re-raised unchanged; a protected outer logger.run boundary is needed to turn an uncaught failure into a sanitized CRITICAL diagnostic and nonzero status. See [Logging integration](LOGGING.md) for configuration, data boundaries, and operational limitations.
