"""Best-effort emergency persistence of already sanitized records."""
import os
import sys
import tempfile
from pathlib import Path


def emergency_write(records, directory=None):
    """Persist records only, never raw exceptions. Return path or None."""
    records = tuple(records)
    if not records:
        return None
    for record in records:
        try:
            sys.stderr.write(record + "\n")
            sys.stderr.flush()
        except Exception:
            pass
    for folder in (directory, None):
        try:
            fd, name = tempfile.mkstemp(prefix="glidephase-recovery-", suffix=".log", dir=folder)
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write("\n".join(records) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            return Path(name)
        except (OSError, ValueError):
            continue
    return None
