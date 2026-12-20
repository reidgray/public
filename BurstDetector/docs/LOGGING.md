# Logging integration

BurstDetector 0.2.1 consumes GlidePhaseLogger >=0.3.1, <0.4, a standalone, dependency-free logging package maintained in the sibling repository directory. It is the same package used by SmartCrossLinker. See its README and architecture document for logger internals, durability, rotation and recovery semantics.

## Public API and ownership

- `create_logger(**options)` selects a logger registered with the trusted BurstDetector catalog. By default it uses STANDARD.
- `BurstDetector(..., logger=logger, log_every_n_batches=100)` and `EventAggregator(..., logger=logger, log_every_n_batches=100)` accept keyword-only diagnostic options. Existing positional arguments, modes, results and exception contracts are unchanged.
- `detect_frames(..., logger=logger)`, `aggregate_events(..., logger=logger)` and `calibrate(..., logger=logger)` accept the same logger. Individual `compare`, `metrics` and filter calls remain diagnostic-free.
- With no logger, the library emits nothing, does not allocate log storage, and installs no hooks. The application owns the logger session and may close it or use the protected `logger.run(main)` boundary. A supplied logger can lazily open on the first enabled event. Direct API exceptions are preserved; the calling application must handle them securely. Create one logger per process, not per signal or per batch.
- The example demo and benchmark initialize one logger per program and run with the protected boundary. The demo defaults to STANDARD; the benchmark defaults to FATAL_ONLY to avoid diagnostic I/O during timing. Their JSON stdout and explicitly generated scientific artifacts are **application output**, not log output.

## Performance and high-rate streams

Normal DEBUG batch tracing occurs once per configurable interval, per detector or aggregator instance. The first attempted batch while DEBUG is enabled is traced, then every N batches (1, 101, 201, ... with the default N=100). Each sampled successful call emits a start and completion, with batch row count and elapsed milliseconds in the latter. Sampling resets on successful fit; while DEBUG is disabled the counter is not advanced. Errors bypass sampling; severity filtering still applies.

The stateless three-port adapter emits one DEBUG pair per call when enabled, and aggregation convenience creates a new aggregator for each call. For high-frequency aggregation, reuse EventAggregator with sampling. Calibration emits an INFO pair for the whole grid, never per candidate. Fit and stream closure are INFO lifecycle stages. Repeated invalid calls can emit repeated ERROR records; handle upstream validation failures and apply operational quotas.

There are no per-observation, per-burst, or per-event log calls, no unbounded telemetry buffer, and no timing or metric computation for suppressed stages. A disabled logger still incurs a bounded stage wrapper and severity check per batch, never per sample. Synchronous log writes can introduce latency when DEBUG tracing or other output is enabled; select FATAL_ONLY for constrained deployments and benchmark under representative workloads.

## Profiles and flags

| Profile | Default level | Detail | Default destination |
|---|---|---|---|
| DEVELOPMENT | DEBUG | VERBOSE | BOTH |
| STANDARD | INFO | STANDARD | STDERR |
| PRODUCTION | CRITICAL | MINIMAL | BOTH |
| FATAL_ONLY | CRITICAL | MINIMAL | STDERR |

PRODUCTION defaults to synchronous durability and requires critical persistence. FATAL_ONLY never creates normal/recovery log files, even on a fatal error or failure of stderr. It rejects conflicting overrides. Production alerts are critical diagnostic records rather than email/webhook or CEP alerts. OFF suppresses valid configured logging; invalid CLI configuration still emits a fixed diskless error.

The example entry points support these flags:

| Flag | Default / values |
|---|---|
| --log-profile | STANDARD for demo; FATAL_ONLY for benchmark |
| --log-level | Profile default; DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF |
| --log-detail | Profile default; MINIMAL, STANDARD, VERBOSE |
| --log-destination | Profile default; STDOUT, STDERR, FILE, BOTH |
| --log-console | STDERR; STDOUT or STDERR for BOTH |
| --log-dir | logs |
| --log-max-lines | 10000 physical lines per normal file |
| --log-max-files | 10 normal files per session |
| --log-max-bytes | 10485760 bytes per normal file |
| --log-recovery-max-records | 128 records |
| --log-recovery-max-bytes | 1048576 bytes |
| --log-durability | FLUSH; SYNC in PRODUCTION |
| --log-require-critical-persistence / --no-log-require-critical-persistence | Profile default |
| --log-timestamp | Timezone-aware ISO 8601 session filename timestamp |
| --log-every-n-batches | 100, positive integer |

Profile/level/detail/destination/console/durability values are case-insensitive. File destinations require a private directory on POSIX (0700); the logger creates one if absent. It rotates at the configured line or byte limit, caps per-session file count, and uses a bounded sanitized recovery journal for failed writes. Rotation/recovery do not impose a global cross-session quota; the operator must manage storage and retention.

Example:

```bash
python -m examples.demo --log-profile DEVELOPMENT \
  --log-destination BOTH --log-dir ./logs --log-max-lines 1000 \
  --log-timestamp 2026-12-19T19:00:00-05:00
```

## Trusted event catalog

| Event | Severity | Meaning / approved metrics |
|---|---|---|
| BD-1000–1001 | INFO | Example application start/completion; elapsed ms |
| BD-1100–1101 | INFO | Historical fit; row count and elapsed ms |
| BD-1200–1201 | DEBUG | Sampled adaptive observation batch; row count and elapsed ms |
| BD-1300–1301 | DEBUG | Three-port comparison; row count and elapsed ms |
| BD-1400–1401 | DEBUG | Sampled event aggregation batch; input row count and elapsed ms |
| BD-1402 | INFO | Event stream closure; elapsed ms |
| BD-1500–1501 | INFO | Calibration; trial count and elapsed ms |
| BD-3000 | WARNING | Dependency warnings suppressed; count only |
| BD-4001 | ERROR | Detector configuration rejected |
| BD-4002 | ERROR | Historical fit failed |
| BD-4003 | ERROR | Observation batch failed |
| BD-4004 | ERROR | Three-port comparison failed |
| BD-4005 | ERROR | Aggregator configuration rejected |
| BD-4006 | ERROR | Event aggregation batch failed |
| BD-4007 | ERROR | Event stream closure failed |
| BD-4008 | ERROR | Calibration failed |
| BD-5001 | CRITICAL | Invalid example CLI configuration |
| BD-5002 | CRITICAL | Example application execution failed |
| BD-5003 | CRITICAL | Fixed example bootstrap failure |

The shared logger may add GP-prefixed lifecycle, suppression, error and nonzero-status records. A recoverable API error is ERROR, not CRITICAL. If it escapes the outer protected run, the shared logger reports a generic CRITICAL record; the example boundary adds BD-5002 for terminal ordinary exceptions. A detected burst is never an error severity.

## Confidentiality and limitations

Only fixed source-controlled descriptions plus bounded row/trial/warning counts and elapsed times are allowed. No actual values, input timestamps, signal identifiers, column names, labels, burst/event counts, forecasts, model parameters, file paths, arbitrary argument strings, exception text, or tracebacks are registered. VERBOSE may include an allowlisted exception class and frame count, not the underlying frames. MINIMAL removes metrics. Even aggregate workload counts, timings and diagnostic timestamps can be operationally sensitive; choose MINIMAL where appropriate.

Example boundaries suppress Python warning contents and report a count; this scope does not cover arbitrary third-party output, native/interpreter startup failures, native crashes, host crash reports, direct library exceptions printed by the caller, or external capture of stderr. The host must review those channels. Application data products (including signal IDs, source values, timestamps, events, and metrics) remain unchanged and require their own protection. No live event broker is included or tested.

A runtime arithmetic or custom-filter failure can leave the stateful detector or aggregator partially advanced, as before. Logging/recovery does not checkpoint algorithm state. Discard/refit/replay from a known state if a processing failure may have advanced it. These classes are not thread-safe; parallelize independent signals externally and use the logger's protected worker contract if required. No public PyPI release is necessary; install the sibling logger or its versioned wheel.


### Release hardening (0.2.1)

Both applications share the logger's safe CLI parser, immutable configuration and protected ApplicationBoundary. UTC Z timestamps and timezone-aware offsets are supported. Console-only PRODUCTION requires explicit `--no-log-require-critical-persistence`; otherwise select FATAL_ONLY for diskless critical-only logging. Quiet PRODUCTION does not create empty normal log files. See [production operations](../../GlidePhaseLogger/OPERATIONS.md) for collector deadlines and cross-session retention.

The example bootstrap emits fixed BD-5003 on ordinary dependency import or boundary errors. The wrapper now propagates None or integer statuses to ApplicationBoundary; nonzero statuses are not discarded. Direct API exceptions and arbitrary third-party prints remain the host's responsibility.
