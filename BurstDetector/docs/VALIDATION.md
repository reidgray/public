# Verification report

## Automated tests

Run python -m unittest discover -s tests -v from the repository root. See test-results.txt for the original detection validation result, and the logging integration tests for v0.2.0. Tests cover the figure example (threshold 7.996), hand-computed smoothing recurrences, equality/negative trend behavior, zero variance, independent filters, historical initialization, no current-sample leakage, adaptive policy differences, state reset, input immutability, datetime cadence/invalid values, chunk equivalence, three-port alignment, event gap and closure rules, calibration ranking, and confusion-matrix metrics.

## Synthetic holdout

Run python -m examples.demo. Seed 42, 720 regularly spaced minute observations. The detector is not given the labels while processing. History (240); separate labeled calibration (200); untouched holdout (280 samples, 42 injected burst samples grouped into four bursts). Each mode is tuned on calibration and then replayed chronologically to advance state before holdout. Output CSVs, each calibration grid, event tables and a plot are included in examples/output. See summary.json for exact configuration and metrics.

| Mode | TP | FP | FN | TN | Precision | Recall | F0.5 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Augustine | 42 | 86 | 0 | 152 | .3281 | 1.0 | .3791 | .3613 |
| Statistical | 42 | 0 | 0 | 238 | 1.0 | 1.0 | 1.0 | 0.0 |

The Augustine mode's high false-positive rate is a meaningful consequence of a signed trend threshold on this signal; it is not evidence of poor original SPOONS performance. The statistical mode's perfect result is on one synthetic generator, whose injected bursts are readily separable from baseline noise. Neither number is proof of real-world quality. Real event-level labeled validation, latency, sensitivity and robustness evaluation are still required.

## Performance

Run python -m examples.benchmark. The script processes 100,000 synthetic observations per run, three runs per detection mode, excluding training time and including output-frame construction. benchmark-results.json records actual local timing and platform. No GPU is required by this CPU implementation. Hardware and workload differences, additional filters, concurrency and integration will change throughput. The synthetic benchmark is not a production capacity guarantee.


## Logging integration (v0.2.0)

The original detection suite is retained, with separate tests/test_logging_integration.py coverage of both detection modes, both adaptation policies, streaming equivalence, preserved forecast state, stateless inputs, calibration rankings, sampled diagnostics, error sanitization, rotation/timestamps, failure recovery and no log storage in FATAL_ONLY. For configuration and confidentiality limitations see [LOGGING.md](LOGGING.md).

Local regression results on Python 3.12/Linux: 36 BurstDetector Python tests (24 original, 12 integration), 32 GlidePhaseLogger tests, 24 SmartCrossLinker Python tests, and four SmartCrossLinker Gatsby adapter tests passed. All nine generated synthetic demo artifacts (CSV, JSON and PNG) matched the pre-integration version byte for byte on this runtime. Locally built wheels for the three packages installed without resolving packages from PyPI, using existing numerical dependencies. These checks do not replace integration with a live broker or deployment-specific verification.


### Diagnostic overhead smoke benchmark

Two interleaved benchmark runs compared the original source with the integrated source using no logger, FATAL_ONLY, PRODUCTION, and DEVELOPMENT at default DEBUG sampling. Timing includes transform and event consume/flush; logger opening/closing and fit are excluded. See [logging-benchmark-results.json](logging-benchmark-results.json) for workloads, medians and ranges.

The controlled seven-run median wall times were:

| Configuration | 25,000 rows (seconds) | 2,000 rows / 500 batches (seconds) |
|---|---:|---:|
| Original | 0.326 | 1.034 |
| Integrated without logger | 0.391 | 1.114 |
| FATAL_ONLY | 0.369 | 1.114 |
| PRODUCTION | 0.341 | 1.098 |
| DEVELOPMENT (sampled) | 0.317 | 1.113 |

Timing ranges overlap, and the no-logger case itself was slower in this run. These noisy end-to-end measurements cannot establish the significance of a regression or speedup. An isolated no-op stage and sampler microbenchmark measured ~0.31 microseconds per invocation without a logger and ~0.92 microseconds in FATAL_ONLY; this excludes actual detection work and is not a latency SLA. Deployment-level workload, log storage and sustained-latency benchmarks remain necessary.
