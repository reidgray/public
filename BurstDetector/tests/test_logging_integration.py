"""Cross-application logger contract, confidentiality and output invariance."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

import pandas as pd
from pandas.testing import assert_frame_equal
from burst_detector import (BurstDetector, EventAggregator, aggregate_events,
                            calibrate, create_logger, detect_frames)
from burst_detector._example_cli import run_example

SECRET = "PRIVATE_SIGNAL_TOKEN_9bd71"
STAMP = "2031-06-12T03:11:09+00:00"


def frame(values, start=0):
    return pd.DataFrame({SECRET: values}, index=pd.RangeIndex(start, start + len(values)))


class LoggingIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.history = frame([9, 10, 11, 10, 9, 10, 11, 10])
        self.data = frame([10, 10, 25, 26, 10, 10, 11], 8)

    def test_no_logger_lazy_and_no_diagnostics(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            rows = BurstDetector().fit(self.history).transform(self.data)
            aggregate_events(rows)
            with self.assertRaises(KeyError):
                BurstDetector().fit(self.history, "not_found")
        self.assertEqual(out.getvalue() + err.getvalue(), "")

    def test_profiles_preserve_all_outputs_and_state(self):
        for mode in ("augustine", "statistical"):
            for policy in ("continuous", "exclude_bursts"):
                kw = dict(mode=mode, adaptation_policy=policy)
                baseline = BurstDetector(**kw).fit(self.history)
                expected = baseline.transform(self.data)
                expected_events = aggregate_events(expected, signal_id=SECRET)
                for profile in ("DEVELOPMENT", "STANDARD", "PRODUCTION", "FATAL_ONLY"):
                    with self.subTest(mode=mode, policy=policy, profile=profile):
                        with contextlib.redirect_stderr(io.StringIO()) as err:
                            log = create_logger(profile=profile, destination="STDERR",
                                                require_critical_persistence=False)
                            d = BurstDetector(**kw, logger=log, log_every_n_batches=1).fit(self.history)
                            parts = [d.transform(self.data.iloc[:2]), d.transform(self.data.iloc[2:])]
                            actual = pd.concat(parts)
                            agg = EventAggregator(signal_id=SECRET, logger=log, log_every_n_batches=1)
                            events = [agg.consume(p) for p in parts] + [agg.flush()]
                            events = pd.concat([p for p in events if not p.empty], ignore_index=True)
                            log.close()
                        assert_frame_equal(expected, actual)
                        assert_frame_equal(expected_events, events)
                        self.assertEqual(baseline.last_timestamp_, d.last_timestamp_)
                        self.assertEqual(baseline.residual_stats_, d.residual_stats_)
                        self.assertEqual(baseline.filter_.predict(), d.filter_.predict())
                        self.assertNotIn(SECRET, err.getvalue())

    def test_sampled_stream_and_reset(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(level="DEBUG")
            d = BurstDetector(logger=log, log_every_n_batches=3).fit(self.history)
            agg = EventAggregator(logger=log, log_every_n_batches=3)
            for i in range(len(self.data)):
                agg.consume(d.transform(self.data.iloc[i:i+1]))
            agg.flush()
            d.fit(self.history)
            d.transform(self.data.iloc[:1])
            log.close()
        text = err.getvalue()
        self.assertEqual(text.count("BD-1200:"), 4)  # 1, 4, 7 and after refit
        self.assertEqual(text.count("BD-1201:"), 4)
        self.assertEqual(text.count("BD-1400:"), 3)
        self.assertEqual(text.count("BD-1401:"), 3)
        self.assertEqual(text.count("BD-1402:"), 1)
        self.assertNotIn(SECRET, text)

    def test_debug_sampling_respects_runtime_level(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(level="INFO")
            d = BurstDetector(logger=log, log_every_n_batches=100).fit(self.history)
            d.transform(self.data.iloc[:2])
            log.set_level("DEBUG")
            d.transform(self.data.iloc[2:3])
            log.set_level("OFF")
            d.transform(self.data.iloc[3:4])
            log.set_level("DEBUG")
            d.transform(self.data.iloc[4:])
            log.close()
        self.assertEqual(err.getvalue().count("BD-1201:"), 1)

    def test_unsampled_validation_failure_keeps_exception_and_state(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(level="DEBUG", detail="VERBOSE")
            d = BurstDetector(logger=log).fit(self.history)
            d.transform(self.data.iloc[:1])
            with self.assertRaises(KeyError):
                d.transform(self.data.iloc[1:2], "raw_" + SECRET)
            self.assertEqual(d.last_timestamp_, self.data.index[0])
            d.transform(self.data.iloc[1:])
            log.close()
        text = err.getvalue()
        self.assertEqual(text.count("BD-1200:"), 1)
        self.assertIn("ERROR [BurstDetector] BD-4003:", text)
        self.assertIn("exception=KeyError", text)
        self.assertNotIn(SECRET, text)
        self.assertNotIn("Traceback", text)

    def test_stateless_ports_and_calibration_outputs_unchanged(self):
        h, c = self.history, self.data
        smooth = frame([10]*len(c), 8)
        trend = frame([1]*len(c), 8)
        labels = pd.Series([0, 0, 1, 1, 0, 0, 0], index=c.index)
        options = dict(labels=labels, mode="statistical", alphas=(.1, .2),
                       betas=(.1,), multipliers=(2, 3))
        expected, table = calibrate(h, c, **options)
        rows = detect_frames(c, smooth, trend, residual_std=1)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(profile="DEVELOPMENT", destination="STDERR")
            result, trials = calibrate(h, c, logger=log, **options)
            actual = detect_frames(c, smooth, trend, residual_std=1, logger=log)
            log.close()
        self.assertEqual(expected, result)
        assert_frame_equal(table, trials)
        assert_frame_equal(rows, actual)
        text = err.getvalue()
        self.assertEqual(text.count("BD-1500:"), 1)
        self.assertEqual(text.count("BD-1501:"), 1)
        self.assertIn("trials=8", text)
        self.assertIn("BD-1301:", text)
        self.assertNotIn("BD-1100:", text)
        self.assertNotIn("BD-1200:", text)
        self.assertNotIn(SECRET, text)

    def test_aggregate_and_calibrate_errors_safe(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(level="DEBUG", detail="VERBOSE")
            rows = BurstDetector().fit(self.history).transform(self.data)
            agg = EventAggregator(signal_id=SECRET, logger=log)
            with self.assertRaises(KeyError):
                agg.consume(rows, "raw_" + SECRET)
            with self.assertRaises(ValueError):
                calibrate(self.history, self.data, labels=[1], logger=log)
            with self.assertRaises(ValueError):
                detect_frames(self.data, self.history, self.data, residual_std=1, logger=log)
            for constructor in (BurstDetector, EventAggregator):
                with self.assertRaises(ValueError):
                    constructor(logger=log, log_every_n_batches=True)
            log.close()
        text = err.getvalue()
        for code in ("BD-4001", "BD-4004", "BD-4005", "BD-4006", "BD-4008"):
            self.assertIn(code, text)
        self.assertNotIn(SECRET, text)

    def test_fatal_only_success_and_crash_no_storage(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as err:
            directory = Path(tmp)/"unused"
            def good(*, logger, log_every_n_batches):
                BurstDetector(logger=logger).fit(self.history).transform(self.data)
            self.assertEqual(run_example(good, ["--log-profile", "FATAL_ONLY",
                                               "--log-dir", str(directory)]), 0)
            self.assertEqual(err.getvalue(), "")
            def bad(*, logger, log_every_n_batches):
                BurstDetector(logger=logger).fit(self.history, SECRET+"missing")
            self.assertEqual(run_example(bad, ["--log-profile", "FATAL_ONLY",
                                              "--log-dir", str(directory)]), 2)
            self.assertFalse(directory.exists())
            text = err.getvalue()
            self.assertIn("BD-5002:", text)
            self.assertTrue(all("CRITICAL" in line for line in text.splitlines()))
            self.assertNotIn(SECRET, text)
            self.assertNotIn("Traceback", text)

    def test_direct_run_boundary_custom_filter_failure_safe(self):
        class BrokenFilter:
            def initialize(self, value): pass
            def predict(self): raise RuntimeError(SECRET)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(level="DEBUG", detail="VERBOSE")
            def work():
                BurstDetector(logger=log, filter_factory=BrokenFilter).fit(self.history)
            self.assertEqual(log.run(work), 2)
        text = err.getvalue()
        self.assertIn("BD-4002:", text)
        self.assertIn("GP-5001:", text)
        self.assertNotIn(SECRET, text)
        self.assertNotIn("Traceback", text)

    def test_rotation_timestamp_and_production_fatal(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as err:
            directory = Path(tmp)/"logs"
            def work(*, logger, log_every_n_batches):
                d = BurstDetector(logger=logger, log_every_n_batches=log_every_n_batches).fit(self.history)
                for i in range(len(self.data)):
                    d.transform(self.data.iloc[i:i+1])
            self.assertEqual(run_example(work, ["--log-profile", "DEVELOPMENT", "--log-destination", "FILE",
                            "--log-dir", str(directory), "--log-max-lines", "2", "--log-max-files", "3",
                            "--log-every-n-batches", "1", "--log-timestamp", STAMP]), 0)
            files = list(directory.glob("*.log"))
            self.assertEqual(len(files), 3)
            self.assertTrue(all("20310612T031109Z" in p.name for p in files))
            self.assertTrue(all(len(p.read_text().splitlines()) <= 2 for p in files))
            self.assertNotIn(SECRET, "".join(p.read_text() for p in files))
            self.assertEqual(err.getvalue(), "")
            production = Path(tmp)/"prod"
            def bad(*, logger, log_every_n_batches):
                work(logger=logger, log_every_n_batches=log_every_n_batches)
                raise ValueError(SECRET)
            self.assertEqual(run_example(bad, ["--log-profile", "PRODUCTION",
                            "--log-dir", str(production)]), 2)
            text = err.getvalue() + "".join(p.read_text() for p in production.glob("*.log"))
            self.assertTrue(all("CRITICAL" in line for line in text.splitlines()))
            self.assertIn("BD-5002:", text)
            self.assertNotIn(SECRET, text)

    def test_recovery_journal_does_not_copy_exception_payload(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as err:
            log = create_logger(profile="DEVELOPMENT", log_dir=Path(tmp)/"logs")
            with log:
                log.info("BD-1000")  # Primary file is lazily created.
                with patch.object(log._file.stream, "write", side_effect=OSError(SECRET)):
                    with self.assertRaises(KeyError):
                        BurstDetector(logger=log).fit(self.history, SECRET+"missing")
                    self.assertGreater(log.get_health()["recovered_records"], 0)
            files = list((Path(tmp)/"logs").glob("*.log"))
            journals = [p for p in files if "recovery" in p.name]
            self.assertTrue(journals)
            text = err.getvalue() + "".join(p.read_text() for p in files)
            self.assertIn("BD-4002:", text)
            self.assertNotIn(SECRET, text)

    def test_cli_warnings_and_invalid_options_are_sanitized(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()) as out:
            directory = Path(tmp)/"unused"
            def warning(*, logger, log_every_n_batches):
                warnings.warn(SECRET, RuntimeWarning)
            self.assertEqual(run_example(warning, []), 0)
            self.assertIn("BD-3000:", err.getvalue())
            for args in (["--unknown", SECRET], ["--log-profile", SECRET],
                         ["--log-profile", "FATAL_ONLY", "--log-destination", "FILE"],
                         ["--log-every-n-batches", "0"], ["--log-timestamp", "2031-06-12"]):
                self.assertEqual(run_example(warning, ["--log-dir", str(directory)]+args), 2)
            self.assertEqual(run_example(warning, ["--help"]), 0)
            self.assertEqual(run_example(warning, ["--log-level", "OFF", "--log-dir", str(directory)]), 0)
            self.assertFalse(directory.exists())
            self.assertEqual(err.getvalue().count("BD-5001:"), 5)
            self.assertNotIn(SECRET, err.getvalue()+out.getvalue())


if __name__ == "__main__":
    unittest.main()
