# Functional requirements and traceability

Derived from the capabilities described in Reid Gray's historical *Windows Media Swamper User Guide*. The source guide is not redistributed with the software. Page references identify the original document's subject areas; these requirements are original restatements, not verbatim reproduction. Modern HTTP media requirements extend beyond the original MMS behavior.

Status refers to the v0.1.5 implementation, not validated production capacity.

| ID | Guide reference | Modern requirement | Status / evidence |
|---|---|---|---|
| FR-01 | pp. 13–20, configuration scope | Define runtime, origin and independent virtual client groups in a validated configuration file. | Implemented; config tests. |
| FR-02 | pp. 66–68, URL selection and iterations | Select group content sequentially or with seeded randomness; independently repeat sessions. | Implemented; seed and iterations configured; additional scenario tests planned. |
| FR-03 | pp. 72–73, session timing | Configure test duration, stagger starts, delay between sessions, and cancel active clients at the deadline. | Implemented; cancellation test. |
| FR-04 | pp. 78–85, group options | Configure client counts, media bit rates, group paths and retrieval mode. | Implemented; strict validation and local mixed-mode fixture. |
| FR-05 | pp. 26–36, throughput scenarios | Measure application payload throughput with concurrent clients and independent rates. | Implemented; local HTTP tests; scalability unverified. |
| FR-06 | pp. 80, 84, first data/play readiness | Measure first body arrival and modeled playback startup. | Implemented; latency and playback tests. |
| FR-07 | pp. 83–84, timing thresholds | Report range completion relative to simulated playback buffer exhaustion, plus observed rebuffering. | Implemented; all admitted eligible ranges classified, including failures and censored cancellation. This is not MMS packet timing. |
| FR-08 | pp. 82, 86, validation and abnormal termination | Validate HTTP status and content range/length, record timeout/termination and configured stops separately. | Implemented; failure, timeout, byte-limit and cancellation tests. Optional complete-object SHA-256 verified incrementally; mismatch and unverified results distinguished. |
| FR-09 | pp. 53–61, 69–71, statistics | Emit periodic and final machine-readable group statistics. | Implemented; bounded samples and report queue, interval reconciliation, per-group acceptance and partial final report. |
| FR-10 | pp. 42–48, playback control | Simulate pause, resume and seek. | Deferred; requires explicit playback state transitions. |
| FR-11 | pp. 37–40, loss analysis | Report application-level delivery failures; optionally correlate with transport telemetry. | Partial; HTTP status/errors and stalls only, no packet-loss inference. |
| FR-12 | Modern extension | Support HTTP/HTTPS progressive and byte-range delivery. | Implemented HTTP/1.1 through formal progressive/range adapters sharing transport; local HTTP integration verified; local HTTPS verification passed with trusted and untrusted certificates. |
| FR-13 | Modern extension | Support HLS/DASH, adaptive rate selection, live-edge tracking. | Deferred. |
| FR-14 | Modern extension | Distinguish transport completion, observed and projected playback completion, and incomplete runs. | Implemented; real-time and projected EOF tests. |
| FR-15 | Modern extension | Report explicit verdict, configured thresholds, and partial final result if interrupted. | Implemented; deadline, SIGINT, runtime-fault and multi-group tests. |
| NFR-01 | pp. 23–29, test-system constraints | Measure generator headroom and characterize scaling. | Generator event-loop lag, process CPU and platform peak RSS implemented; controlled benchmark/calibration still required. |
| NFR-02 | Modern extension | Bound application read reservations, metric cardinality and latency sampling and application response reads; do not retain media bodies. | Implemented; reservoir unit test and chunked reads. |
| NFR-03 | Modern extension | Keep verification enabled for TLS; make remote origin testing explicit; disable redirects. | Implemented; loopback/redirect tests; TLS trust and rejection tests passed, and the execution engine enforces the same local-target policy. |

Phase 1 adds strict configuration parsing, central target validation, bounded response-length validation, request admission limits, aggregate application-read budgets and failure backoff. See [the remediation record](phase1-remediation.md).

Phase 2 adds outcome and deadline accounting, optional content digest verification, an explicit test verdict and best-effort partial-final reporting. See [Phase 2 remediation](phase2-remediation.md).

Phase 3 separates the client, session, protocol, transport and reporting layers, adds bounded report delivery, interval deltas and generator health. See [Phase 3 remediation](phase3-remediation.md).

Phase 4 adds optional independently bounded application diagnostic delivery, fixed event schemas, severity profiles, protected output and failure accounting. See [Phase 4 remediation](phase4-remediation.md).

Phase 5 adds a separate repeatable local-only benchmark suite and records measured throughput, timing, resource headroom, saturation behavior and diagnostic profile comparisons. See [benchmark procedure](benchmarking.md) and [results](phase5-benchmark-results.md). Dedicated-host qualification is still required for deployment.
