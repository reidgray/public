# GlidePhase Networks — BurstDetector

**GlidePhase Networks · Python reference implementation · v0.2.1**

A domain-independent, adaptive time-series module for complex event processing (CEP). Based on Reid Gray's 2014 project and Augustine et al.'s 2012 SPOONS Trend Monitor research. This is a new AI-assisted implementation.

The module answers **when did the signal become unusually high?** It does not determine why. A downstream event engine can correlate burst periods from query traffic, media complaints, service metrics, or any suitably sampled numerical signal.

## Architecture and tradeoffs

**Architectural drivers:** temporal causality and explainability; domain independence and composability; extensibility; adaptation to changing traffic; deterministic validation; predictable processing cost. The detector is a numerical component in a complex event-processing pipeline, not a data-ingestion service or an anomaly-response engine.

| Architectural driver | Design decision | Accepted tradeoff or constraint |
|---|---|---|
| Causal, explainable detection | Predict from previously assimilated samples, compare the current observation, then update. Expose the forecast, signed trend, residual scale, threshold, severity and flag separately. | No future-aware smoothing; initialization and forecast lag affect detection. Severity is a standardized residual, not an anomaly probability. |
| Research fidelity versus sensitivity control | Retain the original Augustine comparison as the default, including its signed-trend interpretation, and offer an explicitly separate Holt forecast plus prior residual-SD mode. | The original mode can flag equality on flat signals and has non-monotonic sensitivity when trend is negative; the statistical extension deliberately uses a different predicate, not a claimed reproduction of SPOONS. |
| Adaptability | Initialize on ordered historical data; offer continuous adaptation and exclusion of flagged samples, with incremental residual variance. | Continuous learning can absorb sustained peaks; exclusion freezes forecast and scale and may miss adaptation to permanent changes. Cumulative variance reacts slowly after long histories. |
| Extensibility and interoperability | Separate forecasting behind the structural `IFilter` protocol, stateless comparison (including the three-port interface), adaptive orchestration and optional event aggregation. | Upstream code owns extraction, resampling and causal alignment; downstream code owns event correlation and response. No broker adapter, checkpoint/replay protocol or asynchronous scheduler is implemented in this release. |
| Throughput and bounded state | Use linear-time processing with constant-size built-in model and event state per signal. Support incremental chunks; aggregate intervals separately from immediate observation flags. | Batch validation and tabular output still require memory proportional to chunk size. Instances are mutable and not thread safe; parallelize independent signals externally. A configurable aggregation gap can delay event closure. |
| Reproducibility and input integrity | Enforce finite numeric, regularly sampled input and chronological history/calibration/holdout partitions; calibrate against explicit labeled or normal-only objectives. | Invalid cadence or missing data must be repaired upstream; parameter search costs grow with the grid. Synthetic sample-level scores are not production or event-level accuracy guarantees. |
| Operational performance and confidentiality | Inject the shared GlidePhaseLogger at the application boundary; sample high-frequency DEBUG batch events and log only aggregate operational metrics, not observations. | Diagnostics intentionally omit per-sample detail and cannot serve as an anomaly-alert transport or checkpoint. Application callers retain exception handling and lifecycle responsibility. |

These decisions preserve the original comparison interface while supporting independent extensions and causal incremental processing. See [architecture and mathematics](docs/ARCHITECTURE.md), [design decision log and requirements traceability](docs/DESIGN_DECISIONS.md), [logging design](docs/LOGGING.md) and [validation results](docs/VALIDATION.md) for the underlying records.

## Pipeline

```mermaid
flowchart TD
    H[Historical time series] --> I[Initialize forecasts and residual statistics]
    I --> F[Independent forecasting filter]
    A[Incoming numerical observation] --> D[Stateless comparison]
    F -->|Previous EWMA, trend and forecast| D
    R[Prior residual standard deviation] --> D
    D --> O[Observation indicators and severity]
    O --> E[Separate event aggregator]
    E --> C[Downstream CEP engine]
    D -->|After comparison: accept or exclude| U[Adaptive update]
    A --> U
    U --> F
    U --> R
```

The comparison can also be called directly from three upstream input ports with detect_frames. It has no dependency on a specific data collection service, message broker, or CEP engine.

## Install and run

Python 3.10+, pandas, NumPy, and the sibling GlidePhaseLogger package (>=0.3.1, <0.4). The example plotting script optionally uses Matplotlib. From the BurstDetector directory in the repository:

```bash
python -m venv .venv
# macOS/Linux; on Windows use .venv/Scripts/activate instead
source .venv/bin/activate
python -m pip install -e ../GlidePhaseLogger -e ".[examples]"
python -m unittest discover -s tests -v
python -m examples.demo
python -m examples.benchmark
```

If dependencies (including GlidePhaseLogger) are installed already, the commands also work from the extracted project root without installation. No network service or API key is required to run the detector. GlidePhaseLogger does not need to be published to PyPI; install it locally from the sibling directory or a versioned wheel.

## Quick start

```python
import pandas as pd
from burst_detector import BurstDetector, aggregate_events

history = pd.Series([98, 100, 102, 99, 100, 101, 99, 100],
                    index=pd.RangeIndex(8), name="requests")
incoming = pd.Series([101, 102, 180, 240, 190, 102, 100],
                     index=pd.RangeIndex(8, 15), name="requests")

detector = BurstDetector(
    mode="statistical",  # "augustine" is the original-predicate default
    alpha=0.2,
    beta=0.1,
    threshold_multiplier=3,
    adaptation_policy="exclude_bursts",  # continuous is the default
)
detector.fit(history)
rows = detector.transform(incoming)
events = aggregate_events(rows, "requests", signal_id="api_requests")
print(rows[["requests", "predicted", "threshold", "burst", "severity"]])
print(events)
```

Use a realistically long, representative history for production calibration. Three historical observations is only a computational minimum, not a recommended training period.

### Operational logging

Logging is opt-in for library callers. Create one shared logger per application/session and inject it into the detector, calibration, three-port adapter and/or aggregator as appropriate. Only the application owns the logger lifecycle. For a production job with no log storage:

```python
from burst_detector import create_logger

logger = create_logger(profile="FATAL_ONLY")

def process():
    detector = BurstDetector(mode="statistical", logger=logger).fit(history)
    rows = detector.transform(incoming)
    events = aggregate_events(rows, "requests", logger=logger)
    # Send results to the application's event consumer, not to the logger.
    return 0

raise SystemExit(logger.run(process))
```

With FATAL_ONLY, successful operations create no diagnostics and fatal failures produce a minimal sanitized stderr record without log/recovery files. The demo now defaults to STANDARD (INFO/stderr), and the benchmark defaults to FATAL_ONLY. Both accept severity, detail, destination, timestamp, rotation, recovery and sampling controls:

```bash
python -m examples.demo --log-profile DEVELOPMENT --log-destination BOTH \
  --log-dir logs --log-max-lines 1000 --log-every-n-batches 100
python -m examples.benchmark --log-profile FATAL_ONLY
```

See [Logging integration](docs/LOGGING.md) for the full event catalog, controls and confidentiality boundary. API exceptions still propagate to callers; use the protected outer run boundary or your own secure exception handling. A detected burst is application data, **not** a logger severity or process failure.

### Detection modes

| Mode | Rule | Notes |
|---|---|---|
| augustine (default) | actual ≥ previous single EWMA + k × previous signed Holt trend | Literal comparison from the paper with explicit trend interpretation; k is integer 1–15. |
| statistical | actual > previous Holt forecast + k × prior residual sample SD | Statistical extension; k is any positive integer; recommended starting point for noisy signals. |

**Important:** The signed trend term can be zero or negative, so a larger k is not guaranteed to reduce detections in Augustine mode. Equality also flags a flat constant signal. These are properties of the implemented research predicate, not silently corrected. For statistical detection, equality is normal. Severity is (actual - forecast) / prior_residual_std and is missing (NaN) when that scale is zero. It is a standardized residual, not a calibrated probability.

### Adaptation policies

- continuous (default): after classification, assimilate every observation into the filter and residual statistics.
- exclude_bursts: freeze both filter and residual statistics on flagged samples; time still advances. This preserves transient anomalies but can prevent adaptation to a permanent change in level. No automatic reset is implemented.

### Independent three-port pipeline interface

Each filter output must be aligned to the target observation timestamp and computed from preceding samples only. This is the original detector boundary; the adaptive class above is a convenience orchestrator.

```python
from burst_detector import detect_frames
import pandas as pd

actual = pd.DataFrame({"requests": [12.498]}, index=[10])
smooth = pd.DataFrame({"ewma": [3.11]}, index=[10])
trend = pd.DataFrame({"trend": [2.443]}, index=[10])
rows = detect_frames(actual, smooth, trend,
    actual_column="requests", smooth_column="ewma", trend_column="trend",
    residual_std=1.0, threshold_multiplier=2)
assert rows.burst.iloc[0]
assert abs(rows.threshold.iloc[0] - 7.996) < 1e-9
```

The values are from Figure 2 of the functional specification; residual SD is illustrative. Supply an optional forecast_column in the trend port if the external forecast differs from smooth + trend. External callers own the forecasting state and are responsible for temporal causality.

### Incremental processing

Call transform on each consecutive nonempty chunk; it returns one row per observation immediately. Maintain one instance per signal. Aggregate event rows separately, keeping an aggregator alive across chunks:

```python
from burst_detector import EventAggregator

detector.fit(history)
agg = EventAggregator(max_gap=1, signal_id="api_requests")
for chunk in (incoming.iloc[:3], incoming.iloc[3:]):
    rows = detector.transform(chunk)
    closed_events = agg.consume(rows, "requests")
    # Send rows immediately; send closed_events to the CEP engine.
remaining = agg.flush()  # call once when the input stream ends
```

Flush finalizes an open event at the last flagged timestamp and closes the aggregator. A new instance is needed for a new stream.

### Calibration

Use separate chronologically ordered history, calibration and holdout sets, preserving the original sample index (do not reset indexes per split).

```python
from burst_detector import calibrate, metrics
# history, calibration, validation: sequential DataFrames with requests column
# calibration and validation additionally have binary label column.
best, trials = calibrate(history, calibration, column="requests",
                         labels=calibration["label"], mode="statistical")
detector = BurstDetector(**best).fit(history, "requests")
detector.transform(calibration, "requests")  # replay to advance state
validation_rows = detector.transform(validation, "requests")
print(metrics(validation["label"], validation_rows["burst"]))
```

Omit labels only when the calibration slice is representative normal data. In that case calibration attempts to meet a target false-positive rate (default 1%); if no configuration meets it, the returned table explicitly reports target_met=False. Normal-only calibration cannot measure recall and may favor insensitive models. Do not use holdout results to select parameters without reserving a new holdout.

## Example results

The bundled deterministic example (examples/output/) simulates 720 minute-level traffic samples with noise, drift, periodic variation and seven injected bursts. It uses the first 240 samples to initialize, the next 200 to calibrate, and the final 280 as a held-out chronological validation set. Each mode is calibrated separately. These are synthetic sample-level scores, not replicated Netflix results.

| Mode | Precision | Recall | F0.5 | False-positive rate | Aggregated events |
|---|---:|---:|---:|---:|---:|
| Augustine | 32.81% | 100% | 0.379 | 36.13% | 44 |
| Statistical | 100% | 100% | 1.000 | 0% | 4 |

![Synthetic holdout comparison](examples/output/holdout_comparison.png)

The statistical result is deliberately easy to interpret on this synthetic dataset; it does not establish production accuracy. No actual Netflix data was used.

## Documentation and provenance

- [Architecture and mathematical design](docs/ARCHITECTURE.md)
- [API and schema reference](docs/API.md)
- [Design decisions and requirements traceability](docs/DESIGN_DECISIONS.md)
- [Validation results](docs/VALIDATION.md)
- [Research references](docs/REFERENCES.md)
- [Original functional specification](reference/BurstDetector.docx) — included with permission stated by its author.

## License

The Python implementation and new accompanying project documentation, examples, tests, and generated synthetic data are available under the [MIT License](LICENSE). Copyright (c) 2026 Reid F. Gray (GlidePhase Networks).

The original 2013 functional specification in the reference directory is included for reference with permission stated by its author; it is **not** relicensed under MIT. Verify that permission covers public redistribution before publishing it. The cited research paper is not distributed here. Third-party dependencies retain their respective licenses.
