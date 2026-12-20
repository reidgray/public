# Architecture and mathematics

## Architectural drivers

| Driver | Design response |
|---|---|
| Composability and interoperability | Pure comparison, tabular three-port adapter, adaptive orchestration, independent aggregation |
| Domain independence | Numeric measurements keyed by sample index or timestamp; raw-log interpretation and aggregation are upstream |
| Extensibility | Structural IFilter protocol, pluggable filter factory, two explicitly named detection modes |
| Temporal causality | Predict and compare before assimilating the current observation |
| Adaptability | Historical initialization plus selectable online update policy |
| Explainability | Explicit smooth, signed trend, forecast, scale, threshold, residual, severity and flag output |
| Determinism/testability | No RNG in detector; deterministic calibration ordering and isolated tests |
| Performance/scalability | Constant-size model and event state per signal for built-in filters; linear work per sample sequence |

The module prioritizes causal detection over retrospective smoothing. It must not read the future to improve an earlier answer.

## Mathematical model

Let x[t] be actual observation t. Let S[t-1], L[t-1], B[t-1] denote the state **after** assimilating the last observation, not a future value. The one-step Holt forecast is F[t] = L[t-1] + B[t-1].

After the detection decision at t, if adaptation accepts the sample, apply:

```text
S[t] = alpha * x[t] + (1 - alpha) * S[t-1]
L[t] = alpha * x[t] + (1 - alpha) * (L[t-1] + B[t-1])
B[t] = beta * (L[t] - L[t-1]) + (1 - beta) * B[t-1]
```

Here 0 < alpha,beta < 1. Separate simple EWMA and Holt level states are kept because their recurrences are different. They initialize to x[0], B[0]=0. This is a documented indexing convention equivalent to labelling the source smoothing recurrence by the last assimilated observation rather than the forecast target. It avoids accidentally delaying the estimate an extra interval when the original document uses t−1 in both smoothing and detection. It is **not** a claim about hidden SPOONS implementation details.

### Mode A: original comparison (default)

```text
H[t] = S[t-1] + k * B[t-1]
burst[t] = x[t] >= H[t]
```

The comparison is the published Trend Monitor predicate (Augustine et al., p.17). The source describes a double exponential smoother but does not unambiguously define which output constitutes trendVal. We interpret it as signed B, the trend component, rather than the doubly smoothed level or forecast. The source figure's supplied values yield 3.11 + 2 * 2.443 = 7.996, and 12.498 is flagged.

The original integer k range 1–15 is enforced. With negative B, increasing k decreases H. With B=0, equality triggers a burst. This conflicts with the specification's general aspiration of monotonic sensitivity control; we retain equality and signed trend to avoid silently changing the predicate. The statistical mode below resolves that trade-off for users needing monotonic sensitivity at a fixed model state. Across an adaptive sequence, threshold choices can alter state under exclusion. No claim of bit-for-bit reproduction of SPOONS is made.

### Mode B: statistical extension

```text
e[t] = x[t] - F[t]
sd[t] = sample standard deviation of accepted residuals from times < t
H[t] = F[t] + k * sd[t]
burst[t] = x[t] > H[t]
severity[t] = e[t] / sd[t]  (undefined if sd[t] == 0)
excess[t] = x[t] - H[t]
```

The strict comparison avoids classifying a constant signal as a burst solely because its residual SD is zero. Any positive deviation then flags. The scale is based on **forecast errors**, not on the standard deviation of raw traffic. The variance uses Welford's online sample variance (n−1 denominator). The mean of residuals is tracked for variance, not subtracted from the residual in the threshold. Thus severity is a residual in units of prior SD, not a mean-centered z-score or normal-probability statement. For Augustine mode these same forecast and severity fields are provided for comparability, even though its threshold is not based on F[t].

## Training and adaptation

History is assumed representative, ordered and already sampled. Fit initializes on the first point, computes out-of-sample-in-time one-step residuals for all subsequent points, and updates using all history. It needs at least three measurements for two residuals. No automatic trimming, imputation, seasonality or outlier classification occurs; the specification's upstream data cleaning workflow is appropriate.

At run time:
1. Snapshot prediction and residual SD.
2. Compare actual with the selected threshold; emit a result.
3. Apply the update policy to the current observation and error.
4. Advance timestamp; repeat.

Continuous adaptation includes burst samples and can absorb sustained high demand. Exclusion skips both level/trend and residual state updates on burst samples. It does not project the trend repeatedly through a gap; it freezes state. A persistent step change may require explicitly refitting or changing policy. Cumulative residual variance adapts slowly after large histories; rolling or forgetting-factor scale estimation could be added later.

## Event building

Events group flagged samples, not arbitrary peaks. With max_gap=N, at most N normal intervening samples are bridged if another flagged sample arrives. Emit closure after N+1 consecutive normal samples or explicit end-of-stream flush. Start/end are inclusive flagged timestamps; trailing gaps are excluded. Peak time is earliest maximum actual, peak severity is largest defined severity (potentially a different timestamp), mean and count include flagged observations only; gap count counts bridged normals. There is no minimum event length or hysteresis. Events may be emitted later than their last flagged time; observation flags do not wait for aggregation.

The event aggregator is separate from model state and optional. A downstream engine decides whether overlapping intervals are meaningful. A burst does not itself authorize autoscaling, caching, or declare an outage.

## Processing constraints and trade-offs

- With default filters, inference is O(n) time, O(1) model state per signal. Tabular output and up-front array validation use O(n) memory. Incremental bounded chunks constrain temporary storage. Calibration is O(grid size × (history + calibration)).
- No actual async scheduler is implemented: nonblocking means sample-by-sample availability in the pipeline sense, not asynchronous I/O or a thread guarantee. The batch calls are synchronous.
- Strict regular sampling across batch boundaries. Upstream code must resample, fill gaps intentionally, and resolve duplicate or out-of-order timestamps. Numeric indexes are treated as sample positions; datetime indexes preserve timezone information. No missing/non-finite or complex data accepted.
- Instances are mutable and not thread safe; parallelize independent signals externally. No durable checkpoints, retry/transaction semantics, replay reconciliation or live broker adapters in this release. Input validation is performed before processing a batch, but runtime arithmetic/custom-filter exceptions can leave state partially advanced; discard and refit/replay in that case.
- Input frames are not mutated. No default logging to stdout/stderr from library methods; applications may inject a shared logger, handle Python exceptions and choose logging profiles. This intentionally differs from the original DLL runner conventions.


## Diagnostic architecture (v0.2.0)

GlidePhaseLogger is an independently versioned sibling package shared with SmartCrossLinker. Only BurstDetector-specific event definitions and lightweight stage instrumentation belong here. No diagnostic calls occur in the per-observation comparison, update, or event aggregation loop. The detector and aggregator sample DEBUG batches with one constant-space counter per instance; error diagnostics bypass sampling. Calibration emits one stage summary instead of logging each grid-search candidate. Severity and detail controls are independent; production fatal-only operation does not require log storage.

Logging is not a checkpoint, event stream, anomaly alert transport, or transactional mechanism. A burst does not imply an application fault. Only a terminal application failure is CRITICAL. The model and event aggregator remain independent and mutable; each is operated by one caller at a time. The outer application owns logger initialization, shutdown, and the protected execution boundary. Never share a logger across forked processes. See [logging specification](LOGGING.md) for details.
