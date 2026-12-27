# Phase 5: local scalability calibration

The benchmark driver exercises the existing StreamTester engine with its normal workload guards. It is development tooling, not a production service or another load-generation engine. The test fixture binds only to an ephemeral IPv4 loopback port; no remote target option is exposed. The generator validates the loopback target independently.

## Reproduce

The benchmark tooling adds no required application dependency. Install the project normally, optionally install the separate trusted GlidePhaseLogger v0.3.1 as documented in [diagnostics](diagnostics.md), and install the measurement observer into the isolated test environment:

```bash
python -m pip install -c constraints-tested.txt .
python -m pip install -r benchmarks/requirements.txt
python benchmarks/run_benchmarks.py smoke --output results-smoke
python benchmarks/run_benchmarks.py sweep --output results-sweep
python benchmarks/run_benchmarks.py profiles --output results-profiles
python benchmarks/run_benchmarks.py soak --soak-clients 64 --soak-mode range --output results-soak
python benchmarks/idle_probe.py --output results-idle.json
```

Use a new output directory for each command. Install the verified optional logger before profiles or soak. The benchmark process writes the exact scenario YAML, full JSONL workload reports, selected post-close diagnostic status, process samples, environment metadata, per-run summary, CSV and JSON aggregate summaries. Non-passing capacity screens are valid results rather than benchmark-driver failures; inspect `screen_pass` and `screen_reasons`. Missing final reports, supervisor timeouts or harness errors produce a nonzero driver status.

Run benchmarks sequentially, with no other intentional workload on the test environment. Record CPU quota/affinity, visible and available memory, process file descriptor limits, OS, Python and dependency versions. For production calibration, use a dedicated host for the generator and a separately monitored authorized target. This local fixture avoids network variation but cannot separate shared-host scheduling, virtual network stack, or hardware resource contention. Never extrapolate this result directly to a remote service.

## Scenario matrix

| Block | Mode | Clients | Profiles | Duration / repetitions |
|---|---|---|---|---|
| Smoke | range | 16 | OFF | 8 s / 1 |
| Tier sweep | progressive and range | 16, 64, 256, 512, 1024 | OFF | 10 s / 2 per combination |
| Logger comparison | range | 256 | all five | 10 s / 2 per profile |
| Endurance screen | range and progressive | each selected repeat-passing tier, capped at 512 | STANDARD | 60 s / 1 per selected mode |
| Idle lag control | no HTTP workload | 0 | OFF | 30 s / 1 |

Two repetitions alternate mode order within a tier and reverse profile order in the profile block. These are screening runs, not statistically powered experiments. The 60-second repeated workload is an initial sustained sanity check, not production endurance or a leak certification.

A fresh fixture and fresh generator subprocess are used for each case. Each group models 2 Mbps constant encoded bitrate per client. Content is the example server's deterministic 512 KiB byte object, not a playable video. The range size is 64 KiB; virtual startup and maximum buffering thresholds are 0.25 and 0.75 seconds. Clients repeat sessions with a 0.05-second delay and real-time virtual drain. The workload ramps for up to two seconds, reports every 0.5 seconds, and samples generator event-loop wake-up every 0.02 seconds. A short session restart/startup overhead makes the achievable long-run application payload rate somewhat less than the nominal client count times 2 Mbps. Brief interval rates may exceed the nominal demand because of prebuffering.

The benchmark presets cap concurrency at 1024, admitted requests at no more than 500,000 per run, shared application reads at no more than 8 GiB per run and in-flight read reservations at 64 MiB. Rate is bounded to 10,000 admitted requests/sec with a 2048-token burst and a 100-failure stop. The supervisor enforces the workload duration plus a 20-second process grace window and terminates both child processes on timeout or interruption. These are local test bounds, not recommended settings for unvalidated external systems.

## Measurement definitions

- **Steady payload throughput:** Sum application payload bytes divided by the sum of elapsed durations of complete report intervals wholly contained in the window from one second after ramp-up to one second before the configured stop. Multiply bytes/sec by 8 and divide by 1,000,000 for decimal Mbps. The report includes the actual selected window duration; no interpolation or inclusion of warm-up/tail is performed. Require at least 75% of that prespecified observation window and at least one second.
- **Completed requests/sec:** Completed-request interval deltas divided by the same selected elapsed time. Progressive request duration includes deliberate playback read pacing and is not HTTP RTT; range request duration measures one range including pacing where applicable. Request and startup p95 metrics are cumulative workload latency metrics, with bounded reservoir sampling; approximation/sample-size fields remain in raw reports.
- **Generator event-loop lag:** Monotonic wake-up lateness measured by the engine's health probe. p95 and exact observed maximum are reported separately. Maximum observed wake-up latency cannot prove that every deadline was observed. A strict maximum can be exceeded at low CPU because of host scheduling noise, contention or external delays; do not attribute jitter solely to the generator.
- **CPU headroom:** Independent process observer samples every 0.25 seconds. Delta user+system process CPU seconds divided by elapsed wall time times 100 is utilization relative to one logical core, not percent of the whole host. Both the generator (including reporter/logger) and fixture are sampled. Their approximate steady sample windows are aligned using the earliest report sink-receipt monotonic time minus workload elapsed and queue wait; residual capture/format/dispatch latency may shift the window slightly. Engine whole-workload process CPU is separately retained. Nominal CPU affinity does not establish dedicated capacity.
- **Memory/FD:** Sampled process RSS and open file descriptors are observer maxima; brief peaks may be missed and descriptors include files/pipes beyond HTTP sockets. Generator lifetime peak RSS from the engine is also retained. A null observation denotes unavailable evidence. No adaptive concurrency or tuning is inferred from CPU/RSS alone.
- **Accounting:** Aggregate interval payload and request-completion counts must match final cumulative counters and active operations/deadline/playback outcomes must be zero at exit. Scheduled-duration cancellations are intentional and counted independently of request/session failures. Byte budgets count application reads, not wire-level traffic.
- **Logger:** Compare post-close diagnostics health, loss, filtering, terminal outcome, and separate reporting statistics. Severity suppression is expected and does not indicate loss. All profiles use default durability/severity and normal 0.5-second reporting cadence. This is not a per-request logging stress test.

## Screen criteria (set before execution)

All conditions must pass for an individual screen:

| Item | Threshold |
|---|---|
| Workload acceptance and process | Both pass, planned duration reached, no budget stop |
| Delivery failure ratios | 0 failed requests/sessions |
| Resolved range deadlines | At most 1% missed where applicable |
| Observed rebuffering ratio | At most 1% |
| Exact observed startup maximum | At most 500 ms |
| Observed generator event-loop lag maximum | At most 50 ms |
| Workload deadline overrun | At most 0.5 s |
| Dropped primary snapshots | Zero |
| Minimum completed sessions | At least configured client count (aggregate per group) |
| Concurrency/accounting | Peak active clients reaches configured count; final counters reconcile and no outstanding operations |
| Steady throughput | At least 80% of nominal demand |
| CPU headroom | Generator **and** fixture each at or below 90% of one logical core in the observed steady window |
| Diagnostic health (enabled) | Confirmed terminal delivery or intentional severity suppression, clean close, no reported diagnostic loss |

The screen is independent of the app acceptance verdict; CPU headroom and throughput evidence are additional benchmark criteria. A two-run tier is considered repeat-passing only if both individual runs pass this screen. Do not select a higher concurrency based on a single passing observation or throughput alone. For each mode, select the highest tier at or below 512 for which both sweep runs passed for the initial endurance screen; if none passes twice, fall back to 16 for characterization. The idle control reuses the 20 ms health probe without an HTTP fixture, workload, reporter or logger. It is sequential, not simultaneous with a load run; it can contextualize host jitter but cannot establish exclusive causality.

## Interpretation limits

The test measures this shared-host loopback fixture with constant bitrate virtual playback; no TLS, manifest/segment fetching, remote network latency, disk-backed media, CDN, real decoder, distributed workers or realistic packet loss is part of this experiment. A fixture CPU ceiling indicates the target itself may limit the result. At high generator CPU, repeat on dedicated hosts, assess loop lag and compare before adding more worker processes. Two repetitions are not enough to establish small logging overhead differences or confidence intervals. A 60-second run and sampled RSS are not evidence of absence of leaks over hours or days. Keep acceptance limits and budget guards enabled when calibrating an authorized environment.
