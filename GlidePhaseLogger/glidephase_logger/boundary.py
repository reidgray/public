"""Explicit, process-wide protected execution boundary; no application data."""
import os
import sys
import threading
from .recovery import last_resort

_RUN_HOOK_LOCK = threading.Lock()


def _reset_run_lock():
    global _RUN_HOOK_LOCK
    _RUN_HOOK_LOCK = threading.Lock()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_reset_run_lock)


class ApplicationBoundary:
    """Own one run and restore process hooks; the caller must join its workers."""
    def __init__(self, logger, *, timestamp=None):
        self.logger = logger
        self.timestamp = timestamp

    @staticmethod
    def _exit_code(value):
        if value is None:
            return 0
        if type(value) is int and 0 <= value <= 255:
            return value
        return None

    def run(self, function, *args, **kwargs):
        """Outer CLI boundary; worker/unraisable hooks are scoped to this call."""
        logger = self.logger
        if os.getpid() != logger._owner or not _RUN_HOOK_LOCK.acquire(blocking=False):
            last_resort()
            return 2
        previous_thread = threading.excepthook
        previous_unraisable = sys.unraisablehook
        def thread_hook(args):
            # Do not print original thread exception or traceback.
            try:
                if args.exc_type is SystemExit and self._exit_code(BaseException.__getattribute__(args.exc_value, "code")) == 0:
                    return
                logger._note_worker(args.exc_value)
            except BaseException:
                last_resort()
                logger._worker_failed = True
        def unraisable_hook(args):
            try:
                logger._note_worker(args.exc_value)
            except BaseException:
                last_resort()
                logger._worker_failed = True
        status = 2
        try:
            logger._worker_failed = False
            threading.excepthook = thread_hook
            sys.unraisablehook = unraisable_hook
            logger.open(self.timestamp)
            try:
                result = function(*args, **kwargs)
            except SystemExit as exc:
                result = BaseException.__getattribute__(exc, "code")
            status = self._exit_code(result)
            if status is None:
                logger._safe_fatal("GP-5001")
                status = 2
            elif status != 0:
                try:
                    logger.critical("GP-5004", status=status)
                except BaseException:
                    last_resort()
                    logger._critical_lost = True
        except BaseException as exc:
            logger._safe_fatal("GP-5001", exc)
            status = 2
        finally:
            try:
                logger.close()
            except BaseException:
                last_resort()
                status = 2
            finally:
                if threading.excepthook is thread_hook:
                    threading.excepthook = previous_thread
                if sys.unraisablehook is unraisable_hook:
                    sys.unraisablehook = previous_unraisable
                _RUN_HOOK_LOCK.release()
        if status == 0 and (logger._worker_failed or
                           ((logger.require_critical_persistence or logger._fatal_only) and logger._critical_lost)):
            status = 2
        return status

