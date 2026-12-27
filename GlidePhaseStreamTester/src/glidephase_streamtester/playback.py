# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Constant-bitrate virtual playback, with explicit validated end-of-media."""
from dataclasses import dataclass, field

_EPS = 1e-9


@dataclass(slots=True)
class Playback:
    bitrate: int
    startup_buffer: float
    max_buffer: float
    started_at: float
    buffer: float = 0.0
    startup_latency: float | None = None
    played: float = 0.0
    stalled: float = 0.0
    stall_events: int = 0
    threshold_reached: bool = False
    eof_startup: bool = False
    eof: bool = False
    played_to_eof: bool = False
    projected_tail: float = 0.0
    _in_stall: bool = False
    _last: float = field(init=False)

    def __post_init__(self):
        self._last = self.started_at

    def advance(self, now: float):
        elapsed = max(0.0, now - self._last)
        self._last = max(self._last, now)
        if self.startup_latency is None or self.played_to_eof:
            return
        played = min(elapsed, self.buffer)
        self.buffer -= played
        self.played += played
        if self.eof:
            # Time after consuming the final playable byte is not a stall.
            if self.buffer <= _EPS:
                self.played += self.buffer
                self.buffer = 0.0
                self.played_to_eof = True
                self._in_stall = False
            return
        deficit = elapsed - played
        if deficit > _EPS:
            self.stalled += deficit
            if not self._in_stall:
                self.stall_events += 1
                self._in_stall = True
        elif played > 0:
            self._in_stall = False

    def receive(self, count: int, now: float):
        if self.eof or count < 0:
            raise ValueError("receive requires nonnegative bytes before EOF")
        self.advance(now)
        self.buffer += count * 8 / self.bitrate
        if self.startup_latency is None and self.buffer >= self.startup_buffer:
            self.startup_latency = now - self.started_at
            self.threshold_reached = True
        if self.buffer > 0:
            self._in_stall = False

    def finish_transfer(self, now: float):
        """Only a validated, complete object may signal end-of-media."""
        self.advance(now)
        self.eof = True
        if self.startup_latency is None and self.buffer > 0:
            # A short, fully available finite clip need not wait forever for a
            # buffer threshold that exceeds its entire duration.
            self.startup_latency = now - self.started_at
            self.eof_startup = True
        if self.startup_latency is not None and self.buffer <= _EPS:
            self.played += self.buffer
            self.buffer = 0.0
            self.played_to_eof = True

    def project_remaining(self, now: float):
        """Record a stall-free post-EOF projection without inventing measured time."""
        self.advance(now)
        if not self.eof or self.startup_latency is None:
            raise ValueError("projection requires validated EOF and playback startup")
        self.projected_tail = self.buffer
        return self.projected_tail

    def delay(self, now: float) -> float:
        self.advance(now)
        return max(0.0, self.buffer - self.max_buffer) if self.startup_latency is not None else 0.0

    def deadline(self, now: float) -> float | None:
        self.advance(now)
        return now + self.buffer if self.startup_latency is not None and not self.eof else None
