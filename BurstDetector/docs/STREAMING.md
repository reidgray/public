# Transport-neutral streaming integration

The optional `burst_detector.streaming` module adds a transport boundary around
the existing detector and event aggregator. Direct calls to `BurstDetector`,
`detect_frames` and `EventAggregator` are unchanged. No broker client, network
connection, new dependency, or per-observation transport callback is introduced.

```mermaid
flowchart LR
    K[Kafka / Redpanda or another source] --> A[EventSource adapter]
    A --> B[InputBatch: signal, samples, receipt]
    B --> R[StreamRunner]
    R --> P[SignalPipeline per signal]
    P --> D[Existing BurstDetector]
    D --> E[Existing EventAggregator]
    E --> O[OutputBatch]
    O --> S[EventSink adapter]
    S --> X[Output topic or other destination]
    S -->|Confirmed publication| R
    R -->|Acknowledge input| A
```

## Adapter contracts

- `EventSource.batches()` yields bounded, nonempty `InputBatch` objects. Each
  contains one signal's normalized pandas Series or DataFrame, its signal ID,
  and an optional opaque receipt (for example broker partition/offset metadata).
- `EventSink.publish()` accepts an `OutputBatch` with observation rows and
  newly closed events, including an empty event frame where appropriate. It
  returns only after the application's required delivery confirmation; otherwise
  it raises. Treat frames as read-only; serialize them without modifying them.
- `EventSource.acknowledge()` confirms progress for that exact input batch
  synchronously, after successful publication. Do not silently swallow errors.
- Adapters own connection setup, authentication, polling, serialization,
  timeouts, shutdown and any receipts. The optional [Kafka adapter](KAFKA.md) implements this contract and has been
  validated against Apache Kafka; Redpanda is not yet validated.
- The runner owns one preconfigured pipeline per signal; each pipeline owns
  a distinct, already-fitted detector and its own aggregator. Unknown signals
  fail rather than silently allocating unbounded state.

## Executable in-memory example

From the project directory with existing dependencies installed:

```python
import pandas as pd
from burst_detector import BurstDetector
from burst_detector.streaming import InputBatch, SignalPipeline, StreamRunner

history = pd.Series([9, 10, 11, 10, 9, 10, 11, 10], name="value")
data = pd.Series([10, 25, 26, 10, 10], index=range(8, 13), name="value")

class Source:
    def batches(self):
        yield InputBatch("requests", data.iloc[:2], receipt=1)
        yield InputBatch("requests", data.iloc[2:], receipt=2)

    def acknowledge(self, batch):
        print("Acknowledged", batch.receipt)

class Sink:
    def publish(self, batch):
        print(batch.events)

detector = BurstDetector(mode="statistical",
                         adaptation_policy="exclude_bursts").fit(history)
pipeline = SignalPipeline("requests", detector, column="value")
runner = StreamRunner(Source(), Sink(), {"requests": pipeline})
assert runner.run() == 2
runner.finish()  # permanent end only; never at a broker poll timeout
```

Use `run()` again if the source temporarily exhausts its batches. Only
`finish()` closes all aggregators, publishing any remaining events with
`rows=None` and no input receipt. A finished runner cannot be reused. The
runner is synchronous and single-owner, not thread safe; parallelize across
independent partitions/sessions in a future broker adapter. Explicitly manage
adapter lifetimes outside the runner, for example with context managers.

## Kafka and Redpanda integration requirements

The following are requirements for full production broker integration. The
initial [Kafka adapter](KAFKA.md) intentionally uses explicit partition assignment
and bounded per-record delivery confirmation; dynamic group ownership and durable
recovery remain future work. A production adapter should:

1. Use the same Kafka-compatible client contracts for both brokers.
2. Disable automatic offset commits; group bounded batches by signal key, retain
   exact partition/offset receipts, and acknowledge only contiguous completed
   offsets per partition (never commit past unfinished work).
3. Route each signal consistently by key; maintain one logical owner. Decode,
   validate, resample and resolve duplicate/out-of-order inputs upstream. Broker
   offsets are not necessarily regularly spaced signal timestamps.
4. Use finite poll and delivery timeouts, bounded buffers, backpressure and
   explicit rebalance handling. Do not commit after losing partition ownership.
5. Map observation/event frames to an agreed versioned schema; encode undefined
   severity as null rather than nonstandard JSON NaN. Preserve timestamp timezone
   and numerical semantics. Use deterministic output IDs where replay is possible.
6. Manage TLS/SASL credentials outside the detector, never log payloads or
   credentials, and use the existing injected GlidePhaseLogger for sanitized
   detector diagnostics.

## Failure, durability and recovery limits

The confirmation order is deliberate, but is **not** an end-to-end delivery or
exactly-once guarantee. Detector and aggregation state are in memory, including
open events spanning batches. An acknowledged input may contribute to an open
event that has not yet been published. A crash can lose that state. A sink can
partially deliver output before failing, and acknowledgement failure can leave
commit status ambiguous. No automatic retries, offset rollback, transactional
publication, durable checkpointing, or rebalance recovery are implemented.

Any source, processing, publication or acknowledgement exception invalidates the
runner. Do not reuse its possibly advanced state; reconstruct the pipeline from
representative history and replay from a known recovery boundary, reconciling
duplicates and output with the sink. Production broker consumption requires a
durable state/offset recovery design before claiming reliable delivery. Do not
flush an open event merely because a consumer stops temporarily or loses a
partition.

## Validation and performance

The tests compare interleaved chunk processing with the direct detector and
aggregator for both algorithms and both adaptation policies. They also cover
acknowledgement order, delivery/commit/source failure, invalid signal/cadence,
independent state, and explicit final flush. These are in-memory contract tests. An additional [live Kafka test](KAFKA.md)
validates the initial concrete adapter; Redpanda has not been system tested.

This change intentionally does not modify detection mathematics, introduce
compiled backends, or tune throughput. No streaming speedup is claimed. Future
work should benchmark the direct and broker-integrated paths separately.
