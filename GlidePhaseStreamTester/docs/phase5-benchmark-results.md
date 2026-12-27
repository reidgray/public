# Phase 5: measured loopback scalability — v0.1.5

## Scope and environment

This is an empirical, repeatable calibration of the existing StreamTester v0.1.4 workload, timing and diagnostics engine (packaged as v0.1.5 with benchmarking tools and evidence). No performance optimization or acceptance-policy relaxation was applied to the runtime. Measurements are from sequential fresh generator and fixture processes on the same Linux x86-64 environment: Intel Xeon Platinum 8573C, 9 visible/affinity logical CPUs, about 9.7 GiB visible RAM, 16,384 per-process file-descriptor limit, Python 3.12.16, aiohttp 3.14.5, PyYAML 6.0.3, psutil 7.2.2 and the verified standalone GlidePhaseLogger 0.3.1 at commit 707df6f520940ab19fd8e8e983061aa2ac3b8766. The environment does not establish dedicated CPUs, quota or exclusive memory bandwidth.

See [procedure, bounds and preselected screen](benchmarking.md). The data source is `benchmark-results/`, including the exact YAML, all primary JSONL reports, observer samples, post-close diagnostic status, per-run summaries, CSVs and plans. No external load targets were contacted. The first smoke attempt preceded a workspace refresh; those local working files were lost, the saved v0.1.4 source was restored and digest-verified, and the retained eight-second smoke run was repeated before the measured matrix. Only retained runs contribute to the tables.

The retained smoke test passed at 16 range clients: 31.3 Mbps steady application payload against 32 Mbps nominal, 25.5 ms maximum observed generator lag.

## Repeated concurrency sweep

Two fresh 10-second workloads per mode/concurrency, real-time virtual playback, nominal demand 2 Mbps/client, logging OFF. Each range cell below is the min–max of two runs; lag is the worse of the two exact observed maxima. A passing screen requires the workload acceptance criteria, no diagnostic/accounting failure, steady payload and CPU headroom as documented earlier. Throughput is **application payload**, not measured NIC throughput.

| Clients | Mode | Nominal Mbps | Steady payload Mbps (two runs) | Generator CPU % of one core | Fixture CPU % of one core | Worst lag ms | Passing runs |
|---:|---|---:|---:|---:|---:|---:|---:|
| 16 | progressive | 32 | 31.2–31.2 | 2.8–3.8 | 0.8–1.7 | 102.1 | 1/2 |
| 16 | range | 32 | 31.2–31.2 | 5.8–6.6 | 3.0–3.6 | 31.9 | 2/2 |
| 64 | progressive | 128 | 125.1–125.4 | 5.9–8.7 | 2.1–3.6 | 108.1 | 1/2 |
| 64 | range | 128 | 125.2–125.7 | 17.4–23.9 | 10.1–12.1 | 145.5 | 1/2 |
| 256 | progressive | 512 | 503.2–504.1 | 14.4–16.7 | 4.9–5.9 | 31.9 | 2/2 |
| 256 | range | 512 | 501.9–503.6 | 32.6–37.4 | 25.9–26.8 | 95.4 | 0/2 |
| 512 | progressive | 1,024 | 1,007.6–1,007.7 | 24.7–28.9 | 9.7–10.6 | 85.7 | 1/2 |
| 512 | range | 1,024 | 1,005.4–1,006.0 | 62.9–73.2 | 37.5–47.8 | 80.5 | 0/2 |
| 1,024 | progressive | 2,048 | 2,014.3–2,022.5 | 51.7–62.5 | 14.6–15.3 | 60.4 | 0/2 |
| 1,024 | range | 2,048 | 1,192.3–1,266.8 | 99.5–99.9 | 45.8–48.9 | 600.7 | 0/2 |


### Findings

- All 20 sweep runs reached the configured concurrency, produced one final result, reconciled interval bytes and completed requests, had zero active operations at end, and recorded **zero failed requests, zero failed sessions and zero dropped primary reports**. The runs delivered 16.03 decimal GB of application payload and completed 124,730 HTTP requests. The planned duration naturally cancels some in-flight requests or drains; these are explicitly counted, not hidden failures.
- Throughput was close to nominal demand through 512 clients in both modes. The 1024-client progressive runs delivered 2,014–2,022 Mbps (over 98% of nominal), but both violated the 50 ms maximum-lag screen (52–60 ms). This is an observed throughput result, not evidence of deadline-safe operation.
- At 1024 **range** clients, payload plateaued at 1,192–1,267 Mbps (58–62% of nominal 2,048 Mbps). Generator CPU reached 99.5–99.9% of one logical core, compared with fixture CPU 45.8–48.9%. Steady completed-request rate was 2,274–2,416/s, far above progressive's 472–474/s at the same nominal client count. Generator lag p95 was 354–379 ms; exact maximum approached 600–601 ms. Resolved range misses reached 37.1–51.4%, observed rebuffering 9.4–13.2%, and startup maximum 839–1,102 ms. This is strong evidence of generator-side request-processing/scheduling saturation in this fixture, not proof of a unique bottleneck in every environment.
- Sampled generator RSS and lifetime peak RSS were distinct measures. At 1024 clients, progressive lifetime peak was 237–252 MiB compared with range 81–86 MiB. Across the sweep the largest sampled generator and fixture open descriptor counts were each 918, below the visible 16,384 limit. The HTTP connector reuses sockets; virtual client count is not a socket count. Sampled FD/RSS maxima may miss short-lived peaks.
- The highest repeat-passing **tested** tiers were 256 progressive and 16 range. Lower tiers were not monotonic: some 16/64-client runs failed only the exact maximum-lag threshold while CPU utilization was small. This prevents asserting that every lower concurrency is safe. The threshold was **not changed** after observing these results.

## Diagnostic profile comparison

Ten additional 10-second range-mode runs at 256 clients, 512 Mbps nominal demand. Reporting cadence: 0.5 seconds. Start and end follow the same workload/observer screen. The delivered counts include logger startup and terminal records; OFF has no diagnostic worker. PRODUCTION and FATAL_ONLY intentionally suppress ordinary and nonfatal diagnostic records.

| Profile | Steady payload Mbps | Generator CPU % of one core | Worst lag ms | Delivered diagnostics per run | Passing runs |
|---|---:|---:|---:|---:|---:|
| OFF | 502.8–503.8 | 42.6–61.2 | 75.7 | 0/0 | 1/2 |
| STANDARD | 503.8–503.9 | 36.0–38.2 | 28.4 | 2/2 | 2/2 |
| DEVELOPMENT | 503.6–503.7 | 40.4–59.3 | 4.9 | 21/21 | 2/2 |
| PRODUCTION | 503.6–503.8 | 29.4–40.7 | 57.9 | 0/0 | 1/2 |
| FATAL_ONLY | 502.7–503.7 | 35.9–42.3 | 72.6 | 0/0 | 1/2 |


All ten profile runs reconciled their interval totals and had zero primary report drops; enabled profiles had no diagnostic loss. Standard delivered start/terminal records (2), Development delivered 21 per run (19 periodic plus start and terminal), and the two critical-only default profiles correctly suppressed noncritical records. Development's largest completed diagnostic call took approximately 1.57 ms. Across profiles and repetitions throughput ranged only from 502.7 to 503.9 Mbps; CPU and exact maximum lag varied much more, including OFF (42.6–61.2% of one core). These two-repetition results are consistent with bounded, low-volume logging not materially suppressing the application throughput of this particular session workload. They do **not** isolate a percent CPU overhead, prove that logging improves performance, or test per-request logging, a slow disk or failed I/O. Phase 4 failure-path tests address the separate slow/blocked diagnostic conditions.

## Initial 60-second endurance screens and idle control

A 60-second STANDARD-profile workload was run at each highest repeat-passing tier at or below 512, selected from the completed OFF-profile sweep without changing the screen.

| Mode | Clients | Nominal Mbps | Steady payload Mbps | Generator CPU % of one core | Lag p95 ms | Lag max ms | Workload screen |
|---|---:|---:|---:|---:|---:|---:|---|
| progressive | 256 | 512 | 498.5 | 18.0 | 1.84 | 112.8 | Fail (lag) |
| range | 16 | 32 | 31.2 | 5.7 | 1.89 | 127.5 | Fail (lag) |


Both endurance workloads sustained approximately 97–98% of nominal application payload with zero failed requests/sessions, zero primary or diagnostic drops, no budget stop, zero observed rebuffering and completely reconciled final reports. The range workload had no resolved range deadline misses. Both nevertheless failed the specified 50 ms maximum-lag requirement. Therefore the two-pass 10-second tier observations are **not** qualified 60-second timing envelopes. No change to product acceptance was made.

The 30-second idle control (same 20 ms health probe; no HTTP, fixture, reporting or logging) measured p95 1.43 ms, maximum 73.5 ms and 8 skipped ticks at 1.06% process CPU relative to one core. It too failed the 50 ms screen. This independently demonstrates scheduling spikes in the execution environment even without a media workload. It does not identify the OS or hypervisor cause or prove that all workload lag is environmental; at the saturated 1024-range tier the high CPU, sustained p95 lag and playback misses are materially different evidence.

Across **33 retained HTTP workloads plus the idle control**, 16 passed the complete prespecified screen and 17 did not. Every HTTP workload reached its duration, reconciled application payload and completed requests, and ended with no active or pending operations. In total the workload tests delivered **26.10 decimal GB** and completed **228,464 requests**, with **zero failed requests, zero failed sessions, zero primary reporting drops and zero diagnostic loss**. The benchmark verifier recomputed all 33 case summaries from their retained reports, configurations and process samples. These accounting and functional successes are distinct from the failed timing/headroom screens.

The strict production timing envelope is **not established on this host**. Start future dedicated-host calibration at conservative client counts, increase one tier at a time, and require both repeatable timing and a longer soak before assigning operational capacity. The highest repeat-passing short tiers only establish the observed conditions of those particular runs.

## Architectural decisions and next actions

1. Preserve the current workload and acceptance counters: a transport-success-only benchmark would have missed the 1024-client range playback collapse.
2. Prefer progressive retrieval when the media use case permits it; byte-range retrieval has different semantics and cannot always be replaced. Calibrate each media mode independently.
3. Investigate the single-workload-event-loop ceiling at high range request rates. Candidate next experiments are larger ranges where server/content semantics permit, profiling scheduling and receive/admission overhead, and multiple separately calibrated worker processes. No optimization is claimed by this benchmark release.
4. Use dedicated generator and target hosts, revisit repeatability, and validate representative real media, TLS, network impairment and longer-duration runs before any production capacity claim. Maintain separate measurements for target saturation and generator headroom.
5. Follow the logger operational controls, including separate report/diagnostic sinks and directory retention. Preserve the preset acceptance criteria and diagnostic evidence when testing.

This phase characterizes a performance envelope under recorded local conditions; it does not certify production scale, distributed worker performance, true streaming QoE, or a no-leak guarantee. A current dependency-advisory scan and GitHub Actions execution remain outstanding.
