"""Application-independent logger with explicit lifecycle and safe event catalog."""
import logging
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from .handlers import LineRotatingFileHandler, SafeConsoleHandler
from .profiles import PROFILES
from .recovery import emergency_write
from .security import Event, SecureLogFilter, identifier, safe_exception, safe_fields

_LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50, "OFF": 100}
_DETAILS = ("MINIMAL", "STANDARD", "VERBOSE")
_DESTINATIONS = ("STDOUT", "STDERR", "FILE", "BOTH")
_BUILTINS = {
    "GP-0001": Event("Diagnostic record suppressed for security reasons."),
    "GP-5001": Event("Application terminated unexpectedly."),
    "GP-5002": Event("Log output unavailable."),
}


class GlidePhaseLogger:
    """Use an explicit trusted Event catalog; free-form messages are suppressed."""
    def __init__(self, name, *, events=None, profile="STANDARD", level=None,
                 detail=None, destination=None, log_dir="logs", max_lines=10000,
                 durability="FLUSH", console="STDERR"):
        self.name = identifier(name)
        if profile not in PROFILES:
            raise ValueError("Unknown logging profile")
        defaults = PROFILES[profile]
        self.level = level or defaults[0]
        self.detail = detail or defaults[1]
        self.destination = destination or defaults[2]
        self.log_dir = log_dir
        self.max_lines = max_lines
        self.durability = durability
        self.console = console
        if (self.level not in _LEVELS or self.detail not in _DETAILS
                or self.destination not in _DESTINATIONS or console not in ("STDOUT", "STDERR")
                or type(max_lines) is not int or max_lines < 1 or durability not in ("FLUSH", "SYNC")):
            raise ValueError("Invalid logging configuration")
        self.events = dict(_BUILTINS)
        for key, event in (events or {}).items():
            identifier(key)
            if key in _BUILTINS or not isinstance(event, Event):
                raise ValueError("Invalid diagnostic catalog")
            self.events[key] = event
        self._logger = logging.Logger(self.name, _LEVELS[self.level])
        self._logger.propagate = False
        self._opened = False
        self._file = None

    def open(self, timestamp=None):
        if self._opened:
            return self
        stamp = timestamp if timestamp is not None else datetime.now(timezone.utc)
        if not isinstance(stamp, datetime) or stamp.utcoffset() is None:
            raise ValueError("Timestamp must be a timezone-aware datetime")
        prefix = f"{self.name}_{stamp.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}_{os.getpid()}_{uuid.uuid4().hex[:12]}"
        fmt = logging.Formatter("%(asctime)sZ %(levelname)s [%(name)s] %(message)s",
                                datefmt="%Y-%m-%dT%H:%M:%S")
        fmt.converter = time.gmtime
        if self.level != "OFF":
            if self.destination in ("FILE", "BOTH"):
                try:
                    self._file = LineRotatingFileHandler(self.log_dir, prefix, self.max_lines, self.durability)
                    self._logger.addHandler(self._file)
                except Exception:
                    emergency_write(("CRITICAL GP-5002: Log output unavailable.",))
            if self.destination in ("STDOUT", "STDERR", "BOTH"):
                target = self.console if self.destination == "BOTH" else self.destination
                self._logger.addHandler(SafeConsoleHandler(sys.stdout if target == "STDOUT" else sys.stderr))
            if not self._logger.handlers:
                self._logger.addHandler(SafeConsoleHandler(sys.stderr))
            for handler in self._logger.handlers:
                handler.setFormatter(fmt)
                handler.addFilter(SecureLogFilter())
        self._opened = True
        return self

    def log(self, level, code, *, exc=None, **measurements):
        if level not in _LEVELS or level == "OFF":
            raise ValueError("Invalid event severity")
        if not self._logger.isEnabledFor(_LEVELS[level]):
            return
        if not self._opened:
            self.open()
        try:
            event = self.events[code]
            fields = safe_fields(event, measurements)
            message = f"{code}: {event.message}"
            if self.detail != "MINIMAL" and fields:
                message += " | " + fields
            if exc is not None and self.detail == "VERBOSE":
                kind, depth = safe_exception(exc)
                message += f" | exception={kind} frames={depth}"
        except Exception:
            message = "GP-0001: Diagnostic record suppressed for security reasons."
        self._logger.log(_LEVELS[level], message, extra={"_glidephase_safe": True})

    def debug(self, code, **fields): self.log("DEBUG", code, **fields)
    def info(self, code, **fields): self.log("INFO", code, **fields)
    def warning(self, code, **fields): self.log("WARNING", code, **fields)
    def error(self, code, **fields): self.log("ERROR", code, **fields)
    def critical(self, code, **fields): self.log("CRITICAL", code, **fields)
    def exception(self, code, exc=None, **fields):
        self.log("ERROR", code, exc=exc if exc is not None else sys.exc_info()[1], **fields)

    def set_level(self, level):
        if level not in _LEVELS:
            raise ValueError("Unknown severity")
        was_off = self.level == "OFF"
        self.level = level
        self._logger.setLevel(_LEVELS[level])
        if was_off and self._opened and level != "OFF":
            self.close()
            self.open()

    def set_detail(self, detail):
        if detail not in _DETAILS:
            raise ValueError("Unknown detail level")
        self.detail = detail

    def set_destination(self, destination):
        if destination not in _DESTINATIONS:
            raise ValueError("Unknown destination")
        opened = self._opened
        self.close()
        self.destination = destination
        if opened:
            self.open()

    def rotate(self):
        if self._file is not None:
            self._file.rotate()

    def flush(self):
        for handler in self._logger.handlers:
            handler.flush()

    def recover(self):
        return self._file.recover() if self._file is not None else None

    def close(self):
        for handler in list(self._logger.handlers):
            self._logger.removeHandler(handler)
            handler.close()
        self._file = None
        self._opened = False

    def run(self, function, *args, **kwargs):
        """CLI boundary: suppress unsafe exception output and return a nonzero status."""
        try:
            self.open()
            return function(*args, **kwargs)
        except (Exception, KeyboardInterrupt):
            self.critical("GP-5001", exc=sys.exc_info()[1])
            self.recover()
            return 2
        finally:
            self.close()

    def __enter__(self):
        return self.open()

    def __exit__(self, exc_type, exc, traceback):
        if exc is not None:
            self.critical("GP-5001", exc=exc)
            self.recover()
        self.close()
        return False
