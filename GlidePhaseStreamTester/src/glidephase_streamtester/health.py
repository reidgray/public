# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Generator-side observations, distinct from server or playback measurements."""
import asyncio
import math
import sys
import time

from .metrics import Latency


def peak_rss_bytes():
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform.startswith("linux"):
            return peak * 1024
        if sys.platform == "darwin":
            return peak
    except (ImportError, OSError):
        pass
    return None


class HealthProbe:
    def __init__(self, start, interval, seed):
        self.start = start
        self.interval = interval
        self.cpu_start = time.process_time()
        self.lag = Latency(seed)
        self.skipped = 0
        self.next_tick = self.start + self.interval

    async def sample(self):
        while True:
            await asyncio.sleep(max(0.0, self.next_tick - time.monotonic()))
            self.observe_due(time.monotonic())

    def observe_due(self, now):
        # A workload reaching its deadline can cancel the monitor before its
        # due wakeup executes. Capture that outstanding observation at shutdown.
        if now >= self.next_tick:
            late = now - self.next_tick
            self.lag.add(late)
            missed = math.floor(late / self.interval)
            self.skipped += missed
            self.next_tick += (missed + 1) * self.interval

    def capture(self, now):
        cpu = max(0, time.process_time() - self.cpu_start)
        elapsed = max(0, now - self.start)
        return {"process_cpu_seconds": cpu,
                "process_cpu_percent": 100 * cpu / elapsed if elapsed else None,
                "process_lifetime_peak_rss_bytes": peak_rss_bytes(),
                "event_loop_lag": self.lag.capture(),
                "probe_interval_seconds": self.interval,
                "probe_ticks_skipped": self.skipped}
