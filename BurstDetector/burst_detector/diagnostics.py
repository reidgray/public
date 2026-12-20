"""Application event catalog and bounded batch instrumentation.

Only trusted fixed events and aggregate workload counts/timings are registered.
No observation, signal identity, timestamp from input, prediction or label is
eligible diagnostic data.
"""
from numbers import Integral
from time import perf_counter
from glidephase_logger import Event, Metric, GlidePhaseLogger


def count(name):
    return Metric(name, "int", 0, 10**15)


ELAPSED = Metric("elapsed_ms", "int", 0, 10**12)
ROWS = (count("rows"), ELAPSED)
EVENTS = {
    "BD-1000": Event("Application run started."),
    "BD-1001": Event("Application run completed.", (ELAPSED,)),
    "BD-1100": Event("Historical fit started."),
    "BD-1101": Event("Historical fit completed.", ROWS),
    "BD-1200": Event("Observation batch started."),
    "BD-1201": Event("Observation batch completed.", ROWS),
    "BD-1300": Event("Three-port comparison started."),
    "BD-1301": Event("Three-port comparison completed.", ROWS),
    "BD-1400": Event("Event aggregation batch started."),
    "BD-1401": Event("Event aggregation batch completed.", ROWS),
    "BD-1402": Event("Event stream closed.", (ELAPSED,)),
    "BD-1500": Event("Calibration started."),
    "BD-1501": Event("Calibration completed.", (count("trials"), ELAPSED)),
    "BD-3000": Event("Dependency warnings suppressed for confidentiality.", (count("warnings"),)),
    "BD-4001": Event("Detector configuration rejected."),
    "BD-4002": Event("Historical fit failed."),
    "BD-4003": Event("Observation batch failed."),
    "BD-4004": Event("Three-port comparison failed."),
    "BD-4005": Event("Event aggregator configuration rejected."),
    "BD-4006": Event("Event aggregation batch failed."),
    "BD-4007": Event("Event stream closure failed."),
    "BD-4008": Event("Calibration failed."),
    "BD-5001": Event("Invalid command-line options or logging configuration. Use --help."),
    "BD-5002": Event("Application execution failed."),
}


def create_logger(**options):
    """Create a shared session logger registered for BurstDetector events."""
    return GlidePhaseLogger("BurstDetector", events=EVENTS, **options)


def enabled(logger, level):
    return logger is not None and logger.is_enabled(level)


def elapsed(start):
    return min(10**12, max(0, int((perf_counter() - start) * 1000)))


def error(logger, code, exc):
    if enabled(logger, "ERROR"):
        logger.log("ERROR", code, exc=exc)


def row_count(result, *args, **kwargs):
    return {"rows": len(result)}


def input_count(result, rows, *args, **kwargs):
    return {"rows": len(rows)}


def fit_count(result, *args, **kwargs):
    return {"rows": result.residual_stats_.n + 1}


def trial_count(result, *args, **kwargs):
    return {"trials": len(result[1])}


def stage(logger, level, start_code, end_code, failure_code, operation,
          *args, measure=None, sampled=True, **kwargs):
    """Run once, keep original exceptions, and log only stage-level diagnostics.

    Error diagnostics are not sampled. A host may recover from an API error;
    only an escaped/terminal error at the outer boundary is fatal.
    """
    if logger is None:
        return operation(*args, **kwargs)
    start = perf_counter() if sampled and enabled(logger, level) else None
    if start is not None and start_code is not None:
        logger.log(level, start_code)
    try:
        result = operation(*args, **kwargs)
    except Exception as exc:
        error(logger, failure_code, exc)
        raise
    if start is not None:
        fields = measure(result, *args, **kwargs) if measure is not None else {}
        logger.log(level, end_code, elapsed_ms=elapsed(start), **fields)
    return result


class BatchSampler:
    """Constant-space sampler: first DEBUG batch, then one per interval.

    Counters advance only while DEBUG is enabled; errors always bypass it.
    """
    def __init__(self, every):
        if isinstance(every, bool) or not isinstance(every, Integral) or every < 1:
            raise ValueError("log_every_n_batches must be a positive integer")
        self.every = int(every)
        self.remaining = 0

    def reset(self):
        self.remaining = 0

    def sample(self, logger):
        if not enabled(logger, "DEBUG"):
            return False
        if self.remaining == 0:
            self.remaining = self.every - 1
            return True
        self.remaining -= 1
        return False
