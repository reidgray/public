"""Independent streaming aggregation of contiguous burst indicators."""
from numbers import Integral
import math
import pandas as pd
from .core import cadence
from .diagnostics import BatchSampler, error, stage, input_count

EVENT_COLUMNS = ["signal_id", "event_type", "start", "end", "peak_time",
                 "peak_value", "peak_severity", "sample_count", "gap_count",
                 "mean_value", "mode"]


class EventAggregator:
    """Emit closed events; bridge <= max_gap normal samples. flush at end of stream."""
    def __init__(self, max_gap=0, signal_id=None, *, logger=None, log_every_n_batches=100):
        try:
            if isinstance(max_gap, bool) or not isinstance(max_gap, Integral) or max_gap < 0:
                raise ValueError("max_gap must be a nonnegative integer")
            self._log_sampler = BatchSampler(log_every_n_batches)
        except Exception as exc:
            error(logger, "BD-4005", exc)
            raise
        self.logger = logger
        self.max_gap, self.signal_id = max_gap, signal_id
        self._event = None
        self._pending = 0
        self._last = self._step = self._mode = None
        self._closed = False

    def _finish(self):
        e = self._event
        self._event = None
        self._pending = 0
        if e is not None:
            e["mean_value"] = e.pop("_total")/e["sample_count"]
        return e

    def consume(self, rows: pd.DataFrame, actual_column=1):
        return stage(self.logger, "DEBUG", "BD-1400", "BD-1401", "BD-4006",
                     self._consume, rows, actual_column, measure=input_count,
                     sampled=self._log_sampler.sample(self.logger))

    def _consume(self, rows, actual_column):
        from .core import series
        if self._closed:
            raise RuntimeError("Aggregator was flushed")
        a = series(rows, actual_column)
        for col in ("burst", "severity", "mode"):
            if col not in rows:
                raise KeyError(f"Missing event input: {col}")
        if not pd.api.types.is_bool_dtype(rows["burst"]) or rows["burst"].isna().any():
            raise ValueError("burst must be a nonmissing Boolean column")
        modes = rows["mode"].unique()
        if len(modes) != 1 or modes[0] not in ("augustine", "statistical") or (self._mode is not None and modes[0] != self._mode):
            raise ValueError("One detection mode per event stream")
        severity = rows["severity"].to_numpy(dtype=float, na_value=math.nan)
        if any(math.isinf(z) for z in severity):
            raise ValueError("Infinite severity")
        newstep = cadence(a.index, self._step, self._last)
        self._mode = modes[0]
        self._step = newstep
        closed = []
        for t, value, burst, z in zip(a.index, a, rows["burst"], severity):
            if burst:
                if self._event is None:
                    self._event = dict(signal_id=self.signal_id, event_type="burst", start=t,
                        end=t, peak_time=t, peak_value=value, peak_severity=z,
                        sample_count=0, gap_count=0, _total=0., mode=self._mode)
                e = self._event
                e["end"] = t
                e["gap_count"] += self._pending
                self._pending = 0
                e["sample_count"] += 1
                e["_total"] += value
                if value > e["peak_value"]:
                    e["peak_value"], e["peak_time"] = value, t
                if not math.isnan(z) and (math.isnan(e["peak_severity"]) or z > e["peak_severity"]):
                    e["peak_severity"] = z
            elif self._event is not None:
                self._pending += 1
                if self._pending > self.max_gap:
                    closed.append(self._finish())
            self._last = t
        return pd.DataFrame(closed, columns=EVENT_COLUMNS)

    def flush(self):
        """Close any open event at its last flagged sample, not at a later gap."""
        return stage(self.logger, "INFO", None, "BD-1402", "BD-4007",
                     self._flush, sampled=not self._closed)

    def _flush(self):
        self._closed = True
        event = self._finish()
        return pd.DataFrame([event] if event is not None else [], columns=EVENT_COLUMNS)


def aggregate_events(rows, actual_column=1, *, max_gap=0, signal_id=None, logger=None):
    agg = EventAggregator(max_gap=max_gap, signal_id=signal_id, logger=logger)
    parts = [agg.consume(rows, actual_column), agg.flush()]
    nonempty = [part for part in parts if not part.empty]
    return pd.concat(nonempty, ignore_index=True) if nonempty else pd.DataFrame(columns=EVENT_COLUMNS)
