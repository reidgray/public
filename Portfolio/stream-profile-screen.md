# StreamTester: throughput and concurrency by workload profile

[![Measured aggregate payload throughput and concurrency across three workload profiles, marked by startup and playback targets](assets/stream-workload-profiles.png)](assets/stream-workload-profiles.png?raw=true)

The 24-run exploratory screen compares deterministic low-bit-rate streams, an equal-client mix, and high-bit-rate streams under the same synthetic 80 Mbps shared bandwidth budget. The horizontal axis is **total measured client payload throughput** in Mbps (the sum of group mean payload rates, with a common elapsed-time denominator). The vertical axis is concurrent virtual clients on a base-2 logarithmic scale; all 24 requested concurrency tiers were reached. The dashed vertical reference marks the 80 Mbps fixture budget. A circle indicates that the 500 ms maximum startup and playback screen was met; a cross indicates that it was not, even when observed startup latency is below 500 ms. Dotted segments connect samples where either endpoint missed the target. Saturated samples overlap near the budget because their measured throughputs are similar; no jitter or offset is applied.

## Highest sampled tier meeting the startup and playback screen

| Profile | Per-client bitrate | Concurrent virtual clients | Measured total payload | Nominal demand | Max startup |
|---|---:|---:|---:|---:|---:|
| Light | 0.5 Mbps | 128 | 72.0 Mbps | 64 Mbps | 388.7 ms |
| Mixed | 50% 0.5 / 50% 8 Mbps | 16 | 71.5 Mbps | 68 Mbps | 192.4 ms |
| Heavy | 8 Mbps | 8 | 67.2 Mbps | 64 Mbps | 155.6 ms |

These are **observations at sampled tiers**, not hard capacity boundaries or guaranteed latency. The light profile reached 128 virtual clients under this limited playback screen, but its generator lag exceeded the strict 50 ms limit. At 32 mixed clients and 16 heavy clients, startup was below 500 ms but ongoing playback missed its range-deadline and rebuffering targets. Some runs were non-monotonic. At 256 clients in the mixed and heavy profiles, not all sessions started playback; the reported maximum startup latencies only represent observed startups.

## Setup and criteria

- StreamTester 0.1.6; Python 3.12.16; Linux; 27 December 2026.
- Separate localhost HTTP fixture with deterministic 10-second byte objects (modeled bitrate, not encoded media); serialized FIFO application-layer reservation at 80 Mbps. No external network, actual network shaping, or remote device.
- Byte ranges of 64 KiB; startup buffer 0.25 s; maximum buffer 0.75 s; five-second duration with one-second ramp. Virtual clients are not physical TCP-connection counts.
- One run per profile and concurrency tier (2, 4, 8, 16, 32, 64, 128, 256 virtual clients); same configuration except profile and client count.
- Startup + playback screen: requested concurrency reached, all sessions started playback, maximum startup at most 500 ms, no failed requests or sessions, all active work accounted for after shutdown, at most 1% range deadline misses and 1% rebuffering per group.
- This narrower screen is **not the engine's full acceptance verdict**. The strict engine verdict was 16 failed and 8 incomplete; none passed. The short window (shorter than media duration) left some session-failure evidence undefined; generator lag exceeded 50 ms in some runs. Repeat with longer workloads, independent generator/target machines, and multiple repetitions before qualifying capacity.

## Reproduce and inspect

- [Measured run data and strict verdicts](stream-profile-results.json)
- [Controlled fixture and workload runner](tools/stream_profile_screen.py)
- [Chart generator](tools/render_stream_profiles.py)
- [Earlier Phase 5 benchmark](../GlidePhaseStreamTester/docs/phase5-benchmark-results.md) (separate experiment; fixed 2 Mbps, delivery-mode comparison).

From the repository root, install StreamTester's runtime dependencies, then run the following; choose a new output directory per run. The fixture only listens on an ephemeral IPv4 loopback port. The runner saves per-case configuration, final reports, and aggregate results.

```bash
PYTHONPATH=GlidePhaseStreamTester/src python Portfolio/tools/stream_profile_screen.py --output /tmp/stream-profile-screen
python Portfolio/tools/render_stream_profiles.py --results /tmp/stream-profile-screen/results.json --output /tmp/stream-workload-profiles.png
```

The chart renderer requires matplotlib.
