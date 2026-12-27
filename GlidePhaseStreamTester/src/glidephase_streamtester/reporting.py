# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Bounded asynchronous report delivery; only the loop captures live counters."""
import asyncio
import queue
import threading
import time

from .acceptance import assess
from .metrics import render_group


class ReportDeliveryError(OSError):
    """The report sink did not complete within its configured deadline."""


def capture_frame(stats, start, kind, budget, health, sequence):
    now = time.monotonic()
    elapsed = now - start
    return {"type": kind, "sequence": sequence, "elapsed_seconds": elapsed,
            "total_payload_bytes": sum(s.bytes_received for s in stats.values()),
            "workload_budget": budget.snapshot(),
            "groups": {name: value.capture(elapsed) for name, value in stats.items()},
            "generator_health": health.capture(now)}


_DELTA_FIELDS = (
    "bytes_received", "validation_bytes", "sessions_started", "sessions_completed",
    "sessions_failed", "sessions_cancelled", "sessions_byte_limited",
    "sessions_budget_limited", "sessions_internal_error", "requests_started",
    "requests_completed", "requests_failed", "requests_cancelled",
    "requests_byte_limited", "requests_budget_limited", "requests_internal_error",
    "played_seconds", "stalled_seconds", "stall_events", "range_deadlines",
    "range_deadline_met", "range_deadline_misses", "range_deadline_censored",
)


def interval_report(frame, previous):
    end = frame["elapsed_seconds"]
    start = previous["elapsed_seconds"] if previous else 0.0
    duration = end - start
    rows = {}
    for name, current in frame["groups"].items():
        old = previous["groups"][name] if previous else {}
        row = {key: current[key] - old.get(key, 0) for key in _DELTA_FIELDS}
        row["payload_mbps"] = row["bytes_received"] * 8 / duration / 1e6 if duration else None
        row["requests_per_second"] = row["requests_started"] / duration if duration else None
        observed = row["played_seconds"] + row["stalled_seconds"]
        resolved = row["range_deadline_met"] + row["range_deadline_misses"]
        row["rebuffering_ratio"] = row["stalled_seconds"] / observed if observed else None
        row["range_deadline_miss_ratio"] = row["range_deadline_misses"] / resolved if resolved else None
        row["latency"] = {}
        for key, lat in current["latency"].items():
            prior = old.get("latency", {}).get(key)
            n = lat.count - (prior.count if prior else 0)
            total = lat.total - (prior.total if prior else 0)
            row["latency"][key] = {"count": n, "mean_ms": max(0.0, total) / n if n else None}
        rows[name] = row
    payload = frame["total_payload_bytes"] - (previous["total_payload_bytes"] if previous else 0)
    cpu = frame["generator_health"]["process_cpu_seconds"] - (
        previous["generator_health"]["process_cpu_seconds"] if previous else 0)
    return {"start_elapsed_seconds": start, "end_elapsed_seconds": end,
            "duration_seconds": duration, "total_payload_bytes": payload,
            "payload_mbps": payload * 8 / duration / 1e6 if duration else None,
            "process_cpu_percent": 100 * cpu / duration if duration else None,
            "groups": rows}


class Reporter:
    def __init__(self, config, emit):
        self.config = config
        self.emit = emit
        self.capacity = config.test.report_queue_capacity
        self.queue = queue.Queue(self.capacity + 1)  # reserved final slot
        self.loop = asyncio.get_running_loop()
        self.failure = self.loop.create_future()
        self.final = self.loop.create_future()
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.counters = {"periodic_enqueued": 0, "periodic_delivered": 0,
                         "periodic_dropped": 0, "periodic_ticks_skipped": 0, "queue_high_water": 0,
                         "max_capture_seconds": 0.0,
                         "max_delivery_lag_seconds": 0.0,
                         "max_format_seconds": 0.0, "max_sink_seconds": 0.0}
        self.thread = threading.Thread(target=self._worker, name="glidephase-reporter", daemon=True)
        self.thread.start()

    def _signal(self, future, value):
        def deliver():
            if not future.done():
                future.set_result(value)
        try:
            self.loop.call_soon_threadsafe(deliver)
        except RuntimeError:
            pass  # loop already closed after a timed-out sink

    def skip_ticks(self, count):
        with self.lock:
            self.counters["periodic_ticks_skipped"] += count

    def offer_periodic(self, factory):
        # Only the loop inserts; the consumer can only decrease queue size.
        with self.lock:
            if self.queue.qsize() >= self.capacity:
                self.counters["periodic_dropped"] += 1
                return False
        started = time.monotonic()
        frame = factory()
        captured = time.monotonic()
        with self.lock:
            self.counters["max_capture_seconds"] = max(self.counters["max_capture_seconds"], captured - started)
            self.counters["periodic_enqueued"] += 1
            self.queue.put_nowait((frame, time.monotonic()))
            self.counters["queue_high_water"] = max(self.counters["queue_high_water"], self.queue.qsize())
        return True

    def _worker(self):
        previous = None
        try:
            while not self.stop.is_set():
                try:
                    frame, queued = self.queue.get(timeout=.05)
                except queue.Empty:
                    continue
                if self.stop.is_set():
                    return
                started = time.monotonic()
                health = frame["generator_health"]
                health = {**health, "event_loop_lag": health["event_loop_lag"].summary()}
                event = {**frame, "groups": {k: render_group(v) for k, v in frame["groups"].items()},
                         "generator_health": health, "interval": interval_report(frame, previous)}
                formatted = time.monotonic()
                with self.lock:
                    self.counters["max_delivery_lag_seconds"] = max(
                        self.counters["max_delivery_lag_seconds"], started - queued)
                    self.counters["max_format_seconds"] = max(
                        self.counters["max_format_seconds"], formatted - started)
                    report = {**self.counters, "queue_capacity": self.capacity,
                              "delivery_lag_seconds": started - queued}
                event["reporting"] = report
                if frame["type"] == "final":
                    event["acceptance"] = assess(self.config, event["groups"], event["run_state"],
                        event["deadline_overrun_seconds"], health=health, reporting=report)
                sink_started = time.monotonic()
                self.emit(event)
                finished = time.monotonic()
                with self.lock:
                    self.counters["max_sink_seconds"] = max(self.counters["max_sink_seconds"], finished - sink_started)
                    if frame["type"] == "periodic":
                        self.counters["periodic_delivered"] += 1
                if frame["type"] == "final":
                    self._signal(self.final, event)
                    return
                previous = frame
        except BaseException as exc:
            self._signal(self.failure, exc if isinstance(exc, Exception)
                         else ReportDeliveryError("report callback aborted"))

    async def finish(self, frame):
        if self.failure.done():
            raise self.failure.result()
        self.queue.put_nowait((frame, time.monotonic()))
        done, _ = await asyncio.wait((self.final, self.failure),
                                    timeout=self.config.test.report_flush_timeout,
                                    return_when=asyncio.FIRST_COMPLETED)
        if self.failure in done:
            raise self.failure.result()
        if self.final in done:
            return self.final.result()
        raise ReportDeliveryError("report flush timed out; final delivery not confirmed")

    def close(self):
        self.stop.set()
