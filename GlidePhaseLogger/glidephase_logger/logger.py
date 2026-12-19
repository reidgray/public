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
from .security import Event, SafeFormatter, SecureLogFilter, identifier, safe_exception, safe_fields
from .storage import SecureDirectory

_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50, "OFF": 100}
_DETAILS = ("MINIMAL", "STANDARD", "VERBOSE")
_DESTINATIONS = ("STDOUT", "STDERR", "FILE", "BOTH")
_BUILTINS = {
    "GP-0001": Event("Diagnostic record suppressed for security reasons."),
    "GP-5001": Event("Application terminated unexpectedly."),
    "GP-5002": Event("Log output unavailable."),
    "GP-5003": Event("Worker terminated unexpectedly."),
    "GP-5004": Event("Application returned a nonzero status.", ("status",)),
}
_RUN_HOOK_LOCK = threading.Lock()


def _reset_run_lock():
    global _RUN_HOOK_LOCK
    _RUN_HOOK_LOCK = threading.Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_run_lock)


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

    @property
    def profile(self):
        return self._profile

    @property
    def events(self):
        return self._events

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
                self._recovered += len(self._pending) - dropped
                self._retention_evicted += evicted - dropped
                self._dropped += dropped
                self._critical_lost |= critical > 0
                self._pending.clear()
            return path
        except Exception:
            return None

    def log(self, level, code, *, exc=None, **measurements):
        self._check_owner()
        with self._lock:
            if level not in _LEVELS or level == "OFF":
                raise ValueError("Invalid event severity")
            severity = _LEVELS[level]
            # Fast path: no event lookup, sanitization, timestamp, handler or I/O.
            threshold = logging.CRITICAL if self._fatal_only else _LEVELS[self.level]
            if severity < threshold:
                return False
            if self._closed:
                self._dropped += 1
                self._degraded = True
                self._critical_lost |= severity >= logging.CRITICAL
                return False
            if not self._opened:
                self.open()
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
                return False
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
            if self._fatal_only:
                # A failed stream is not permission to create log files elsewhere.
                if not console_ok:
                    console_ok = screen(line)
                if not console_ok:
                    self._dropped += 1
                    self._degraded = True
                    self._critical_lost = True
                    last_resort()
                return console_ok
            file_requested = self.destination in ("FILE", "BOTH")
            console_requested = self.destination in ("STDOUT", "STDERR", "BOTH")
            if (file_requested and not file_ok) or (console_requested and not console_ok):
                self._degraded = True
                if not file_ok:
                    entry = (severity, line)
                    self._queue(entry)
                    # Record can be evicted on queue overflow; require proof that it
                    # remains in the persisted journal before reporting durability.
                    if not console_ok:
                        console_ok = screen(line)
                    self._recover_pending()
                    file_ok = self._journal is not None and any(r is entry for r in self._journal.records)
                if not file_ok and not console_ok:
                    last_resort()
            if severity >= logging.CRITICAL and file_requested and not file_ok:
                self._critical_lost = True
            if severity >= logging.CRITICAL and not file_ok and not console_ok:
                self._critical_lost = True
            return file_ok if file_requested else (console_ok or file_ok)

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
            if destination == self.destination:
                return
            opened = self._opened
            self.close()
            self.destination = destination
            if opened:
                self.open()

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
            return self._recover_pending()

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
                    "worker_failed": self._worker_failed}

    def close(self):
        self._check_owner()
        with self._lock:
            self._recover_pending()
            for handler in list(self._logger.handlers):
                self._logger.removeHandler(handler)
                try:
                    handler.close()
                except Exception:
                    self._failures += 1
                    self._degraded = True
                    last_resort()
            for resource in (self._journal, self._directory):
                if resource is not None:
                    try:
                        resource.close()
                    except Exception:
                        self._failures += 1
                        self._degraded = True
                        last_resort()
            self._file = self._journal = self._directory = None
            self._opened = False
            self._closed = True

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

    @staticmethod
    def _exit_code(value):
        if value is None:
            return 0
        if type(value) is int and 0 <= value <= 255:
            return value
        return None

    def run(self, function, *args, **kwargs):
        """Outer CLI boundary; worker/unraisable hooks are scoped to this call."""
        if os.getpid() != self._owner or not _RUN_HOOK_LOCK.acquire(blocking=False):
            last_resort()
            return 2
        previous_thread = threading.excepthook
        previous_unraisable = sys.unraisablehook
        def thread_hook(args):
            # Do not print original thread exception or traceback.
            try:
                if args.exc_type is SystemExit and self._exit_code(BaseException.__getattribute__(args.exc_value, "code")) == 0:
                    return
                self._note_worker(args.exc_value)
            except BaseException:
                last_resort()
                self._worker_failed = True
        def unraisable_hook(args):
            try:
                self._note_worker(args.exc_value)
            except BaseException:
                last_resort()
                self._worker_failed = True
        status = 2
        try:
            self._worker_failed = False
            threading.excepthook = thread_hook
            sys.unraisablehook = unraisable_hook
            self.open()
            try:
                result = function(*args, **kwargs)
            except SystemExit as exc:
                result = BaseException.__getattribute__(exc, "code")
            status = self._exit_code(result)
            if status is None:
                self._safe_fatal("GP-5001")
                status = 2
            elif status != 0:
                try:
                    self.critical("GP-5004", status=status)
                except BaseException:
                    last_resort()
                    self._critical_lost = True
        except BaseException as exc:
            self._safe_fatal("GP-5001", exc)
            status = 2
        finally:
            try:
                self.close()
            except BaseException:
                last_resort()
                status = 2
            finally:
                if threading.excepthook is thread_hook:
                    threading.excepthook = previous_thread
                if sys.unraisablehook is unraisable_hook:
                    sys.unraisablehook = previous_unraisable
                _RUN_HOOK_LOCK.release()
        if status == 0 and (self._worker_failed or
                           ((self.require_critical_persistence or self._fatal_only) and self._critical_lost)):
            status = 2
        return status

    def __enter__(self):
        return self.open()

    def __exit__(self, exc_type, exc, traceback):
        if exc is not None:
            self._safe_fatal("GP-5001", exc)
        self.close()
        return False
