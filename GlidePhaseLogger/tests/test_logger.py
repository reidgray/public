import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from glidephase_logger import Event, GlidePhaseLogger

EVENTS = {"START": Event("Processing started.", ("count",)),
          "FAIL": Event("Processing failed.")}
STAMP = datetime(2026, 12, 19, 21, 15, tzinfo=timezone.utc)


class LoggerTests(unittest.TestCase):
    def test_severity_and_detail(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with GlidePhaseLogger("Test", events=EVENTS, destination="STDOUT", detail="VERBOSE") as log:
                log.debug("START", count=99)
                log.info("START", count=3)
                log.set_detail("MINIMAL")
                log.info("START", count=4)
        self.assertEqual(out.getvalue().count("Processing started."), 2)
        self.assertIn("count=3", out.getvalue())
        self.assertNotIn("count=4", out.getvalue())

    def test_production_only_critical(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(out):
            with GlidePhaseLogger("Test", events=EVENTS, profile="PRODUCTION", log_dir=directory) as log:
                for level in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
                    log.log(level, "FAIL")
            self.assertEqual(out.getvalue().count("Processing failed."), 1)
            self.assertIn("CRITICAL", out.getvalue())
            self.assertEqual(len(list(Path(directory).glob("*.log"))), 1)

    def test_rotation_and_timestamp(self):
        with tempfile.TemporaryDirectory() as directory:
            log = GlidePhaseLogger("Test", events=EVENTS, destination="FILE", log_dir=directory, max_lines=2)
            log.open(STAMP)
            for _ in range(5):
                log.info("START")
            log.close()
            files = sorted(Path(directory).glob("*.log"))
            self.assertEqual([len(f.read_text().splitlines()) for f in files], [2, 2, 1])
            self.assertTrue(all("20261219T211500Z" in f.name for f in files))
            if __import__("os").name == "posix":
                self.assertTrue(all(f.stat().st_mode & 0o777 == 0o600 for f in files))

    def test_no_untrusted_output(self):
        out = io.StringIO()
        secret = "TOKEN=super_secret"
        with contextlib.redirect_stderr(out):
            with GlidePhaseLogger("Test", events=EVENTS, detail="VERBOSE") as log:
                log.info(secret)
                log.info("START", count=secret)
                log.error("FAIL", password=secret)
                try:
                    raise ValueError(secret)
                except ValueError as exc:
                    log.exception("FAIL", exc)
        text = out.getvalue()
        self.assertNotIn(secret, text)
        self.assertIn("suppressed", text)
        self.assertIn("exception=ValueError", text)

    def test_run_crash(self):
        out = io.StringIO()
        def fail():
            raise RuntimeError("SECRET")
        with contextlib.redirect_stderr(out):
            log = GlidePhaseLogger("Test", detail="VERBOSE")
            self.assertEqual(log.run(fail), 2)
        self.assertNotIn("SECRET", out.getvalue())
        self.assertIn("Application terminated unexpectedly.", out.getvalue())

    def test_recovery_after_write_failure(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(out):
            log = GlidePhaseLogger("Test", events=EVENTS, destination="FILE", log_dir=directory)
            log.open(STAMP)
            log.info("START")  # Create the primary file before injecting a write failure.
            with patch.object(log._file.stream, "write", side_effect=OSError("SECRET")):
                log.error("FAIL")
            recovery = log.recover()
            log.close()
            self.assertTrue(recovery.is_file())
            self.assertIn("Processing failed.", recovery.read_text())
            self.assertNotIn("SECRET", recovery.read_text() + out.getvalue())

    def test_off(self):
        with tempfile.TemporaryDirectory() as directory:
            with GlidePhaseLogger("Test", events=EVENTS, level="OFF", destination="FILE", log_dir=directory) as log:
                log.critical("FAIL")
            self.assertFalse(list(Path(directory).iterdir()))

    def test_independent_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            a = GlidePhaseLogger("Test", events=EVENTS, destination="FILE", log_dir=directory)
            b = GlidePhaseLogger("Test", events=EVENTS, destination="FILE", log_dir=directory)
            a.open(STAMP); b.open(STAMP)
            a.info("START"); b.error("FAIL")
            a.close(); b.close()
            self.assertEqual(len(list(Path(directory).glob("*.log"))), 2)


if __name__ == "__main__":
    unittest.main()
