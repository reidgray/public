# Concurrent Clients, Different Bitrates

[![Measured aggregate payload throughput and concurrency across three workload profiles, marked by startup and playback targets](assets/stream-workload-profiles.png)](assets/stream-workload-profiles.png?raw=true)

This exploratory screen compares fixed low-rate streams, a three-rate mixed workload, and fixed high-rate streams under the same synthetic 80 Mbps shared bandwidth budget. The horizontal axis is **total measured client payload throughput** in Mbps (sum of group mean payload rates over common elapsed time). The vertical axis is the sampled concurrent virtual client tier (log₂). A circle marks a run meeting the maximum 500 ms startup and playback screen; a cross marks a run that did not. Dotted segments connect observations where either endpoint missed the target. The dashed vertical line is the fixture's 80 Mbps budget, not a latency threshold. The first predetermined seeded trial per profile/tier is plotted; additional mixed trials are retained separately, rather than selecting the best result.

## Workload derived from published Akamai measurements

Krishnappa, Zink and Sitaraman, [*Optimizing the Video Transcoding Workflow in Content Delivery Networks*](https://doi.org/10.1145/2713168.2713175), ACM MMSys 2015 ([author-hosted paper, Fig. 2(b), §3.1](https://people.cs.umass.edu/~ramesh/Site/PUBLICATIONS_files/paper.pdf#page=5)), analyzed five million video sessions from roughly 200,000 clients served by 1,294 video servers on Akamai's CDN during a three-day June 2014 trace. Their segment-bitrate CDF shows concentrations near 1.5 and 2.5 Mbps. Approximate visual readings at 1.25 and 2 Mbps are 17% and 64%; differencing these values gives the following three coarse bins. These are **rounded estimates from a historical CDF**, not Akamai's exact raw counts.

| Class | Source bitrate bin | Estimated segment share | Modeled fixed rate |
|---|---|---:|---:|
| Light | ≤ 1.25 Mbps | 17% | 0.5 Mbps |
| Medium | > 1.25 to 2 Mbps | 47% | 1.5 Mbps |
| Heavy | > 2 Mbps | 36% | 2.5 Mbps |

The mixed client counts approximate these shares by integer apportionment, with at least one client in each class. Each range represents 0.5 seconds of media at that client's bitrate (31,250 / 93,750 / 156,250 bytes). This equal media-time granularity supports a segment-request-like workload; actual requests depend on scheduling, congestion, playback, and the finite trial window. The low and high fixed-rate profiles use the same endpoint rates for comparison.

All groups have a three-second arrival window within each five-second trial. Light and medium starts are deterministic; mixed heavy-client starts are independently drawn uniformly over the window from a documented seed (42 + 100 × tier + zero-based repetition). A harness-only schedule wrapper adjusts dispatch time while preserving the original virtual-client and session implementation. Planned and observed dispatch offsets are saved for each heavy client; they are not TCP handshake timestamps. No traffic is directed to Akamai or any external network.

**Limitation:** this is a fixed-rate, trace-informed synthetic workload, not a replay of Akamai's raw traces, an adaptive-bitrate player, current CDN traffic distribution, or measured CDN capacity. The 2014 trace is dated; current HD/4K bitrates can be higher. Three short repetitions explore sensitivity to arrival timing, not statistical significance or a production service-level guarantee.

## Highest sampled tier meeting the startup and playback screen

| Profile | Per-client bitrate | Concurrent virtual clients | Measured total payload | Nominal demand | Max startup | Trials met at tier |
|---|---:|---:|---:|---:|---:|---:|
| Light | 0.5 Mbps | 128 | 57.5 Mbps | 64 Mbps | 50.3 ms | 1/1 |
| Mixed | 0.5 / 1.5 / 2.5 Mbps | 48 | 68.4 Mbps | 81 Mbps | 176.2 ms | 3/3 |
| Heavy | 2.5 Mbps | 32 | 68.4 Mbps | 80 Mbps | 195.8 ms | 1/1 |

These are **observations at sampled tiers**, not hard capacity boundaries. The plotted first trial uses the narrower startup/playback screen, not the complete strict engine acceptance. The chart includes 40- and 48-client refinement points near the mixed/high-rate transition; their positions are unshifted, between the power-of-two axis marks.

## Mixed workload request distribution and repeatability

Actual HTTP byte-range requests started, pooled over the three seeded trials at each tier (ordered light / medium / heavy). At high load, observed request shares can deviate from the target because different groups stall, starts are staggered, and some sessions do not reach playback.

| Virtual clients | Allocated L / M / H | Requests started (3 trials) | Observed L / M / H share | Startup/playback screen met |
|---:|---:|---:|---:|---:|
| 4 | 1 / 2 / 1 | 126 | 28.6% / 50.0% / 21.4% | 3/3 |
| 8 | 1 / 4 / 3 | 225 | 16.0% / 50.7% / 33.3% | 3/3 |
| 16 | 3 / 7 / 6 | 442 | 20.4% / 44.8% / 34.8% | 3/3 |
| 32 | 5 / 15 / 12 | 892 | 16.1% / 46.4% / 37.4% | 3/3 |
| 40 | 7 / 19 / 14 | 1,099 | 18.0% / 47.1% / 34.8% | 3/3 |
| 48 | 8 / 23 / 17 | 1,285 | 17.3% / 48.6% / 34.2% | 3/3 |
| 64 | 11 / 30 / 23 | 1,507 | 17.5% / 46.5% / 36.0% | 0/3 |
| 128 | 22 / 60 / 46 | 1,792 | 17.7% / 46.8% / 35.5% | 0/3 |
| 256 | 44 / 120 / 92 | 2,184 | 17.3% / 46.4% / 36.3% | 0/3 |

## Setup and criteria

- StreamTester 0.1.6; Python 3.12.16; Linux; 27 December 2026.
- Separate IPv4-loopback HTTP fixture with deterministic ten-second byte objects (modeled media, not encoded video); serialized FIFO application-layer bandwidth reservation at 80 Mbps. No external network, actual NIC shaping, or remote device.
- Startup buffer 0.25 s; maximum buffer 0.75 s; five-second duration; three-second arrival window; equal-media-time byte ranges described above. Virtual clients are not physical TCP-connection counts.
- Nine sampled tiers (4, 8, 16, 32, 40, 48, 64, 128, 256); one light and one heavy trial and three mixed trials per tier, **45 measured trials**. Executed in two serial batches (original seven tiers, then 40 and 48 refinements) using the same fixture, configuration, and seed formula. 27 first trials are plotted.
- Startup + playback screen: requested concurrency reached, all sessions started playback, maximum startup at most 500 ms, no failed requests or sessions, all active work accounted for after shutdown, at most 1% range deadline misses and 1% rebuffering per group.
- Strict engine acceptance verdicts across all trials: 17 fail, 28 incomplete. The short window leaves some session-failure evidence undefined; generator lag and playback can also miss limits. 0 trials had aggregate per-group peak client counts below the requested tier. Where playback did not start, the reported maximum startup reflects only observed starts. Repeat with longer workloads and independent generator/target machines before qualifying capacity.

## Reproduce and inspect

- [Measured run data, per-group request counts, randomized schedule and strict verdicts](stream-profile-results.json)
- [Controlled fixture and workload runner](tools/stream_profile_screen.py)
- [Chart generator](tools/render_stream_profiles.py)
- [Earlier Phase 5 benchmark](../GlidePhaseStreamTester/docs/phase5-benchmark-results.md) (separate experiment; fixed 2 Mbps, delivery-mode comparison).

From the repository root, install StreamTester's runtime dependencies and matplotlib. The runner saves per-case configuration, final reports and aggregate results. It only listens on an ephemeral IPv4 loopback port. Choose a new output directory for each run.

```bash
PYTHONPATH=GlidePhaseStreamTester/src python Portfolio/tools/stream_profile_screen.py --output /tmp/stream-profile-screen
python Portfolio/tools/render_stream_profiles.py --results /tmp/stream-profile-screen/results.json --output /tmp/stream-workload-profiles.png
```

To repeat only the transition refinement, supply `--tiers 40 48` to the runner. Timing measurements vary with host conditions.
