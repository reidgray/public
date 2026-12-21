"""Python logging handlers with bounded line/byte rotation and exclusive files."""
import logging
import os
from collections import deque
from .storage import write_all
from .delivery import write_text_all


class LineRotatingFileHandler(logging.Handler):
    def __init__(self, directory, prefix, max_lines, durability, max_files, max_bytes):
        super().__init__()
        self.directory = directory
        self.prefix = prefix
        self.max_lines = max_lines
        self.durability = durability
        self.max_files = max_files
        self.max_bytes = max_bytes
        self.sequence = 0
        self.lines = 0
        self.bytes = 0
        self.stream = None
        self.files = deque()
        self.owner = os.getpid()
        # No file until the first enabled record (or an explicit rotate).

    def _check_owner(self):
        if self.owner != os.getpid():
            raise RuntimeError("Create a new logger in the child process")

    def rotate(self):
        self._check_owner()
        with self.lock:
            if self._closed:
                raise RuntimeError("Diagnostic handler closed")
            if self.stream is not None:
                self.stream.close()
                self.stream = None
            # Never grow the retention set if deletion is unavailable.
            while len(self.files) >= self.max_files:
                self.directory.unlink(self.files[0])
                self.files.popleft()
            # Unique session prefix; fail safely rather than looping forever on collisions.
            self.sequence += 1
            name = f"{self.prefix}_{self.sequence:06d}.log"
            self.stream = self.directory.create(name)
            self.files.append(name)
            self.lines = self.bytes = 0
            if self.durability == "SYNC":
                self.directory.sync()

    def emit(self, record):
        self._check_owner()
        if self._closed:
            raise RuntimeError("Diagnostic handler closed")
        line = self.format(record)
        data = (line + "\n").encode("utf-8")
        count = line.count("\n") + 1
        if len(data) > self.max_bytes:
            raise ValueError("Diagnostic record exceeds file size limit")
        try:
            if self.stream is None or (self.lines and (self.lines + count > self.max_lines or self.bytes + len(data) > self.max_bytes)):
                self.rotate()
            write_all(self.stream, data)
            self.stream.flush()
            if self.durability == "SYNC" or record.levelno >= logging.CRITICAL:
                os.fsync(self.stream.fileno())
                self.directory.sync()
            self.lines += count
            self.bytes += len(data)
        except Exception:
            if self.stream is not None:
                try:
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None
            raise

    def flush(self):
        if self.owner == os.getpid() and self.stream is not None:
            with self.lock:
                if self.stream is not None:
                    self.stream.flush()

    def close(self):
        # Unbuffered file descriptors can safely be closed in the fork child without
        # flushing any inherited Python file buffer.
        with self.lock:
            try:
                if self.stream is not None:
                    self.stream.close()
            finally:
                self.stream = None
                super().close()


class SafeConsoleHandler(logging.StreamHandler):
    def emit(self, record):
        # Unlike StreamHandler.emit, check the number of characters accepted.
        # The owning logger, not logging.handleError, handles any exception.
        if self._closed:
            raise OSError("Diagnostic handler closed")
        write_text_all(self.stream, self.format(record) + self.terminator)

    def handleError(self, record):
        # Dispatcher handles delivery failure without invoking logging's traceback.
        raise OSError("Console diagnostic output unavailable") from None

    def flush(self):
        # During explicit emit, flushing is a delivery requirement. At interpreter
        # shutdown a closed redirected stream must not trigger a traceback.
        if self._closed:
            return
        super().flush()
