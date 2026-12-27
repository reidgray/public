# Operational responsibilities

GlidePhaseStreamTester is a single-process, playback-aware HTTP load generator. The [cookbook](cookbook/README.md) demonstrates functional use. Responsibility for production authorization, deployment, capacity, observability and incident response remains with the operator and the service owner.

## Before the run

| Responsibility | Operator action |
|---|---|
| Authorization | Obtain approval for the **specific** target, traffic sources, load window, ceilings, and stop conditions. Loopback examples require no remote opt-in; use `--allow-remote` only for approved targets. |
| Change control | Record package version, configuration, content representation/digest, environment, traffic plan, thresholds, contacts, and affected service dependencies. |
| TLS and content | Validate DNS, certificate chain and hostname normally. Obtain representative encoded bitrate and content hashes from a trusted source. Do not disable verification. |
| Generator capacity | Run the calibration recipe; leave headroom for scheduling, memory, descriptors, network bandwidth, report processing and logging. |
| Service capacity | Agree on server/CDN quotas, observability, retry policy, approved peak and stop signals with the service owner. |
| Storage | Use new report paths and private log directories; set retention and allot space; monitor downstream collectors. Consider FATAL_ONLY if routine diagnostic file storage is unavailable. |

## Execute and monitor

1. Validate the configuration. Check the total client ceiling, rate/burst, request count, bytes and failure caps; ensure the duration and ramp are appropriate.
2. Start with a small authorized connectivity check. Increase load gradually, watching the origin and generator independently.
3. Observe per-group completions, failures, startup, stalls, eligible range deadlines and interval payload rate. Use generator wakeup lag, CPU, RSS, descriptors and dropped telemetry as quality signals.
4. Stop or lower load if an agreed limit is approached, the service owner requests it, or unexpected service degradation, resource saturation or loss of trustworthy telemetry occurs. Ctrl-C attempts to stop and flush a partial final; forced termination is not guaranteed to preserve evidence.
5. Compare the final verdict and exit status. Preserve failed and incomplete reports as well as passing ones. Separate measured outcomes from estimates.

## After the run

| Exit | Meaning and response |
|---:|---|
| 0 | Config validation or the configured workload acceptance passed. Review generator capacity and measurement limitations before interpreting service performance. |
| 1 | Acceptance criterion violated. Inspect the specific group or global violation; determine whether the service, generator or test design caused it. |
| 2 | Configuration, I/O or requested diagnostic outcome error. Diagnose and correct before rerunning. Do not assume a final report exists. |
| 3 | Incomplete evidence or budget stop without a threshold violation. Review completed work, missing metrics and budget reasons; do not call it a pass. |
| 4 | Unexpected execution error. Preserve partial reports and diagnostics; investigate before repeating. |
| 130 | Interrupted. Confirm traffic ceased and assess partial evidence. |

Archive the exact configuration, report, diagnostic status, resource observations and environment information. Where possible, retain independent origin metrics with the same time window. Remove private certificate keys when local TLS exercises end. Protect potentially sensitive operational artifacts, even though the tester does not include content paths or digests in telemetry.

## Scope and escalation

The load model is synthetic CBR playback and HTTP application delivery, not actual decode/render quality or a physical network trace. A loopback fixture validates behavior but does not certify system-scale or remote service performance. Phase 5 screening documents generator limitations; do not use its highest tested concurrency as a capacity claim. HLS/DASH and distributed load generation are outside this release.
