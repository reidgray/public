# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Optional, independent bounded dispatch to GlidePhaseLogger 0.3.1.

No logger import or disk operation when disabled. The report thread submits only
trusted scalar observations. A separate worker owns all logger I/O and lifecycle.
"""
import asyncio
from dataclasses import dataclass
import math
import queue
import threading
import time


LOGGER_VERSION = "0.3.1"
_SEVERITY = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
_PROFILE_LEVEL = {"DEVELOPMENT": "DEBUG", "STANDARD": "INFO",
                  "PRODUCTION": "CRITICAL", "FATAL_ONLY": "CRITICAL"}
_HEALTH_FIELDS = ("delivery_failures", "dropped_records", "recovered_records",
                  "retention_evicted", "pending_records", "critical_persistence_failed",
                  "shutdown_dropped_records", "shutdown_failed", "schema_suppressed_records")


class DiagnosticError(OSError):
    """An explicitly requested diagnostics session could not initialize or finish."""


@dataclass(frozen=True, slots=True)
class LoggingOptions:
    profile: str = "STANDARD"
    level: str | None = None
    detail: str | None = None
    destination: str | None = None
    log_dir: str = "logs"
    max_lines: int = 10000
    max_files: int = 10
    max_bytes: int = 10 * 1024 * 1024
    durability: str | None = None
    queue_capacity: int = 16
    start_timeout: float = 5.0
    flush_timeout: float = 5.0

    def __post_init__(self):
        if self.profile not in ("DEVELOPMENT", "STANDARD", "PRODUCTION", "FATAL_ONLY"):
            raise ValueError("Unknown diagnostics profile")
        if self.level not in (None, "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            raise ValueError("Invalid diagnostics severity")
        if self.detail not in (None, "MINIMAL", "STANDARD", "VERBOSE"):
            raise ValueError("Invalid diagnostics detail")
        if self.destination not in (None, "STDERR", "FILE", "BOTH"):
            raise ValueError("Diagnostics must not write to stdout")
        if self.durability not in (None, "FLUSH", "SYNC"):
            raise ValueError("Invalid diagnostics durability")
        if not isinstance(self.log_dir, str) or not self.log_dir:
            raise ValueError("Invalid diagnostics directory")
        for value, low, high in (
            (self.queue_capacity, 1, 128), (self.max_lines, 1, 1_000_000),
            (self.max_files, 1, 100), (self.max_bytes, 4096, 1024**3),
        ):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("Invalid diagnostics queue or rotation limit")
        for value in (self.start_timeout, self.flush_timeout):
            if type(value) not in (float, int) or not math.isfinite(value) or not .05 <= value <= 300:
                raise ValueError("Diagnostics timeout must be between 0.05 and 300 seconds")
        if self.profile == "FATAL_ONLY" and (
            self.level not in (None, "CRITICAL") or self.detail not in (None, "MINIMAL")
            or self.destination not in (None, "STDERR")
        ):
            raise ValueError("FATAL_ONLY requires CRITICAL, MINIMAL, STDERR")
        if self.profile == "PRODUCTION" and self.destination == "STDERR":
            raise ValueError("PRODUCTION requires a file destination")


def event_catalog(Event, Metric):
    """Catalog definitions are compile-time constants; no scenario text enters it."""
    def counts(*names):
        return tuple(Metric(name, "int", 0, 10**18) for name in names)

    periodic = counts("sequence", "payload_bytes", "requests_completed", "requests_failed",
                      "deadline_misses", "report_drops")
    terminal = counts("payload_bytes", "requests_completed", "requests_failed",
                      "sessions_completed", "deadline_misses", "report_drops", "diagnostic_drops")
    return {
        "ST-100": Event("Authorized workload starting.", counts("clients", "groups")),
        "ST-110": Event("Workload interval observed.", periodic),
        "ST-210": Event("Workload interval contains delivery or reporting anomalies.", periodic),
        "ST-190": Event("Workload passed acceptance criteria.", terminal),
        "ST-291": Event("Workload failed acceptance criteria.", terminal),
        "ST-292": Event("Workload acceptance evidence incomplete.", terminal),
        "ST-293": Event("Workload interrupted.", terminal),
        "ST-490": Event("Workload terminated with an internal error.", terminal),
        "ST-491": Event("Execution or report delivery failed before final acknowledgement.", terminal),
    }


_FINAL_CODES = {
    "pass": ("INFO", "ST-190"),
    "fail": ("ERROR", "ST-291"),
    "incomplete": ("WARNING", "ST-292"),
    "interrupted": ("WARNING", "ST-293"),
    "error": ("CRITICAL", "ST-490"),
}


def project_event(event):
    """Project only fixed numeric fields. Never send paths, IDs or exceptions."""
    if event["type"] == "periodic":
        groups = event["interval"]["groups"].values()
        fields = {"sequence": event["sequence"],
                  "payload_bytes": event["interval"]["total_payload_bytes"],
                  "requests_completed": sum(g["requests_completed"] for g in groups),
                  "requests_failed": sum(g["requests_failed"] for g in groups),
                  "deadline_misses": sum(g["range_deadline_misses"] for g in groups),
                  "report_drops": event["reporting"]["periodic_dropped"]}
        warning = fields["requests_failed"] or fields["deadline_misses"] or fields["report_drops"]
        return ("WARNING", "ST-210", fields) if warning else ("DEBUG", "ST-110", fields)
    groups = event["groups"].values()
    fields = {"payload_bytes": event["total_payload_bytes"],
              "requests_completed": sum(g["requests_completed"] for g in groups),
              "requests_failed": sum(g["requests_failed"] for g in groups),
              "sessions_completed": sum(g["sessions_completed"] for g in groups),
              "deadline_misses": sum(g["range_deadline_misses"] for g in groups),
              "report_drops": event["reporting"]["periodic_dropped"]}
    level, code = _FINAL_CODES[event["acceptance"]["verdict"]]
    return level, code, fields


class DiagnosticSession:
    """One run, one logger worker. status() is detached and performs no I/O."""

    def __init__(self, options=LoggingOptions()):
        if not isinstance(options, LoggingOptions):
            raise ValueError("Expected LoggingOptions")
        self.options = options
        self._threshold = _SEVERITY[options.level or _PROFILE_LEVEL[options.profile]]
        self._queue = queue.Queue(options.queue_capacity + 1)  # one reserved terminal slot
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._done = threading.Event()
        self._abort = threading.Event()
        self._accepting = False
        self._thread = None
        self._final = None
        self._health = None
        self._counters = {
            "periodic_enqueued": 0, "periodic_filtered": 0, "periodic_dropped": 0,
            "periodic_discarded_for_critical": 0, "periodic_processed": 0,
            "periodic_unavailable": 0, "queue_high_water": 0,
            "max_delivery_seconds": 0.0, "max_queue_wait_seconds": 0.0,
            "projection_failed": 0,
            "delivered": 0, "suppressed": 0, "delivery_failed": 0,
            "recovered": 0, "partial": 0, "schema_suppressed": 0,
            "startup_failed": False, "worker_failed": False,
            "timed_out": False, "closed": False, "shutdown_failed": False,
            "terminal_delivered": False, "terminal_suppressed": False,
            "terminal_failed": False,
        }

    def status(self):
        with self._lock:
            unconfirmed = (self._counters["periodic_enqueued"]
                           - self._counters["periodic_processed"]
                           - self._counters["periodic_discarded_for_critical"])
            return {**self._counters, "profile": self.options.profile,
                    "periodic_unconfirmed": unconfirmed,
                    "queue_capacity": self.options.queue_capacity,
                    "logger_health": dict(self._health) if self._health is not None else None}

    def _set(self, **values):
        with self._lock:
            self._counters.update(values)

    def _make_logger(self):
        try:
            from glidephase_logger import __version__, GlidePhaseLogger, Event, Metric
        except ImportError:
            raise DiagnosticError("Install GlidePhaseLogger 0.3.1 to enable diagnostics") from None
        if __version__ != LOGGER_VERSION:
            raise DiagnosticError("Diagnostics require GlidePhaseLogger 0.3.1")
        o = self.options
        return GlidePhaseLogger("GlidePhaseStreamTester", events=event_catalog(Event, Metric),
            profile=o.profile, level=o.level, detail=o.detail, destination=o.destination,
            log_dir=o.log_dir, max_lines=o.max_lines, max_files=o.max_files,
            max_bytes=o.max_bytes, durability=o.durability, console="STDERR")

    @property
    def periodic_enabled(self):
        return self._threshold <= _SEVERITY["WARNING"]

    def filter_periodic(self):
        with self._lock:
            if self._accepting and not self._abort.is_set():
                self._counters["periodic_filtered"] += 1

    def projection_failed(self):
        with self._lock:
            self._counters["projection_failed"] += 1

    def _health_snapshot(self, logger):
        health = logger.get_health()
        return {key: health[key] for key in _HEALTH_FIELDS}

    def _deliver(self, logger, observation, terminal=False):
        level, code, fields = observation
        started = time.monotonic()
        result = logger.log_result(level, code, **fields)
        elapsed = time.monotonic() - started
        suppressed = result.disposition == "SUPPRESSED" and not result.schema_suppressed
        delivered = result.accepted and not result.schema_suppressed and not suppressed
        health = self._health_snapshot(logger)
        with self._lock:
            self._health = health
            self._counters["max_delivery_seconds"] = max(self._counters["max_delivery_seconds"], elapsed)
            self._counters["suppressed" if suppressed else "delivered" if delivered else "delivery_failed"] += 1
            self._counters["recovered"] += int(result.disposition == "RECOVERED")
            self._counters["partial"] += int(result.disposition == "PARTIAL")
            self._counters["schema_suppressed"] += int(result.schema_suppressed)
            if terminal:
                self._counters.update(terminal_delivered=delivered,
                    terminal_suppressed=suppressed, terminal_failed=not (delivered or suppressed))
        return delivered or suppressed

    def _worker(self, starting):
        logger = None
        try:
            logger = self._make_logger()
            logger.open()
            # A selected storage destination that could not initialize is an
            # explicit configuration failure, not permission to start testing.
            if logger.get_health()["status"] != "OK":
                raise DiagnosticError("Diagnostics initialization failed")
            if self._abort.is_set():
                return
            if not self._deliver(logger, ("INFO", "ST-100", starting)):
                raise DiagnosticError("Diagnostics start record was not delivered")
            if self._abort.is_set():
                return
            with self._lock:
                self._accepting = True
            self._ready.set()
            while not self._abort.is_set():
                try:
                    terminal, observation, queued = self._queue.get(timeout=.05)
                except queue.Empty:
                    continue
                if self._abort.is_set():
                    break
                with self._lock:
                    self._counters["max_queue_wait_seconds"] = max(
                        self._counters["max_queue_wait_seconds"], time.monotonic() - queued)
                self._deliver(logger, observation, terminal)
                if terminal:
                    break
                with self._lock:
                    self._counters["periodic_processed"] += 1
        except BaseException:
            # No arbitrary exception type, message or stack is recorded.
            self._set(**({"worker_failed": True} if self._ready.is_set()
                         else {"startup_failed": True}))
        finally:
            with self._lock:
                self._accepting = False
            try:
                if logger is not None:
                    clean = logger.close()
                    # Explicit health projection, not arbitrary logger metadata.
                    safe = self._health_snapshot(logger)
                    with self._lock:
                        self._health = safe
                        self._counters["closed"] = bool(clean)
                        self._counters["shutdown_failed"] = not clean
            except BaseException:
                self._set(worker_failed=True)
            finally:
                self._ready.set()
                self._done.set()

    async def _wait(self, flag, seconds):
        deadline = time.monotonic() + seconds
        while not flag.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            await asyncio.sleep(min(.005, remaining))
        return True

    def _stop(self, timed_out=False):
        with self._lock:
            self._accepting = False
            if timed_out:
                self._counters["timed_out"] = True
        self._abort.set()

    async def start(self, config):
        if self._thread is not None:
            raise DiagnosticError("DiagnosticSession is single-use")
        # Import/version errors are communicated via fixed failure status.
        self._thread = threading.Thread(target=self._worker,
            args=({"clients": sum(g.clients for g in config.groups), "groups": len(config.groups)},),
            daemon=True, name="glidephase-diagnostics")
        try:
            self._thread.start()
        except Exception:
            self._set(startup_failed=True)
            raise DiagnosticError("Diagnostics worker could not start") from None
        try:
            if not await self._wait(self._ready, self.options.start_timeout):
                self._stop(timed_out=True)
                raise DiagnosticError("Diagnostics initialization timed out; workload not started")
            if self.status()["startup_failed"]:
                raise DiagnosticError("Diagnostics initialization failed; verify GlidePhaseLogger 0.3.1 and settings")
            if self._done.is_set():
                raise DiagnosticError("Diagnostics worker unavailable; workload not started")
        except asyncio.CancelledError:
            self._stop()
            raise

    def observe(self, observation, final):
        """Called only after a report sink has acknowledged the event."""
        with self._lock:
            if not self._accepting or self._abort.is_set():
                if not final:
                    self._counters["periodic_unavailable"] += 1
                return
            if final:
                self._final = observation
                return
            # Match the configured threshold before allocating a queue slot.
            # This deliberately avoids acquiring the synchronous logger lock.
            if _SEVERITY[observation[0]] < self._threshold:
                self._counters["periodic_filtered"] += 1
                return
            if self._queue.qsize() >= self.options.queue_capacity:
                self._counters["periodic_dropped"] += 1
                return
            self._queue.put_nowait((False, observation, time.monotonic()))
            self._counters["periodic_enqueued"] += 1
            self._counters["queue_high_water"] = max(
                self._counters["queue_high_water"], self._queue.qsize())

    async def finish(self, outcome="final"):
        """Reserve terminal delivery and close, without extending workload timing."""
        with self._lock:
            if self._accepting and not self._abort.is_set():
                if outcome == "failed":
                    level, code, fields = "CRITICAL", "ST-491", {}
                elif outcome == "interrupted":
                    level, code, fields = "WARNING", "ST-293", self._final[2] if self._final else {}
                elif self._final is not None:
                    level, code, fields = self._final
                else:
                    level, code, fields = "CRITICAL", "ST-491", {}
                # A fatal outcome takes priority over queued (not in-flight)
                # periodic diagnostics. Keep the primary report stream intact.
                if level == "CRITICAL":
                    while True:
                        try:
                            self._queue.get_nowait()
                        except queue.Empty:
                            break
                        self._counters["periodic_discarded_for_critical"] += 1
                fields = {**fields, "diagnostic_drops": self._counters["periodic_dropped"]
                          + self._counters["periodic_discarded_for_critical"]}
                self._queue.put_nowait((True, (level, code, fields), time.monotonic()))
            self._accepting = False
        try:
            if not await self._wait(self._done, self.options.flush_timeout):
                self._stop(timed_out=True)
                raise DiagnosticError("Diagnostics flush timed out; delivery unconfirmed")
        except asyncio.CancelledError:
            self._stop()
            raise
        status = self.status()
        health = status["logger_health"] or {}
        if (status["worker_failed"] or status["startup_failed"] or status["terminal_failed"]
                or (outcome == "final" and self._final is None)
                or not status["closed"] or health.get("critical_persistence_failed")
                or not (status["terminal_delivered"] or status["terminal_suppressed"])):
            raise DiagnosticError("Diagnostics terminal delivery or shutdown failed")
