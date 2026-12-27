# Application diagnostics

GlidePhaseStreamTester v0.1.4 integrates the independently maintained GlidePhaseLogger v0.3.1. It is optional; installing the tester does not fetch the logger. Diagnostic records are operational messages, not the JSONL workload and acceptance report.

## Installation

The tested logger source was obtained from [reidgray/public, commit 707df6f520940ab19fd8e8e983061aa2ac3b8766](https://github.com/reidgray/public/tree/707df6f520940ab19fd8e8e983061aa2ac3b8766/GlidePhaseLogger). Install the separate package from that trusted checkout into the environment that contains the tester:

```bash
python -m pip install /path/to/public/GlidePhaseLogger
python -m pip install -c constraints-tested.txt .
```

The integration checks the logger's public version at initialization. The pinned Git revision identifies the source used in verification; version matching alone is not cryptographic verification of another local installation. No logger source is copied into this project, no external logger dependency is installed automatically, and no package index publication is required. The base installation continues to work with the logger absent. If diagnostics are explicitly requested but the logger is absent, incompatible, or cannot initialize, the workload is not started.

## Profiles

| Profile | Default severity | Detail | Destination | Intended use |
|---|---|---|---|---|
| OFF (CLI default) | None | None | None | No logger import, worker, records or files. |
| DEVELOPMENT | DEBUG | VERBOSE | BOTH | Development, routine interval observations and detailed operational diagnostics. |
| STANDARD | INFO | STANDARD | STDERR | Run start, terminal outcome, anomalous intervals. |
| PRODUCTION | CRITICAL | MINIMAL | BOTH | Required critical persistence, with disk rotation and logger recovery. |
| FATAL_ONLY | CRITICAL | MINIMAL | STDERR | Fatal outcomes only, with no normal or recovery log storage. |

Examples:

```bash
glidephase-streamtester examples/local.yaml --log-profile STANDARD
glidephase-streamtester examples/local.yaml --log-profile DEVELOPMENT --log-dir ./logs --output results.jsonl
glidephase-streamtester examples/realtime.yaml --log-profile PRODUCTION --log-dir ./logs
glidephase-streamtester examples/local.yaml --log-profile FATAL_ONLY
```

PRODUCTION validates its private directory even on a quiet successful run but does not create an empty normal log file. FATAL_ONLY does not create a directory or file, including during logger recovery. The JSONL report may still be written to a user-requested report file, independently of the logging profile. A quiet workload may complete without any FATAL_ONLY diagnostic output.

### CLI options

| Option | Default | Meaning |
|---|---|---|
| --log-profile | OFF | Select one of the profiles above. |
| --log-level | Profile default | DEBUG, INFO, WARNING, ERROR, CRITICAL. To disable logging, use profile OFF. |
| --log-detail | Profile default | MINIMAL, STANDARD, VERBOSE. |
| --log-destination | Profile default | STDERR, FILE, BOTH. STDOUT is intentionally prohibited to protect structured reports. BOTH uses stderr and a file. |
| --log-dir | logs | Private log directory. |
| --log-max-lines | 10000 | Lines per normal file (1–1,000,000). |
| --log-max-files | 10 | Normal files per logger session (1–100). |
| --log-max-bytes | 10485760 | Bytes per normal file (4096–1 GiB). |
| --log-durability | Profile default | FLUSH or SYNC; required critical persistence follows the logger profile. |
| --log-queue-capacity | 16 | Pending periodic diagnostic observations (1–128), plus a reserved terminal slot. |
| --log-start-timeout | 5 | Maximum asynchronous wait for initialization before starting workload (0.05–300 seconds). |
| --log-flush-timeout | 5 | Maximum asynchronous wait for terminal diagnostic delivery and logger close (0.05–300 seconds). |

Non-profile options require an enabled profile. FATAL_ONLY rejects incompatible severity, detail or destination overrides. PRODUCTION requires FILE or BOTH and retains the logger's required-critical-persistence setting; this integration does not disable it. `--validate` validates configuration and CLI diagnostic options without opening a diagnostics session, checking actual storage, or contacting the server.

## Event catalog

Only source-defined event IDs, messages and bounded numeric fields are sent to GlidePhaseLogger. Group IDs, origins, media paths, hashes, request headers, passwords, query parameters, arbitrary exception strings and stack traces are excluded. Run-level diagnostics avoid per-request log traffic. JSONL retains its existing workload fields and should be protected separately.

| ID | Severity | Emission point |
|---|---|---|
| ST-100 | INFO | Validated, authorized workload about to start. Client and group counts only. |
| ST-110 | DEBUG | Acknowledged periodic workload report, ordinary interval. |
| ST-210 | WARNING | Acknowledged interval contains failed requests, deadline misses or cumulative primary report drops. |
| ST-190 | INFO | Final report acknowledged; acceptance passed. |
| ST-291 | ERROR | Final report acknowledged; acceptance failed. |
| ST-292 | WARNING | Final report acknowledged; acceptance evidence incomplete. |
| ST-293 | WARNING | Workload interrupted; partial result attempted. |
| ST-490 | CRITICAL | Final report acknowledged; workload internal error. |
| ST-491 | CRITICAL | Execution abort or report delivery failed without final acknowledgement. |

Periodic payload bytes and completed/failed requests/deadline misses are interval deltas; report drops are cumulative. Terminal numeric fields are cumulative and include total diagnostic queue losses known at terminal enqueue. If the final report was not acknowledged, terminal records need not include workload counts. Severity distinguishes application failure from ordinary acceptance failure; an acceptance failure is not classified as fatal. The fatal-only profile therefore does not log ordinary SLA failures or intentional cancellation. Configuration/authorization errors are handled at the CLI/API boundary before logger initialization and do not create diagnostic files.

## API and health

```python
from glidephase_streamtester.config import load_config
from glidephase_streamtester.diagnostics import DiagnosticSession, LoggingOptions
from glidephase_streamtester.engine import run

config = load_config("examples/local.yaml")
diagnostics = DiagnosticSession(LoggingOptions(profile="STANDARD"))
try:
    result = await run(config, diagnostics=diagnostics)
finally:
    status = diagnostics.status()
```

A DiagnosticSession is single-use and owns its own logger. With no session supplied, the workload API behaves as in Phase 3. The reporter projects fixed scalars, attaches an instantaneous diagnostic status snapshot to each event, delivers the primary report, and submits the observation only after its sink acknowledges the report. The separate diagnostics worker executes logger operations; no workload or primary-report callback calls synchronous file logging. At the default PRODUCTION and FATAL_ONLY thresholds, ordinary interval observations are filtered before projection and enqueue.

A status snapshot includes the profile, pending queue capacity/high-water, periodic enqueued, severity-filtered, queue-dropped, discarded-for-critical, processed, unavailable and unconfirmed counts, completed delivery/suppression/failure/recovery/partial counts, schema-suppression and projection failures, and maximum completed diagnostic call and queue-wait durations in seconds. It also exposes startup/worker/timeout/shutdown flags, terminal disposition and selected logger-health counters (pending, dropped, recovered, retention evictions, critical persistence, shutdown failures and schema suppression). Severity suppression is expected, not failure. A schema-suppressed record is never treated as an original delivered event.

The final JSONL report contains the status **before terminal diagnostics and close**, because primary report delivery must not wait for log persistence. The post-close `diagnostics.status()` is the authoritative API diagnostic status. Unconfirmed is enqueued minus processed and critical-priority discards; processed means the logger returned a delivery disposition, not necessarily success. Unavailable counts enabled periodic observations presented after diagnostic acceptance closed or failed. The status may remain incomplete on timeout, including an in-flight synchronous write and abandoned queued observations. The CLI prints a fixed diagnostic degradation notice to stderr when loss/failure is observed; it never appends an additional JSONL event or rewrites a workload verdict.

## Failure behavior and performance limits

- The bounded diagnostic queue drops newly arriving periodic observations when full. Primary periodic reports, cumulative measurements and acceptance are unaffected by diagnostic admission drops. Ordinary terminal observations are queued behind accepted observations in order, using a reserved slot. A critical terminal record takes precedence by discarding queued periodic observations; it still cannot preempt an active blocking write.
- An explicit logger initialization failure stops the run before client activity. Once a workload starts, log delivery failures do not stop it. The logger performs its existing bounded file rotation and recovery policy without changing the workload engine.
- If a workload passes but terminal diagnostic delivery, worker health, required critical persistence, or clean close cannot be confirmed, the API raises `DiagnosticError` and the CLI returns 2. The final primary report may already contain a passing verdict and exit code 0, which remains valid workload evidence. For a nonzero workload acceptance exit code, report error, or external cancellation, the original outcome takes precedence over a secondary diagnostic failure. Noncritical periodic drops and recoverable/partial delivery are diagnostic-health signals, not additional workload acceptance criteria.
- No workload elapsed time includes logger startup or final diagnostic drain. CPU/GIL contention, snapshot projection, temporary storage, and OS resource sharing still affect actual resource use and may influence timing. This is not strict real-time or process isolation.
- A synchronous callback blocked in I/O cannot be forcibly terminated safely. The asynchronous wait is bounded; the daemon may complete a write or close later. A supervisor must enforce a separate process deadline. A blocked stderr/stdout stream can also impede CLI message delivery or interpreter shutdown. Neither API acknowledgement nor a recovered journal proves permanent persistence after power loss or forced termination.
- Do not use GlidePhaseLogger's process-wide `run()` boundary or global exception hooks inside the tester library. Only its instance-level lifecycle and explicit `log_result()` API are used. CLI parser errors, the primary JSONL report, third-party diagnostics, operating-system output and application code outside the protected catalog are not covered by the logger's sanitization contract.

## Operational controls

Follow the separate [GlidePhaseLogger operations guide](https://github.com/reidgray/public/blob/707df6f520940ab19fd8e8e983061aa2ac3b8766/GlidePhaseLogger/OPERATIONS.md). Use a private directory with safe ownership and permissions, drain stderr/stdout continuously, configure a directory quota and retention across runs, monitor primary report and diagnostic loss separately, and choose an appropriate supervisor deadline. Only per-session rotation is bounded by the logger; old sessions require external retention. Verify storage controls on the deployment OS. STANDARD and DEVELOPMENT can use logger recovery if their sinks fail; only FATAL_ONLY explicitly prohibits recovery storage.
