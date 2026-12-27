"""Opt-in live Kafka integration against a disposable local broker."""
import json
import os
import time
import unittest
import uuid
import pandas as pd
from burst_detector import BurstDetector, aggregate_events
from burst_detector.streaming import SignalPipeline, StreamRunner
from burst_detector.kafka_adapter import KafkaEventSource, KafkaEventSink

BROKER = os.environ.get("BURST_KAFKA_TEST_BROKER")


@unittest.skipUnless(BROKER, "set BURST_KAFKA_TEST_BROKER to opt in to live Kafka")
class KafkaLiveTests(unittest.TestCase):
    def test_end_to_end_and_offsets(self):
        from confluent_kafka import Consumer, Producer, TopicPartition
        from confluent_kafka.admin import AdminClient, NewTopic
        token = uuid.uuid4().hex
        topics = [f"burst-test-in-{token}", f"burst-test-out-{token}"]
        group = f"burst-test-{token}"
        cfg = {"bootstrap.servers": BROKER}
        admin = AdminClient(cfg)
        for future in admin.create_topics([NewTopic(t, 1, 1) for t in topics],
                                          operation_timeout=15).values():
            future.result(20)
        self.addCleanup(lambda: admin.delete_topics(topics, operation_timeout=10))
        history = pd.Series([9, 10, 11, 10, 9, 10, 11, 10], name="value")
        data = pd.Series([10, 25, 26, 10, 10, 30, 31], index=range(8, 15), name="value")
        opts = dict(mode="statistical", adaptation_policy="exclude_bursts")
        producer = Producer(cfg)
        deliveries = []
        for chunk in (data.iloc[:2], data.iloc[2:]):
            obj = {"schema_version": 1, "signal_id": "a", "index_type": "numeric",
                   "samples": [{"index": int(i), "value": int(v)} for i, v in chunk.items()]}
            producer.produce(topics[0], key=b"a", value=json.dumps(obj).encode(),
                             on_delivery=lambda err, msg: deliveries.append(err))
        self.assertEqual(producer.flush(15), 0)
        self.assertEqual(deliveries, [None, None])
        with KafkaEventSource({**cfg, "group.id": group}, topic=topics[0],
                              partition=0, start_offset=0, poll_timeout=3) as source:
            sink = KafkaEventSink(cfg, topic=topics[1], delivery_timeout=15)
            pipeline = SignalPipeline("a", BurstDetector(**opts).fit(history), column="value")
            runner = StreamRunner(source, sink, {"a": pipeline})
            count = 0
            until = time.monotonic() + 20
            while count < 2 and time.monotonic() < until:
                count += runner.run()
            self.assertEqual(count, 2)
            runner.finish()
        reader = Consumer({**cfg, "group.id": group, "enable.auto.commit": False})
        try:
            committed = reader.committed([TopicPartition(topics[0], 0)], timeout=10)
            self.assertEqual(committed[0].offset, 2)
            reader.assign([TopicPartition(topics[1], 0, 0)])
            outputs = []
            deadline = time.monotonic() + 15
            while len(outputs) < 3 and time.monotonic() < deadline:
                msg = reader.poll(1)
                if msg is not None:
                    self.assertIsNone(msg.error())
                    self.assertEqual(msg.key(), b"a")
                    outputs.append(json.loads(msg.value()))
            self.assertEqual(len(outputs), 3)
            self.assertEqual([o["input"]["offset"] for o in outputs[:2]], [0, 1])
            self.assertIsNone(outputs[2]["input"])
            rows = [r for o in outputs if o["observations"] is not None for r in o["observations"]]
            direct = BurstDetector(**opts).fit(history).transform(data)
            self.assertEqual([r["burst"] for r in rows], direct.burst.tolist())
            self.assertEqual([r["index"] for r in rows], list(data.index))
            for actual, expected in zip(rows, direct.itertuples()):
                self.assertAlmostEqual(actual["threshold"], expected.threshold)
            events = [e for o in outputs for e in o["events"]]
            expected = aggregate_events(direct, "value", signal_id="a")
            self.assertEqual([(e["start"], e["end"]) for e in events],
                             list(zip(expected.start, expected.end)))
        finally:
            reader.close()
