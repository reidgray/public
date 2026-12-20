"""Adaptive orchestration of causal forecasts, residual statistics and detection."""
from dataclasses import dataclass
import math
from .core import (series, cadence, compare, append_results, validate_config,
                   OUTPUT_COLUMNS)
from .filters import ExponentialFilter, IFilter
from .diagnostics import BatchSampler, error, stage, fit_count, row_count


@dataclass
class ResidualStats:
    """Welford's cumulative sample variance; O(1) state."""
    n: int = 0
    mean: float = 0.0
    m2: float = 0.0

    @property
    def std(self):
        return math.sqrt(max(0.0, self.m2/(self.n-1))) if self.n > 1 else 0.0

    def update(self, error):
        n = self.n+1
        delta = error-self.mean
        mean = self.mean+delta/n
        m2 = self.m2+delta*(error-mean)
        if not (math.isfinite(mean) and math.isfinite(m2)):
            raise ValueError("Numeric overflow in residual statistics")
        self.n, self.mean, self.m2 = n, mean, m2


class BurstDetector:
    """One detector per signal. fit resets state; transform consumes observations."""
    def __init__(self, *, mode="augustine", alpha=0.2, beta=0.1,
                 threshold_multiplier=3, adaptation_policy="continuous",
                 filter_factory=None, logger=None, log_every_n_batches=100):
        try:
            validate_config(mode, threshold_multiplier, adaptation_policy)
            # Validate coefficients even when a custom factory is supplied.
            ExponentialFilter(alpha, beta)
            self._log_sampler = BatchSampler(log_every_n_batches)
        except Exception as exc:
            error(logger, "BD-4001", exc)
            raise
        self.logger = logger
        self.mode = mode
        self.alpha, self.beta = alpha, beta
        self.threshold_multiplier = threshold_multiplier
        self.adaptation_policy = adaptation_policy
        self.filter_factory = filter_factory
        self._fitted = False

    def fit(self, historical_data, column=1):
        result = stage(self.logger, "INFO", "BD-1100", "BD-1101", "BD-4002",
                       self._fit, historical_data, column, measure=fit_count)
        self._log_sampler.reset()
        return result

    def _fit(self, historical_data, column):
        s = series(historical_data, column)
        if len(s) < 3:
            raise ValueError("At least three historical observations are required")
        step = cadence(s.index)
        f: IFilter = (self.filter_factory() if self.filter_factory is not None
                      else ExponentialFilter(self.alpha, self.beta))
        stats = ResidualStats()
        f.initialize(s.iloc[0])
        for value in s.iloc[1:]:
            # Forecast error is computed before assimilating value.
            pred = f.predict()
            error = value-pred.forecast
            if not math.isfinite(error):
                raise ValueError("Non-finite historical residual")
            stats.update(error)
            f.update(value)
        self.filter_, self.residual_stats_ = f, stats
        self.cadence_, self.last_timestamp_ = step, s.index[-1]
        self._fitted = True
        return self

    def transform(self, incoming_data, column=1):
        return stage(self.logger, "DEBUG", "BD-1200", "BD-1201", "BD-4003",
                     self._transform, incoming_data, column, measure=row_count,
                     sampled=self._log_sampler.sample(self.logger))

    def _transform(self, incoming_data, column):
        if not self._fitted:
            raise RuntimeError("Call fit before transform")
        s = series(incoming_data, column)
        # Validate complete batch and schema before progressing model state.
        columns = incoming_data.columns if hasattr(incoming_data, "columns") else [incoming_data.name]
        if set(columns).intersection(OUTPUT_COLUMNS):
            raise ValueError("Input contains reserved output columns")
        cadence(s.index, self.cadence_, self.last_timestamp_)
        results = []
        for t, value in s.items():
            result = compare(value, self.filter_.predict(), self.residual_stats_.std,
                             mode=self.mode, threshold_multiplier=self.threshold_multiplier)
            if self.adaptation_policy == "continuous" or not result.burst:
                self.filter_.update(value)
                self.residual_stats_.update(result.residual)
            self.last_timestamp_ = t
            results.append(result)
        return append_results(incoming_data, results)
