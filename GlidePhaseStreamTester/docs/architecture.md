# GlidePhaseStreamTester architecture

## Scope and drivers

Time-sensitive delivery calls for more than measuring requests per second. A workload should define independent clients, nominal media demand, buffering, session pacing, deadlines, errors and resource constraints. The ordered architectural drivers are:

1. Measurement integrity
2. Performance and scalability
3. Timing precision
4. Reliability and resilience
5. Extensibility
6. Security and operational safety
7. Observability
8. Reproducibility
9. Maintainability and testability
10. Portability

Never sacrifice measurement integrity to achieve higher reported performance.

## Components

```mermaid
flowchart TD
  A[YAML scenario] --> B[Strict config validation]
  subgraph EL["Async workload event loop"]
    C[Run orchestrator] --> D[Virtual clients]
    D --> E[Media sessions]
    E --> F[Playback model]
    E --> T[Shared HTTP transport]
    T <--> P[Protocol adapters: progressive / byte range]
    T <--> W[Workload admission]
    T --> F
    E --> K[Optional streaming SHA-256]
    T --> I[Per-group counters and latency reservoirs]
    E --> I
    K --> I
    C --> H[Generator health probe]
    H --> S[Detached snapshot capture]
    I --> S
  end
  B --> C
  T <-->|HTTP / HTTPS| O[Authorized media origin]
  S --> Q[Bounded queue with reserved final slot]
  subgraph RT["Dedicated reporter thread"]
    R[Format snapshots and calculate interval deltas] --> L[Final acceptance]
    L --> J[Serialized JSON Lines sink]
    R --> J
  end
  Q --> R
  J -. delivery acknowledgement or fault .-> C
  J -. acknowledged report projection .-> U[Bounded diagnostic queue]
  C -->|start and terminal lifecycle| U
  subgraph DT["Optional diagnostics thread"]
    V[Trusted event catalog and scalar metrics] --> Z[GlidePhaseLogger]
    Z --> Y[stderr / private rotating files]
  end
  U --> V
```

- **Configuration:** validates schema field names, numeric units, origin URL, group identity, limits, timing and requested retrieval mode. Rejects duplicate keys, YAML anchors/aliases, excessive nesting and unsupported protocols. The engine revalidates dataclass input before opening network connections.
- **Target policy:** loopback-only by default, including actual DNS answers returned to the connector. Explicit remote opt-in is required for non-loopback scenarios; it is not proof of permission.
- **Orchestrator:** schedules each group's clients evenly across the ramp-up window. Each client selects a URL, runs a bounded session, waits the configured inter-session delay and repeats as requested. At the global deadline, unfinished tasks are cancelled and awaited. Tests can finish earlier if every client's iterations finish.
- **Workload admission:** one event-loop-local token bucket and request counter shared by all virtual clients, plus shared application-byte and in-flight read reservation limits. Admission is before HTTP timing starts, so configured pacing is excluded from request latency. A failed request increments a shared failure counter and repeating clients apply capped exponential failure backoff. The counters are application operations, not a wire-level bandwidth or connection-attempt shaper.
- **Transport and adapters:** `transport.py` owns I/O, byte reservations, deadlines and request metrics. The pure `MediaProtocolAdapter` contract in `protocols.py` maps a session cursor to a request plan, validates response metadata, advances representation state and signals object completion. Both built-in implementations use the same transport; the explicit mode registry cannot dynamically import code from YAML. aiohttp uses an HTTP/1.1 connector shared by virtual clients. Requests can reuse pooled connections; one task does not imply one permanently dedicated TCP connection. The connector limit equals configured client count. Responses must be 200 for progressive GET or 206 with a valid Content-Range for ranges. Redirects, ambient proxy configuration, transparent compression and persistent cookies are disabled. Strong ETags, when supplied, are checked across ranges and sent as If-Range. The origin's representation length must remain consistent.
- **Playback:** transforms delivered payload bytes into estimated playable seconds at the configured constant encoded bit rate. It starts playback once the startup buffer is reached (or at a validated EOF for a short complete object), consumes the buffer according to monotonic elapsed time, and measures depletion after startup. Max-buffer pacing slows the application's reads or new range requests, but does not impose a hard bound on OS/HTTP buffering. This is a model, not decoding, actual presentation timestamps, or a network shaper.
- **Metrics:** per-group counters and bounded latency reservoirs. The mean and maximum use all relevant observations; p50/p95/p99 use a reservoir of up to 4,096 observations. Percentiles are marked approximate when the sample is smaller than the population. All updates happen within the single workload event loop; detached snapshots cross into the reporter thread. Latency sorting, interval calculation, final acceptance evaluation and sink calls execute on that thread. Copying bounded reservoirs still costs event-loop time.

## Timing semantics

All time measurement uses a monotonic clock. Request timeout is an upper bound on waiting for response headers or an individual body read, excluding intentional playback pacing. The overall test duration is a separate upper bound on scheduling and transfer.

First-body latency is measured when the application first receives a nonempty body chunk, not the TCP-stack arrival time. Completed-request duration includes intentional read pacing and is not a network-only RTT. Request admission delay is excluded from HTTP request latency, but still consumes playback buffer.

A range's deadline is determined once after deliberate playback pacing, **before** request admission, when playback has begun: current monotonic time plus buffer seconds remaining. Only admitted ranges enter the eligible population. A validated completion by that instant is met; later completion is missed. A failed eligible range is a miss even if it fails early. Cancellation or a configured limit before or at the deadline censors the observation; after the deadline it is a miss. The ratio is misses / (met + misses), or null with no resolved observations. Censored and pending counts are explicit. This conservative whole-range metric is not the same as a stall, because partial bytes may be playable during transfer. No range deadline is attributed to startup-phase ranges or requests denied admission.

For verified finite objects shorter than the configured startup buffer, startup falls back to EOF; this is recorded separately from the buffer threshold. Incomplete content cannot trigger EOF startup. In projected mode (default), a verified object's remaining playable tail is recorded as a separate stall-free **projection**, not measured playback time or actual session occupancy. In real-time mode, the client remains occupied during drain; global cancellation during drain marks playback incomplete without reclassifying the validated transfer as failed. No stall is accumulated after observed end-of-media. Rebuffer ratio uses observed stall time / (observed played + observed stall time), excluding startup and projected tail. A null denominator indicates unavailable evidence.

The cumulative throughput is application payload bytes divided by elapsed test time, not link utilization. The separate interval report uses deltas between consecutive delivered captures, including any gap caused by dropped reports. Playback totals/outcomes are committed at session end, so periodic playback metrics include finalized sessions only; pending outcomes are reported. Session and request failure ratios use completed + failed operations (cancelled and limited operations are separate, not silent successes). Content hashing is opt-in; the model treats bytes already received before a digest mismatch as an incomplete simulation, never a verified complete object.

## Reliability and scaling

Failures are reported distinctly from test cancellation and configured byte limits. Response length and byte-range consistency are checked before completion; bounded numeric metadata and a one-byte EOF probe for chunked ranges protect against false success at the exact payload limit. Probe bytes are counted in the shared application-read budget but are not credited as playable media. With an optional configured expected SHA-256 for each content path, the session hashes bytes incrementally and verifies the complete representation. A mismatch fails the session even if each HTTP response was valid. Incomplete transfers cannot verify the digest; only configured hashes are checked. Without a trusted expected digest or strong validator, same-size origin content changes may remain undetected. Media decoding is still outside scope.

Final acceptance checks failure ratios, minimum completed sessions, playback evidence, finite-plan completion, optional configured deadline/rebuffer/startup thresholds, and run-wide optional overrun, event-loop lag and dropped-report thresholds. A full finite plan is required even when duration cancellations are allowed for continuous scenarios. Output includes the raw counters, reasons and the final verdict; a configured threshold with no applicable observations is incomplete rather than silently passing. Run state is distinct from verdict. Final/partial reporting is best effort after cancelling and awaiting outstanding clients. API cancellation emits a partial report and propagates cancellation; CLI SIGINT returns 130. An unexpected runtime error emits a final error summary (exit 4 if reachable). Broken output sinks are not retried. A forced kill, repeated interrupt, or unusable report sink cannot guarantee final persistence.

A single event loop avoids thousands of OS threads and receives data incrementally. The implementation is intended for controlled authorized tests. Its default request/admission and payload caps are conservative; tune them only for authorized test scenarios. The group ceiling and per-group reservoirs bound metric cardinality, and the read reservation budget constrains concurrent application read requests. The limits do not bound OS/TLS/aiohttp buffering, process RSS, or implicit transport retries. Reporting has a dedicated thread with bounded queued snapshots and distinct delivery timing. The final report exposes `deadline_overrun_seconds` including workload cleanup but excluding final-report flush. Python thread scheduling, shared CPU/GIL and reservoir-copy costs can still interfere with the workload; no hard real-time guarantee is implied. At higher concurrency, monitor event-loop delay, process CPU, open sockets, ephemeral ports, NIC throughput and server resources. Do not infer tested capacity from the configuration ceiling of 10,000 clients. There is currently no distributed coordinator, separate per-client connection ownership, packet capture, TLS latency breakdown, true DASH/HLS parser, latency synchronization across machines, or traffic shaping.

## Reporter and generator health

The event loop owns all mutable workload counters. A periodic capture is attempted only if the queue has capacity. The reporter accepts at most the configured number of pending periodic frames, plus one reserved final slot; one callback may also be executing. Queue saturation drops a periodic capture, not payload, request outcomes or accumulated totals. The next delivered frame reconciles the gap. Separate counts expose reporting cadence ticks skipped while the scheduler is late and periodic captures dropped at queue admission. A final event is ordered after accepted periodic frames and acknowledged only after its sink call returns. If delivery raises an error, the run aborts and does not retry; a configured flush timeout bounds the API's waiting time after workload cleanup. A blocked daemon callback cannot be forcibly stopped and may finish late. The sink should be synchronous, thread-safe and fast; never use a non-thread-safe event-loop object directly in that callback.

Generator health uses a recurring monotonic probe to measure event-loop wakeup lateness and skipped sampling ticks. Percentiles have the same bounded-reservoir semantics as workload latency. Process CPU consumption is elapsed process CPU time across all threads, normalized to one logical core (can exceed 100%); the reporter is included. Peak RSS is the process-lifetime high-water mark on supported Linux/macOS systems, not current memory or a run-specific peak. An absent sample or unavailable platform measurement is null, not zero. These are generator signals, not target-server utilization. Final measurements end before the report drain. See [configuration](configuration.md#interval-and-generator-telemetry) for field semantics.

## Application diagnostics

Workload telemetry and operational diagnostics have different responsibilities. JSONL reports retain full cumulative and interval measurements and the acceptance verdict. The optional diagnostic worker consumes a bounded queue of trusted aggregate numeric observations projected from acknowledged reports; it owns logger construction, opening, delivery, recovery and closing. It does not log every request, URL, media path or exception. Production and fatal-only profiles filter ordinary intervals before queue allocation. A terminal slot is reserved, and a critical terminal event discards queued periodic diagnostics to take priority; an executing write cannot be preempted. Logger initialization occurs before workload timing, and its bounded shutdown wait occurs after final report acknowledgement or failure. Queue admission and status snapshots do not invoke the logger or access disk.

The workload acceptance verdict never depends on log delivery. An explicitly enabled diagnostics session that cannot initialize prevents workload startup; a terminal delivery or shutdown failure after a passing workload is an operational diagnostic error (CLI exit 2). Previously confirmed workload reports remain intact. A pre-existing nonzero workload verdict, report error or cancellation keeps precedence. Worker errors and periodic drops are observable through diagnostic status; these signals are distinct from the primary reporting queue's counters.

The independent threads still share CPU, Python's GIL, and OS/storage resources. A blocked synchronous sink cannot be killed safely, and process shutdown, abrupt termination and filesystem durability are not guaranteed. See [diagnostics](diagnostics.md) for severity policy, dependency pin, lifecycle and operational constraints.

## Extension seams

The formal HTTP media adapter interface separates progressive and range request decisions from transport. HLS/DASH will require an expanded media-session contract for manifest retrieval, stream selection, segment timing, live availability and sequence handling; the current fixed-object cursor is not a full segmented-streaming abstraction. The optional diagnostic adapter integrates GlidePhaseLogger v0.3.1 without requiring it for ordinary workload runs. BurstDetector analysis on timestamped interval observations remains a future integration; it is not required for this release.
