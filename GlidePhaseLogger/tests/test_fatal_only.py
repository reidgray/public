"""Fatal-only mode must never create logging or recovery files."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from glidephase_logger import Event, GlidePhaseLogger

EVENTS = {"TEST": Event("Test diagnostic.", ("count",))}
SECRET = "SYNTHETIC_SECRET_DONT_LOG"


class FatalOnlyTests(unittest.TestCase):
    def test_only_fatal_records_and_no_storage(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()) as output:
            with patch("glidephase_logger.logger.SecureDirectory") as storage, patch("glidephase_logger.logger.RecoveryJournal") as journal:
                logger = GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY",
                                          log_dir=Path(directory)/"unused")
                for level in ("DEBUG", "INFO", "WARNING", "ERROR"):
                    self.assertFalse(logger.is_enabled(level))
                    self.assertFalse(logger.log(level, "TEST", count=42))
                self.assertEqual(logger.get_health()["lifecycle"], "NEW")
                self.assertTrue(logger.is_enabled("CRITICAL"))
                self.assertTrue(logger.fatal("TEST", count=42))
                self.assertFalse(logger.get_health()["disk_logging_allowed"])
                self.assertIsNone(logger.recover())
                self.assertFalse(logger.rotate())
                logger.close()
                storage.assert_not_called()
                journal.assert_not_called()
            self.assertFalse(list(Path(directory).iterdir()))
            self.assertEqual(output.getvalue().count("Test diagnostic."), 1)
            self.assertIn("CRITICAL", output.getvalue())
            self.assertNotIn("count=42", output.getvalue())

    def test_stderr_failure_never_spills_to_disk(self):
        class Broken(io.StringIO):
            def write(self, text):
                raise OSError(SECRET)
        with contextlib.redirect_stderr(Broken()), patch("glidephase_logger.logger.last_resort") as fallback, patch("glidephase_logger.logger.RecoveryJournal") as journal, patch("glidephase_logger.logger.SecureDirectory") as storage:
            logger = GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY")
            self.assertEqual(logger.run(lambda: (logger.fatal("TEST"), 0)[1]), 2)
            fallback.assert_called_once()
            journal.assert_not_called()
            storage.assert_not_called()
            self.assertTrue(logger.get_health()["critical_persistence_failed"])
            self.assertEqual(logger.get_health()["dropped_records"], 1)
            self.assertEqual(logger.get_health()["pending_records"], 0)

    def test_fatal_application_exception(self):
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            logger = GlidePhaseLogger("Test", profile="FATAL_ONLY")
            def main():
                raise RuntimeError(SECRET)
            self.assertEqual(logger.run(main), 2)
        self.assertIn("CRITICAL", output.getvalue())
        self.assertNotIn(SECRET, output.getvalue())

    def test_conflicting_configuration_rejected(self):
        for options in ({"level":"DEBUG"}, {"level":"OFF"}, {"detail":"VERBOSE"},
                        {"destination":"BOTH"}, {"console":"STDOUT"}, {"require_critical_persistence":True}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                GlidePhaseLogger("Test", profile="FATAL_ONLY", **options)
        log = GlidePhaseLogger("Test", profile="FATAL_ONLY")
        for setter, value in ((log.set_level,"DEBUG"), (log.set_detail,"VERBOSE"),
                              (log.set_destination,"FILE")):
            with self.assertRaises(ValueError):
                setter(value)

    def test_public_field_changes_cannot_enable_disk_or_lower_severity(self):
        # The supported setters reject these changes; the mode also guards its
        # security invariant against accidental direct attribute assignment.
        with contextlib.redirect_stderr(io.StringIO()) as output, patch("glidephase_logger.logger.SecureDirectory") as storage, patch("glidephase_logger.logger.RecoveryJournal") as journal:
            log = GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY")
            log.level = "DEBUG"; log.detail = "VERBOSE"; log.destination = "FILE"
            self.assertFalse(log.info("TEST",count=4))
            self.assertTrue(log.fatal("TEST",count=42))
            log.close()
            storage.assert_not_called()
            journal.assert_not_called()
            self.assertNotIn("count=", output.getvalue())

    def test_suppressed_events_do_not_prepare_records(self):
        with patch("glidephase_logger.logger.safe_fields") as validate, patch("glidephase_logger.logger.logging.LogRecord") as record, patch("glidephase_logger.logger.uuid.uuid4") as uuid:
            logger = GlidePhaseLogger("Test", events=EVENTS, profile="FATAL_ONLY")
            for _ in range(1000):
                self.assertFalse(logger.debug("TEST", count=42))
            validate.assert_not_called()
            record.assert_not_called()
            uuid.assert_not_called()


if __name__ == "__main__":
    unittest.main()
