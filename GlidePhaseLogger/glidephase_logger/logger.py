"""Application-independent, synchronous logging with an explicit security boundary."""
import logging
import os
import sys
import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from types import MappingProxyType
from .handlers import LineRotatingFileHandler, SafeConsoleHandler
from .profiles import PROFILES
from .recovery import RecoveryJournal, last_resort, screen
from .security import Event, Metric, SafeFormatter, SecureLogFilter, identifier, safe_exception, safe_fields, catalog_schema
from .storage import SecureDirectory
from .delivery import DeliveryResult
from .boundary import ApplicationBoundary

_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50, "OFF": 100}
_DETAILS = ("MINIMAL", "STANDARD", "VERBOSE")
_DESTINATIONS = ("STDOUT", "STDERR", "FILE", "BOTH")
_BUILTINS = {
    "GP-0001": Event("Diagnostic record suppressed for security reasons."),
    "GP-5001": Event("Application terminated unexpectedly."),
    "GP-5002": Event("Log output unavailable."),
    "GP-5003": Event("Worker terminated unexpectedly."),
    "GP-5004": Event("Application returned a nonzero status.", (Metric("status", "int", 1, 255),)),
}
class WorkerFailure(RuntimeError):
    """A worker failure with no original exception payload."""


class GlidePhaseLogger:
    """Only trusted registered events and numeric/boolean metrics are accepted."""
    def __init__(self, name, *, events=None, profile="STANDARD", level=None,
                 detail=None, destination=None, log_dir="logs", max_lines=10000,
                 durability=None, console="STDERR", max_files=10,
                 max_bytes=10*1024*1024, recovery_max_records=128,
                 recovery_max_bytes=1024*1024, require_critical_persistence=None):
        self.name = identifier(name)
        if profile not in PROFILES:
            raise ValueError("Unknown logging profile")
        defaults = PROFILES[profile]
        self._profile = profile
        self._fatal_only = profile == "FATAL_ONLY"
        if self._fatal_only and (
                level not in (None, "CRITICAL") or detail not in (None, "MINIMAL")
                or destination not in (None, "STDERR") or console != "STDERR"
                or require_critical_persistence not in (None, False)):
            raise ValueError("FATAL_ONLY requires CRITICAL, MINIMAL, STDERR and no disk persistence")
        self.level = defaults[0] if level is None else level
        self.detail = defaults[1] if detail is None else detail
        self.destination = defaults[2] if destination is None else destination
        self.log_dir = log_dir
        self.max_lines = max_lines
        self.durability = ("SYNC" if profile == "PRODUCTION" else "FLUSH") if durability is None else durability
        self.console = console
        self.max_files = max_files
        self.max_bytes = max_bytes
        self.recovery_max_records = recovery_max_records
        self.recovery_max_bytes = recovery_max_bytes
        self.require_critical_persistence = (profile == "PRODUCTION") if require_critical_persistence is None else require_critical_persistence
        if (self.level not in _LEVELS or self.detail not in _DETAILS
                or self.destination not in _DESTINATIONS or console not in ("STDOUT", "STDERR")
                or self.durability not in ("FLUSH", "SYNC")
                or type(self.require_critical_persistence) is not bool
                or any(type(n) is not int or n < 1 for n in (max_lines, max_files, recovery_max_records))
                or any(type(n) is not int or n < 4096 for n in (max_bytes, recovery_max_bytes))):
            raise ValueError("Invalid logging configuration")
        if self.require_critical_persistence and self.destination not in ("FILE", "BOTH"):
            raise ValueError("Critical persistence requires a file destination")
        catalog = dict(_BUILTINS)
        for key, event in (events or {}).items():
            identifier(key)
            if key in _BUILTINS or type(event) is not Event:
                raise ValueError("Invalid diagnostic catalog")
            catalog[key] = event
        self._events = MappingProxyType(catalog)
        # Native handlers, levels and records; avoid global logger caches/factories.
        self._logger = logging.Logger(self.name)
        self._logger.propagate = False
        self._lock = threading.RLock()
        self._owner = os.getpid()
        self._opened = False
        self._closed = False
        self._file = None
        self._directory = None
        self._journal = None
        self._pending = deque()
        self._sequence = 0
        self._failures = self._dropped = self._recovered = self._retention_evicted = 0
        self._critical_lost = False
        self._worker_failed = False
        self._degraded = False
        self._shutdown_dropped = 0
        self._shutdown_failed = False
        self._schema_suppressed = 0
        self._last_recovery_path = None

    @property
    def profile(self):
        return self._profile

    @property
    def events(self):
        return self._events

    def diagnostic_schema(self):
        """Export only trusted event definitions, never records or runtime data."""
        return catalog_schema(self._events)

    def _check_owner(self):
        if os.getpid() != self._owner:
            raise RuntimeError("Create a new logger in the child process")

    def _setup_handler(self, handler):
        handler.setFormatter(SafeFormatter())
        handler.addFilter(SecureLogFilter())
        self._logger.addHandler(handler)

    def open(self, timestamp=None):
        self._check_owner()
        with self._lock:
            if self._opened:
                return self
            stamp = timestamp if timestamp is not None else datetime.now(timezone.utc)
            if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
                raise ValueError("Timestamp must be a timezone-aware datetime")
            self._opened = True
            self._closed = False
            if self._fatal_only:
                # Deliberately never construct a storage or recovery object.
                self._setup_handler(SafeConsoleHandler(sys.stderr))
                return self
            if self.level == "OFF":
                return self
            prefix = f"{self.name}_{stamp.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}_{os.getpid()}_{uuid.uuid4().hex[:12]}"
            if self.destination in ("FILE", "BOTH"):
                try:
                    self._directory = SecureDirectory(self.log_dir)
                    self._file = LineRotatingFileHandler(self._directory, prefix, self.max_lines,
                                                        self.durability, self.max_files, self.max_bytes)
                    self._setup_handler(self._file)
                except Exception:
                    if self._file is not None:
                        try:
                            self._logger.removeHandler(self._file)
                            self._file.close()
                        except Exception:
                            pass
                        self._file = None
                    self._failures += 1
                    self._degraded = True
                    self._critical_lost |= self.require_critical_persistence
                    # Configuration failures must not expose paths or native error messages.
                    last_resort()
            self._journal = RecoveryJournal(self._directory, prefix, self.recovery_max_records,
                                            self.recovery_max_bytes)
            if self.destination in ("STDOUT", "STDERR", "BOTH"):
                target = self.console if self.destination == "BOTH" else self.destination
                self._setup_handler(SafeConsoleHandler(sys.stdout if target == "STDOUT" else sys.stderr))
            return self

    def is_enabled(self, level):
        self._check_owner()
        with self._lock:
            threshold = logging.CRITICAL if self._fatal_only else _LEVELS[self.level]
            return level in _LEVELS and level != "OFF" and _LEVELS[level] >= threshold

    def _queue(self, entry):
        self._pending.append(entry)
        if len(self._pending) > self.recovery_max_records:
            index = min(range(len(self._pending)), key=lambda i: self._pending[i][0])
            dropped = self._pending[index]
            del self._pending[index]
            self._dropped += 1
            self._critical_lost |= dropped[0] >= logging.CRITICAL

    def _recover_pending(self):
        if not self._pending or self._journal is None:
            return self._journal.path if self._journal is not None else None
        try:
            path, evicted, dropped, critical = self._journal.store(tuple(self._pending))
            if path is not None:
                self._last_recovery_path = path
                self._recovered += len(self._pending) - dropped
                self._retention_evicted += evicted - dropped
                self._dropped += dropped
                self._critical_lost |= critical > 0
                self._pending.clear()
            return path
        except Exception:
            return None

    def log(self, level, code, *, exc=None, **measurements):
        return self._dispatch(level, code, exc, measurements, detailed=False)

    def log_result(self, level, code, *, exc=None, **measurements):
        """Return sink-level delivery status without changing the boolean log API."""
        return self._dispatch(level, code, exc, measurements, detailed=True)

    def _dispatch(self, level, code, exc, measurements, *, detailed):
        self._check_owner()
        with self._lock:
            if level not in _LEVELS or level == "OFF":
                raise ValueError("Invalid event severity")
            severity = _LEVELS[level]
            # Fast path: no event lookup, sanitization, timestamp, handler or I/O.
            threshold = logging.CRITICAL if self._fatal_only else _LEVELS[self.level]
            if severity < threshold:
                return DeliveryResult("SUPPRESSED") if detailed else False
            if self._closed:
                self._dropped += 1
                self._degraded = True
                self._critical_lost |= severity >= logging.CRITICAL
                return DeliveryResult("CLOSED") if detailed else False
            if not self._opened:
                self.open()
            schema_suppressed = False
            try:
                event = self._events[identifier(code)]
                fields = safe_fields(event, measurements)
                message = f"{code}: {event.message}"
                if not self._fatal_only and self.detail != "MINIMAL" and fields:
                    message += " | " + fields
                if not self._fatal_only and exc is not None and self.detail == "VERBOSE":
                    kind, depth = safe_exception(exc)
                    message += f" | exception={kind} frames={depth}"
            except Exception:
                schema_suppressed = True
                self._schema_suppressed += 1
                message = "GP-0001: Diagnostic record suppressed for security reasons."
            try:
                self._sequence += 1
                record = logging.LogRecord(self.name, severity, "", 0,
                                           f"{message} | seq={self._sequence}", (), None)
                record._glidephase_safe = True
                line = SafeFormatter().format(record)
            except Exception:
                self._failures += 1
                self._degraded = True
                self._dropped += 1
                self._critical_lost |= severity >= logging.CRITICAL
                last_resort()
                return DeliveryResult("FAILED", schema_suppressed=schema_suppressed) if detailed else False
            file_ok = console_ok = False
            for handler in tuple(self._logger.handlers):
                try:
                    delivered = handler.handle(record)
                    if not delivered:
                        raise OSError("Diagnostic handler rejected record")
                    if handler is self._file:
                        file_ok = True
                    else:
                        console_ok = True
                except Exception:
                    self._failures += 1
                    self._degraded = True
            fallback_console = False
            if self._fatal_only:
                # A failed stream is not permission to create log files elsewhere.
                if not console_ok:
                    console_ok = fallback_console = screen(line)
                if not console_ok:
                    self._dropped += 1
                    self._degraded = True
                    self._critical_lost = True
                    last_resort()
                if detailed:
                    return DeliveryResult("RECOVERED" if fallback_console else "DELIVERED" if console_ok else "FAILED",
                                          console_ok, console=console_ok,
                                          schema_suppressed=schema_suppressed, fallback_console=fallback_console)
                return console_ok
            file_requested = self.destination in ("FILE", "BOTH")
            console_requested = self.destination in ("STDOUT", "STDERR", "BOTH")
            primary_ok = file_ok
            recovered = pending = False
            if (file_requested and not file_ok) or (console_requested and not console_ok):
                self._degraded = True
                if not console_ok:
                    console_ok = fallback_console = screen(line)
                # Console-only delivery does not need a recovery file if its
                # sanitized fallback reaches a console. File requests do.
                if not file_ok and (file_requested or not console_ok):
                    entry = (severity, line)
                    self._queue(entry)
                    self._recover_pending()
                    recovered = self._journal is not None and any(r is entry for r in self._journal.records)
                    pending = any(r is entry for r in self._pending)
                    file_ok = file_ok or recovered
                if not file_ok and not console_ok:
                    last_resort()
            if severity >= logging.CRITICAL and (
                    (file_requested or self.require_critical_persistence) and not file_ok
                    or not file_ok and not console_ok):
                self._critical_lost = True
            accepted = file_ok if file_requested or (severity >= logging.CRITICAL and self.require_critical_persistence) else (console_ok or file_ok)
            if not detailed:
                return accepted
            partial = ((file_requested and not file_ok) or
                       (console_requested and not console_ok))
            disposition = ("PARTIAL" if partial and (file_ok or console_ok) else
                           "RECOVERED" if recovered or fallback_console else "DELIVERED" if accepted else "FAILED")
            return DeliveryResult(disposition, accepted, primary_ok, console_ok,
                                  recovered, pending, schema_suppressed, fallback_console)

    def debug(self, code, **fields): return self.log("DEBUG", code, **fields)
    def info(self, code, **fields): return self.log("INFO", code, **fields)
    def warning(self, code, **fields): return self.log("WARNING", code, **fields)
    def error(self, code, **fields): return self.log("ERROR", code, **fields)
    def critical(self, code, **fields): return self.log("CRITICAL", code, **fields)
    def fatal(self, code, **fields): return self.critical(code, **fields)
    def exception(self, code, exc=None, **fields):
        return self.log("ERROR", code, exc=exc if exc is not None else sys.exc_info()[1], **fields)

    def set_level(self, level):
        self._check_owner()
        with self._lock:
            if level not in _LEVELS:
                raise ValueError("Unknown severity")
            if self._fatal_only and level != "CRITICAL":
                raise ValueError("FATAL_ONLY severity is fixed")
            was_off = self.level == "OFF"
            self.level = level
            if was_off and level != "OFF" and self._opened and self._journal is None:
                self.close()
                self.open()

    def set_detail(self, detail):
        self._check_owner()
        with self._lock:
            if detail not in _DETAILS:
                raise ValueError("Unknown detail level")
            if self._fatal_only and detail != "MINIMAL":
                raise ValueError("FATAL_ONLY detail is fixed")
            self.detail = detail

    def set_destination(self, destination):
        self._check_owner()
        with self._lock:
            if destination not in _DESTINATIONS:
                raise ValueError("Unknown destination")
            if self._fatal_only and destination != "STDERR":
                raise ValueError("FATAL_ONLY destination is fixed")
            if self.require_critical_persistence and destination not in ("FILE", "BOTH"):
                raise ValueError("Critical persistence requires a file destination")
            if destination == self.destination:
                return
            if self._opened:
                self.close()
                self.destination = destination
                self.open()
            else:
                # Preserve NEW vs explicitly CLOSED; a new logger still lazily opens.
                self.destination = destination

    def rotate(self):
        self._check_owner()
        with self._lock:
            if self._file is not None:
                try:
                    self._file.rotate()
                    return True
                except Exception:
                    self._failures += 1
                    self._degraded = True
                    last_resort()
            return False

    def flush(self):
        self._check_owner()
        with self._lock:
            for handler in self._logger.handlers:
                try:
                    handler.flush()
                except Exception:
                    self._failures += 1
                    self._degraded = True
                    last_resort()
            return not self._degraded

    def recover(self):
        self._check_owner()
        with self._lock:
            return self._recover_pending() or self._last_recovery_path

    def get_health(self):
        self._check_owner()
        with self._lock:
            return {"status": "DEGRADED" if self._degraded else "OK",
                    "profile": self._profile,
                    "disk_logging_allowed": not self._fatal_only and self.level != "OFF",
                    "active_handlers": len(self._logger.handlers),
                    "lifecycle": "OPEN" if self._opened else ("CLOSED" if self._closed else "NEW"),
                    "persistence_available": self._file is not None and self._file.stream is not None,
                    "pending_records": len(self._pending),
                    "dropped_records": self._dropped,
                    "recovered_records": self._recovered,
                    "retention_evicted": self._retention_evicted,
                    "delivery_failures": self._failures,
                    "critical_persistence_failed": self._critical_lost,
                    "worker_failed": self._worker_failed,
                    "shutdown_dropped_records": self._shutdown_dropped,
                    "shutdown_failed": self._shutdown_failed,
                    "recovery_available": self._last_recovery_path is not None,
                    "schema_suppressed_records": self._schema_suppressed}

    def close(self):
        self._check_owner()
        with self._lock:
            before_dropped = self._dropped
            self._recover_pending()
            recovery_dropped = self._dropped - before_dropped
            clean = not self._pending and recovery_dropped == 0
            if recovery_dropped:
                self._shutdown_dropped += recovery_dropped
                self._shutdown_failed = self._degraded = True
                last_resort()
            if self._pending:
                # Final disposition: never silently carry old-session records
                # into a later session. No persistence location accepted them.
                count = len(self._pending)
                self._shutdown_dropped += count
                self._dropped += count
                self._critical_lost |= any(level >= logging.CRITICAL for level, _ in self._pending)
                self._pending.clear()
                self._shutdown_failed = self._degraded = True
                last_resort()
            for handler in list(self._logger.handlers):
                self._logger.removeHandler(handler)
                try:
                    handler.close()
                except Exception:
                    self._failures += 1
                    self._degraded = True
                    self._shutdown_failed = True
                    clean = False
                    last_resort()
            for resource in (self._journal, self._directory):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception:
                        self._failures += 1
                        self._degraded = True
                        self._shutdown_failed = True
                        clean = False
                        last_resort()
            self._file = self._journal = self._directory = None
            self._opened = False
            self._closed = True
            return clean

    def _safe_fatal(self, code, exc=None):
        try:
            self.critical(code, exc=exc)
        except BaseException:
            last_resort()
            self._critical_lost = True

    def _note_worker(self, exc):
        self._check_owner()
        with self._lock:
            self._worker_failed = True
            self._safe_fatal("GP-5003", exc)

    def worker(self, function, *args, **kwargs):
        """Run a worker/future; propagate only a fixed exception, not its payload."""
        self._check_owner()
        try:
            return function(*args, **kwargs)
        except BaseException as exc:
            self._note_worker(exc)
        raise WorkerFailure("Worker terminated unexpectedly") from None

    def run(self, function, *args, **kwargs):
        """Compatibility wrapper for the protected outer application boundary."""
        return ApplicationBoundary(self).run(function, *args, **kwargs)

    def __enter__(self):
        return self.open()

    def __exit__(self, exc_type, exc, traceback):
        if exc is not None:
            self._safe_fatal("GP-5001", exc)
        self.close()
        return False
