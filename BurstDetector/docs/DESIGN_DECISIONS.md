# Design decision log and traceability

| ID | Decision | Rationale/status |
|---|---|---|
| DD-001 | Python / pandas | Agreed language; DataFrame replaces .NET DataTable. |
| DD-002 | Separate filter, comparison and event aggregation | Original modular design; IFilter protocol and three-port API preserve independence. |
| DD-003 | Historical warm-up | Agreed; first sample initializes levels, initial trend zero, minimum three samples. |
| DD-004 | Adaptive model | User approved; predict/compare before updating. |
| DD-005 | Continuous default; exclude_bursts option | User approved; rejected points freeze both forecasts and scale. |
| DD-006 | Augustine predicate default | User approved; literal >= and integer 1–15. |
| DD-007 | Statistical extension | User approved; prior Holt forecast plus residual-SD multiplier, strict >. |
| DD-008 | Signed Holt trend interpretation | Implementation decision due to source ambiguity; not guaranteed monotone for falling trends. |
| DD-009 | Target-time alignment using last assimilated state | Implementation decision to avoid double lag; external port alignment explicit. |
| DD-010 | Observation output plus independent interval aggregator | Proposed architecture accepted in discussion; gap tolerance configurable, default 0. |
| DD-011 | Historical forecast-error SD plus online Welford updates | Extension interpreting requirement 6; zero scale produces missing severity. |
| DD-012 | Chronological train/calibration/holdout, labeled F0.5 or normal-only FPR | Proposed calibration strategy adopted; sample-level, not paper's event-level evaluation. |
| DD-013 | Strict cadence and finite numeric-only inputs | Fail fast; leave missing-data repair and signal extraction to upstream modules. |
| DD-014 | Python exceptions, no implicit logging | Deliberate migration from original DLL runner conventions; opt-in logging in v0.2.0 preserves this exception contract. |
| DD-015 | Sequential one-instance-per-signal, bounded state | No async runtime or thread safety; external orchestration required. |
| DD-016 | Initial defaults alpha=.2, beta=.1, k=3 | Engineering starting point; not validated general-purpose optima. |
| DD-017 | Research attribution and original spec inclusion | User confirmed permission to include spec. Cite, do not redistribute, conference paper. |
| DD-018 | Reuse GlidePhaseLogger through injection | One independently versioned package; logger ownership remains at the application boundary. |
| DD-019 | Sample DEBUG batches, not observations | Constant-space per-instance counters; no diagnostic work in the sample loop; no per-candidate calibration logging. |
| DD-020 | Separate detector output from diagnostic severity | A burst is data, not an application fault. Log safe workload counts only; recoverable API errors remain ERROR and terminal failures are CRITICAL. |

## Functional requirements traceability

| Original requirement | Implementation | Automated evidence |
|---|---|---|
| 1. Ease of use | BurstDetector.fit/transform; README quickstart | Pipeline and example tests; user usability not formally evaluated |
| 2. Name or index columns | core.series one-based selector | test_inputs_not_mutated_and_selectors |
| 3. Flag each point | append_results; transform; detect_frames | test_batch_stream_equivalence_both_modes_and_policies, test_three_ports |
| 4. Replaceable smoothing/trending | IFilter; factory; independent external ports | test_custom_filter, test_hand_calculated, test_three_ports |
| 5. Threshold multiplier | core.compare; validate_config | test_specification_figure, test_positive_multiplier_monotonic, test_signed_trend_and_equality; original-mode negative-trend exception documented |
| 6. Standardized deviation/severity | ResidualStats; Observation.severity | test_state_moments, test_statistical_strict_and_zero |
| Three ports | detect_frames with explicit aligned target-time histories | test_three_ports |
| Deterministic and no input mutation | Pure core, explicit state initialization | test_refit, test_inputs_not_mutated_and_selectors |
| IsBlocking=False | Incremental chunks, no wait for future samples | test_batch_stream_equivalence_both_modes_and_policies; calls synchronous, no async engine |
| Error conditions | ValueError, KeyError, RuntimeError, TypeError | test_invalid, test_invalid_input_does_not_advance |
| Single table output | transform and detect_frames return one augmented table | test_three_ports |
| Logging / standard error | Caller-directed exceptions plus optional shared diagnostics and protected example entry points | See DD-014 and DD-018–020; test_logging_integration.py |
| Scaling and performance | O(n) built-in processing; benchmark script | Local throughput benchmark, not deployment guarantee |

## Future work

Checkpointable state; event-level precision, recall and onset delays on real labeled signals; daily/weekly seasonal filters; configurable scale floor or forgetting; multi-tenant scheduling and broker adapter; robust monitoring of concept drift; exact comparison to an archived reference implementation if one becomes available. No requirements are set for hard real-time latency, production throughput, SLA, resource limits, or regulatory compliance.
