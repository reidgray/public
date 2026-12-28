# GlidePhaseLogger

Version 0.3.1. A standalone, dependency-free Python 3.10+ package for application diagnostics, intended for reuse by SmartCrossLinker, BurstDetector and other projects. Uses native Python logging levels, records and handlers with an explicit secure formatter and isolated dispatch. Does not configure the root logger or use the global record factory.

## Architecture and tradeoffs

**Guiding principle:** keep the logging library small, deterministic, secure, independently reusable, dependency-free at runtime and inexpensive in production. The ranked drivers are security and confidentiality; production performance and resource predictability; extensibility; reliability; and deployability. Security is a non-negotiable boundary, not a performance optimization to be relaxed.

| Architectural driver | Design decision | Accepted tradeoff or constraint |
|---|---|---|
| Confidentiality and controlled diagnostics | Use native Python logging levels and isolated record creation with trusted immutable event catalogs, bounded typed metrics and explicit safe formatting; omit arbitrary extras, raw exceptions and stack contents. | Consumers must register and review safe event definitions. Free-form logging and full tracebacks are deliberately unavailable, and protection does not sandbox other code in the interpreter. |
| Production performance | Filter severity before event lookup, formatting, timestamp creation or I/O; keep severity, detail and destination independent. Production defaults to CRITICAL/MINIMAL. | Suppressed-event cost is minimized, not eliminated. Callers should guard expensive diagnostic preparation with `is_enabled`; less detail sacrifices routine forensic context. Deployment-specific benchmarks are still required. |
| Delivery reliability versus latency | Keep delivery synchronous, check writes/flushes, synchronize critical records, and report primary, fallback, partial and recovery outcomes through `DeliveryResult` and health. | Synchronous sinks and disk synchronization can block the application; there is no transparent background queue or hard I/O deadline. An external draining collector and supervisor are needed. Recovery is best effort and may duplicate records. |
| Bounded resource consumption | Use lazy, private session files, line/byte rotation, per-session file caps, bounded priority recovery/journals and explicit loss accounting. | Retention may evict older records; per-session caps do not impose a global disk quota. Operators own cross-session retention, permissions and storage qualification. No guaranteed persistence across power loss or forced termination. |
| Extensibility and independent deployment | Separate policy, trusted catalog/formatter, handlers, storage/recovery and lifecycle; expose `ApplicationBoundary`, `LoggerConfiguration` and `DeliveryResult` while preserving the legacy boolean API. Use only the Python standard library. | New destinations must preserve sanctioned sanitized-record and delivery contracts. Custom sink registration, a public versioned structured/JSONL schema and third-party adapters remain future work, not current features. |
| Restricted infrastructure | Lock FATAL_ONLY to CRITICAL/MINIMAL on stderr with no file or recovery storage; distinguish it from OFF, which suppresses all records. | No durable recovery when stderr cannot deliver. Attempt a fixed emergency diagnostic and report terminal loss through health and applicable exit status; external stderr capture is outside the library. |
| Lifecycle and fault containment | Serialize dispatch/lifecycle with a per-instance lock and PID ownership guard; explicit protected entry-point and worker boundaries normalize terminal failures. | One run boundary per process, no shared logger across forked processes, and hooks are scoped rather than universal. Thread contention and platform-specific filesystem behavior require validation. |

The v0.2.0 security/reliability audit, v0.3.0 production/FATAL_ONLY work and v0.3.1 boundary and delivery-result refinements established these decisions. See [architectural drivers and extension contract](ARCHITECTURE.md), [development and hardening history](CHANGELOG.md) and [operational responsibilities](OPERATIONS.md) for the detailed rationale and deployment constraints.

## Install and use

From the repository root:

```sh
python -m pip install ./GlidePhaseLogger
```

```python
from datetime import datetime, timezone
from glidephase_logger import Event, Metric, GlidePhaseLogger

events = {
    "INDEX-100": Event("Indexing completed.", (Metric("documents", "int", 0, 1000000),)),
    "INDEX-500": Event("Indexing failed."),
}
log = GlidePhaseLogger("SmartCrossLinker", events=events,
                       profile="STANDARD", destination="BOTH",
                       log_dir="logs", max_lines=10000)

def main():
    log.info("INDEX-100", documents=42)
    return 0

log.open(datetime.now(timezone.utc))
raise SystemExit(log.run(main))
```

For BurstDetector, use the same package with the application name "BurstDetector" and its own trusted event catalog. Applications must explicitly adopt the package and protected entry point; installation alone does not intercept their diagnostics.

## Configuration

| Setting | Choices / default |
|---|---|
| profile | DEVELOPMENT, STANDARD (default), PRODUCTION, FATAL_ONLY |
| level | DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF |
| detail | MINIMAL, STANDARD, VERBOSE |
| destination | STDOUT, STDERR, FILE, BOTH |
| console | STDERR (default) or STDOUT for BOTH |
| log_dir | logs |
| max_lines | 10000, positive integer |
| max_files | 10 normal log files per session, positive integer |
| max_bytes | 10 MiB per normal file, minimum 4096 bytes |
| recovery_max_records | 128 pending / retained journal records, positive integer |
| recovery_max_bytes | 1 MiB per recovery journal, minimum 4096 bytes |
| durability | FLUSH (default), SYNC (PRODUCTION default) |
| require_critical_persistence | True in PRODUCTION, otherwise False |

Profile defaults: DEVELOPMENT = DEBUG/VERBOSE/BOTH; STANDARD = INFO/STANDARD/STDERR; PRODUCTION = CRITICAL/MINIMAL/BOTH; FATAL_ONLY = CRITICAL/MINIMAL/STDERR (no disk). Explicit settings override ordinary profile defaults; FATAL_ONLY rejects conflicting overrides. Critical persistence requires FILE or BOTH; selecting a console-only destination in PRODUCTION requires an explicit `require_critical_persistence=False` (or the FATAL_ONLY profile). A required storage initialization failure makes an otherwise successful protected run return 2. Production alerts are critical diagnostic records, not email/webhook delivery. OFF creates no logs on open; setting it on an active logger suppresses further records without deleting existing logs.

MINIMAL contains a UTC event timestamp, application name, severity, event ID, trusted message, and session sequence number. STANDARD adds allowed numeric/boolean metrics. VERBOSE also reports an allowlisted exception class and frame count, not real stack frames, paths or exception text. Severity and detail are independent.

### Public API

- `open(timestamp=None)` starts a session, using a timezone-aware datetime for the UTC filename timestamp. Opening an already active session is idempotent. The first enabled event lazily opens a new instance and creates the first normal file if requested; opening a session validates/prepares its directory but does not create an empty normal file. After explicit close use open to start another session.
- `log(level, code, **measurements)`, `debug`, `info`, `warning`, `error`, `critical` (alias `fatal`), `exception`: return True if the requested file output was persisted (primary or journal), or if console-only output was delivered (console or journal). False indicates suppression, disabled output, closed logger or inability to deliver to the requested sink. This is not a guarantee against subsequent physical storage failure.
- `set_level`, `set_detail`, `set_destination`, `is_enabled`: runtime settings. Changing destination closes the session and opens a new one if previously active; configuring a NEW logger preserves lazy initialization. A change that contradicts required persistence is rejected.
- `diagnostic_schema()`: returns a detached JSON-compatible projection of trusted event messages, metric constraints and exception classes (no runtime records or inputs).
- `log_result(level, code, **measurements)`: returns a `DeliveryResult` without changing the legacy boolean methods. Dispositions are SUPPRESSED, CLOSED, DELIVERED, RECOVERED, PARTIAL, FAILED; boolean acceptance retains the historical delivery semantics. Flags distinguish primary file, console, fallback console, journal, pending and schema suppression. A delivered suppression record is not the original event; inspect `schema_suppressed`. A requested file is satisfied by confirmed primary/journal delivery, not by console delivery alone.
- `rotate`, `flush`, `recover`, `close`: lifecycle and recovery. Explicit rotate may create a new file. Recover returns the last successfully written journal path (including after close); it may no longer exist if externally removed. Close makes a final recovery attempt, counts and releases unpersisted pending records, and returns False if that close loses records or encounters a sink/resource-close failure.
- `get_health()`: snapshot of lifecycle, active handlers, currently open primary file (persistence_available), delivery failures, pending/dropped/recovered records, deliberate retention evictions and critical persistence failure. Health also includes shutdown_dropped_records, shutdown_failed, recovery_available (a journal was recorded, not proof it still exists), and schema_suppressed_records. Health is cumulative for the logger instance. A degraded state or failed critical persistence is latched conservatively; create a new instance for an independent job.
- `run(function, *args, **kwargs)`: protected outer CLI boundary, returning a portable integer status. None means success; integers 0–255 are preserved; unexpected values, unsafe SystemExit messages and uncaught exceptions become status 2. Nonzero application statuses emit a generic critical record.
- `worker(function, *args, **kwargs)`: worker/future boundary; logs a fixed critical event, latches worker failure, raises a fixed WorkerFailure without printing the original exception. Join threads and collect futures before returning from run.

Use `ApplicationBoundary(logger, timestamp=stamp).run(main)` to open a timestamped session inside the protected boundary. The optional `LoggerConfiguration` and `glidephase_logger.config.add_logging_arguments` share safe CLI configuration across clients; the logger constructor remains authoritative.

A context manager closes handlers but intentionally allows exceptions to propagate. Use run for sanitized CLI termination. Run temporarily installs process-wide thread and unraisable exception hooks and restores them when finished. Only one run boundary per process is allowed at once; use it at the outer application boundary, not in a shared library or an application with unrelated active threads. Threads must finish before the boundary exits. Direct application output, third-party logging, worker processes outside a protected entry point, OS crash reports, native fatal faults and exceptions outside run are not controlled by this package.

## Restricted-infrastructure operation

```python
logger = GlidePhaseLogger("BurstDetector", profile="FATAL_ONLY")
raise SystemExit(logger.run(main))
```

FATAL_ONLY suppresses DEBUG, INFO, WARNING and ERROR, accepts CRITICAL (`fatal()` is an alias), and emits sanitized minimal events to stderr only. It never creates normal or recovery files, even when stderr is unavailable. Checked console writes retry a positive short write; zero/invalid counts and failed flushes are delivery failures. The logger first retries the sanitized record on stderr, then attempts a fixed emergency diagnostic on fd 2. If the full fatal event cannot be delivered, health records loss and an otherwise successful protected run returns status 2. No disk persistence is requested. Unlike OFF, this mode still reports fatal failures. External stderr capture is outside the library's control. Select another profile to enable files or lower severity.

For the design drivers, extension contracts and production performance benchmark, see [ARCHITECTURE.md](ARCHITECTURE.md).

## File output and recovery

Normal files are created on the first enabled event (or explicit rotate), not on successful quiet production runs. File names combine UTC session timestamp, PID, random session suffix and sequence number. Records are written synchronously, rotated by physical lines **or bytes** and capped by max_files among **this session's** normal files. Older files for that session are deleted before the next rotation. A failed rotation may leave no current file; the recovery journal is then used. Other concurrent/previous session files are never deleted by the running logger. An operator must apply a directory-level quota and retention policy across sessions, including temporary recoveries.

On POSIX, directory access uses anchored descriptors and rejects symbolic links (including ancestor components), non-owner directories and group/other permission bits on the final log directory. New directories use 0700; files are exclusively created 0600. Use a private directory with a canonical, non-symlink path. Existing unsafe directories are rejected rather than changed. Windows performs link/reparse-point checks but private ACLs must be configured and validated by the operator; Windows and macOS are not yet tested.

FLUSH writes each record synchronously and flushes the stream. SYNC requests fsync after each record; CRITICAL requests file and directory synchronization on POSIX even in FLUSH. On partial writes, the current file is retired and the full sanitized record is offered to recovery. A partial record may remain in the original file.

On a sink failure, the logger attempts a sanitized stderr fallback when another console sink has not already received the record. Failed file deliveries enter a bounded priority buffer, evicting older lower-severity records before critical ones. It atomically replaces a bounded recovery journal in the verified log directory, or uses one securely created private OS temporary directory if that fails. A session can have one journal in each location after a fallback; repeated failures do not create a new permanent file per event. If both persistence locations fail, pending records remain bounded in memory until a final recovery attempt at close. Remaining undeliverable records are counted as dropped and released; they cannot be transferred silently into another session. A console-only event successfully delivered by the stderr fallback does not spill to disk. Recovery may duplicate a record already partly or fully written before a failure. Sequence numbers assist reconciliation. The distinction between lost pending records and deliberately expired journal history is exposed in health. If critical persistence fails, production run converts an otherwise successful status to 2. No claim of recovery after SIGKILL, power loss, filesystem failure, or a crash mid-write is made. Noncritical diagnostic loss is observable in health/close; it does not independently override a successful application exit status unless an applicable critical/worker failure policy is triggered.

## Production deployment controls

See the [Operations Guide](OPERATIONS.md) for profile selection, mandatory stdout/stderr drainage, supervisor deadlines, filesystem quotas, retention across sessions, and the limits of synchronous I/O. The [Configuration Cookbook](cookbook/README.md) provides executable, validated operator scenarios.

## Security contract

Only register **trusted source-code constants** as event IDs, descriptions, application names and metric names. Catalog mappings are read-only after construction. Metric definitions may specify bool, int, float or number, with finite bounded values. Legacy string field names remain supported as bounded number/bool fields. Never register or pass credentials, identifiers containing secrets, raw source data, URLs, filesystem paths, or arbitrary exception messages. Even numbers may be sensitive; the application's catalog must be reviewed. Free-form/unregistered events and invalid measurements produce a fixed suppression record.

The formatter explicitly serializes only the approved event fields and never appends cached exception text, stack data, or arbitrary extras. A fixed-message last-resort reporter does not invoke the logger or format exceptions. Logger lifecycle and dispatch share a per-instance reentrant lock; forked children must create their own logger. The library does not install global hooks except during the explicit run boundary.

Security is not a sandbox against malicious code running in the same interpreter. Keep directory access restricted, review event definitions, avoid application prints of secrets, protect OS-level crash dumps and validate platform controls in the deployment environment.

## Tests

```sh
cd GlidePhaseLogger
python -m unittest discover -s tests -v
```

See [CHANGELOG.md](CHANGELOG.md) for the audit remediation scope. Regression tests include fatal-only no-storage and failure behavior, synthetic leakage probes, failed writes, recovery priority/retention, explicit close, eight-thread stress (2,400 records), fork isolation, record-factory isolation, exit-status normalization and scoped hooks. The package has been tested on Linux with Python 3.12; application integrations and deployment-specific security review are separate work.
