"""Regression tests for the v0.1.0 audit findings (synthetic data only)."""
import contextlib
import io
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from unittest.mock import patch

from glidephase_logger import Event, GlidePhaseLogger, Metric, WorkerFailure
from glidephase_logger.handlers import LineRotatingFileHandler
from glidephase_logger.recovery import RecoveryJournal

SECRET = "SYNTHETIC_SECRET_89d61"
EVENTS = {"OK": Event("Completed.", ("count",)), "FAIL": Event("Failure.")}
STAMP = datetime(2026, 12, 19, tzinfo=timezone.utc)


def process(snippet):
    prefix = "from glidephase_logger import GlidePhaseLogger, Event\nimport sys, threading, logging\n"
    return subprocess.run([sys.executable, "-c", prefix + snippet],
                          capture_output=True, text=True, timeout=10)


class HardeningTests(unittest.TestCase):
    def test_system_exit_and_return_values(self):
        for statement in (f"raise SystemExit({SECRET!r})", f"return {SECRET!r}"):
            with self.subTest(statement=statement):
                p = process(f"def main(): {statement}\nraise SystemExit(GlidePhaseLogger('Test', profile='PRODUCTION', destination='STDERR', require_critical_persistence=False).run(main))")
                self.assertEqual(p.returncode, 2)
                self.assertNotIn(SECRET, p.stderr)
                self.assertIn("CRITICAL", p.stderr)
        for expr, status in (("None", 0), ("0", 0), ("7", 7), ("256", 2)):
            p = process(f"def main(): raise SystemExit({expr})\nraise SystemExit(GlidePhaseLogger('Test', destination='STDERR').run(main))")
            self.assertEqual(p.returncode, status)

    def test_worker_crash_scoped_hook(self):
        p = process(f"""def worker(): raise RuntimeError({SECRET!r})
def main():
 t=threading.Thread(target=worker); t.start(); t.join(); return 0
raise SystemExit(GlidePhaseLogger('Test',profile='PRODUCTION',destination='STDERR',require_critical_persistence=False).run(main))""")
        self.assertEqual(p.returncode, 2)
        self.assertNotIn(SECRET, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("GP-5003", p.stderr)

    def test_hooks_restored_and_future_sanitized(self):
        native_thread, native_unraisable = threading.excepthook, sys.unraisablehook
        log = GlidePhaseLogger("Test", destination="STDERR")
        def fail(): raise RuntimeError(SECRET)
        def main():
            with ThreadPoolExecutor(1) as pool:
                future = pool.submit(log.worker, fail)
                with self.assertRaises(WorkerFailure) as exc:
                    future.result()
                self.assertNotIn(SECRET, str(exc.exception))
            return 0
        out=io.StringIO()
        with contextlib.redirect_stderr(out):
            self.assertEqual(log.run(main), 2)
        self.assertNotIn(SECRET, out.getvalue())
        self.assertIs(threading.excepthook, native_thread)
        self.assertIs(sys.unraisablehook, native_unraisable)

    def test_record_factory_cannot_leak(self):
        old = logging.getLogRecordFactory()
        def factory(*a, **k):
            r = old(*a, **k); r.exc_text = SECRET; return r
        logging.setLogRecordFactory(factory)
        try:
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()) as out:
                with GlidePhaseLogger("Test",profile="PRODUCTION",log_dir=d) as log:
                    log.critical("GP-5001")
                    with patch.object(log._file.stream,"write",side_effect=OSError(SECRET)):
                        log.critical("GP-5001")
                files = list(Path(d).glob("*.log"))
                self.assertTrue(any("recovery" in f.name for f in files))
                self.assertNotIn(SECRET, out.getvalue()+"".join(f.read_text() for f in files))
        finally:
            logging.setLogRecordFactory(old)

    def test_secondary_failure_no_traceback(self):
        p = process(f"""from unittest.mock import patch
with patch("glidephase_logger.logger.SafeFormatter.format",side_effect=RuntimeError({SECRET!r})):
 log=GlidePhaseLogger('Test',profile='PRODUCTION',destination='STDERR',require_critical_persistence=False)
 def main(): raise RuntimeError({SECRET!r})
 raise SystemExit(log.run(main))""")
        self.assertEqual(p.returncode, 2)
        self.assertNotIn(SECRET, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertIn("GP-5002", p.stderr)

    def test_global_disable_does_not_change_private_level(self):
        original = logging.root.manager.disable
        try:
            logging.disable(logging.CRITICAL)
            output = io.StringIO()
            with contextlib.redirect_stderr(output):
                with GlidePhaseLogger("Test",events=EVENTS,profile="PRODUCTION",destination="STDERR",require_critical_persistence=False) as log:
                    log.info("OK")
                    log.critical("FAIL")
            self.assertIn("CRITICAL", output.getvalue())
            self.assertNotIn("INFO", output.getvalue())
        finally:
            logging.disable(original)

    def test_concurrent_lazy_open_no_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,max_lines=37,max_files=100)
            barrier=threading.Barrier(8)
            def work(worker):
                barrier.wait(5)
                for i in range(300): log.info("OK",count=worker*300+i)
            with ThreadPoolExecutor(8) as pool:
                list(pool.map(work, range(8)))
            self.assertEqual(log.get_health()["active_handlers"],1)
            log.close()
            files=list(Path(d).glob("*.log"))
            lines=[line for f in files for line in f.read_text().splitlines()]
            self.assertEqual(len(lines),2400)
            self.assertEqual(len({line.split("count=")[1].split(" ")[0] for line in lines}),2400)
            self.assertLessEqual(max(len(f.read_text().splitlines()) for f in files),37)

    def test_close_serializes_with_emit_and_explicit_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d)
            log.open(); old=log._file
            entered=threading.Event(); proceed=threading.Event(); closed=threading.Event()
            handle=old.handle
            def gate(record):
                entered.set(); self.assertTrue(proceed.wait(5)); return handle(record)
            with patch.object(old,"handle",gate):
                t=threading.Thread(target=lambda:log.info("OK")); t.start()
                self.assertTrue(entered.wait(5))
                c=threading.Thread(target=lambda:(log.close(),closed.set())); c.start()
                self.assertFalse(closed.wait(.05))
                proceed.set(); t.join(5); c.join(5)
            self.assertTrue(closed.is_set())
            self.assertIsNone(old.stream)
            self.assertFalse(log.info("OK"))
            self.assertEqual(len(list(Path(d).glob("*.log"))),1)
            log.open(); self.assertTrue(log.info("OK")); log.close()
            self.assertEqual(len(list(Path(d).glob("*.log"))),2)

    @unittest.skipUnless(hasattr(os, "fork"), "POSIX fork only")
    def test_inherited_logger_rejects_file_use(self):
        with tempfile.TemporaryDirectory() as d:
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,max_lines=2)
            log.open(STAMP); log.info("OK",count=0)
            pid=os.fork()
            if pid==0:
                try:
                    try: log.info("OK",count=1)
                    except RuntimeError: pass
                    else: os._exit(5)
                    child=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,max_lines=2)
                    status=child.run(lambda:(child.info("OK",count=1),0)[1])
                    os._exit(status)
                except BaseException: os._exit(6)
            _,status=os.waitpid(pid,0)
            self.assertEqual(os.waitstatus_to_exitcode(status),0)
            log.info("OK",count=2);log.close()
            self.assertEqual(sorted(len(f.read_text().splitlines()) for f in Path(d).glob("*.log")),[1,2])

    def test_critical_failure_status_and_priority_buffer(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()):
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,
                                 recovery_max_records=3,require_critical_persistence=True)
            log.open()
            with patch.object(log._file,"emit",side_effect=OSError(SECRET)), patch.object(RecoveryJournal,"store",return_value=(None,0,0,0)):
                self.assertFalse(log.critical("FAIL"))
                for i in range(10): log.info("OK",count=i)
                self.assertIn(50,[entry[0] for entry in log._pending])
                self.assertEqual(log.get_health()["pending_records"],3)
                self.assertEqual(log.get_health()["dropped_records"],8)
                self.assertEqual(log.run(lambda:0),2)
            self.assertTrue(log.get_health()["critical_persistence_failed"])

    def test_recovery_bounded_and_priority(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()) as err:
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,recovery_max_records=5)
            log.open()
            with patch.object(log._file,"emit",side_effect=OSError(SECRET)):
                self.assertTrue(log.critical("FAIL"))
                for i in range(30): log.info("OK",count=i)
            path=log.recover(); health=log.get_health(); log.close()
            self.assertEqual(len(list(Path(d).glob("*recovery.log"))),1)
            self.assertLessEqual(len(path.read_text().splitlines()),5)
            self.assertIn("CRITICAL",path.read_text())
            self.assertNotIn(SECRET,path.read_text()+err.getvalue())
            self.assertGreater(health["retention_evicted"],0)

    def test_line_byte_retention_limit(self):
        with tempfile.TemporaryDirectory() as d:
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=d,max_lines=2,max_files=3,max_bytes=4096)
            with log:
                for i in range(20): log.info("OK",count=i)
            files=list(Path(d).glob("*.log"))
            self.assertEqual(len(files),3)
            self.assertTrue(all(f.stat().st_size <= 4096 for f in files))

    @unittest.skipUnless(os.name=="posix","POSIX permissions only")
    def test_reject_symlink_and_shared_dir(self):
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d)/"shared"; directory.mkdir(mode=0o777); directory.chmod(0o777)
            link=Path(d)/"link"; link.symlink_to(directory,target_is_directory=True)
            for target in (link,directory):
                with self.subTest(target=target):
                    # Direct secure directory validation avoids creating fallback logs.
                    from glidephase_logger.storage import SecureDirectory
                    with self.assertRaises(OSError): SecureDirectory(target)
            self.assertFalse(list(directory.iterdir()))

    def test_metric_contract_and_immutable_catalog(self):
        e={"OK":Event("Completed.",(Metric("count","int",0,100),))}
        out=io.StringIO()
        with contextlib.redirect_stderr(out):
            log=GlidePhaseLogger("Test",events=e)
            with self.assertRaises(TypeError): log.events["X"]=Event("Injected.")
            e["OK"]=Event(SECRET)
            log.info("OK",count=5)
            log.info("OK",count=101)
            log.info("OK",count=True)
            log.close()
        self.assertIn("count=5",out.getvalue())
        self.assertEqual(out.getvalue().count("suppressed"),2)
        self.assertNotIn(SECRET,out.getvalue())

    def test_byte_limit_without_line_limit(self):
        with tempfile.TemporaryDirectory() as d:
            events = {"LONG": Event("x" * 256)}
            with GlidePhaseLogger("Test",events=events,destination="FILE",log_dir=d,
                                  max_lines=1000,max_files=100,max_bytes=4096) as log:
                for _ in range(40): log.info("LONG")
            files=list(Path(d).glob("*.log"))
            self.assertGreater(len(files),1)
            self.assertEqual(sum(len(f.read_text().splitlines()) for f in files),40)
            self.assertTrue(all(f.stat().st_size<=4096 for f in files))

    def test_recovery_uses_one_private_fallback_directory(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()):
            primary=Path(d)/"primary"
            log=GlidePhaseLogger("Test",events=EVENTS,destination="FILE",log_dir=primary)
            log.open()
            with patch("glidephase_logger.recovery.tempfile.gettempdir", return_value=d), patch.object(log._directory,"create",side_effect=OSError(SECRET)), patch.object(log._file,"emit",side_effect=OSError(SECRET)):
                for _ in range(6): self.assertTrue(log.critical("FAIL"))
                recovery=log.recover()
            log.close()
            self.assertEqual(len(list(Path(d).glob("glidephase-recovery-*"))),1)
            self.assertEqual(len(recovery.read_text().splitlines()),6)
            self.assertNotIn(SECRET,recovery.read_text())
            if os.name=="posix":
                self.assertEqual(recovery.stat().st_mode & 0o777,0o600)
                self.assertEqual(recovery.parent.stat().st_mode & 0o777,0o700)

    def test_unraisable_and_thread_system_exit(self):
        p=process(f"""class Failing:
 def __del__(self): raise RuntimeError({SECRET!r})
def worker(): raise SystemExit({SECRET!r})
def main():
 Failing()
 t=threading.Thread(target=worker);t.start();t.join()
 return 0
raise SystemExit(GlidePhaseLogger('Test',profile='PRODUCTION',destination='STDERR',require_critical_persistence=False).run(main))""")
        self.assertEqual(p.returncode,2)
        self.assertNotIn(SECRET,p.stderr)
        self.assertEqual(p.stderr.count("GP-5003"),2)

    def test_file_write_short_write_and_recovery(self):
        # A real short write must not silently acknowledge an incomplete record.
        from glidephase_logger.storage import write_all
        class Partial:
            def __init__(self): self.data=bytearray()
            def write(self,data):
                self.data.extend(data[:1]); return 1
        stream=Partial();write_all(stream,b"abcdef")
        self.assertEqual(stream.data,b"abcdef")
        with self.assertRaises(OSError): write_all(type("Broken",(),{"write":lambda s,d:0})(),b"x")


if __name__=="__main__":
    unittest.main()
