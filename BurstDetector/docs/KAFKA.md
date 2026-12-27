# Apache Kafka integration

The optional `burst_detector.kafka_adapter` module implements the streaming
source and sink protocols using the Confluent Python client (librdkafka). It is
independent of the computational core. Redpanda compatibility is a future test,
not a validation claim.

## Install

From the BurstDetector directory:

```bash
python -m pip install -e ../GlidePhaseLogger -e ".[kafka]"
```

Direct execution and the transport-neutral runner do not require this extra.

## Input and output

Create distinct input and output topics on a disposable Kafka broker. Each input
record has one UTF-8 signal ID as its message key and contains one bounded,
ordered series batch. Example key: `requests`; JSON value:

```json
{"schema_version":1,"signal_id":"requests","index_type":"numeric","samples":[{"index":8,"value":10},{"index":9,"value":25}]}
```

For time-based series set `index_type` to `datetime` and use ISO-format datetime
strings with explicit offsets. The adapter normalizes these to UTC. Numeric
indexes use the detector's existing cadence and ordering rules. Resampling,
gap handling and duplicate resolution remain upstream responsibilities. The
matching pre-fitted detector must use the same index type and cadence, and the
selected column must be `value`. By default limit messages to 256 KiB and 4096
samples; reduce the batch size if the output would exceed 900000 bytes. The
broker's limits must also permit the output record. Payload validation rejects
duplicate JSON keys, invalid values and mismatched message keys.

The sink writes one keyed JSON envelope per processed input record, containing
the v1 schema identifier, signal ID, original topic/partition/offset, observation
rows (with explicit index) and closed events. Undefined severity is JSON null.
An explicit permanent end-of-stream flush may emit a final record with null
observations and input receipt. Output contains application data, not log data.

## Run a bounded session

```python
import pandas as pd
from burst_detector import BurstDetector
from burst_detector.streaming import SignalPipeline, StreamRunner
from burst_detector.kafka_adapter import KafkaEventSource, KafkaEventSink

cfg = {"bootstrap.servers": "localhost:9092"}
history = pd.Series([9, 10, 11, 10, 9, 10, 11, 10], name="value")
detector = BurstDetector(mode="statistical", adaptation_policy="exclude_bursts").fit(history)
pipeline = SignalPipeline("requests", detector, column="value")

# Example only: exclusively own input partition 0 and reconstruct state
# immediately preceding offset 0. Never point this demo at a production topic.
with KafkaEventSource({**cfg, "group.id": "burst-demo"}, topic="telemetry.raw",
                      partition=0, start_offset=0) as source:
    sink = KafkaEventSink(cfg, topic="telemetry.bursts")
    runner = StreamRunner(source, sink, {"requests": pipeline})
    runner.run()  # returns after an idle poll; may be called again
    # Only call runner.finish() at a genuine permanent end of input.
```

## Delivery and recovery boundaries

This initial adapter uses explicit assignment of one partition and an explicit
nonnegative starting offset, not dynamic group subscription. The application
must ensure external exclusive ownership; a shared group ID does not enforce
exclusive ownership with manual assignment. Partition signals by key upstream.
Use separate runner instances for independent partitions and do not share
detector state across threads.

Auto-commit and auto-offset-store are disabled. Every source record is
acknowledged synchronously at offset+1 only after a confirmed sink delivery.
The sink uses idempotent production, all-replica acknowledgements and a bounded
delivery wait. On uncertain publication or commit, the session fails rather
than silently continuing or automatically replaying. An idle poll does not
flush pending detection events.

This is **not exactly-once processing or durable restart recovery**. Open events
and model state remain in memory; a confirmed input can contribute to an event
not yet published. Rebuild history/state and reconcile output before choosing
a restart offset; do not simply resume from the consumer group's committed
offset. Topic/partition/offset in the output supports downstream reconciliation,
but does not implement a deduplication store. Do not use automatic rebalancing
until partition ownership and durable checkpoint/replay have been designed.

Provide TLS/SASL settings via the client configuration supplied by the
application; do not put credentials in code or logs. Client-native diagnostics
are outside the GlidePhaseLogger boundary. The example uses local plaintext
only. A full security and reliability audit, authenticated multi-broker testing,
and performance characterization remain future work.

## Validation

Run the ordinary suite without a broker:

```bash
python -m unittest discover -s tests -v
```

To run the live test, use a disposable broker (the test creates and deletes
uniquely named topics and commits offsets in a unique consumer group):

```bash
BURST_KAFKA_TEST_BROKER=127.0.0.1:9092 python -m unittest discover -s tests -v
```

Validated with Apache Kafka 4.1.1, a local single-node KRaft broker, Python 3.12
and confluent-kafka 2.16.2: all 56 tests passed, including the live test.
The live test produced keyed observations, ran the detector over two input
records, verified committed offset 2, consumed the output topic including a
final open-event flush, and compared detection flags, thresholds and event
boundaries against direct execution. No Redpanda broker was tested. Production
recovery, dynamic consumer-group rebalancing and throughput optimization are
not part of this change.
