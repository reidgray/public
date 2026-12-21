# GlidePhaseLogger — architectural drivers

## Guiding principle

Keep GlidePhaseLogger **small, deterministic, secure, extensible, dependency-free at runtime, and inexpensive to run in production**. Prefer measured improvement and narrowly defined interfaces to speculative features. It is a reusable diagnostic library, not a clone of a full enterprise logging stack or a tamper-evident security audit system.

## Ranked design drivers

| Driver | Architectural implications | Verification |
|---|---|---|
| Security and confidentiality | Trusted immutable event catalogs; typed metrics; no raw exception messages, locals, paths or arbitrary records; fixed emergency diagnostics. | Synthetic-secret and failure-injection regression tests. |
| Production performance and resource predictability | Filter severity before formatting, timestamps or I/O; bounded files, journal and pending state; synchronous delivery for critical events; no background thread by default. | Benchmark disabled and active logging, contention and actual deployment storage. |
| Extensibility | Application-independent event API, policy, formatting, sink/handler and lifecycle responsibilities. Preserve stable contracts and keep new destinations optional. | Contract tests for new adapters, with an unchanged application call site and identical sanitization. |
| Reliability | Explicit lifecycle and process ownership, normalized exit codes, bounded recovery and observable delivery failure. | Concurrent open/close, rotation, short-write, storage failure and process tests. |
| Deployability | Standard-library-only runtime; supported console-only operation with no log space; independently installable package. | Fresh environment package install and cross-platform tests. |

Security cannot be traded away to improve performance or extensibility.

## Extension boundary (design contract)

Every approved event passes through validation and severity policy before it reaches a destination. A future extension receives only an immutable, sanitized, versioned record, never the raw exception, document, arbitrary caller object or Python log-record extras. Implement sink delivery failures through a predictable acknowledgement/health contract. Extensions must have bounded resource use, deterministic close/flush, and optionally declare whether they can persist data or transmit it over the network. They must never be discovered or enabled automatically. Explicit application policy enables each sink; FATAL_ONLY disallows all storage/network sinks and permits stderr only.

Existing layout: logger/session orchestration, security/catalog/formatter, profile policy, native handlers, private storage and recovery are separate modules. The current public API supports the built-in destinations. v0.3.1 separates ApplicationBoundary, shared LoggerConfiguration and DeliveryResult; legacy log/run APIs remain compatible. A public custom-sink extension interface, structured/JSONL record schema, and adapter registry are future additions. Add those only when an actual consumer needs them, with conformance/security tests. Keep third-party adapter dependencies optional and external to the core.

## Production performance

- Keep synchronous logging as the default. It minimizes unsent records and makes failure handling explicit. An asynchronous adapter would require bounded queues, explicit backpressure/drop behavior, flush acknowledgement, and synchronous handling for critical events.
- Use `is_enabled(level)` before computing expensive diagnostics. Suppressed events skip field validation, timestamp/record creation and file I/O. No background worker is started.
- Separate severity from detail; prefer CRITICAL/MINIMAL in production. Measure throughput, latency, contention, rotation and the cost of disk synchronization on the deployment filesystem before changing defaults.
- Keep record and buffer sizes bounded. Retention limits apply per session; deploy an external directory-level retention/quota policy for multiple sessions.
- Run the benchmark harness locally; compare like-for-like Python versions, hardware, filesystem, profile, record count and worker count. The null-device console case measures logging overhead, not actual terminal or collector performance. No fixed portable throughput SLA is claimed. Sinks can block; arbitrary synchronous Python stream writes cannot be made reliably time-bounded without changing the execution model. Require a draining collector and supervisor deadline; see [OPERATIONS.md](OPERATIONS.md).

```sh
cd GlidePhaseLogger
python -m benchmarks.benchmark_logger --events 20000 --sync-events 500 --workers 8
```

## Restricted-infrastructure profile: FATAL_ONLY

This explicit profile is for environments where there is no designated log storage, no writable filesystem, or no logging infrastructure. All levels below CRITICAL are suppressed. Fatal events (including protected application/worker errors) are sanitized and sent to stderr only. No log directory, normal file, recovery journal, or temporary recovery file is created, even if stderr fails. A fixed emergency message is attempted on fd 2; exhausted delivery is visible in health and an otherwise successful protected run exits nonzero. File rotation/recovery calls have no file to operate on. Conflicting severity, detail, destination, or disk persistence overrides are rejected; select another profile to change the policy. OFF remains a separate setting for complete logging suppression. External process supervisors or shell redirection may collect stderr; the library does not create or control that storage.

```python
logger = GlidePhaseLogger("BurstDetector", profile="FATAL_ONLY")
raise SystemExit(logger.run(main))
```

## Decisions to revisit after integration

1. Validate the extracted ApplicationBoundary, LoggerConfiguration and DeliveryResult against additional consumers.
2. Specify a versioned structured event schema and opt-in JSONL formatter.
3. Introduce a narrow, sanitized sink interface and contract tests.
4. Establish benchmark baselines and target budgets for SmartCrossLinker/BurstDetector on their deployment systems.
5. Validate Windows/macOS and the actual build and analysis pipelines.

All architectural changes must preserve confidentiality and tested delivery/exit semantics before merging to the default branch.
