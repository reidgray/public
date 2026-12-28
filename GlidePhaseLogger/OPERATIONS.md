# GlidePhaseLogger Operations Guide

Configure, deploy, monitor, and recover application diagnostics with GlidePhaseLogger 0.3.1. The logger is synchronous, application-independent, and dependency-free. It is not a collector, storage quota manager, or supervisor.

**Start here:** [Choose a profile](#1-choose-a-profile) · [Configuration cookbook](cookbook/README.md) · [Storage and rotation](#4-manage-storage-and-retention) · [Troubleshooting](#6-troubleshoot-and-recover) · [Deployment checklist](#8-qualify-the-deployment)

## 1. Choose a profile

[![Choose a logging profile: development for DEBUG and verbose diagnostics; standard for routine INFO; production for critical persistence; fatal-only for no logger-managed storage. OFF suppresses all configured diagnostics.](docs/assets/operations-profiles.svg)](docs/assets/operations-profiles.svg)

| Operational goal | Configuration | Minimum severity | Detail | Default destination |
| --- | --- | --- | --- | --- |
| Investigate a problem locally | `DEVELOPMENT` | DEBUG | VERBOSE | File + stderr |
| Monitor routine execution | `STANDARD` | INFO | STANDARD | stderr |
| Minimize logging overhead while preserving critical records | `PRODUCTION` | CRITICAL | MINIMAL | File + stderr, SYNC |
| No storage infrastructure for diagnostics | `FATAL_ONLY` | CRITICAL | MINIMAL | stderr only; no disk fallback |
| Suppress all configured diagnostics, including critical | `STANDARD` with level `OFF` | None | Not applicable | No configured output |

The level is a threshold: DEBUG includes INFO, WARNING, ERROR, and CRITICAL. Detail controls which approved fields appear; destination controls where they go. PRODUCTION requires critical file persistence by default. A console-only override must explicitly disable that requirement and can still use a recovery journal. FATAL_ONLY rejects overrides that weaken its CRITICAL/MINIMAL/stderr/no-disk guarantee. A supervisor may capture stderr externally. OFF is a severity setting, not a profile.

## 2. Configure and verify

From the `GlidePhaseLogger` directory in a checkout (Python 3.10+):

```sh
python -m cookbook.scenarios production
python -m cookbook.scenarios all
```

The first command uses the actual CLI configuration parser and runs a controlled production-profile fixture; the second executes the entire [configuration cookbook](cookbook/README.md). Both use temporary directories and synthetic diagnostics, not your deployment. Each recipe reports observed behavior and returns a nonzero status if a check fails. Compare with the [recorded validation results](cookbook/VALIDATION.md).

For an integrating application, select the profile through its exposed shared logging arguments, for example `--log-profile PRODUCTION --log-dir /private/logs` (supply an actual private deployment path). In Python:

```python
from glidephase_logger import Event, GlidePhaseLogger

logger = GlidePhaseLogger(
    "Worker",
    profile="PRODUCTION",
    log_dir="logs",
    events={"WORK-500": Event("Work failed.")},
)

def main():
    # Replace with the actual application. This example emits a trusted event.
    logger.critical("WORK-500")
    return 1

status = logger.run(main)
raise SystemExit(status)
```

`run()` establishes and closes a protected application boundary, restores thread/unraisable hooks, and preserves valid nonzero application exit statuses. Join application workers before the boundary exits. An unexpected failure returns 2; an otherwise successful run can also return 2 when required critical persistence, fatal-only diagnostic delivery, or worker execution fails. Do not interpret 2 as a unique storage error.

### Find the right recipe

| I need to… | Executable recipe |
| --- | --- |
| Debug a local run or check routine diagnostics | [Development](cookbook/README.md#development) · [Standard](cookbook/README.md#standard) |
| Reduce production I/O or run on a diskless host | [Production](cookbook/README.md#production) · [Diskless](cookbook/README.md#diskless) · [OFF](cookbook/README.md#off) |
| Increase verbosity temporarily | [Temporary verbosity](cookbook/README.md#temporary-verbosity) |
| Bound files and retain recent records | [Rotation and retention](cookbook/README.md#rotation-retention) |
| Handle unavailable sinks and recover diagnostics | [Destination failure](cookbook/README.md#destination-failure) · [Recovery after failure](cookbook/README.md#recovery-after-failure) |
| Monitor losses, validate options, supervise execution | [Monitor health](cookbook/README.md#monitor-health) · [CLI configuration](cookbook/README.md#cli-configuration) · [Supervisor](cookbook/README.md#supervisor) |

See the [API and configuration reference](README.md) for all arguments, return values, and extension points.

## 3. Read a log record

[![Log Record Detail and Severity Controls: timestamp, severity tag, application and event message; nested severity thresholds distinguish development, standard, and production.](../Portfolio/assets/logger-anatomy.png)](../Portfolio/assets/logger-anatomy.png)

Illustrative record (not captured from a live system):

```text
2026-12-27T07:35:44Z CRITICAL [Worker] WORK-500: Work failed. | seq=1
```

| Attribute | Meaning |
| --- | --- |
| Timestamp (UTC) | Time the record is formatted from the log event; use UTC when correlating across applications. |
| Severity | The threshold used to determine whether a record is emitted. `fatal()` is an alias for `critical()`. |
| Application and event ID | Identify the emitting application and a registered event definition. |
| Message | Trusted static event message; STANDARD/VERBOSE may add approved numeric or Boolean measurements. |
| Sequence | Local record sequence, not a global event ID or cross-process ordering guarantee. |

MINIMAL omits measurements; STANDARD includes approved measurements; VERBOSE can additionally include a sanitized exception class and frame count. Raw user input, arbitrary strings, exception messages, paths, stack traces, and secrets must not be added to the diagnostic catalog. An unregistered or invalid event can produce a fixed security-suppression diagnostic rather than its requested message; inspect `schema_suppressed_records`. Protect application output and host crash dumps independently.

## 4. Manage storage and retention

[![Storage budget and rotation: default 100 MiB normal file allocation, 1 MiB configured journal, potentially 1 MiB private temporary fallback, and oldest-file eviction within the current session.](docs/assets/operations-storage.svg)](docs/assets/operations-storage.svg)

Normal files are allocated on the first enabled event or explicit rotation. A quiet successful PRODUCTION job prepares the directory but creates no empty log file. FATAL_ONLY creates neither.

| Control | Default | Operational decision |
| --- | ---: | --- |
| `max_lines` | 10,000 | Rotate before adding a record that would exceed the line cap. |
| `max_bytes` | 10 MiB | Rotate before a record crosses the byte cap; a record larger than the cap cannot fit in a normal file. Minimum 4,096 bytes. |
| `max_files` | 10 | Retain at most this many normal files per session; if deletion fails, opening another fails rather than growing the set. |
| `recovery_max_records` | 128 | Bound the journal's record count; preferentially evict lower severity, then oldest within a severity. |
| `recovery_max_bytes` | 1 MiB | Bound journal contents; minimum 4,096 bytes. |
| `durability` | FLUSH; PRODUCTION SYNC | SYNC requests filesystem synchronization for normal writes; critical normal-file writes also synchronize under FLUSH. Neither guarantees survival under every OS/storage failure. |

The default nominal combined configured limits are 102 MiB per file-backed session: 100 MiB normal files, up to 1 MiB configured recovery journal, and potentially another up to 1 MiB in a private OS temporary directory. This is **not a global disk quota or absolute filesystem allocation guarantee**. Recovery replacement may create transient artifacts; crashes may leave partial files or journals; other sessions and external collector storage are additional.

For file-backed deployments:

1. Assign private log and recovery directories. On POSIX, the logger uses private directory/file permissions; validate target filesystem permissions and ACLs. Enforce disk/inode quotas and alert before exhaustion, including separate policy for OS temporary recovery storage.
2. Size the storage budget for concurrent sessions, completed history, transient artifacts, and collectors. Tune the limits to the workload.
3. Archive/delete expired inactive files and abandoned recovery artifacts only after stopping/quiescing relevant jobs or using a deployment-specific active-session registry. Do not delete active files or another process's logs from inside the logger; global automatic deletion could race and remove incident evidence.
4. Record health and final close status through a separate trusted host monitor; never publish recovery paths or raw errors.

Use [rotation-retention](cookbook/README.md#rotation-retention) to exercise small line, byte, and file-count caps without touching real deployment files.

## 5. Monitor delivery and supervise execution

A successful boolean log result means the requested delivery was accepted (file or recovery journal where file delivery was requested). It does not mean every sink succeeded. Use `log_result()` for per-record delivery flags and `get_health()` for cumulative session/instance signals.

| Health signal | What to do |
| --- | --- |
| `status=DEGRADED`, `delivery_failures` | Inspect sink/collector health; alert even if recovery succeeded. |
| `pending_records` | Check file and journal capacity/permissions; ensure final close is observed. |
| `recovered_records`, `recovery_available` | Securely inspect/preserve recovered records; the availability flag records a known path, not proof it still exists. |
| `dropped_records`, `retention_evicted` | Investigate lost records vs bounded retention eviction. Set appropriate alerts for each. |
| `critical_persistence_failed` | Escalate critical delivery/persistence failure, including fatal-only terminal failure. This signal is latched. |
| `shutdown_dropped_records`, `shutdown_failed`, `close() == False` | Alert through the host; record failure to recover pending records or close resources. |
| `schema_suppressed_records`, `worker_failed` | Investigate event schema violations or worker failure without copying raw data to logs. |
| `persistence_available` | Primary file stream is currently open; false is normal before the first file event and after close. |

Monitor cumulative counters with lifecycle state and deltas, not as a complete external durability guarantee. Do not depend on a failed logger to report its own failure. Read the [delivery result contract](README.md) for disposition and sink flags.

### Drain and supervise synchronous sinks

The per-instance dispatch lock spans synchronous delivery. A Python stream, pipe, terminal, network mount, or filesystem may block inside write or flush. Checked writes detect reported short writes or zero progress; they cannot interrupt a call that never returns.

A production host must:

- Continuously drain stdout/stderr, including fallback file descriptor 2.
- Monitor application progress and apply an external execution deadline or watchdog with a finite termination grace period.
- Preserve completed files and any recovered journal after failure; keep application checkpoints separately.

For a finite Linux batch job (GNU timeout, with deployment-specific deadline):

```sh
timeout --kill-after=5s 600s python -m smart_cross_linker --content docs --output related-links.json --log-profile FATAL_ONLY
```

A persistent BurstDetector service needs a heartbeat/progress monitor and bounded restart/shutdown policy, not a fixed short lifetime. Forced termination may prevent Python cleanup and lose in-memory records; refit/replay detection state from a separate application checkpoint.

The supplied Gatsby adapter has a configurable positive child timeout (10 minutes default), bounded per-stream diagnostic capture (1 MiB default, max 16 MiB), and kills stalled/excess-output children. This bounds the child invocation; the host build process must still be supervised and its streams drained. No untrusted native output is forwarded by the helper.

## 6. Troubleshoot and recover

| Symptom | Check first | Resolution |
| --- | --- | --- |
| Successful PRODUCTION job, directory but no log file | No enabled events | Expected for a quiet run; generate a controlled critical diagnostic to test delivery. |
| No DEBUG or INFO records | Profile, threshold, detail | Use DEVELOPMENT during a bounded diagnostic window; restore prior settings. |
| File missing despite critical event | `log_result()` flags, health, recovery | Inspect private directory and journal; alert on partial/failed persistence. |
| Application stops making progress | Collector drainage, storage latency, external deadline | Apply watchdog/restart policy; do not expect logger I/O to time out internally. |
| Logs grow across jobs | Per-session limits vs host history | Enforce global quotas and reclaim inactive artifacts safely. |
| Exit status 2 | Application failure, required persistence/terminal delivery, worker failure | Inspect trusted health and application monitor; status alone does not identify the cause. |
| Close reports failure | Pending, dropped, shutdown counters | Record final state through separate monitoring, preserve available evidence, investigate and qualify before restart. |
| FATAL_ONLY emits nothing when a fatal occurs | stderr and fd 2 capture | Correct host drainage/routing. Do not enable disk fallback implicitly. |

**Recovery workflow:**

1. Capture safe delivery and health signals through the trusted monitor; preserve the application's status.
2. Fix the failing sink or storage capacity, using the incident response policy. Attempt `recover()` for pending sanitized records while the logger is available. After close, a known recovery path may still be returned; verify it exists within the restricted environment.
3. Preserve the journal and completed log files only through approved incident channels. Do not print returned recovery paths or raw host errors.
4. Recover/replay application data from its own checkpoint. Logger recovery is diagnostic recovery, not transaction or application-state recovery.
5. Restart only under the approved policy; recheck critical delivery and monitor status.

See [destination-failure](cookbook/README.md#destination-failure), [recovery-after-failure](cookbook/README.md#recovery-after-failure), and [monitor-health](cookbook/README.md#monitor-health) for controlled demonstrations.

## 7. Assign security and operational ownership

These are deployment roles, not necessarily separate people. Assign an accountable owner before rollout. Keep event catalogs reviewed and trusted; use restricted directories and collectors, and keep raw application results/crash dumps separately protected.

| Responsible role | Required controls and handoff |
| --- | --- |
| Application maintainer | Select profile explicitly; emit allowlisted non-sensitive events; close on normal/handled exits; preserve application status; own state/checkpoints and replay; report safe final health. |
| Platform / deployment operator | Drain stdout/stderr including fd 2; monitor progress; configure watchdog and bounded termination/restart; provision private log/temp directories; respond to stalls or collector failures. |
| Storage / retention operator | Size and enforce disk/inode quotas across concurrent sessions and temp storage; alert before exhaustion; archive/delete verified inactive artifacts only; preserve incident evidence. |
| Security / incident responder | Approve event content, file/journal/collector access, application output and crash-dump policy; investigate abnormal loss/disclosure through restricted channels. |
| Release owner | Record profile, watchdog/collector settings, quota/retention, owners, qualification results and rollback procedure. Withhold rollout until controls are validated; code merge is not deployment approval. |

## 8. Qualify the deployment

- [ ] Select an explicit profile consistent with infrastructure: FATAL_ONLY for diskless logging, PRODUCTION for required critical file persistence, OFF only if suppressing all configured diagnostics is acceptable.
- [ ] Verify continuous collector drainage and alert routing with a controlled critical event; test congestion/stalls and external deadline/restart.
- [ ] For file-backed hosts, exercise permissions/ACLs, rotation, quota alerts, journal recovery and concurrent-session retention.
- [ ] Test clean shutdown and sink failures; expose final health, dropped-record counts and shutdown status through an independent monitor.
- [ ] Exercise restart, checkpoint and replay separately; establish how incident artifacts are preserved after a crash.
- [ ] Record target-environment validation, assigned owners and an approved rollback/restart procedure.

The [cookbook validation](cookbook/VALIDATION.md) records local Linux/Python 3.12 verification. Before release, qualify Windows/macOS ACLs and platform paths where applicable, the target filesystem/collector (including real congestion, disk exhaustion and termination), full Gatsby deployment, and live Ollama/broker traffic. A local fixture does not certify hard real-time behavior, performance at production scale, crash-dump security, power-loss durability, or external dependency vulnerability scanning.

## Further reading

The operator workflow follows common logging documentation patterns: Python's [Logging HOWTO](https://docs.python.org/3/howto/logging.html) and [Logging Cookbook](https://docs.python.org/3/howto/logging-cookbook.html) separate levels, handlers and worked configurations; Apache Log4j's [Appenders](https://logging.apache.org/log4j/2.x/manual/appenders.html), [Rolling File Appenders](https://logging.apache.org/log4j/2.x/manual/appenders/rolling-file.html) and [Status Logger](https://logging.apache.org/log4j/2.x/manual/status-logger.html) separate delivery, retention and internal logging health. The settings and guarantees above are GlidePhaseLogger-specific.
