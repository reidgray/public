# Phase 3 architecture and observability — v0.1.3

## Scope

Preserve the security and measurement contract in v0.1.2 while separating protocol rules from transport, client and session scheduling from orchestration, and report delivery from the workload event loop. Add interval statistics and generator-side health. No transport protocol, media decoding, dependency or external logging integration is introduced.

| Finding / driver | Change | Verification |
|---|---|---|
| R-05: report I/O interferes with scheduling | Dedicated reporter thread; bounded queue, pre-capture admission, reserved final slot, one serialized sink, explicit dropped samples and bounded final flush. | Slow and blocked sinks, full queue, exception propagation, final callback acknowledgement; regression test now expects isolation. |
| A-02/A-04: architecture and extension seams | Pure protocol adapter interface and explicit built-in registry. Separate transport, session, client and orchestration modules. | Adapter planning, cursor advancement, short tail, duplicate/changed metadata tests; existing end-to-end HTTP/HTTPS tests. |
| Measurement integrity / observability | Detached latency reservoirs; sort in reporter; cumulative and reconciled interval counters, rates, exact observation-count deltas and interval means. | Detached-capture, interval-math and saturated-queue reconciliation tests. |
| Performance and timing precision | Monotonic event-loop wakeup probe; process CPU, platform-dependent lifetime peak RSS, client/session occupancy gauges and reporter overhead. | Due-at-shutdown, induced scheduling lag, missing-sample and final-gauge tests. |
| Reliability / acceptance | Optional run-wide maximum observed lag and periodic queue-drop criteria; missing evidence is incomplete; sink failure does not retry or claim successful delivery. | Global criterion, no-sample, invalid configuration, sink error and timeout tests. |

## Decisions and constraints

- Keep the existing single-process, single-workload-event-loop model. One daemon reporter thread performs reporting computations and synchronous output. Moving blocking output off the event loop reduces direct interference; it does not isolate CPU or the GIL. Capturing reservoir copies costs event-loop time. No hard real-time guarantees.
- Favor workload validity over preserving every periodic frame: drop a new periodic capture if the queue is full, reserve a slot for the final frame, preserve cumulative totals, and report the number of drops. A downstream consumer needing every interval should configure a drop threshold of zero. Scheduling ticks skipped due to generator lag are reported independently.
- Retain cumulative fields and add interval deltas, not fabricated interval percentiles. The next accepted frame covers the entire elapsed capture gap. Session-finalized playback time is attributed to the interval in which it is committed, not necessarily the interval in which playback physically occurred.
- The API's emit callback now runs on the reporter thread. Callbacks must be synchronous, thread-safe and bounded in duration. A final report is returned only after the callback acknowledges success. A timed-out callback cannot be killed safely and may complete late; do not infer final persistence. The timeout bounds waiting for the reporter, not an operating-system write, interpreter teardown or arbitrary downstream I/O.
- Generator lag is sampled wakeup delay; RSS is a process-lifetime high-water measure only where units are known. CPU includes all process threads and can exceed 100% of a single core. Report completion time is excluded from workload elapsed time; this is a deliberate change from the synchronous Phase 2 contract.

## Compatibility

Existing YAML configurations and cumulative event fields remain supported. Three optional reporting/health test options and two optional global acceptance limits have been added; their defaults preserve existing acceptance decisions. The Python callback thread-affinity change is the main API compatibility consideration. The original Phase 2 injected-fault test follows the transport function to its new module, and the Phase 2 synchronous-overrun regression is superseded by an isolation regression. No external dependencies were added.

## Remaining work

Phase 4: optional GlidePhaseLogger integration using the separated delivery path. Phase 5: sustained scalability, resource headroom, scheduling jitter, reporter overhead and throughput calibration, including conditions where the generator is saturated. An advisory scan in CI is still pending. Phase 6: operational documentation and publication. Phase 7: adaptive and segmented media semantics. Current adapters support fixed progressive and byte-range HTTP/1.1 only.
