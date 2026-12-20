# Changelog

## 0.2.1

- Require GlidePhaseLogger 0.3.1+ and use shared configuration/boundary.
- Preserve example program return statuses; protect dependency initialization with a stdlib-only bootstrap.
- Retain detection and aggregation behavior and sampled instrumentation; add release-audit regression tests.


## 0.2.0

- Integrate the reusable GlidePhaseLogger 0.3.x as a separate versioned dependency.
- Add opt-in injected logging to historical fit, adaptive transform, three-port comparison, event aggregation and calibration; preserve detection outputs and original API exceptions.
- Sample high-frequency DEBUG batch diagnostics with a constant-space per-instance counter. Keep per-observation comparison/filter/update paths free of log calls and calibration diagnostics at grid level.
- Add trusted event IDs, bounded aggregate workload metrics and sanitized failure handling without observation, signal identity, data timestamp, prediction, label, burst count, model configuration or exception text.
- Protect example entry points with independent severity/detail/destination controls, rotation, recovery, timestamp and FATAL_ONLY. Demo defaults to STANDARD; benchmark defaults to FATAL_ONLY. Existing stdout JSON/CSV/result data is unchanged.
- Add logging integration regression tests and document operational/security limits.

## 0.1.0

Initial independent adaptive burst detection, three-port comparison, streaming event aggregation and chronological calibration implementation.
