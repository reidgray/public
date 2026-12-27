# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Bounded-memory telemetry with deterministic reservoir sampling."""
from collections import Counter
from dataclasses import dataclass, field
import math
import random


class Latency:
    def __init__(self, seed: int, capacity: int = 4096):
        self.values = []
        self.count = 0
        self.total = 0.0
        self.maximum = None
        self.capacity = capacity
        self.rng = random.Random(seed)

    def add(self, seconds: float):
        ms = seconds * 1000
        self.count += 1
        self.total += ms
        self.maximum = ms if self.maximum is None else max(self.maximum, ms)
        if len(self.values) < self.capacity:
            self.values.append(ms)
        else:
            i = self.rng.randrange(self.count)
            if i < self.capacity:
                self.values[i] = ms

    def capture(self):
        return LatencySnapshot(tuple(self.values), self.count, self.total, self.maximum, self.capacity)

    def summary(self):
        return self.capture().summary()


@dataclass(frozen=True, slots=True)
class LatencySnapshot:
    values: tuple
    count: int
    total: float
    maximum: float | None
    capacity: int

    def summary(self):
        ordered = sorted(self.values)
        result = {"count": self.count, "sample_size": len(ordered),
                  "approximate_percentiles": self.count > self.capacity,
                  "mean_ms": round(self.total / self.count, 3) if self.count else None,
                  "max_ms": self.maximum}
        for p in (50, 95, 99):
            result[f"p{p}_ms"] = round(ordered[math.ceil(len(ordered) * p / 100) - 1], 3) if ordered else None
        return result


@dataclass
class Stats:
    seed: int
    bytes_received: int = 0
    validation_bytes: int = 0
    hash_verification_requested: int = 0
    hash_verified: int = 0
    hash_mismatches: int = 0
    hash_unverified: int = 0
    sessions_started: int = 0
    sessions_completed: int = 0
    sessions_failed: int = 0
    sessions_cancelled: int = 0
    sessions_byte_limited: int = 0
    sessions_budget_limited: int = 0
    startup_not_reached: int = 0
    startup_threshold_not_reached: int = 0
    startup_eof_fallback: int = 0
    playback_started: int = 0
    playback_completed_observed: int = 0
    playback_completed_projected: int = 0
    playback_incomplete: int = 0
    playback_drain_cancelled: int = 0
    playback_not_started: int = 0
    active_clients: int = 0
    peak_active_clients: int = 0
    active_sessions: int = 0
    peak_active_sessions: int = 0
    clients_started: int = 0
    client_plans_completed: int = 0
    sessions_internal_error: int = 0
    requests_internal_error: int = 0
    post_eof_projected_seconds: float = 0.0
    unplayed_buffer_seconds: float = 0.0
    requests_started: int = 0
    requests_completed: int = 0
    requests_failed: int = 0
    requests_cancelled: int = 0
    requests_byte_limited: int = 0
    requests_budget_limited: int = 0
    range_deadlines: int = 0
    range_deadline_misses: int = 0
    range_deadline_met: int = 0
    range_deadline_censored: int = 0
    range_deadline_outcomes: Counter = field(default_factory=Counter)
    played_seconds: float = 0.0
    stalled_seconds: float = 0.0
    stall_events: int = 0
    errors: Counter = field(default_factory=Counter)
    statuses: Counter = field(default_factory=Counter)

    def __post_init__(self):
        self.latencies = {name: Latency(self.seed + i) for i, name in enumerate(
            ("first_body", "request", "startup"))}

    def finish_deadline(self, deadline, now, outcome):
        """Classify every admitted, playback-eligible range exactly once."""
        if deadline is None:
            return
        if outcome == "completed":
            category = "late" if now > deadline else "met"
            if category == "met":
                self.range_deadline_met += 1
            else:
                self.range_deadline_misses += 1
        elif outcome in ("failed", "internal_error") or now > deadline:
            category = outcome if outcome in ("failed", "internal_error") else outcome + "_late"
            self.range_deadline_misses += 1
        else:
            category = outcome + "_before_deadline"
            self.range_deadline_censored += 1
        self.range_deadline_outcomes[category] += 1

    def capture(self, elapsed: float):
        fields = {k: v for k, v in self.__dict__.items()
                  if k not in {"seed", "latencies", "errors", "statuses", "range_deadline_outcomes"}}
        total = self.played_seconds + self.stalled_seconds
        resolved = self.range_deadline_met + self.range_deadline_misses
        sessions_resolved = self.sessions_completed + self.sessions_failed
        requests_resolved = self.requests_completed + self.requests_failed
        playback_terminal = (self.playback_completed_observed + self.playback_completed_projected +
                             self.playback_incomplete + self.playback_not_started)
        return {**fields, "errors": dict(self.errors), "http_statuses": dict(self.statuses),
                "range_deadline_outcomes": dict(self.range_deadline_outcomes),
                "sessions_resolved": sessions_resolved,
                "requests_resolved": requests_resolved,
                "active_requests": self.requests_started - sum(getattr(self, "requests_" + k) for k in
                    ("completed", "failed", "cancelled", "byte_limited", "budget_limited", "internal_error")),
                "session_failure_ratio": self.sessions_failed / sessions_resolved if sessions_resolved else None,
                "request_failure_ratio": self.requests_failed / requests_resolved if requests_resolved else None,
                "playback_outcomes_pending": self.sessions_started - playback_terminal,
                "range_deadlines_resolved": resolved,
                "range_deadlines_pending": self.range_deadlines - resolved - self.range_deadline_censored,
                "playback_started_ratio": self.playback_started / self.sessions_started if self.sessions_started else None,
                "modeled_played_plus_projected_seconds": self.played_seconds + self.post_eof_projected_seconds,
                "mean_payload_mbps": self.bytes_received * 8 / max(elapsed, 1e-9) / 1e6,
                "rebuffering_ratio": self.stalled_seconds / total if total else None,
                "range_deadline_miss_ratio": self.range_deadline_misses / resolved if resolved else None,
                "latency": {k: v.capture() for k, v in self.latencies.items()}}

    def snapshot(self, elapsed: float):
        return render_group(self.capture(elapsed))


def render_group(frame):
    return {**frame, "latency": {k: v.summary() for k, v in frame["latency"].items()}}
