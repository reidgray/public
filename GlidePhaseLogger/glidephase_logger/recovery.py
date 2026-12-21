"""Bounded journal of already-sanitized diagnostics; never serialize exceptions."""
from collections import deque
import os
import sys
import tempfile
import uuid
from .storage import SecureDirectory, write_all
from .delivery import write_text_all

EMERGENCY_MESSAGE = b"CRITICAL GP-5002: Diagnostic output unavailable.\n"


def last_resort():
    """Independent fixed diagnostic, no logger, formatter, paths, or exception data."""
    try:
        view = memoryview(EMERGENCY_MESSAGE)
        while view:
            count = os.write(2, view)
            if not 0 < count <= len(view):
                return False
            view = view[count:]
        return True
    except BaseException:
        return False


def screen(line):
    try:
        write_text_all(sys.stderr, line + "\n")
        return True
    except Exception:
        return False


class RecoveryJournal:
    """One atomically replaced, bounded journal per session, with private fallback."""
    def __init__(self, directory, prefix, max_records=128, max_bytes=1024*1024):
        self.directory = directory
        self.name = prefix + "_recovery.log"
        self.max_records = max_records
        self.max_bytes = max_bytes
        self.records = deque()
        self.fallback = None
        self.path = None
        self.evicted = 0

    def store(self, pending):
        records = list(self.records) + list(pending)
        size = sum(len(line.encode("utf-8")) + 1 for _, line in records)
        evicted = 0
        dropped_pending = dropped_critical = 0
        pending_ids = {id(record) for record in pending}
        while len(records) > self.max_records or size > self.max_bytes:
            # Remove lower severity first; ties evict the oldest entry.
            index = min(range(len(records)), key=lambda i: records[i][0])
            record = records.pop(index)
            level, line = record
            if id(record) in pending_ids:
                dropped_pending += 1
                dropped_critical += int(level >= 50)
            size -= len(line.encode("utf-8")) + 1
            evicted += 1
        data = ("\n".join(line for _, line in records) + "\n").encode("utf-8")
        # If any new pending record was evicted, do not acknowledge it as persisted.
        # Caller receives the count and conservatively treats an affected critical batch as lost.
        for use_fallback in (False, True):
            target = self.directory
            tmp = ".recovery-" + uuid.uuid4().hex + ".tmp"
            try:
                if use_fallback:
                    if self.fallback is None:
                        # Canonicalize the OS temp root, then create a uniquely owned private dir.
                        root = os.path.realpath(tempfile.gettempdir())
                        self.fallback = SecureDirectory(tempfile.mkdtemp(prefix="glidephase-recovery-", dir=root))
                    target = self.fallback
                if target is None:
                    continue
                with target.create(tmp) as stream:
                    write_all(stream, data)
                    os.fsync(stream.fileno())
                target.replace(tmp, self.name)
                target.sync()
                self.records = deque(records)
                self.evicted += evicted
                self.path = target.path / self.name
                return self.path, evicted, dropped_pending, dropped_critical
            except Exception:
                if target is not None:
                    try:
                        target.unlink(tmp)
                    except Exception:
                        pass
        return None, 0, 0, 0

    def close(self):
        if self.fallback is not None:
            self.fallback.close()
