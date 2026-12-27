"""Broker-independent tests of the Kafka adapter contracts."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import pandas as pd
from burst_detector.streaming import InputBatch, OutputBatch
from burst_detector.kafka_adapter import (KafkaEventSource, KafkaEventSink, KafkaReceipt,
                                          KafkaTransportError, decode_batch, encode_output)


def payload(index=8):
    return json.dumps({"schema_version": 1, "signal_id": "a", "index_type": "numeric",
                       "samples": [{"index": index, "value": 25}]}).encode()


def partition(topic, number, offset):
    return SimpleNamespace(topic=topic, partition=number, offset=offset, error=None)


def message(offset=0, data=None):
    msg = Mock()
    msg.error.return_value = None
    msg.topic.return_value = "in"
    msg.partition.return_value = 0
    msg.offset.return_value = offset
    msg.key.return_value = b"a"
    msg.value.return_value = payload() if data is None else data
    return msg


class KafkaAdapterTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock()
        self.client.TopicPartition.side_effect = partition
        self.consumer = self.client.Consumer.return_value
        self.producer = self.client.Producer.return_value
        self.consumer.poll.side_effect = [message(), None]
        self.consumer.commit.return_value = [partition("in", 0, 1)]
        self.mock = patch("burst_detector.kafka_adapter._client", return_value=self.client)
        self.mock.start()
        self.addCleanup(self.mock.stop)

    def source(self):
        return KafkaEventSource({"group.id": "g", "enable.auto.commit": True},
                                topic="in", partition=0, start_offset=0)

    def sink(self):
        return KafkaEventSink({"acks": 0}, topic="out")

    def output(self):
        return OutputBatch("a", pd.DataFrame({"severity": [float("nan")]}),
                           pd.DataFrame(), KafkaReceipt("in", 0, 0))

    def test_numeric_schema_and_key(self):
        b = decode_batch(payload(), b"a", None)
        self.assertEqual(b.data.iloc[0], 25)
        self.assertEqual(b.data.index[0], 8)
        for raw, key in [(payload(), b"x"), (b"{}", b"a"),
                         (b'{"schema_version":1,"schema_version":1}', b"a")]:
            with self.assertRaises(ValueError):
                decode_batch(raw, key, None)
        with self.assertRaises(ValueError):
            decode_batch(payload(), b"a", None, max_bytes=1)

    def test_datetime_schema(self):
        data = json.loads(payload())
        data["index_type"] = "datetime"
        data["samples"][0]["index"] = "2026-01-01T03:00:00-05:00"
        self.assertEqual(decode_batch(json.dumps(data).encode(), b"a", None).data.index[0],
                         pd.Timestamp("2026-01-01T08:00:00Z"))
        data["samples"][0]["index"] = "2026-01-01T03:00:00"
        with self.assertRaises(ValueError):
            decode_batch(json.dumps(data).encode(), b"a", None)

    def test_manual_commit_exact_batch(self):
        with self.source() as src:
            cfg = self.client.Consumer.call_args.args[0]
            self.assertFalse(cfg["enable.auto.commit"])
            self.assertFalse(cfg["enable.auto.offset.store"])
            self.assertEqual(cfg["auto.offset.reset"], "error")
            iterator = src.batches()
            batch = next(iterator)
            self.consumer.commit.assert_not_called()
            with self.assertRaises(RuntimeError):
                src.acknowledge(InputBatch("a", batch.data, batch.receipt))
            src.acknowledge(batch)
            self.consumer.commit.assert_called_once_with(offsets=[partition("in", 0, 1)],
                                                         asynchronous=False)
            self.assertEqual(list(iterator), [])
        self.consumer.close.assert_called_once()

    def test_commit_error_fail_stop(self):
        src = self.source()
        b = next(src.batches())
        self.consumer.commit.return_value = []
        with self.assertRaises(KafkaTransportError):
            src.acknowledge(b)
        with self.assertRaises(RuntimeError):
            src.acknowledge(b)

    def test_no_next_poll_without_ack(self):
        src = self.source()
        it = src.batches()
        next(it)
        with self.assertRaises(RuntimeError):
            next(it)
        self.assertEqual(self.consumer.poll.call_count, 1)

    def test_invalid_payload_poisoned(self):
        self.consumer.poll.side_effect = [message(data=b"{}")]
        src = self.source()
        with self.assertRaises(ValueError):
            next(src.batches())
        with self.assertRaises(RuntimeError):
            next(src.batches())
        self.consumer.commit.assert_not_called()

    def test_sink_confirmation_and_null(self):
        self.producer.produce.side_effect = lambda *a, **kw: kw["on_delivery"](None, None)
        self.producer.flush.return_value = 0
        sink = self.sink()
        sink.publish(self.output())
        cfg = self.client.Producer.call_args.args[0]
        self.assertTrue(cfg["enable.idempotence"])
        self.assertEqual(cfg["acks"], "all")
        obj = json.loads(self.producer.produce.call_args.kwargs["value"])
        self.assertIsNone(obj["observations"][0]["severity"])
        self.assertEqual(obj["input"]["offset"], 0)
        self.assertEqual(self.producer.produce.call_args.kwargs["key"], b"a")
        with self.assertRaises(ValueError):
            encode_output(self.output(), max_bytes=1)

    def test_sink_uncertain_delivery_poisoned(self):
        self.producer.flush.return_value = 1
        sink = self.sink()
        with self.assertRaises(KafkaTransportError):
            sink.publish(self.output())
        with self.assertRaises(RuntimeError):
            sink.publish(self.output())

    def test_sink_callback_error(self):
        self.producer.produce.side_effect = lambda *a, **kw: kw["on_delivery"]("failure", None)
        self.producer.flush.return_value = 0
        with self.assertRaises(KafkaTransportError):
            self.sink().publish(self.output())


if __name__ == "__main__":
    unittest.main()
