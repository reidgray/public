# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Run against the actual optional GlidePhaseLogger, not a replacement facade."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from aiohttp import web
import yaml

from glidephase_streamtester.cli import main
from glidephase_streamtester.config import parse_config
from glidephase_streamtester.diagnostics import DiagnosticError, DiagnosticSession, LoggingOptions
from glidephase_streamtester.engine import run

try:
    from glidephase_logger import GlidePhaseLogger, DeliveryResult, __version__ as logger_version
    HAS_LOGGER = logger_version == "0.3.1"
except ImportError:
    HAS_LOGGER = False


class LoggingOptionsTests(unittest.TestCase):
    def test_reject_stdout_and_invalid_limits_or_profiles(self):
        for opts in (
            {"destination": "STDOUT"}, {"queue_capacity": 0}, {"queue_capacity": 129},
            {"queue_capacity": True}, {"flush_timeout": float("nan")},
            {"start_timeout": 0}, {"max_bytes": 100}, {"max_files": 101},
            {"profile": "FATAL_ONLY","destination":"FILE"},
            {"profile": "FATAL_ONLY","level":"INFO"},
            {"profile": "PRODUCTION","destination":"STDERR"},
        ):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                LoggingOptions(**opts)

    def test_off_rejects_log_options_instead_of_silently_ignoring(self):
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = main(["nonexistent.yaml", "--log-destination", "FILE"])
        self.assertEqual(code, 2)
        self.assertIn("Select an enabled", errors.getvalue())


class Fixture(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hits = 0
        self.seen = asyncio.Event()
        app = web.Application()

        async def media(_):
            self.hits += 1
            self.seen.set()
            await asyncio.sleep(.005)
            return web.Response(body=b"x"*4096)

        async def slow(_):
            self.hits += 1
            self.seen.set()
            await asyncio.sleep(.35)
            return web.Response(body=b"x"*4096)

        app.router.add_get("/media",media)
        app.router.add_get("/slow",slow)
        self.runner = web.AppRunner(app,shutdown_timeout=.05)
        await self.runner.setup()
        site = web.TCPSite(self.runner,"127.0.0.1",0)
        await site.start()
        self.port = self.runner.addresses[0][1]

    async def asyncTearDown(self):
        await self.runner.cleanup()

    def raw(self, path="/media", continuous=False, duration=.35):
        return {"test":{"duration":duration,"statistics_interval":.05,"request_timeout":.5,
                        "health_sample_interval":.02},
                "server":{"url":f"http://127.0.0.1:{self.port}"},
                "groups":[{"id":"SECRET_GROUP_123","clients":1,"paths":[path+"?token=SECRET_QUERY_123"],
                           "media_bitrate_bps":2_000_000,"iterations":0 if continuous else 1,
                           "session_delay":.005,"startup_buffer_seconds":.01}],
                "acceptance":{"allow_duration_cancellations":True}}

    def cfg(self, **kwargs):
        return parse_config(self.raw(**kwargs))


class OptionalDependencyTests(Fixture):
    async def test_disabled_does_not_import_optional_logger(self):
        with patch.dict(sys.modules, {"glidephase_logger": None}):
            result = await run(self.cfg())
        self.assertEqual(result["acceptance"]["exit_code"], 0)
        self.assertNotIn("diagnostics", result)

    async def test_missing_logger_fails_before_network_or_report(self):
        session = DiagnosticSession()
        events = []
        with patch.dict(sys.modules, {"glidephase_logger":None}):
            with self.assertRaisesRegex(DiagnosticError,"verify GlidePhaseLogger 0.3.1"):
                await run(self.cfg(), events.append, diagnostics=session)
        self.assertEqual(self.hits, 0)
        self.assertEqual(events, [])
        self.assertTrue(session.status()["startup_failed"])


@unittest.skipUnless(HAS_LOGGER, "optional GlidePhaseLogger 0.3.1 not installed")
class RealLoggerTests(Fixture):
    async def test_standard_logs_fixed_catalog_and_final_delivery(self):
        session = DiagnosticSession()
        events = []
        errors = io.StringIO()
        with redirect_stderr(errors):
            result = await run(self.cfg(), events.append, diagnostics=session)
        self.assertIs(result, events[-1])
        self.assertEqual(result["acceptance"]["verdict"], "pass")
        self.assertIn("diagnostics", result)
        logs = errors.getvalue()
        self.assertIn("ST-100", logs)
        self.assertIn("ST-190", logs)
        self.assertNotIn("SECRET", logs)
        self.assertNotIn("http://", logs)
        status = session.status()
        self.assertTrue(status["terminal_delivered"])
        self.assertTrue(status["closed"])
        self.assertEqual(status["schema_suppressed"],0)
        self.assertEqual(status["delivery_failed"],0)
        with self.assertRaisesRegex(DiagnosticError,"single-use"):
            await run(self.cfg(),diagnostics=session)

    async def test_fatal_only_silent_on_success_and_no_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            ignored = Path(tmp)/"logs"
            session = DiagnosticSession(LoggingOptions(profile="FATAL_ONLY",log_dir=str(ignored)))
            errors = io.StringIO()
            with redirect_stderr(errors):
                result = await run(self.cfg(continuous=True), diagnostics=session)
            self.assertEqual(result["acceptance"]["verdict"],"pass")
            self.assertEqual(errors.getvalue(),"")
            self.assertFalse(ignored.exists())
            status = session.status()
            self.assertTrue(status["terminal_suppressed"])
            self.assertGreater(status["periodic_filtered"],0)
            self.assertEqual(status["periodic_enqueued"],0)
            self.assertEqual(status["periodic_dropped"],0)

    async def test_fatal_only_reports_internal_fault_without_secrets_or_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            ignored = Path(tmp)/"logs"
            session = DiagnosticSession(LoggingOptions(profile="FATAL_ONLY",log_dir=str(ignored)))
            errors = io.StringIO()
            with redirect_stderr(errors), patch("glidephase_streamtester.transport.bounded_read",
                    side_effect=RuntimeError("SECRET_EXCEPTION_123")):
                result = await run(self.cfg(), diagnostics=session)
            self.assertEqual(result["acceptance"]["exit_code"],4)
            self.assertIn("CRITICAL",errors.getvalue())
            self.assertIn("ST-490",errors.getvalue())
            self.assertNotIn("SECRET",errors.getvalue())
            self.assertFalse(ignored.exists())
            self.assertTrue(session.status()["terminal_delivered"])

    async def test_slow_diagnostics_drops_only_diagnostic_periodic_records(self):
        session = DiagnosticSession(LoggingOptions(profile="DEVELOPMENT",destination="STDERR",
                                    queue_capacity=1,flush_timeout=2))
        original = GlidePhaseLogger.log_result
        threads = []
        report_threads = []
        records = []
        def slow_log(logger, level, code, **fields):
            threads.append(threading.get_ident())
            if code in ("ST-110","ST-210"):
                time.sleep(.16)
            return original(logger,level,code,**fields)
        def emit(event):
            report_threads.append(threading.get_ident())
            records.append(event)
        errors = io.StringIO()
        with redirect_stderr(errors),patch.object(GlidePhaseLogger,"log_result",slow_log):
            result = await run(self.cfg(continuous=True),emit,diagnostics=session)
        status = session.status()
        self.assertEqual(result["acceptance"]["verdict"],"pass")
        self.assertEqual(result["reporting"]["periodic_dropped"],0)
        self.assertEqual(sum(e["interval"]["total_payload_bytes"] for e in records),result["total_payload_bytes"])
        self.assertGreater(status["periodic_dropped"],0)
        self.assertLessEqual(status["queue_high_water"],1)
        self.assertTrue(status["terminal_delivered"])
        self.assertIn("diagnostic_drops="+str(status["periodic_dropped"]),errors.getvalue())
        self.assertEqual(len(set(threads)),1)
        self.assertEqual(len(set(report_threads)),1)
        self.assertNotEqual(threads[0],report_threads[0])
        self.assertNotEqual(threads[0],threading.get_ident())
        self.assertLess(result["elapsed_seconds"],.50)

    async def test_hung_diagnostics_timeout_does_not_erase_final_report(self):
        session = DiagnosticSession(LoggingOptions(profile="DEVELOPMENT",destination="STDERR",
                                    queue_capacity=1,flush_timeout=.06))
        original = GlidePhaseLogger.log_result
        entered, release = threading.Event(),threading.Event()
        codes, events = [], []
        def block(logger, level, code, **fields):
            codes.append(code)
            if code in ("ST-110","ST-210"):
                entered.set()
                release.wait(2)
            return original(logger,level,code,**fields)
        errors = io.StringIO()
        started = time.monotonic()
        with redirect_stderr(errors),patch.object(GlidePhaseLogger,"log_result",block):
            try:
                with self.assertRaisesRegex(DiagnosticError,"flush timed out"):
                    await run(self.cfg(continuous=True,duration=.22),events.append,diagnostics=session)
                self.assertTrue(entered.is_set())
                self.assertEqual(events[-1]["acceptance"]["verdict"],"pass")
                self.assertTrue(session.status()["timed_out"])
                self.assertFalse(session.status()["terminal_delivered"])
                self.assertGreater(session.status()["periodic_unconfirmed"],0)
                self.assertLess(time.monotonic()-started,.60)
            finally:
                release.set()
                await asyncio.sleep(.08)
        self.assertNotIn("ST-190",codes)

    async def test_terminal_delivery_failure_keeps_primary_report(self):
        session = DiagnosticSession()
        original = GlidePhaseLogger.log_result
        events = []
        def fail(logger, level, code, **fields):
            if code=="ST-190":
                return DeliveryResult("FAILED")
            return original(logger,level,code,**fields)
        with redirect_stderr(io.StringIO()),patch.object(GlidePhaseLogger,"log_result",fail):
            with self.assertRaisesRegex(DiagnosticError,"terminal delivery"):
                await run(self.cfg(),events.append,diagnostics=session)
        self.assertEqual(events[-1]["acceptance"]["exit_code"],0)
        self.assertTrue(session.status()["terminal_failed"])
        self.assertTrue(session.status()["closed"])

    async def test_report_failure_original_exception_and_fatal_record(self):
        session = DiagnosticSession(LoggingOptions(profile="FATAL_ONLY"))
        errors = io.StringIO()
        def bad(_):
            raise OSError("SECRET_OUTPUT_123")
        with redirect_stderr(errors):
            with self.assertRaisesRegex(OSError,"SECRET_OUTPUT_123"):
                await run(self.cfg(),bad,diagnostics=session)
        self.assertIn("ST-491",errors.getvalue())
        self.assertNotIn("SECRET",errors.getvalue())
        self.assertTrue(session.status()["terminal_delivered"])

    async def test_cancel_preserves_partial_report_and_warning(self):
        session = DiagnosticSession()
        events = []
        errors = io.StringIO()
        with redirect_stderr(errors):
            task = asyncio.create_task(run(self.cfg(path="/slow"),events.append,diagnostics=session))
            await asyncio.wait_for(self.seen.wait(),1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertEqual(events[-1]["run_state"],"interrupted")
        self.assertIn("ST-293",errors.getvalue())
        self.assertTrue(session.status()["terminal_delivered"])

    async def test_unsafe_logging_directory_refused_before_workload(self):
        if os.name != "posix":
            self.skipTest("POSIX private directory semantics")
        with tempfile.TemporaryDirectory() as tmp:
            unsafe = Path(tmp)/"unsafe"
            unsafe.mkdir(mode=0o755)
            unsafe.chmod(0o755)
            session = DiagnosticSession(LoggingOptions(profile="PRODUCTION",log_dir=str(unsafe)))
            with redirect_stderr(io.StringIO()),self.assertRaises(DiagnosticError):
                await run(self.cfg(),diagnostics=session)
            self.assertEqual(self.hits,0)
            self.assertTrue(session.status()["startup_failed"])

    async def test_cli_development_file_rotation_and_json_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/"scenario.yaml"
            path.write_text(yaml.safe_dump(self.raw(continuous=True)))
            logs = root/"private_logs"
            process = await asyncio.create_subprocess_exec(sys.executable,"-m","glidephase_streamtester.cli",
                str(path),"--log-profile","DEVELOPMENT","--log-destination","BOTH","--log-dir",str(logs),
                "--log-max-lines","1","--log-max-files","2",
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            stdout,stderr = await asyncio.wait_for(process.communicate(),5)
            self.assertEqual(process.returncode,0,stderr)
            events = [json.loads(line) for line in stdout.splitlines()]
            self.assertEqual(events[-1]["type"],"final")
            self.assertIn(b"ST-100",stderr)
            self.assertIn(b"ST-190",stderr)
            self.assertNotIn(b"SECRET",stderr)
            files = sorted(logs.glob("*.log"))
            self.assertEqual(len(files),2)
            self.assertTrue(any("ST-190" in p.read_text() for p in files))
            if os.name=="posix":
                self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in files))

    async def test_fatal_terminal_has_priority_over_queued_periodic(self):
        session = DiagnosticSession(LoggingOptions(profile="DEVELOPMENT",destination="STDERR",
                                    queue_capacity=4,flush_timeout=1))
        original = GlidePhaseLogger.log_result
        codes, reports = [], []
        entered, release = threading.Event(), threading.Event()
        def slow(logger,level,code,**fields):
            codes.append(code)
            if code in ("ST-110","ST-210"):
                entered.set()
                release.wait(2)
            return original(logger,level,code,**fields)
        def broken(event):
            reports.append(event)
            if event["type"] == "final":
                raise OSError("failed primary output")
        errors = io.StringIO()
        with redirect_stderr(errors),patch.object(GlidePhaseLogger,"log_result",slow):
            task = asyncio.create_task(run(self.cfg(continuous=True,duration=.35),broken,diagnostics=session))
            try:
                deadline = time.monotonic()+.9
                while not session.status()["periodic_discarded_for_critical"] and time.monotonic()<deadline:
                    await asyncio.sleep(.005)
                release.set()
                with self.assertRaisesRegex(OSError,"failed primary output"):
                    await asyncio.wait_for(task,1)
            finally:
                release.set()
        status = session.status()
        self.assertTrue(entered.is_set())
        self.assertGreater(status["periodic_discarded_for_critical"],0)
        self.assertEqual(codes[:1],["ST-100"])
        self.assertEqual(codes[-1],"ST-491")
        self.assertEqual(len(codes),3)
        self.assertTrue(status["terminal_delivered"])

    async def test_initialize_timeout_refuses_workload(self):
        session = DiagnosticSession(LoggingOptions(start_timeout=.06))
        original = GlidePhaseLogger.open
        release = threading.Event()
        def block(logger,*args,**kwargs):
            release.wait(2)
            return original(logger,*args,**kwargs)
        with redirect_stderr(io.StringIO()),patch.object(GlidePhaseLogger,"open",block):
            try:
                with self.assertRaisesRegex(DiagnosticError,"initialization timed out"):
                    await run(self.cfg(),diagnostics=session)
                self.assertEqual(self.hits,0)
                self.assertTrue(session.status()["timed_out"])
            finally:
                release.set()
                await asyncio.sleep(.08)

    async def test_workload_error_takes_precedence_over_logger_failure(self):
        session = DiagnosticSession(LoggingOptions(profile="FATAL_ONLY"))
        original = GlidePhaseLogger.log_result
        def fail(logger,level,code,**fields):
            if code=="ST-490":
                return DeliveryResult("FAILED")
            return original(logger,level,code,**fields)
        with redirect_stderr(io.StringIO()),patch.object(GlidePhaseLogger,"log_result",fail),patch(
                "glidephase_streamtester.transport.bounded_read",side_effect=RuntimeError("fixture")):
            result = await run(self.cfg(),diagnostics=session)
        self.assertEqual(result["acceptance"]["exit_code"],4)
        self.assertTrue(session.status()["terminal_failed"])

    async def test_worker_exception_does_not_invalidate_measurements(self):
        session = DiagnosticSession(LoggingOptions(profile="DEVELOPMENT",destination="STDERR"))
        original = GlidePhaseLogger.log_result
        reports = []
        def fail(logger,level,code,**fields):
            if code in ("ST-110","ST-210"):
                raise RuntimeError("SECRET_LOG_FAULT")
            return original(logger,level,code,**fields)
        with redirect_stderr(io.StringIO()),patch.object(GlidePhaseLogger,"log_result",fail):
            with self.assertRaises(DiagnosticError):
                await run(self.cfg(continuous=True),reports.append,diagnostics=session)
        self.assertEqual(reports[-1]["acceptance"]["verdict"],"pass")
        self.assertTrue(session.status()["worker_failed"])


if __name__ == "__main__":
    unittest.main()
