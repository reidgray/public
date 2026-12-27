# Configuration reference

YAML file with `test`, `server`, `groups`, and optional `acceptance`. Unrecognized or duplicate keys and unsupported modes are errors. YAML anchors/aliases and merge keys are not supported. Files are limited to 1,000,000 bytes, 32 nesting levels and 50,000 YAML nodes; use 1–128 groups and 1–2,048 paths per group. Groups must have unique IDs. Durations are in seconds, bitrate is in bits per second, payload limits and requested range size are bytes. Use one or more origin-relative paths beginning with a single slash. The server URL must be an HTTP or HTTPS origin with optional port, without credentials, query, or path.

## Test parameters

| Parameter | Default | Meaning |
|---|---:|---|
| duration | 30 | Scheduling deadline; workload cleanup can cause measured overrun. Final-report flushing is separate. |
| ramp_up | 0 | Stagger client starts within each group; must be shorter than duration. |
| statistics_interval | 5 | Time between periodic JSON reports. Very short completed tests may emit only final output. |
| request_timeout | 30 | Maximum wait for response headers or each active read; intentional pacing excluded. |
| seed | 1 | Seed for repeatable URL selection. Network scheduling is not deterministic. |
| max_clients | 1000 | Scenario client ceiling, bounded to 10,000. A limit is not a tested throughput claim. |
| max_requests | 100000 | Maximum admitted application HTTP requests across all groups. |
| max_payload_bytes | 1073741824 | Aggregate application bytes read, including any extra byte used to verify response length. |
| max_inflight_read_bytes | 16777216 | Maximum shared outstanding application-read reservations (1 KiB–64 MiB). |
| request_rate_per_second | 500 | Shared token-bucket request admission rate. |
| request_burst | 50 | Maximum immediate token burst. |
| max_failures | 100 | Stop new admissions and further reads after this many observed request failures. Already admitted requests may report additional failures. |
| failure_backoff_initial | 0.1 | Initial delay after a failed repeating session. |
| failure_backoff_max | 5 | Maximum exponential delay; the configured session delay still applies. |
| report_queue_capacity | 4 | Pending periodic snapshots (1–16); one additional final slot is reserved. |
| report_flush_timeout | 10 | Maximum wait for final delivery after workload cleanup (0.05–300 seconds). |
| health_sample_interval | 0.05 | Event-loop lag probe cadence (0.01–10 seconds). |


## Group parameters

| Parameter | Default | Meaning |
|---|---:|---|
| id | Required | Unique group identifier. |
| clients | Required | Number of virtual clients. |
| paths | Required | List of origin-relative paths. |
| media_bitrate_bps | Required | Constant encoded bit rate used by the virtual playback model. |
| mode | progressive | Either progressive or range. |
| startup_buffer_seconds | 2 | Normal startup target; a short, fully validated object may start at EOF. |
| max_buffer_seconds | 8 | Read-ahead pacing threshold; at least the startup buffer. Not a hard transport memory bound. |
| range_bytes | 262144 | Requested range size for range mode. |
| max_session_bytes | 1073741824 | Upper bound on payload bytes read per session, across its requests. |
| iterations | 1 | Number of media sessions per virtual client; 0 repeats until the test deadline. |
| session_delay | 1 | Delay between a client's sessions. |
| selection | sequential | Sequential (client-index offset) or random (seeded). |
| playback_completion | projected | projected: estimate a post-EOF drain separately from observation; realtime: hold the client until observed buffer depletion or run cancellation. |
| expected_sha256 | {} | Optional mapping of configured content paths to trusted 64-digit hexadecimal SHA-256 digests. Verified only after receiving an entire valid representation. |

## Acceptance criteria

The optional top-level `acceptance` applies the same criteria to each group independently (so one group cannot hide another group's failure); the overrun, generator lag and reporting-drop criteria apply to the whole run. Null disables optional measurement thresholds. A configured threshold when the relevant metric is undefined is incomplete, not zero or a pass.

| Parameter | Default | Meaning |
|---|---:|---|
| max_session_failure_ratio | 0 | Maximum failed / (completed + failed) media sessions. |
| max_request_failure_ratio | 0 | Maximum failed / (completed + failed) HTTP requests. |
| max_range_deadline_miss_ratio | null | Range groups only: maximum missed / resolved eligible deadlines. |
| max_rebuffering_ratio | null | Maximum observed stall / (observed play + stall). Startup and projected tail excluded. |
| max_startup_latency_ms | null | Maximum observed startup latency in milliseconds (all observations, not reservoir-based). |
| min_playback_started_ratio | null | Minimum started-playback / started-session ratio. |
| min_completed_sessions | 1 | Minimum verified complete transfers per group. |
| max_run_overrun_seconds | null | Whole-run upper bound on elapsed time exceeding configured duration, including workload cleanup but not report flush. |
| max_event_loop_lag_ms | null | Whole-run maximum observed generator wakeup lag; missing probe evidence is incomplete. |
| max_dropped_periodic_reports | null | Maximum periodic snapshots dropped because the report queue was full. Does not count skipped scheduling ticks. |
| allow_byte_limited | false | Permit intentionally per-session-byte-limited transfers; adjust minimum completed sessions explicitly if desired. |
| allow_duration_cancellations | false | Allow cancellation at the duration deadline for continuous groups only (iterations: 0). Does not waive the finite-plan requirement or other criteria. |

At least one modeled playback startup per group is required even with a zero completed-session minimum. Budget interruptions and missing finite-plan sessions are incomplete; configured digest mismatches always fail, and requested digests that cannot be verified leave insufficient evidence. A default pass confirms the default acceptance criteria only, not a strict zero-deadline-miss or zero-stall SLA. For example, set `max_range_deadline_miss_ratio: 0` to require every resolved range deadline to be met. A cancelled continuous scenario may pass with an explicit allowance and sufficient evidence; an all-cancelled default finite run cannot pass.

## Optional application diagnostics

Diagnostics are configured separately from the workload YAML using CLI `--log-*` options or Python `LoggingOptions`. Logging defaults to OFF, does not require the optional package unless enabled, and never writes diagnostic data to stdout. See [profiles, configuration and status](diagnostics.md).

## Output and exit status

Without `--output`, JSON Lines reports are printed to standard output. An output path must not already exist. Each event has a type (periodic or final), elapsed seconds, aggregate payload bytes, and cumulative per-group counters. Latency fields are milliseconds, throughput is decimal Mbps, ratios are fractions or null if there is no denominator. HTTP statuses and error classes are counted; content URLs are not written to the report. The `workload_budget` object includes admitted requests, application bytes read, peak in-flight reservations, observed failures and stop reasons. Budget-limited sessions and requests are separately counted; an admission rejected before a request starts does not count toward requests started. `validation_bytes` are not included in playable/payload bytes. If available application-read budget cannot prove EOF on a chunked range, the response is not counted complete.

These limits count application operations. They are not physical packet counts, limits on bytes buffered by the OS or HTTP library, or guarantees of a given request rate. A global budget may stop a run before duration is reached. Localhost must resolve exclusively to loopback; non-loopback work requires deliberate authorization. The Python API and CLI share that policy.

### Interval and generator telemetry

The cumulative fields remain available. New fields appear in each event:

| Field | Interpretation |
|---|---|
| sequence | Scheduled capture sequence, starting at 1. Gaps can result from queue drops or cadence ticks skipped while the loop is late. |
| interval | Start/end workload time, duration, payload bytes/Mbps, process CPU percent, group counter deltas, request-start rate, resolved-deadline and rebuffer ratios, latency observation counts and means. Covers time since the preceding delivered capture (or run start). |
| groups.*.active_clients / active_sessions / active_requests | Instantaneous virtual clients that have started and not exited, sessions including real-time drain, requests admitted but not terminal. Peak client/session gauges are cumulative maxima. |
| generator_health.event_loop_lag | Sample count, mean/max from all observations (mean rounded to three decimal places in milliseconds), and potentially approximate reservoir percentiles in milliseconds. Null if no sample. |
| generator_health.probe_ticks_skipped | Probe ticks missed while the loop was late; no burst of synthetic catch-up measurements. |
| generator_health.process_cpu_seconds / process_cpu_percent | Process-wide CPU time and one-core-equivalent utilization since run start, including reporter activity so far. May exceed 100%. |
| generator_health.process_lifetime_peak_rss_bytes | Process lifetime peak resident set size on Linux/macOS; null if unsupported. Not current or per-run memory. |
| reporting | Periodic enqueued, previously delivered, dropped and skipped-tick counters; observed periodic-queue high-water and capacity; maximum periodic capture, formatting and previously completed sink durations; current/max delivery queue lag. Durations in seconds. |

Interval bytes and completed operation counters reconcile with final cumulative totals, even after queue saturation. Playback time and startup outcomes are committed at session exit, so their interval deltas are not live instantaneous playback measurements. Latency interval means use differences of accumulated sums and counts from all observations; percentiles and maxima are cumulative only and cannot be subtracted to obtain interval percentiles. A skipped frame widens the next interval rather than inventing samples. A generator lag maximum measures observed wakes, not every possible scheduling delay.

The synchronous Python API callback `emit(event)` is called serially from a dedicated reporter thread, not the event-loop thread. Treat the event as read-only and use a thread-safe sink. Report delivery measurements are as of formatting/capture and exclude the currently executing sink call; the final event cannot contain its own future delivery duration. A confirmed final callback is not a disk fsync. On queue saturation, periodic captures are dropped, with no loss of cumulative workload counters; the final slot is reserved. On sink failure no retry is attempted. On flush timeout the API raises `ReportDeliveryError` (CLI exit 2), and final delivery is unconfirmed. A blocked callback may still complete later; a daemon thread cannot be forcibly interrupted. Avoid indefinite I/O in the callback. Workload duration excludes final delivery wait, and CPU/GIL contention can still affect generator timing.

### Final-result contract

The final event adds `run_state` (completed, duration_elapsed, budget_limited, interrupted or internal_error), `error_type`, `deadline_overrun_seconds` and `acceptance` with criteria, global violations/insufficient evidence, per-group violations/insufficient evidence, verdict and exit_code. Threshold failure takes precedence over incomplete evidence unless the run itself was interrupted or errored.

Relevant additional fields:
- `range_deadlines`, `range_deadline_met`, `range_deadline_misses`, `range_deadline_censored`, `range_deadlines_pending` and reason counts. Ratio denominators exclude censored/pending observations, never failed eligible requests.
- `playback_started`, `startup_threshold_not_reached`, `startup_eof_fallback`, `playback_completed_observed`, `playback_completed_projected`, `playback_drain_cancelled`, `playback_incomplete`, `playback_not_started` and pending outcomes. Legacy `startup_not_reached` remains the no-playback-start count.
- `played_seconds` and `stalled_seconds` are observed model time. `post_eof_projected_seconds` and `modeled_played_plus_projected_seconds` are estimates, not elapsed time. `unplayed_buffer_seconds` is buffered but unconsumed media at incomplete session end.
- `hash_verification_requested`, `hash_verified`, `hash_mismatches`, `hash_unverified` count per-session digest status. Hash digests and paths are not written to telemetry.

| Exit code | Meaning |
|---:|---|
| 0 | Validated configuration or test passed configured criteria. |
| 1 | One or more acceptance criteria failed. |
| 2 | Configuration or report I/O error, or explicitly enabled diagnostics initialization/terminal-delivery/shutdown failure after an otherwise passing run. |
| 3 | Insufficient evidence or incomplete test (including budget stop without criterion failure). |
| 4 | Unexpected execution error; partial final report attempted. |
| 130 | User interruption; partial final report attempted and API cancellation propagated. |

Ctrl-C cancels active tasks and attempts one final partial JSON Lines event. Forced shutdown, repeated interruption, a process crash or a report sink failure may prevent final report persistence. Report files are flushed per event, not guaranteed durable against system power loss. Reporting is isolated from workload I/O on a separate thread. The overrun threshold can detect, not prevent, excessive overrun; the flush timeout bounds the reporter wait, not arbitrary OS I/O or process shutdown.
