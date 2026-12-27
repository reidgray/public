"""Optional, synchronous, transport-neutral orchestration of pre-fitted signals.

Broker clients, serialization, checkpoints, and connection lifetimes are owned
by adapters/applications, not by the detector or this module.
"""
from dataclasses import dataclass
from typing import Iterable, Mapping, Protocol
import pandas as pd
from .detector import BurstDetector
from .events import EventAggregator


@dataclass(frozen=True)
class InputBatch:
    """One nonempty, ordered signal batch; receipt is opaque to the runner."""
    signal_id: str
    data: pd.Series | pd.DataFrame
    receipt: object = None


@dataclass(frozen=True)
class OutputBatch:
    """Observation rows and closed burst events; rows=None means final flush."""
    signal_id: str
    rows: pd.DataFrame | None
    events: pd.DataFrame
    receipt: object = None


class EventSource(Protocol):
    """Yield bounded, normalized batches; acknowledge only successful batches."""
    def batches(self) -> Iterable[InputBatch]: ...

    def acknowledge(self, batch: InputBatch) -> None:
        """Confirm progress synchronously; raise if confirmation fails."""
        ...


class EventSink(Protocol):
    def publish(self, batch: OutputBatch) -> None:
        """Return only after required output is confirmed; otherwise raise."""
        ...


class SignalPipeline:
    """Own one already-fitted detector and independent aggregator per signal."""
    def __init__(self, signal_id: str, detector: BurstDetector, *,
                 column=1, max_gap=0):
        if not isinstance(signal_id, str) or not signal_id:
            raise ValueError("signal_id must be a nonempty string")
        self.signal_id = signal_id
        self.detector = detector
        self.column = column
        self.aggregator = EventAggregator(max_gap=max_gap, signal_id=signal_id,
                                          logger=detector.logger)

    def process(self, batch: InputBatch) -> OutputBatch:
        if batch.signal_id != self.signal_id:
            raise ValueError("Batch signal does not match pipeline")
        rows = self.detector.transform(batch.data, self.column)
        events = self.aggregator.consume(rows, self.column)
        return OutputBatch(self.signal_id, rows, events, batch.receipt)

    def flush(self) -> OutputBatch:
        return OutputBatch(self.signal_id, None, self.aggregator.flush())


class StreamRunner:
    """Single-owner batch runner; any failure poisons this in-memory session.

    Acknowledge after sink confirmation, never before. No retry, rollback,
    checkpoint or exactly-once guarantee is provided. Reconstruct state and
    reconcile output before replaying after failure.
    """
    def __init__(self, source: EventSource, sink: EventSink,
                 pipelines: Mapping[str, SignalPipeline]):
        self.source, self.sink = source, sink
        self._pipelines = dict(pipelines)
        if not self._pipelines:
            raise ValueError("At least one preconfigured signal is required")
        if any(key != pipeline.signal_id
               for key, pipeline in self._pipelines.items()):
            raise ValueError("Pipeline key must match signal_id")
        if len({id(p.detector) for p in self._pipelines.values()}) != len(self._pipelines):
            raise ValueError("Each signal requires its own detector")
        self._state = "ready"

    def _require_ready(self):
        if self._state != "ready":
            raise RuntimeError("Stream session is running, failed or finished")

    def run(self) -> int:
        """Consume until the source ends; do not flush on temporary exhaustion."""
        self._require_ready()
        self._state = "running"
        count = 0
        try:
            for batch in self.source.batches():
                output = self._pipelines[batch.signal_id].process(batch)
                self.sink.publish(output)
                self.source.acknowledge(batch)
                count += 1
        except BaseException:
            self._state = "failed"
            raise
        self._state = "ready"
        return count

    def finish(self) -> None:
        """Explicit permanent end of stream; publish any remaining open events."""
        self._require_ready()
        self._state = "running"
        try:
            for pipeline in self._pipelines.values():
                output = pipeline.flush()
                if not output.events.empty:
                    self.sink.publish(output)
        except BaseException:
            self._state = "failed"
            raise
        self._state = "finished"
