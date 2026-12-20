# Production deployment controls

GlidePhaseLogger is synchronous, application-independent and dependency-free. The following controls are part of the production contract, not promises of hard real-time behavior.

## Select the durable policy explicitly

- **FATAL_ONLY**: CRITICAL/MINIMAL to stderr; no normal files, temporary recovery journal, or log-directory creation even on sink failure. A supervisor may still capture stderr externally.
- **PRODUCTION**: CRITICAL/MINIMAL to file and stderr; synchronous file persistence and required critical persistence by default. A console-only override must explicitly disable required persistence.
- **OFF**: suppress configured diagnostics. This is not equivalent to fatal-only.
- Do not register raw input data or exception messages as events. Protect application results and host crash dumps independently.

## Drain and supervise synchronous sinks

A Python stream, pipe, terminal, network mount or physical filesystem can block inside a write or flush. Checked write counts detect short writes and zero progress reported by the sink, but cannot interrupt a call that never returns. Holding the per-instance dispatch lock during synchronous delivery is intentional; do not assume that the logger itself enforces a wall-clock deadline.

A production host must continuously drain stdout/stderr (including fallback fd 2), monitor job progress, and apply an external execution deadline or watchdog with a finite termination grace period. For a finite Linux batch job, an illustrative supervisor command is:

```sh
timeout --kill-after=5s 600s python -m smart_cross_linker --content docs --output related-links.json --log-profile FATAL_ONLY
```

Choose the deadline based on the workload. A persistent BurstDetector service should use an external heartbeat/progress monitor and a bounded restart/shutdown policy, not a fixed short lifetime. If the host forcibly kills the application, Python cleanup and in-memory recovery cannot be guaranteed. Retain completed files and any recovered journal; refit/replay detection state from a separate application checkpoint.

The supplied Gatsby adapter sets a configurable positive child timeout (10 minutes default), a bounded per-stream diagnostic capture (1 MiB default, max 16 MiB), and kills stalled/excess-output children. This bounds the child invocation; the hosting build process must still be supervised and its own output drained. No untrusted native output is forwarded by the helper.

## Storage and retention

Normal files are allocated only on the first enabled log event or explicit rotation. A quiet successful PRODUCTION job prepares the directory but does not create an empty log file. FATAL_ONLY creates neither.

Default maximum normal-file allocation per session is 10 × 10 MiB, plus one recovery journal up to 1 MiB in the configured directory and potentially one up to 1 MiB in a private OS temporary directory. These limits are per session, not across jobs or processes. A crash can leave a partial file or temporary journal artifact.

For file-backed production:

1. Assign a private log directory with an operational disk/inode quota and an alert threshold below it. Apply a separate quota and retention policy to the OS temporary recovery area.
2. Provision a storage budget for concurrent sessions and completed history. Set max_lines, max_bytes, max_files and journal limits to suit the workload.
3. After stopping/quiescing the relevant jobs (or using a deployment-specific active-session registry), archive or delete expired files and abandoned temporary journals. Do not delete active files or another process's logs from inside the logger. The logger deliberately does not attempt global automatic deletion, which could race with active sessions and remove evidence.
4. Report logger health and final close status through a trusted host monitor. The new shutdown_dropped_records count and shutdown_failed flag distinguish records not recoverable at final close. Do not log returned recovery paths or raw host errors.

For a host without storage infrastructure, use FATAL_ONLY instead of assuming a console-only standard profile prohibits all disk fallback.

## Operational ownership and handoffs

These are deployment roles, not necessarily separate people. Assign an accountable owner for each before deploying; the library does not provide a supervisor, collector, or site-wide retention service.

| Responsible role | Required control | When / response to failure |
| --- | --- | --- |
| Application maintainer | Select a profile explicitly; emit only allowlisted, non-sensitive events; close the logger on normal and handled-error exits; preserve application exit status. Own detection state/checkpoints and replay. | At integration and shutdown. Report final health to the host without raw exception text or recovery paths. Never treat log recovery as detection-state recovery. |
| Platform / deployment operator | Provide continuously drained stdout/stderr (including fd 2), progress monitoring, bounded watchdog and termination grace, and private log and temporary directories where applicable. | Before startup and throughout execution. Alert on stalls or collector failures; apply the configured termination/restart policy. Hard kills may lose in-memory records. |
| Storage / retention operator | Size and enforce disk/inode quotas across concurrent sessions and temporary recovery storage; alert before exhaustion; govern retention and access. | Continuously monitor capacity. Archive or remove only verified inactive artifacts; preserve incident evidence under the applicable retention policy. |
| Security / incident responder | Approve event content and access controls for collectors, files, journals, application output and host crash dumps. | At release and after configuration changes. Investigate abnormal loss or disclosure through restricted incident channels; do not copy raw diagnostic data into general-purpose logs. |
| Release owner | Record the chosen profile, watchdog/collector settings, quota/retention policy, responsible owners, and deployment qualification results. | Before production rollout. Withhold rollout if required controls or target-environment tests are missing; merging code is not deployment approval. |

## Operator readiness checklist

- [ ] Verify that the selected profile matches infrastructure: FATAL_ONLY for diskless logging, PRODUCTION for required critical file persistence, or OFF only when complete diagnostic suppression is explicitly acceptable.
- [ ] Confirm the collector continuously drains all configured streams, alert routing receives a controlled critical event, and congestion/stall tests exercise the external timeout or restart policy.
- [ ] For file-backed deployments, test permissions, rotation, quota alerts, recovery behavior and retention of inactive artifacts under concurrent load.
- [ ] Test clean shutdown and sink failures; surface the logger's final health, dropped-record count and shutdown status through a separate trusted host monitor. Do not depend on a failed logger to report its own failure.
- [ ] Exercise restart and application checkpoint/replay independently of log recovery. Establish how the operator preserves recovered diagnostic artifacts after a crash.
- [ ] Record target-environment validation and an approved rollback/restart procedure.

## Release qualification

Locally verified on Linux/Python 3.12. Validate ACLs and platform-specific paths on Windows/macOS, target filesystem latency, collector congestion and supervisor termination, full Gatsby deployment, and live Ollama/broker traffic before production release. No external dependency vulnerability scan or OS crash-dump certification is represented by the unit tests.
