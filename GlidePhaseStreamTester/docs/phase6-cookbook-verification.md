# Phase 6 verification — v0.1.6

**GlidePhase Networks · MIT License**

The 16-recipe operational cookbook was executed on a fresh installed v0.1.6 package with Python 3.12.16, aiohttp 3.14.5, PyYAML 6.0.3, psutil 7.2.2 and the separate pinned GlidePhaseLogger 0.3.1. All 16 recipes verified (runner exit 0). Each positive control, negative control, expectation and workload accounting assertion matched the recorded result. The runner used separate bounded loopback fixtures (except the independent benchmark supervisor); it did not enable remote testing.

## Final installed-package results

| Recipe | Expected workload or probe exit(s) | Observed evidence | Result |
|---|---|---|---|
| 01 HTTP | 0 | One HTTP 200; 524,288 bytes | Verified |
| 02 TLS | 1, 0 | Untrusted certificate rejected; trusted transfer completed | Verified |
| 03 Progressive | 0 | Full GET, verified SHA-256 and observed playback completion | Verified |
| 04 Range | 0 | Eight HTTP 206 responses, verified SHA-256 | Verified |
| 05 Mixed | 0 | Four sessions, 18 requests across two groups | Verified |
| 06 Ramp | 0 | Eight staggered clients; 28 completed sessions | Verified |
| 07 Peak | 0 | Peak 32 clients, 32 completed sessions and observed playback completions | Verified |
| 08 Sustained | 0 | Four clients, 12.001 seconds, 44 completed transfers | Verified |
| 09 Starvation | 1 | Full transfer; 0.673 s modeled stall, 39.1% observed rebuffering above 5% gate | Verified negative control |
| 10 Acceptance | 0, 1 | Maximum startup 3.13 ms vs 654.79 ms; 300 ms gate | Verified |
| 11 Calibration | 0, 0 | Benchmark and evidence verifier passed; 31.31 Mb/s steady payload, 464 completed requests, 11.03 ms max generator lag; independent screen passed | Verified |
| 12 Failure/recovery | 1, 1, 1, 0 | Timeout, invalid range, truncated payload each failed; recovery observed one 503 then three complete sessions, 302 ms measured backoff | Verified |
| 13 Protection | 3, 3, 2, 1 | Three admitted requests, 100,000-byte cap, client-cap rejection, one failure stop | Verified |
| 14 Diagnostics | 0, 0, 0 | Real development and production logs; default production quiet; terminal ST-190 on populated logs | Verified |
| 15 Fatal-only | 0, 2 | Normal run quiet; deliberately failed primary report sink emitted CRITICAL ST-491 without file storage | Verified |
| 16 Regression | 0, 0, 0, 1 | Baseline/candidate completed; self-comparison passed; candidate startup max increased by 649.76 ms, exceeding 200 ms gate | Verified |

The workload acceptance exit status is not identical to the cookbook verdict. Intentional negative controls must fail or stop in the specific way documented. The runner checks the particular acceptance violation, error category, resource-stop reason, or diagnostic event, and reconciles admitted requests, bytes, terminal counts and delivered interval totals for each primary report.

## Evidence and reproducibility

- `cookbook-results/results.json`: all 16 recipe outcomes and harness wall times.
- `cookbook-results/01/` through `16/`: exact executed configs, workload JSONL, fixture output, command status, stderr, and selected application diagnostic or comparator output.
- `cookbook-results/11/benchmark/`: resource samples, generated workload, benchmark plan and independently recomputable summary.
- `cookbook-results/unit-tests-with-logger.txt`: all 100 automated tests passed, including five new cookbook tests. The independent base installation ran 100 tests: 86 passed, 14 optional-logger tests skipped (see `unit-tests-base.txt`).
- `cookbook-results/runner.txt`: the final full run.

Reproduce with `python examples/scenarios/run_cookbook.py --output cookbook-rerun` after installing the runtime, optional logger and benchmark observer. The supervisor assigns ephemeral loopback ports; observed times, scheduling and session counts for continuous workloads may vary. Use the documented acceptance predicates rather than comparing numeric timing samples for exact equality.

A preliminary harness run exposed a mismatched interval-counter name; a subsequent run verified 15 recipes but exposed incorrect handling of the original exception from the deliberately failed sink. Both harness issues were corrected, the fatal-only case independently rerun, and the full final installed-package run verified all 16. Neither issue required a change to the core runtime beyond the release version.

## Limits

The 32-client peak and 12-second sustained recipe are deliberately modest functional exercises, not maximum tested capacity or production endurance results. The independent calibration screen passed for this particular 16-client case on this host; Phase 5 recorded both passing and nonpassing higher-load screens and remains unchanged. No real video decoder, remote server, production service, HLS or DASH workflow was exercised. TLS tests use temporary one-day loopback certificates whose private keys are not retained. CI now includes the cookbook invocation but has not itself run in GitHub Actions. The prior advisory scan remains a release gate, not a claim that dependencies have no vulnerabilities.
