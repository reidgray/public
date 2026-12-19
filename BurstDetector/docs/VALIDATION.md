# Verification report

## Automated tests

Run python -m unittest discover -s tests -v from the repository root. See test-results.txt for the actual captured result. Tests cover the figure example (threshold 7.996), hand-computed smoothing recurrences, equality/negative trend behavior, zero variance, independent filters, historical initialization, no current-sample leakage, adaptive policy differences, state reset, input immutability, datetime cadence/invalid values, chunk equivalence, three-port alignment, event gap and closure rules, calibration ranking, and confusion-matrix metrics.

## Synthetic holdout

Run python -m examples.demo. Seed 42, 720 regularly spaced minute observations. The detector is not given the labels while processing. History (240); separate labeled calibration (200); untouched holdout (280 samples, 42 injected burst samples grouped into four bursts). Each mode is tuned on calibration and then replayed chronologically to advance state before holdout. Output CSVs, each calibration grid, event tables and a plot are included in examples/output. See summary.json for exact configuration and metrics.

| Mode | TP | FP | FN | TN | Precision | Recall | F0.5 | FPR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Augustine | 42 | 86 | 0 | 152 | .3281 | 1.0 | .3791 | .3613 |
| Statistical | 42 | 0 | 0 | 238 | 1.0 | 1.0 | 1.0 | 0.0 |

The Augustine mode's high false-positive rate is a meaningful consequence of a signed trend threshold on this signal; it is not evidence of poor original SPOONS performance. The statistical mode's perfect result is on one synthetic generator, whose injected bursts are readily separable from baseline noise. Neither number is proof of real-world quality. Real event-level labeled validation, latency, sensitivity and robustness evaluation are still required.

## Performance

Run python -m examples.benchmark. The script processes 100,000 synthetic observations per run, three runs per detection mode, excluding training time and including output-frame construction. benchmark-results.json records actual local timing and platform. No GPU is required by this CPU implementation. Hardware and workload differences, additional filters, concurrency and integration will change throughput. The synthetic benchmark is not a production capacity guarantee.
