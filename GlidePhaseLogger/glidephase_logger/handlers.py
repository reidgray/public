"""Exclusive timestamped files, physical-line rotation and safe failure fallback."""
import logging
import os
from collections import deque
from pathlib import Path
from .recovery import emergency_write


class LineRotatingFileHandler(logging.Handler):
    def __init__(self, directory, prefix, max_lines, durability):
        super().__init__()
        self.directory = Path(directory)
        self.prefix = prefix
        self.max_lines = max_lines
        self.durability = durability
        self.sequence = 0
        self.lines = 0
        self.stream = None
        self.pending = deque(maxlen=128)
        self.recovery_path = None
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.rotate()

    def rotate(self):
        with self.lock:
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            while True:
                self.sequence += 1
                path = self.directory / f"{self.prefix}_{self.sequence:04d}.log"
                try:
                    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    continue
                self.stream = os.fdopen(fd, "w", encoding="utf-8", newline="\n")
                self.lines = 0
                break

    def emit(self, record):
        line = self.format(record)
        self.pending.append(line)
        try:
            count = line.count("\n") + 1
            if self.stream is None or (self.lines and self.lines + count > self.max_lines):
                self.rotate()
            self.stream.write(line + "\n")
            self.stream.flush()
            if self.durability == "SYNC" or record.levelno >= logging.CRITICAL:
                os.fsync(self.stream.fileno())
            self.lines += count
            self.pending.pop()
        except Exception:
            self.recover()

    def recover(self):
        with self.lock:
            if not self.pending:
                return self.recovery_path
            path = emergency_write(self.pending, self.directory)
            if path is not None:
                self.recovery_path = path
                self.pending.clear()
            return path

    def flush(self):
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.flush()
                except Exception:
                    self.recover()

    def close(self):
        with self.lock:
            try:
                self.recover()
                if self.stream is not None:
                    self.stream.close()
            except Exception:
                self.recover()
            finally:
                self.stream = None
                super().close()


class SafeConsoleHandler(logging.StreamHandler):
    def handleError(self, record):
        # Never call logging's default handler: it can print raw diagnostics.
        emergency_write((self.format(record),))
