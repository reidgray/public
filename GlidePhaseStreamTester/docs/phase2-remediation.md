# Phase 2 measurement integrity — v0.1.2

## Scope

Preserve the audited and hardened v0.1.1 release. Address R-02, R-03, R-04, R-06, R-07, R-08 and A-05. R-05 (reporting interference), A-02/A-04 (larger modular refactor) and generator resource instrumentation remain Phase 3 items. An optional overrun criterion exposes the timing impact but does not solve synchronous reporter blocking.

| Audit finding | Implemented remediation | Evidence |
|---|---|---|
| R-02 | Count every admitted eligible range at demand time; met/missed/censored/pending outcomes, failure as miss, cancellation before deadline as censored and late cancellation as miss. | Failed, late, admission-delayed, censored and overdue-cancelled range tests. |
| R-03 / A-05 | Separate run state, verdict, exit code, per-group evidence and thresholds. Require complete finite plans by default; intentional continuous cancellation can be explicitly accepted with evidence. | All-cancelled CLI exits 3; per-group failure, continuous, missing-sample, exact startup and overall overrun tests. |
| R-04 | Distinguish validated transfer from virtual playback start and completion; validated short-file EOF fallback; default projected tail separate from time observation; optional real-time drain. | EOF, projection, real-time completion and cancelled-drain tests. |
| R-06 | Cancel/drain tasks on external cancellation and emit best-effort partial final report; propagate cancellation to API and CLI. | Direct task cancellation and actual POSIX CLI SIGINT tests. Cannot guarantee a write on repeated interrupt, forced process termination or unusable sink. |
| R-07 | Optional trusted SHA-256 per group content path, calculated incrementally across requests. | Matching, same-size changed-range, and unverified cancellation tests. No claim of content authenticity without a trusted expected digest. |
| R-08 | Track unexpected request/session faults, gather outstanding tasks, emit final error type and distinct exit 4. | Injected internal fault test. Broken reporter test verifies no duplicate write attempt. |

## Measurement decisions

- Range deadlines are conservative whole-range deadlines expressed before admission, not actual presentation timestamps. Failed eligible ranges cannot meet their promised delivery regardless of when the failure occurs. Early administrative censoring is not treated as successful or as a definitive timing miss; all eligible counts and outstanding/censored cases remain visible.
- If the file is validated complete but shorter than the normal startup threshold, play can start at EOF. This is a separately labeled fallback, not a claim that the startup threshold was achieved sooner.
- Projected playback tails preserve transfer-focused workload behavior; users who want realistic client occupancy can opt into real-time drain. Neither mode decodes real media. Observed rebuffer ratios never include a projected stall-free tail.
- Optional SLA thresholds default to null; the default is a transfer/plan/evidence acceptance policy, not a guarantee of every playback deadline. Failure ratios count completed plus failed outcomes, not cancelled or byte-limited sessions as hidden successes. Hash mismatches are hard failures even if a tolerable failure ratio was configured.
- A stopped finite schedule cannot pass merely because no network error occurred. Continuous scenarios use duration as the intended boundary. Exceptions and interruptions carry different exit codes from acceptance failures.
- Existing Phase 1 workload guards, TLS and target security policy remain in force. No external targets were used for this verification.

## Remaining limitations

Timing is application-observed and depends on generator scheduling. Playback is a constant-bit-rate model, not a codec, timestamp-aware segment engine, or proof of presentation quality. HTTP response durations include intentional read pacing; estimated future playback is not elapsed time. Reporting remains synchronous and can cause duration overrun; it must be isolated in Phase 3. No sustained scalability or production benchmark, distributed synchronization, adaptive streaming, or independent current dependency scan has been performed for this release.
