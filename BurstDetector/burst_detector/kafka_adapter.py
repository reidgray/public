"""Optional Kafka adapter. Explicit partition assignment; no durable model state."""
import json
import math
from dataclasses import dataclass
from numbers import Integral, Real
from typing import Mapping
import numpy as np
import pandas as pd

from .streaming import InputBatch, OutputBatch


class KafkaTransportError(RuntimeError):
    """Sanitized transport failure; session must be reconstructed."""


def _client():
    try:
        import confluent_kafka
    except ImportError:
        raise ImportError("Install glidephase-burst-detector[kafka]") from None
    return confluent_kafka


def _positive_int(value, name, minimum=1):
    if isinstance(value, bool) or not isinstance(value, Integral) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


def _timeout(value):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value <= 0:
        raise ValueError("Timeout must be finite and positive")
    return float(value)


def _name(value):
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > 249:
        raise ValueError("Invalid topic or signal name")
    return value


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("Non-finite JSON constant")


@dataclass(frozen=True)
class KafkaReceipt:
    topic: str
    partition: int
    offset: int


def decode_batch(payload, key, receipt, *, max_samples=4096, max_bytes=262144):
    """Decode v1 JSON, one signal per Kafka record, with a numeric or UTC index."""
    if not isinstance(payload, bytes) or not 0 < len(payload) <= max_bytes:
        raise ValueError("Invalid Kafka payload size")
    try:
        obj = json.loads(payload.decode("utf-8"), object_pairs_hook=_strict_object,
                         parse_constant=_reject_constant)
        if not isinstance(obj, dict) or set(obj) != {"schema_version", "signal_id", "index_type", "samples"}:
            raise ValueError
        if type(obj["schema_version"]) is not int or obj["schema_version"] != 1:
            raise ValueError
        signal = _name(obj["signal_id"])
        if key != signal.encode("utf-8"):
            raise ValueError
        samples = obj["samples"]
        if not isinstance(samples, list) or not 0 < len(samples) <= max_samples:
            raise ValueError
        indexes, values = [], []
        for sample in samples:
            if not isinstance(sample, dict) or set(sample) != {"index", "value"}:
                raise ValueError
            value = sample["value"]
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError
            index = sample["index"]
            if obj["index_type"] == "numeric":
                if type(index) not in (int, float) or not math.isfinite(index):
                    raise ValueError
            elif obj["index_type"] == "datetime":
                if not isinstance(index, str):
                    raise ValueError
                index = pd.Timestamp(index)
                if pd.isna(index) or index.tzinfo is None:
                    raise ValueError
                index = index.tz_convert("UTC")
            else:
                raise ValueError
            indexes.append(index)
            values.append(float(value))
        index = pd.Index(indexes, name="index")
        if index.hasnans or not index.is_unique or not index.is_monotonic_increasing:
            raise ValueError
        return InputBatch(signal, pd.Series(values, index=index, name="value"), receipt)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        raise ValueError("Invalid Kafka input schema or key") from None


def _scalar(value):
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float):
        if math.isnan(value):
            return None
        if not math.isfinite(value):
            raise ValueError("Non-finite output value")
    if type(value) not in (str, int, float, bool):
        raise TypeError("Unsupported output scalar")
    return value


def _records(frame, *, include_index=False):
    if frame is None:
        return None
    columns = list(frame.columns)
    if include_index and "index" in columns:
        raise ValueError("Reserved output index column")
    result = []
    for index, values in zip(frame.index, frame.itertuples(index=False, name=None)):
        record = {column: _scalar(value) for column, value in zip(columns, values)}
        if include_index:
            record["index"] = _scalar(index)
        result.append(record)
    return result


def encode_output(batch: OutputBatch, *, max_bytes=900000):
    """One v1 JSON envelope per input batch; NaN severity maps to JSON null."""
    receipt = batch.receipt
    if receipt is not None and not isinstance(receipt, KafkaReceipt):
        raise TypeError("Expected Kafka receipt")
    obj = {
        "schema_version": 1,
        "signal_id": _name(batch.signal_id),
        "input": None if receipt is None else {
            "topic": receipt.topic, "partition": receipt.partition, "offset": receipt.offset,
        },
        "observations": _records(batch.rows, include_index=True),
        "events": _records(batch.events),
    }
    encoded = json.dumps(obj, allow_nan=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError("Kafka output exceeds configured size; reduce source batch size")
    return encoded


class KafkaEventSource:
    """Consume one externally owned partition from an explicit recovery offset.

    Auto commit/store are forcibly disabled. No automatic group balancing.
    One record is one normalized batch; never acknowledge a different batch.
    """
    def __init__(self, config: Mapping, *, topic, partition, start_offset,
                 poll_timeout=1.0, max_samples=4096, max_bytes=262144):
        self.topic = _name(topic)
        self.partition = _positive_int(partition, "partition", 0)
        start_offset = _positive_int(start_offset, "start_offset", 0)
        self.poll_timeout = _timeout(poll_timeout)
        self.max_samples = _positive_int(max_samples, "max_samples")
        self.max_bytes = _positive_int(max_bytes, "max_bytes")
        settings = dict(config)
        if not settings.get("group.id"):
            raise ValueError("A Kafka group.id is required for offset commits")
        settings.update({"enable.auto.commit": False, "enable.auto.offset.store": False,
                         "auto.offset.reset": "error", "enable.partition.eof": False})
        client = _client()
        consumer = None
        try:
            consumer = client.Consumer(settings)
            consumer.assign([client.TopicPartition(self.topic, self.partition, start_offset)])
        except Exception:
            if consumer is not None:
                try:
                    consumer.close()
                except Exception:
                    pass
            raise KafkaTransportError("Kafka consumer initialization failed") from None
        self._consumer = consumer
        self._closed = False
        self._failed = False
        self._pending = None
        self._last_offset = start_offset - 1

    def batches(self):
        if self._closed or self._failed or self._pending is not None:
            raise RuntimeError("Kafka source closed or has an unacknowledged batch")
        while True:
            try:
                message = self._consumer.poll(self.poll_timeout)
                if message is None:
                    return
                if message.error() is not None:
                    raise KafkaTransportError("Kafka consumer returned an error")
                receipt = KafkaReceipt(message.topic(), message.partition(), message.offset())
                if (receipt.topic != self.topic or receipt.partition != self.partition
                        or receipt.offset <= self._last_offset):
                    raise KafkaTransportError("Unexpected Kafka partition or offset")
                batch = decode_batch(message.value(), message.key(), receipt,
                                     max_samples=self.max_samples, max_bytes=self.max_bytes)
            except (KafkaTransportError, ValueError):
                self._failed = True
                raise
            except Exception:
                self._failed = True
                raise KafkaTransportError("Kafka poll failed") from None
            self._pending = batch
            yield batch
            if self._pending is not None:
                raise RuntimeError("Acknowledge the batch before polling again")

    def acknowledge(self, batch):
        if self._closed or self._failed or self._pending is None or batch is not self._pending:
            raise RuntimeError("Kafka acknowledgement must match the pending batch")
        receipt = batch.receipt
        try:
            offsets = [_client().TopicPartition(receipt.topic, receipt.partition, receipt.offset + 1)]
            result = self._consumer.commit(offsets=offsets, asynchronous=False)
            if (not result or len(result) != 1 or result[0].error is not None
                    or result[0].topic != receipt.topic
                    or result[0].partition != receipt.partition
                    or result[0].offset != receipt.offset + 1):
                raise KafkaTransportError("Kafka offset confirmation failed")
        except Exception:
            self._failed = True
            raise KafkaTransportError("Kafka offset confirmation failed") from None
        self._last_offset = receipt.offset
        self._pending = None

    def close(self):
        if not self._closed:
            self._closed = True
            try:
                self._consumer.close()
            except Exception:
                raise KafkaTransportError("Kafka consumer close failed") from None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


class KafkaEventSink:
    """Publish keyed envelopes with synchronous confirmation via delivery callback."""
    def __init__(self, config: Mapping, *, topic, delivery_timeout=10.0, max_bytes=900000):
        self.topic = _name(topic)
        self.delivery_timeout = _timeout(delivery_timeout)
        self.max_bytes = _positive_int(max_bytes, "max_bytes")
        settings = dict(config)
        settings.update({"enable.idempotence": True, "acks": "all"})
        # Fail if app does not receive confirmation within the deadline. The
        # broker can still have accepted the message; recovery must reconcile it.
        try:
            self._producer = _client().Producer(settings)
        except ImportError:
            raise
        except Exception:
            raise KafkaTransportError("Kafka producer initialization failed") from None
        self._failed = False

    def publish(self, batch):
        if self._failed:
            raise RuntimeError("Kafka sink failed; reconstruct before retry")
        try:
            payload = encode_output(batch, max_bytes=self.max_bytes)
            outcomes = []

            def delivered(error, _message):
                outcomes.append(error is None)

            self._producer.produce(self.topic, key=batch.signal_id.encode("utf-8"),
                                   value=payload, on_delivery=delivered)
            pending = self._producer.flush(self.delivery_timeout)
            if pending != 0 or outcomes != [True]:
                raise KafkaTransportError("Kafka output delivery not confirmed")
        except (ValueError, TypeError):
            self._failed = True
            raise
        except Exception:
            self._failed = True
            raise KafkaTransportError("Kafka output delivery not confirmed") from None
