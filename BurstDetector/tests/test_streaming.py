"""Transport contract and unchanged detection/aggregation semantics."""
import unittest
import pandas as pd
from pandas.testing import assert_frame_equal
from burst_detector import BurstDetector, aggregate_events
from burst_detector.streaming import InputBatch, SignalPipeline, StreamRunner


class MemorySource:
    def __init__(self, batches, trace):
        self.pending = batches
        self.trace = trace

    def batches(self):
        yield from self.pending

    def acknowledge(self, batch):
        self.trace.append(("ack", batch.receipt))


class MemorySink:
    def __init__(self, trace):
        self.outputs = []
        self.trace = trace

    def publish(self, batch):
        self.outputs.append(batch)
        self.trace.append(("publish", batch.receipt))


class StreamingTests(unittest.TestCase):
    def setUp(self):
        self.history = pd.Series([9, 10, 11, 10, 9, 10, 11, 10], name="value")
        self.data = pd.Series([10, 25, 26, 10, 10, 30, 31],
                              index=pd.RangeIndex(8, 15), name="value")
        self.trace = []
        self.sink = MemorySink(self.trace)

    def pipeline(self, signal="a", **kwargs):
        return SignalPipeline(signal, BurstDetector(**kwargs).fit(self.history),
                              column="value", max_gap=1)

    def test_chunked_and_interleaved_signals_equal_direct(self):
        for mode in ("augustine", "statistical"):
            for policy in ("continuous", "exclude_bursts"):
                with self.subTest(mode=mode, policy=policy):
                    kw = dict(mode=mode, adaptation_policy=policy)
                    self.trace.clear()
                    self.sink.outputs.clear()
                    batches = [InputBatch(s, chunk, (s, i))
                               for i, chunk in enumerate((self.data.iloc[:2],
                                                          self.data.iloc[2:5],
                                                          self.data.iloc[5:]))
                               for s in ("a", "b")]
                    runner = StreamRunner(MemorySource(batches, self.trace), self.sink,
                                          {s: self.pipeline(s, **kw) for s in ("a", "b")})
                    self.assertEqual(runner.run(), 6)
                    self.assertEqual(self.trace, [item for batch in batches
                                     for item in (("publish", batch.receipt),
                                                  ("ack", batch.receipt))])
                    runner.finish()
                    for s in ("a", "b"):
                        outputs = [o for o in self.sink.outputs if o.signal_id == s]
                        expected = BurstDetector(**kw).fit(self.history).transform(self.data)
                        assert_frame_equal(pd.concat([o.rows for o in outputs if o.rows is not None]),
                                           expected)
                        events = [o.events for o in outputs if not o.events.empty]
                        actual = pd.concat(events, ignore_index=True)
                        assert_frame_equal(actual, aggregate_events(expected, "value",
                                                               signal_id=s, max_gap=1))
                    with self.assertRaises(RuntimeError):
                        runner.run()

    def test_exhaustion_not_permanent_end(self):
        source = MemorySource([InputBatch("a", self.data.iloc[:2], 1)], self.trace)
        runner = StreamRunner(source, self.sink, {"a": self.pipeline(mode="statistical", adaptation_policy="exclude_bursts")})
        runner.run()
        self.assertTrue(self.sink.outputs[-1].events.empty)
        source.pending = [InputBatch("a", self.data.iloc[2:], 2)]
        runner.run()
        runner.finish()
        self.assertIsNone(self.sink.outputs[-1].rows)
        self.assertEqual(self.sink.outputs[-1].events.iloc[0]["end"], 14)
        with self.assertRaises(RuntimeError):
            runner.finish()

    def test_sink_failure_no_ack_and_no_reuse(self):
        class FailedSink:
            def publish(self, batch):
                raise OSError("delivery failed")
        source = MemorySource([InputBatch("a", self.data, 1)], self.trace)
        runner = StreamRunner(source, FailedSink(), {"a": self.pipeline()})
        with self.assertRaises(OSError):
            runner.run()
        self.assertEqual(self.trace, [])
        with self.assertRaises(RuntimeError):
            runner.run()
        with self.assertRaises(RuntimeError):
            runner.finish()

    def test_ack_failure_after_delivery(self):
        class FailedSource(MemorySource):
            def acknowledge(self, batch):
                raise OSError("commit uncertain")
        runner = StreamRunner(FailedSource([InputBatch("a", self.data, 1)], self.trace),
                              self.sink, {"a": self.pipeline()})
        with self.assertRaises(OSError):
            runner.run()
        self.assertEqual(self.trace, [("publish", 1)])
        with self.assertRaises(RuntimeError):
            runner.run()

    def test_unknown_signal_and_bad_cadence_fail_before_ack(self):
        for batch in (InputBatch("unknown", self.data, 1),
                      InputBatch("a", self.data.iloc[1:], 2),
                      InputBatch("a", self.data.iloc[:0], 3)):
            runner = StreamRunner(MemorySource([batch], self.trace), self.sink,
                                  {"a": self.pipeline()})
            with self.assertRaises((KeyError, ValueError)):
                runner.run()
            self.assertEqual(self.trace, [])

    def test_shared_detector_rejected(self):
        pipeline = self.pipeline()
        with self.assertRaises(ValueError):
            StreamRunner(MemorySource([], self.trace), self.sink,
                         {"a": pipeline, "b": SignalPipeline("b", pipeline.detector)})

    def test_source_failure_poisoned(self):
        class FailedSource(MemorySource):
            def batches(self):
                raise OSError("source unavailable")
        runner = StreamRunner(FailedSource([], self.trace), self.sink,
                              {"a": self.pipeline()})
        with self.assertRaises(OSError):
            runner.run()
        with self.assertRaises(RuntimeError):
            runner.finish()

    def test_flush_failure_poisoned(self):
        class FailedFlush(MemorySink):
            def publish(self, batch):
                if batch.rows is None:
                    raise OSError("flush failed")
                super().publish(batch)
        source = MemorySource([InputBatch("a", self.data.iloc[:2], 1)], self.trace)
        runner = StreamRunner(source, FailedFlush(self.trace),
                              {"a": self.pipeline(mode="statistical", adaptation_policy="exclude_bursts")})
        runner.run()
        with self.assertRaises(OSError):
            runner.finish()
        with self.assertRaises(RuntimeError):
            runner.finish()


if __name__ == "__main__":
    unittest.main()
