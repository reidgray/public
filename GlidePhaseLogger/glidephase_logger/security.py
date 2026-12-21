"""Trusted event definitions and a formatter with an explicit output schema."""
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import math
import re

_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
_SAFE_EXCEPTIONS = {
    ValueError, TypeError, OSError, RuntimeError, TimeoutError,
    ConnectionError, FileNotFoundError, PermissionError, UnicodeDecodeError,
    MemoryError, ZeroDivisionError, KeyError, IndexError, KeyboardInterrupt,
    SystemExit,
}


def identifier(value):
    if type(value) is not str or not _IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid diagnostic identifier")
    return value


def _number(value):
    return (type(value) is int and abs(value) <= 10**18
            or type(value) is float and math.isfinite(value) and abs(value) <= 10**18)


@dataclass(frozen=True)
class Metric:
    """Trusted metric definition; kind is bool, int, float, or number."""
    name: str
    kind: str = "number"
    minimum: int | float = -10**18
    maximum: int | float = 10**18

    def __post_init__(self):
        identifier(self.name)
        if (self.kind not in ("bool", "int", "float", "number")
                or not _number(self.minimum) or not _number(self.maximum)
                or self.minimum > self.maximum):
            raise ValueError("Invalid diagnostic metric")

    def validate(self, value):
        if self.kind == "bool":
            valid = type(value) is bool
        elif self.kind == "int":
            valid = type(value) is int
        elif self.kind == "float":
            valid = type(value) is float
        else:
            valid = _number(value) or type(value) is bool
        if not valid or not self.minimum <= value <= self.maximum:
            raise ValueError("Unsafe diagnostic measurement")


@dataclass(frozen=True)
class Event:
    """Trusted source-code constant; never construct from untrusted data."""
    message: str
    fields: tuple[str | Metric, ...] = ()

    def __post_init__(self):
        if (type(self.message) is not str or not self.message
                or len(self.message) > 256 or not self.message.isprintable()):
            raise ValueError("Invalid diagnostic event definition")
        if type(self.fields) is not tuple or len(self.fields) > 16:
            raise ValueError("Invalid diagnostic field list")
        names = []
        for field in self.fields:
            names.append(field.name if type(field) is Metric else identifier(field))
        if len(set(names)) != len(names):
            raise ValueError("Duplicate diagnostic field")


def safe_exception(exc):
    kind = type(exc)
    name = kind.__name__ if kind in _SAFE_EXCEPTIONS else "Exception"
    depth = 0
    # Do not invoke an arbitrary exception object's __getattribute__.
    if isinstance(exc, BaseException):
        tb = BaseException.__traceback__.__get__(exc)
        while tb is not None and depth < 10000:
            depth += 1
            tb = tb.tb_next
    return name, depth


def safe_fields(event, values):
    schema = tuple(f if type(f) is Metric else Metric(f) for f in event.fields)
    if set(values) - {f.name for f in schema}:
        raise ValueError("Unregistered diagnostic field")
    result = []
    for field in schema:
        if field.name in values:
            value = values[field.name]
            field.validate(value)
            result.append(f"{field.name}={value}")
    return " ".join(result)


def catalog_schema(events):
    """Return a detached JSON-compatible projection of trusted definitions."""
    schema = {}
    for code, event in events.items():
        fields = (field if type(field) is Metric else Metric(field) for field in event.fields)
        schema[code] = {
            "message": event.message,
            "fields": [{"name": f.name, "kind": f.kind, "min": f.minimum, "max": f.maximum}
                       for f in fields],
        }
    return {"events": schema,
            "exception_classes": sorted({"Exception"} | {kind.__name__ for kind in _SAFE_EXCEPTIONS})}


class SecureLogFilter(logging.Filter):
    def filter(self, record):
        return (type(record) is logging.LogRecord
                and getattr(record, "_glidephase_safe", False) is True
                and not record.args and record.exc_info is None
                and record.exc_text is None and record.stack_info is None
                and type(record.msg) is str and record.msg.isprintable())


class SafeFormatter(logging.Formatter):
    """Never append exc_text, traceback, stack data or arbitrary extra fields."""
    def format(self, record):
        if not SecureLogFilter().filter(record):
            return "CRITICAL GP-0001: Diagnostic record suppressed for security reasons."
        name = identifier(record.name)
        level = {10:"DEBUG",20:"INFO",30:"WARNING",40:"ERROR",50:"CRITICAL"}[record.levelno]
        stamp = datetime.fromtimestamp(record.created, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return f"{stamp} {level} [{name}] {record.msg}"
