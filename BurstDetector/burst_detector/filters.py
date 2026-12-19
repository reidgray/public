"""Causal, replaceable forecasting filters. States are indexed by last observation."""
from dataclasses import dataclass
from typing import Protocol
import math


@dataclass(frozen=True)
class Prediction:
    smooth: float
    trend: float
    forecast: float


class IFilter(Protocol):
    """A fresh instance per signal; predict() must not mutate state."""
    def initialize(self, first: float) -> None: ...
    def predict(self) -> Prediction: ...
    def update(self, actual: float) -> None: ...


class ExponentialFilter:
    """Separate simple EWMA and Holt level/trend; initialized at first sample."""
    def __init__(self, alpha: float = 0.2, beta: float = 0.1):
        if not (0 < alpha < 1 and 0 < beta < 1):
            raise ValueError("alpha and beta must be strictly between 0 and 1")
        self.alpha, self.beta = float(alpha), float(beta)
        self._initialized = False

    def initialize(self, first: float) -> None:
        self.smooth = self.level = float(first)
        self.trend = 0.0
        self._initialized = True

    def predict(self) -> Prediction:
        if not self._initialized:
            raise RuntimeError("Initialize filter before predicting")
        return Prediction(self.smooth, self.trend, self.level + self.trend)

    def update(self, actual: float) -> None:
        if not self._initialized:
            raise RuntimeError("Initialize filter before updating")
        a, b = self.alpha, self.beta
        smooth = a * actual + (1-a) * self.smooth
        level = a * actual + (1-a) * (self.level + self.trend)
        trend = b * (level-self.level) + (1-b) * self.trend
        if not all(math.isfinite(x) for x in (smooth, level, trend)):
            raise ValueError("Non-finite forecasting state")
        self.smooth, self.level, self.trend = smooth, level, trend
