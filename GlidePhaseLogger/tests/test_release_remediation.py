"""Regression coverage of the cross-application release audit (GP-002/003/004/006/008)."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from glidephase_logger import Event, GlidePhaseLogger, ApplicationBoundary, LoggerConfiguration
from glidephase_logger.config import SafeArgumentParser, add_logging_arguments

EVENTS = {"OK": Event("Trusted event."), "FAIL": Event("Trusted failure.")}
SECRET = "AUDIT_SYNTHETIC_PRIVATE_TOKEN"


class ZeroWriter(io.StringIO):
    def write(self, text):
        return 0


class PartialWriter(io.StringIO):
    def write(self, text):
        return super().write(text[:min(3, len(text))])


class ReleaseRemediationTests(unittest.TestCase):
    def test_zero_console_write_is_failure_and_diskless(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(ZeroWriter()) as out:
            p = Path(d)/"unused"
            log = GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY", log_dir=p)
            results = []
            def run():
                results.append(log.log_result("CRITICAL", "FAIL"))
                return 0
            with patch("glidephase_logger.logger.last_resort") as emergency:
                self.assertEqual(log.run(run), 2)
                emergency.assert_called_once()
            self.assertFalse(results[0])
            self.assertEqual(results[0].disposition, "FAILED")
            self.assertEqual(out.getvalue(), "")
            self.assertFalse(p.exists())
            self.assertTrue(log.get_health()["critical_persistence_failed"])

    def test_partial_console_write_completes_exact_record(self):
        with contextlib.redirect_stderr(PartialWriter()) as out:
            with GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY") as log:
                result = log.log_result("CRITICAL", "FAIL")
                self.assertTrue(result)
                self.assertTrue(result.console)
                self.assertEqual(result.disposition, "DELIVERED")
            self.assertEqual(len(out.getvalue().splitlines()), 1)
            self.assertIn("Trusted failure. | seq=1", out.getvalue())

    def test_failed_stdout_uses_checked_stderr_without_disk(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(ZeroWriter()), contextlib.redirect_stderr(PartialWriter()) as err:
            p = Path(d)/"unused"
            with GlidePhaseLogger("Test", events=EVENTS, destination="STDOUT", log_dir=p) as log:
                result = log.log_result("INFO", "OK")
                self.assertTrue(result)
                self.assertTrue(result.fallback_console)
                self.assertEqual(result.disposition, "RECOVERED")
                self.assertEqual(log.get_health()["delivery_failures"], 1)
            self.assertFalse(p.exists())
            self.assertIn("Trusted event.", err.getvalue())

    def test_destination_change_in_new_closed_and_open_states(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            log = GlidePhaseLogger("Test", events=EVENTS)
            log.set_destination("STDOUT")
            self.assertEqual(log.get_health()["lifecycle"], "NEW")
            self.assertTrue(log.info("OK"))
            log.set_destination("STDERR")
            self.assertEqual(log.get_health()["lifecycle"], "OPEN")
            self.assertTrue(log.info("OK"))
            log.close()
            log.set_destination("STDOUT")
            self.assertEqual(log.get_health()["lifecycle"], "CLOSED")
            self.assertEqual(log.log_result("INFO", "OK").disposition, "CLOSED")
            log.open()
            self.assertTrue(log.info("OK"))
            log.close()
            self.assertEqual(out.getvalue().count("Trusted event."), 2)
            self.assertEqual(err.getvalue().count("Trusted event."), 1)

    def test_critical_persistence_requires_file_and_valid_runtime_change(self):
        for profile in ("STANDARD", "PRODUCTION"):
            with self.assertRaises(ValueError):
                GlidePhaseLogger("Test", profile=profile, destination="STDERR",
                                 require_critical_persistence=True)
        with tempfile.TemporaryDirectory() as d:
            log = GlidePhaseLogger("Test", profile="PRODUCTION", log_dir=d)
            with self.assertRaises(ValueError):
                log.set_destination("STDOUT")
            self.assertEqual(log.destination, "BOTH")
            self.assertEqual(log.get_health()["lifecycle"], "NEW")
        with contextlib.redirect_stderr(io.StringIO()):
            log = GlidePhaseLogger("Test", events=EVENTS, profile="PRODUCTION",
                                   destination="STDERR", require_critical_persistence=False)
            self.assertEqual(log.run(lambda: (log.fatal("FAIL"), 0)[1]), 0)

    def test_required_persistence_unavailable_at_initialization(self):
        with tempfile.TemporaryDirectory() as d, patch("glidephase_logger.logger.last_resort"):
            p = Path(d)/"not-directory"; p.write_text("synthetic")
            log = GlidePhaseLogger("Test", profile="PRODUCTION", log_dir=p)
            self.assertEqual(log.run(lambda: 0), 2)
            self.assertTrue(log.get_health()["critical_persistence_failed"])

    def test_final_unrecoverable_pending_records_counted_once(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()), patch("glidephase_logger.logger.last_resort"):
            log = GlidePhaseLogger("Test", events=EVENTS, destination="FILE",
                                   require_critical_persistence=True, log_dir=d)
            log.open()
            with patch.object(log._file, "emit", side_effect=OSError(SECRET)), patch("glidephase_logger.recovery.RecoveryJournal.store", return_value=(None,0,0,0)):
                result = log.log_result("CRITICAL", "FAIL")
                self.assertFalse(result)
                self.assertTrue(result.pending)
                self.assertEqual(log.get_health()["pending_records"], 1)
                self.assertFalse(log.close())
            health = log.get_health()
            self.assertEqual(health["pending_records"], 0)
            self.assertEqual(health["shutdown_dropped_records"], 1)
            self.assertEqual(health["dropped_records"], 1)
            self.assertTrue(health["shutdown_failed"])
            self.assertTrue(health["critical_persistence_failed"])
            log.close()
            self.assertEqual(log.get_health()["dropped_records"], 1)
            log.open()
            log.close()
            self.assertEqual(log.get_health()["pending_records"], 0)

    def test_actual_recovery_result_and_path_survive_close(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()) as err:
            log = GlidePhaseLogger("Test", events=EVENTS, profile="PRODUCTION", log_dir=d)
            log.open()
            with patch.object(log._file, "emit", side_effect=OSError(SECRET)):
                result = log.log_result("CRITICAL", "FAIL", exc=ValueError(SECRET))
            self.assertTrue(result)
            self.assertTrue(result.journal)
            self.assertFalse(result.primary_file)
            self.assertEqual(result.disposition, "RECOVERED")
            self.assertTrue(log.close())
            path = log.recover()
            self.assertTrue(path.is_file())
            self.assertNotIn(SECRET, path.read_text() + err.getvalue())
            self.assertTrue(log.get_health()["recovery_available"])

    def test_successful_production_sessions_create_no_empty_log_files(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)/"logs"
            for _ in range(30):
                log = GlidePhaseLogger("Test", profile="PRODUCTION", log_dir=directory, max_files=1)
                self.assertEqual(log.run(lambda: 0), 0)
            self.assertFalse(list(directory.glob("*.log")))

    def test_shared_configuration_boundary_and_delivery_result(self):
        p = SafeArgumentParser()
        add_logging_arguments(p)
        with tempfile.TemporaryDirectory() as d:
            args = p.parse_args(["--log-destination","FILE","--log-dir",d,
                                "--log-timestamp","2031-01-01T02:03:04Z"])
            config = LoggerConfiguration.from_namespace(args)
            log = config.create(lambda **kw: GlidePhaseLogger("Test", events=EVENTS, **kw))
            def run():
                self.assertEqual(log.log_result("DEBUG","OK").disposition, "SUPPRESSED")
                result = log.log_result("INFO","not-registered")
                self.assertTrue(result.schema_suppressed)
                self.assertTrue(result.primary_file)
                self.assertTrue(result)
                return 7
            self.assertEqual(ApplicationBoundary(log, timestamp=config.timestamp).run(run), 7)
            self.assertEqual(log.get_health()["schema_suppressed_records"], 1)
            self.assertTrue(all("20310101T020304Z" in f.name for f in Path(d).glob("*.log")))


if __name__ == "__main__":
    unittest.main()
