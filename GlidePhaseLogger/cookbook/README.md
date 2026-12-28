# GlidePhaseLogger Configuration Cookbook

Runnable operator recipes for v0.3.1. Each uses the local package, real shared CLI parser and synthetic trusted events in isolated temporary directories. No installation, dependencies, real credentials, live services, or deployment logs are required.

[Operations Guide](../OPERATIONS.md) · [API and configuration reference](../README.md) · [Recorded validation](VALIDATION.md)

## Run the recipes

From the repository checkout's `GlidePhaseLogger` directory (Python 3.10+):

```sh
python -m cookbook.scenarios list
python -m cookbook.scenarios all
python -m cookbook.scenarios all --json
```

Run an individual recipe with `python -m cookbook.scenarios NAME`. The runner checks actual records, return values, files and health counters. Exit 0 means all selected checks passed; exit 1 means at least one failed. The output contains safe evidence, not raw records, paths, or exception messages. The individual recipes below show the configuration **options for an integrating application's shared logging CLI**; the runner applies them internally. Do not pass those options directly to the scenario runner.

| Recipe | Use when… |
| --- | --- |
| [development](#development) | Debugging a local application |
| [standard](#standard) | Monitoring routine runs |
| [production](#production) | Preserving critical records with minimal noise |
| [diskless](#diskless) | Operating without logger-managed storage |
| [off](#off) | Suppressing all configured diagnostics |
| [temporary-verbosity](#temporary-verbosity) | Investigating a short-lived issue |
| [rotation-retention](#rotation-retention) | Controlling file count and size |
| [destination-failure](#destination-failure) | A stream or file destination fails |
| [recovery-after-failure](#recovery-after-failure) | A failing application and primary file sink |
| [monitor-health](#monitor-health) | Tracking failed delivery and final loss |
| [cli-configuration](#cli-configuration) | Validating options and explicit overrides |
| [supervisor](#supervisor) | Bounding an external child invocation |

## Development

**Goal:** See debug events, allowed numeric measurements, and sanitized exception metadata in local development.

**Configuration:** `--log-profile DEVELOPMENT --log-dir logs`

```sh
python -m cookbook.scenarios development
```

**Verify:** One DEBUG record is delivered to stderr and a normal file; both contain the same trusted event, allowed `count=7`, and exception class. The synthetic raw exception text is absent.

**Tradeoff:** More formatting, file and console I/O; never register raw input or secret-bearing text.

## Standard

**Goal:** See routine INFO and higher events, with approved measurements.

**Configuration:** `--log-profile STANDARD`

```sh
python -m cookbook.scenarios standard
```

**Verify:** DEBUG is suppressed, one INFO event appears on stderr with the allowed count, and neither exception metadata nor raw text appears. No configured log directory is created on successful console-only delivery.

**Tradeoff:** Console delivery is synchronous; recovery storage may be used if delivery fails. This is not a diskless guarantee.

## Production

**Goal:** Minimize ordinary diagnostic work and require critical persistence.

**Configuration:** `--log-profile PRODUCTION --log-dir logs`

```sh
python -m cookbook.scenarios production
```

**Verify:** A quiet run exits 0 and creates no empty normal file; a CRITICAL event reaches file and stderr without measurement details; ERROR is suppressed. The logger is configured with SYNC and required critical persistence, and a primary stream is open after the enabled event.

**Tradeoff:** Suppression reduces routine logging work; critical file delivery synchronizes and can block. This verifies configuration and normal writes, not latency or power-loss durability. Use externally drained sinks and a watchdog.

## Diskless

**Goal:** Keep fatal diagnostic delivery without logger-managed files or a journal.

**Configuration:** `--log-profile FATAL_ONLY`

```sh
python -m cookbook.scenarios diskless
```

**Verify:** DEBUG through ERROR are suppressed. One minimal CRITICAL record reaches stderr. A deliberately zero-progress stderr writer results in exit 2; even then, no storage or journal objects are constructed and no log directory is created. The fixed emergency fd 2 path is observed via a mock rather than writing to the host's fd 2.

**Tradeoff:** External collectors may write stderr to disk outside the library. No on-disk recovery is available. Conflicting overrides are rejected; arrange reliable host capture.

## OFF

**Goal:** Deliberately suppress even fatal configured diagnostics.

**Configuration:** `--log-profile STANDARD --log-level OFF`

```sh
python -m cookbook.scenarios off
```

**Verify:** A CRITICAL event has disposition SUPPRESSED. No configured diagnostic output or log-directory creation occurs in the fresh session.

**Tradeoff:** Loss of diagnostic visibility. OFF is not a profile or FATAL_ONLY; independent emergency output and host reporting are not a promise of silence in all failure paths.

## Temporary verbosity

**Goal:** Raise a STANDARD instance's diagnostic detail during a bounded investigation.

**Configuration:** Start with `--log-profile STANDARD`, then use the supported instance controls:

```python
previous = (logger.level, logger.detail)
try:
    logger.set_level("DEBUG")
    logger.set_detail("VERBOSE")
    # Perform the bounded diagnostic operation with allowlisted events.
finally:
    logger.set_level(previous[0])
    logger.set_detail(previous[1])
```

```sh
python -m cookbook.scenarios temporary-verbosity
```

**Verify:** DEBUG is suppressed before and after the window; one temporary DEBUG with exception class appears. INFO continues at STANDARD detail after restoration, with no raw exception text.

**Tradeoff:** The settings apply to the logger instance, not one concurrent request. Coordinate the window with other workers, monitor overhead, and restore previous values. FATAL_ONLY rejects this change.

## Rotation retention

**Goal:** Bound normal diagnostics by lines, bytes and file count.

**Configuration for the small fixture:** `--log-profile STANDARD --log-destination FILE --log-max-lines 2 --log-max-files 2 --log-max-bytes 4096`. For the independent byte-limit trial, use `--log-max-lines 10000 --log-max-files 10 --log-max-bytes 4096`.

```sh
python -m cookbook.scenarios rotation-retention
```

**Verify:** Seven records with a two-line/two-file policy retain the newest three records in two normal files. A prior session's file remains untouched. The separate 100-record byte-cap trial rotates without exceeding 4,096 bytes per file and retains all records.

**Tradeoff:** A restrictive cap evicts older records earlier; journal bounds are separate. The tiny values are for a test, not a production sizing recommendation. Enforce quotas and retention across sessions outside the library.

## Destination failure

**Goal:** Understand what a failed stream or invalid file destination means for the host.

**Configuration:** `--log-profile STANDARD --log-destination STDOUT`; separately, use `--log-profile PRODUCTION --log-dir <private-directory>` for required persistence (replace the placeholder).

```sh
python -m cookbook.scenarios destination-failure
```

**Verify:** A zero-progress stdout fixture falls back to stderr with disposition RECOVERED, one delivery failure, and DEGRADED health; no disk fallback is needed. A real file used in place of a directory prevents required persistence initialization and an otherwise successful application returns 2.

**Tradeoff:** Successful fallback does not mean the original sink is healthy. The fixture does not simulate a permanently blocked sink; monitor the host, drain output, and supervise deadlines.

## Recovery after failure

**Goal:** Preserve an allowlisted fatal diagnostic when the primary file write fails.

**Configuration:** `--log-profile PRODUCTION --log-dir logs`; optionally size `--log-recovery-max-records 128 --log-recovery-max-bytes 1048576`.

```sh
python -m cookbook.scenarios recovery-after-failure
```

**Verify:** A synthetic unexpected application exception plus an injected primary-file emit failure returns 2. The actual recovery journal contains the sanitized GP-5001 critical record, remains available after close, and reports one recovered record; raw exception/sink error text is absent.

**Tradeoff:** This exercises real journal storage with an injected write failure, not a crash or physical disk fault. Preserve recovered files through restricted incident channels; do not print paths. Application checkpoint/replay is distinct.

## Monitor health

**Goal:** Detect a critical record that cannot reach required storage.

**Configuration:** `--log-profile PRODUCTION --log-destination FILE --log-dir logs`. Integrate `log_result()`, `get_health()`, and the final `close()` result with an independent trusted host monitor.

```sh
python -m cookbook.scenarios monitor-health
```

**Verify:** Inject both a primary file emit failure and failed journal storage. The fallback console may still receive the record, but required file delivery is not accepted (PARTIAL). One record is pending before close; close returns false, pending becomes zero, exactly one dropped and one shutdown-dropped record are reported, and critical persistence and shutdown failure flags are true. A second close does not count the loss again.

**Tradeoff:** The injected failures make the loss deterministic without exhausting the host's disk. Use separate monitoring for alerts; do not log the failure through the failed sink.

## CLI configuration

**Goal:** Verify supported combinations and reject invalid options before deployment.

**Configuration example:** `--log-profile PRODUCTION --log-destination STDERR --no-log-require-critical-persistence` explicitly opts out of required file persistence.

```sh
python -m cookbook.scenarios cli-configuration
```

**Verify:** FATAL_ONLY with DEBUG, PRODUCTION with console-only destination but required persistence, and a normal-file byte limit below 4,096 are rejected. The explicit console-only override accepts critical stderr delivery, preserves a nonzero application status of 7, and still allows disk fallback if needed.

**Tradeoff:** This override weakens PRODUCTION's default persistence; use FATAL_ONLY rather than this override if logger-managed disk use is forbidden.

## Supervisor

**Goal:** Bound a finite external child invocation independently of logger I/O.

**Configuration:** Deploy a watchdog appropriate to the application; for finite Linux batches, GNU `timeout --kill-after=5s 600s <application-and-arguments>` is an illustrative pattern, not a universal timeout.

```sh
python -m cookbook.scenarios supervisor
```

**Verify:** A controlled Python child that sleeps for five seconds is terminated/reaped by `subprocess.run` with a 0.25-second timeout; the runner catches TimeoutExpired. No real workload or blocked filesystem is involved.

**Tradeoff:** Forced termination can lose in-memory records; keep application checkpoints separately. Qualify actual collector drainage, watchdog grace period, service restart and incident handling on the deployment target.

## Reuse the shared options in your application

```python
from glidephase_logger import ApplicationBoundary, GlidePhaseLogger, LoggerConfiguration
from glidephase_logger.config import SafeArgumentParser, add_logging_arguments

parser = SafeArgumentParser()
add_logging_arguments(parser)
config = LoggerConfiguration.from_namespace(parser.parse_args())
logger = config.create(lambda **options: GlidePhaseLogger("Worker", **options))
raise SystemExit(ApplicationBoundary(logger, timestamp=config.timestamp).run(lambda: 0))
```

This minimal entry point exercises the same configuration path used by the recipes. Add reviewed application-specific events and actual work before deployment. The constructor validates profile/parameter conflicts. For the full integration pattern see [README.md](../README.md).

## Validation boundaries

The [runner](scenarios.py) verifies each recipe using normal files in fresh temporary directories, captured streams and controlled fault injection. It returns observed evidence rather than example output. [VALIDATION.md](VALIDATION.md) describes the recorded run. The scenarios do not test a live service, hostile host, physical disk failure, power loss, large-scale concurrent workloads, or real platform-specific collector/ACL settings. Complete the [deployment checklist](../OPERATIONS.md#8-qualify-the-deployment) before production rollout.
