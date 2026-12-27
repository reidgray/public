# Verification record — v0.1.0

Executed with Python 3.12.16, aiohttp 3.14.5 and PyYAML 6.0.3.

- 15 automated tests passed (configuration, playback, statistics, local HTTP progressive/range requests, response validation, changed ETag, byte limit, timeout, cancellation, redirects, and local HTTPS certificate validation).
- The example fixture completed four clients in two groups: 2,097,152 payload bytes in total, 18 completed HTTP requests, four completed sessions, no failed or cancelled sessions.
- The local TLS fixture rejected an untrusted certificate and accepted the same privately generated certificate when explicitly trusted by the client. The rejected handshake may produce an expected server-side connection-reset debug message.
- The example YAML passed CLI validation.

These are functional tests against loopback fixtures, not throughput or multi-host benchmarks. The fixture is synthetic bytes, not decoded media. Production server behavior, adaptive streaming, high-concurrency performance and resource headroom remain unverified.

## Phase 1 — v0.1.1

The original 15 tests passed again. Added 18 targeted tests for strict YAML, configuration limits, origin and DNS policy, budget admission/reservations, malformed and duplicate Content-Range, overlong and valid chunked ranges, concurrent request and byte caps, cross-group admission, explicit CLI budget exit status, and failure backoff. All 33 passed on Python 3.12.16 with aiohttp 3.14.5 and PyYAML 6.0.3.

This is local functional regression verification, not a fresh sustained throughput benchmark. The CI vulnerability scan has not run locally; it is a release gate, not evidence of a clean dependency graph.

Installed package locally without fetching dependencies, verified version and configuration validation, and re-ran the four-client local example: 18 completed requests, four completed sessions, 2,097,152 application payload bytes, no failed or cancelled sessions. All active exact constraints matched installed versions.

## Phase 2 — v0.1.2

All 33 original/Phase 1 tests passed again. Added 27 measurement-integrity regression tests (60 total) on Python 3.12.16 with the existing tested dependencies. These exercise observed/projected EOF playback, short-file fallback, real-time drain, deadline miss and censor classification including admission wait, content-digest validation, finite and continuous acceptance, missing observations, per-group and global acceptance, actual CLI SIGINT, unexpected internal faults and a failing report sink. All 60 passed. No remote traffic or fresh production-scale benchmark was performed.

Reinstalled the package locally without fetching dependencies, verified CLI version and both example configurations. The projected-mode local example passed with four completed sessions, 18 successful requests, 2,097,152 payload bytes, four projected playback completions and zero deadline misses. The new real-time example passed with two completed sessions, 16 successful requests, 1,048,576 payload bytes, two observed virtual playback completions and zero deadline misses. Both use deterministic synthetic content on loopback, not decoded media.

## Phase 3 — v0.1.3

Executed on Python 3.12.16, aiohttp 3.14.5 and PyYAML 6.0.3. All 71 tests passed (5.738 seconds in the final source run). The 60 existing tests were retained; the injected-fault test now patches the relocated transport function, and the blocking-telemetry test now asserts isolation, rather than the synchronous overrun it previously exposed. Eleven additional tests cover pure adapter contracts, detached snapshots, interval latency means and totals, generator sampling at shutdown, bounded periodic saturation, thread affinity, final acknowledgement, hung and failed sinks, observed event-loop lag and missing evidence, and new configuration constraints.

The package installed locally without fetching dependencies, reported version 0.1.3, and validated both examples. The end-to-end installed-package runs used the same deterministic local HTTP fixture as Phase 2:

| Scenario | Sessions completed | Requests completed | Payload bytes | Deadline misses | Dropped periodic reports | Acceptance |
|---|---:|---:|---:|---:|---:|---|
| Projected playback | 4 | 18 | 2,097,152 | 0 | 0 | Pass |
| Real-time virtual drain | 2 | 16 | 1,048,576 | 0 | 0 | Pass |

Four projected and two observed playback completions were recorded, respectively. Both runs reconciled interval bytes exactly with final cumulative bytes and ended with zero active clients, sessions or requests. Sampled maximum event-loop lag was approximately 4.9 ms and 8.0 ms respectively for these individual loopback runs; these values are observations, not performance guarantees or comparative benchmark results.

All tests used loopback or pure in-memory fixtures. The local untrusted TLS rejection can emit an expected server-side debug message. No current advisory scan, sustained scalability benchmark or external server test was performed.

## Phase 4 — v0.1.4

Verified the independently maintained GlidePhaseLogger v0.3.1 from Reid Gray's public repository at commit 707df6f520940ab19fd8e8e983061aa2ac3b8766. All ten package source files and the package README and pyproject were fetched from that commit and verified against their Git blob hashes. The logger was built and installed locally without fetching dependencies. No modifications to its source were required.

On Python 3.12.16, using the existing tested aiohttp and PyYAML constraints, all **89 tests passed** with GlidePhaseLogger installed (9.138 seconds on the final source run). The 71 existing regressions were retained and 18 diagnostics tests added. Without the optional logger, 75 tests passed and the 14 actual-logger tests were explicitly skipped. These tests cover optional dependency and option validation, private catalog and leakage checks, profile suppression, FATAL_ONLY no-disk behavior, bounded independent queue, priority for critical terminal events, initialization and flush timeouts, terminal/worker failures, preserved workload error precedence, cancellation, JSONL stdout separation, file rotation and private-directory enforcement.

The installed package reported version 0.1.4 and validated the example configuration. Loopback example tests were independently run under these profiles:

| Example / profile | Completed sessions | Completed requests | Payload bytes | Workload verdict |
|---|---:|---:|---:|---|
| Projected / STANDARD | 4 | 18 | 2,097,152 | Pass |
| Real-time / PRODUCTION | 2 | 16 | 1,048,576 | Pass |
| Projected / FATAL_ONLY | 4 | 18 | 2,097,152 | Pass |

All three reconciled cumulative/interval payloads, had no active operations at final report, and recorded no diagnostic delivery failures before the final report. STANDARD emitted the expected trusted start and pass events; successful quiet PRODUCTION created no normal file; successful FATAL_ONLY created neither the requested directory nor log files and emitted no diagnostic records. These are functional loopback tests, not throughput guarantees.

The supplied CI now has a pinned-logger integration job in addition to base tests and dependency auditing. GitHub Actions and the current advisory scan have not been run for this release. Production-scale workload testing and cross-platform logger storage behavior remain unverified.

## Phase 5 — v0.1.5

The saved v0.1.4 archive was restored after a workspace refresh and verified at SHA-256 8b4c99f6939dddf0457ead93e7dbe5a6cb02707af2c912ad3cd92019b3589f8a. The actual GlidePhaseLogger 0.3.1 was restored from the same pinned Git commit and verified against the source blobs. This release changes the version and adds a separate benchmark harness, result verifier, observer dependency and tests; it does not change the workload or diagnostic runtime calculations.

All 95 automated tests passed with the actual logger and benchmark observer installed (8.979 s). With the optional logger absent and observer installed, 81 tests passed and 14 actual-logger tests were skipped (5.873 s). Six new tests verify scenario bounds/validation, nominal-versus-steady throughput calculation, exact interval reconciliation, missing-final failure, separate CPU headroom criteria and missing resource evidence.

Retained benchmark evidence consists of 33 HTTP workloads (one smoke, 20 tier-sweep cases, 10 profile comparisons and two 60-second initial endurance screens) plus one 30-second idle health probe. Verified all 33 case summaries by recomputing them from final/periodic workload reports and independently observed process samples. 26.10 GB application payload and 228,464 completed requests, zero request/session failures, no primary report loss or diagnostic loss, and reconciled final counters in every retained HTTP case. **16 of 33 passed all screening criteria; 17 failed the stricter screen.** The idle control also exceeded the exact 50 ms maximum-lag screen. These are performance observations and not failed unit tests. The narrative, per-mode results, resource ceilings, limitations and next action are in [Phase 5 results](phase5-benchmark-results.md).

No external media origin was contacted; HTTPS, real-media/network conditions, dedicated-host benchmark repeatability, longer-duration production soak, GitHub Actions and current dependency advisory scanning remain pending qualification beyond these functional and loopback tests.

## Phase 6 — v0.1.6

The complete 16-recipe executable cookbook verified against an installed package. The full source regression suite passed 100 tests with the separate pinned logger and psutil installed (95 prior tests plus five cookbook tests). See [the Phase 6 verification record](phase6-cookbook-verification.md) for actual results, controls, scope and retained evidence. The prior Phase 5 benchmark artifacts remain intact.
