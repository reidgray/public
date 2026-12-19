"""Only registered, trusted event definitions may produce diagnostic records."""
from dataclasses import dataclass
import logging
import math
import re

_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
_SAFE_EXCEPTIONS = {
    ValueError, TypeError, OSError, RuntimeError, TimeoutError,
    ConnectionError, FileNotFoundError, PermissionError, UnicodeDecodeError,
    MemoryError, ZeroDivisionError, KeyError, IndexError, KeyboardInterrupt,
}


def identifier(value):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid diagnostic identifier")
    return value


@dataclass(frozen=True)
class Event:
    """Trusted source-code constant; never construct from user or document data."""
    message: str
    fields: tuple[str, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.message, str) or not self.message
                or len(self.message) > 256 or not self.message.isprintable()):
            raise ValueError("Invalid diagnostic event definition")
        if not isinstance(self.fields, tuple):
            raise ValueError("Diagnostic fields must be a tuple")
        for field in self.fields:
            identifier(field)


def safe_exception(exc):
    """Never serialize exception messages, filenames, frames or local variables."""
    kind = type(exc)
    name = kind.__name__ if kind in _SAFE_EXCEPTIONS else "Exception"
    depth = 0
    tb = exc.__traceback__
    while tb is not None:
        depth += 1
        tb = tb.tb_next
    return name, depth


def safe_fields(event, values):
    """Only explicitly registered finite numeric/boolean measurements are accepted."""
    if set(values) - set(event.fields):
        raise ValueError("Unregistered diagnostic field")
    result = []
    for key in event.fields:
        if key not in values:
            continue
        value = values[key]
        if type(value) not in (bool, int, float):
            raise ValueError("Unsafe diagnostic value")
        if type(value) is float and not math.isfinite(value):
            raise ValueError("Invalid diagnostic measurement")
        if type(value) is int and abs(value) > 10**18:
            raise ValueError("Invalid diagnostic measurement")
        result.append(f"{key}={value}")
    return " ".join(result)


class SecureLogFilter(logging.Filter):
    """Defense in depth: reject records not explicitly constructed by this package."""
    def filter(self, record):
        return (getattr(record, "_glidephase_safe", False) is True
                and not record.args and record.exc_info is None
                and record.stack_info is None and isinstance(record.msg, str)
                and record.msg.isprintable())
