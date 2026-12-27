# Phase 4 logger integration — v0.1.4

## Scope and decisions

Integrate the actual GlidePhaseLogger 0.3.1 as a separate optional package, keeping the workload report as the source of measurement and acceptance evidence. The integration is based on the version in Reid Gray's public repository, commit 707df6f520940ab19fd8e8e983061aa2ac3b8766. The logger itself was not modified or vendored.

| Driver / concern | Change | Evidence |
|---|---|---|
| Measurement integrity | Separate primary reporting from diagnostic queue and sink; start and drain logger outside workload elapsed interval. | Slow and hung logger tests preserve primary final report and reconciled payload totals. |
| Performance and scalability | Only run lifecycle and aggregated periodic diagnostics; severity-prefilter periodic dispatch; no per-request file I/O. Bounded independent queue. | Saturated queue drops only diagnostics; FATAL_ONLY ordinary intervals never enqueue. |
| Reliability and resilience | Reserved terminal slot; critical terminal records discard queued periodic diagnostics; bounded initialization/flush; independent logger close and health status. | Queue priority, startup timeout, terminal failure, worker fault, and report-error tests. |
| Security | Trusted event IDs and bounded numeric metrics; no group/URL/token/path/exception strings, no diagnostic stdout; preserve logger's diskless FATAL_ONLY and secure rotation. | Real logger synthetic-secret probes, JSONL stdout, file permission/rotation and refusal of unsafe directory. |
| Extensibility | Optional single-use DiagnosticSession and LoggingOptions; no new mandatory runtime dependency; no unrelated global logging hooks. | Disabled mode works without logger; missing enabled dependency fails before media traffic. |
| Observability and operational responsibilities | Profile and delivery/filter/drop/recovery/health snapshots; post-close status available separately; preserve original workload verdict on secondary diagnostic faults. | Terminal failure, acceptance-error precedence, cancellation and status tests. |

## Compatibility

Existing YAML, CLI commands, API calls and primary event fields are supported without a logger. The CLI default is OFF. Enabling diagnostics adds a status snapshot to primary JSONL reports, without changing the acceptance calculations. Diagnostics can cause a separate operational error after a passing workload; the acknowledged workload report is not changed. The tester deliberately does not adopt GlidePhaseLogger's process-wide exception boundary.

## Remaining work

The integration does not make logging independent of CPU/GIL, file descriptors, OS scheduling or storage resources. A hung synchronous call cannot be forcibly stopped in a thread. Diagnostic waits are bounded, not arbitrary process shutdown. Durability and directory retention rely on the logger and operator controls. Synchronous CLI stderr output can also block when the downstream consumer fails to drain it.

Production-scale benchmarks, generator calibration, cross-platform storage verification and a fresh dependency advisory scan are pending. The supplied CI includes a separate logger-integration job at the verified Git commit; run it before publication. Base-only CI runs skip real-logger tests when the optional package is absent. The integration job has not run in GitHub Actions. Phase 5 is the sustained scalability and calibration phase.
