# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Architecture contracts and reporter failure isolation; loopback fixtures only."""
import asyncio
import copy
import threading
import time
import unittest

from aiohttp import web
from multidict import CIMultiDict

from glidephase_streamtester.config import parse_config
from glidephase_streamtester.engine import run
from glidephase_streamtester.health import HealthProbe
from glidephase_streamtester.metrics import Stats
from glidephase_streamtester.protocols import ByteRangeAdapter, Cursor, MediaError, ProgressiveAdapter
from glidephase_streamtester.reporting import ReportDeliveryError, interval_report


class AdapterTests(unittest.TestCase):
    def test_progressive_plan_and_identity_validation(self):
        adapter = ProgressiveAdapter()
        plan = adapter.plan(Cursor(), 8)
        self.assertEqual(dict(plan.headers), {"Accept-Encoding": "identity"})
        self.assertEqual(adapter.validate(200, CIMultiDict({"Content-Length":"8"}), plan, Cursor()).expected_bytes, 8)
        with self.assertRaisesRegex(MediaError, "content_encoding"):
            adapter.validate(200, CIMultiDict({"Content-Encoding":"gzip"}), plan, Cursor())
        with self.assertRaisesRegex(MediaError, "expected_200"):
            adapter.validate(206, CIMultiDict(), plan, Cursor())

    def test_range_plan_cursor_and_short_tail(self):
        adapter = ByteRangeAdapter(4)
        cursor = Cursor()
        plan = adapter.plan(cursor, 99)
        self.assertEqual(dict(plan.headers)["Range"], "bytes=0-3")
        headers = CIMultiDict({"Content-Range":"bytes 0-3/6", "Content-Length":"4", "ETag":'"one"'})
        cursor = adapter.advance(cursor, adapter.validate(206, headers, plan, cursor), 4)
        self.assertFalse(adapter.object_complete(cursor))
        plan = adapter.plan(cursor, 99)
        self.assertEqual(dict(plan.headers)["If-Range"], '"one"')
        self.assertEqual(dict(plan.headers)["Range"], "bytes=4-7")
        headers = CIMultiDict({"Content-Range":"bytes 4-5/6", "ETag":'"one"'})
        cursor = adapter.advance(cursor, adapter.validate(206, headers, plan, cursor), 2)
        self.assertTrue(adapter.object_complete(cursor))

    def test_range_rejects_changed_object_and_duplicate_headers(self):
        adapter = ByteRangeAdapter(4)
        cursor = Cursor(4, 8, '"one"')
        plan = adapter.plan(cursor, 99)
        with self.assertRaisesRegex(MediaError,"range_object_size_changed"):
            adapter.validate(206, CIMultiDict({"Content-Range":"bytes 4-7/9", "ETag":'"one"'}), plan, cursor)
        with self.assertRaisesRegex(MediaError,"range_etag_changed"):
            adapter.validate(206, CIMultiDict({"Content-Range":"bytes 4-7/8", "ETag":'"two"'}), plan, cursor)
        with self.assertRaisesRegex(MediaError,"duplicate_content_range"):
            adapter.validate(206, CIMultiDict([("Content-Range","bytes 4-7/8"),("Content-Range","bytes 4-7/8")]), plan, cursor)

    def test_detached_snapshot_and_interval_latency(self):
        stats = Stats(1)
        stats.latencies["request"].add(.010)
        stats.bytes_received = 50
        def frame(elapsed, cpu):
            return {"elapsed_seconds":elapsed,"groups":{"g":stats.capture(elapsed)},
                    "total_payload_bytes":stats.bytes_received,
                    "generator_health":{"process_cpu_seconds":cpu}}
        first = frame(1,.2)
        stats.latencies["request"].add(.030)
        stats.bytes_received += 100
        second = frame(3,.8)
        self.assertEqual(first["groups"]["g"]["latency"]["request"].summary()["count"],1)
        delta = interval_report(second,first)
        self.assertEqual(delta["total_payload_bytes"],100)
        self.assertAlmostEqual(delta["process_cpu_percent"],30)
        self.assertEqual(delta["groups"]["g"]["latency"]["request"],{"count":1,"mean_ms":30})
        self.assertNotIn("p95_ms",delta["groups"]["g"]["latency"]["request"])

    def test_health_observation_of_due_tick_at_stop(self):
        probe = HealthProbe(0, .1, 1)
        probe.observe_due(.36)
        self.assertAlmostEqual(probe.lag.maximum,260)
        self.assertEqual(probe.skipped,2)
        self.assertEqual(probe.lag.count,1)
        probe.observe_due(.38)
        self.assertEqual(probe.lag.count,1)


class ReportingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        app = web.Application()
        async def media(_):
            await asyncio.sleep(.005)
            return web.Response(body=b"x"*4096)
        async def slow(_):
            await asyncio.sleep(.3)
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

    def raw(self, path="/media"):
        return {"test":{"duration":.30,"statistics_interval":.05,"request_timeout":.5,
                        "health_sample_interval":.02,"report_queue_capacity":1,"report_flush_timeout":2},
                "server":{"url":f"http://127.0.0.1:{self.port}"},
                "groups":[{"id":"g","clients":1,"paths":[path],"media_bitrate_bps":2_000_000,
                           "iterations":0,"session_delay":.005,"startup_buffer_seconds":.01}],
                "acceptance":{"allow_duration_cancellations":True}}

    async def test_slow_sink_queue_is_bounded_final_reconciles(self):
        events, threads = [], []
        caller = threading.get_ident()
        raw = self.raw()
        raw["acceptance"]["max_dropped_periodic_reports"] = 0
        def sink(event):
            threads.append(threading.get_ident())
            events.append(event)
            if event["type"] == "periodic":
                time.sleep(.14)
        started = time.monotonic()
        result = await run(parse_config(raw),sink)
        total = time.monotonic() - started
        self.assertIs(result,events[-1])
        self.assertEqual([e["type"] for e in events].count("final"),1)
        self.assertTrue(all(t != caller for t in threads))
        self.assertEqual(len(set(threads)),1)
        report = result["reporting"]
        self.assertGreater(report["periodic_dropped"],0)
        self.assertLessEqual(report["queue_high_water"],1)
        self.assertEqual(report["periodic_delivered"],len(events)-1)
        self.assertEqual(report["periodic_enqueued"],report["periodic_delivered"])
        self.assertLess(result["elapsed_seconds"],.40)
        self.assertGreater(total-result["elapsed_seconds"],.05)
        self.assertEqual(sum(e["interval"]["total_payload_bytes"] for e in events),result["total_payload_bytes"])
        self.assertAlmostEqual(sum(e["interval"]["duration_seconds"] for e in events),result["elapsed_seconds"])
        self.assertTrue(any(b["sequence"]-a["sequence"]>1 for a,b in zip(events,events[1:])))
        final_group = result["groups"]["g"]
        for metric in ("active_requests","active_clients","active_sessions"):
            self.assertEqual(final_group[metric],0)
        self.assertGreaterEqual(final_group["peak_active_sessions"],1)
        self.assertTrue(any(v["metric"]=="dropped_periodic_reports" for v in result["acceptance"]["global_violations"]))
        self.assertGreater(result["generator_health"]["event_loop_lag"]["count"],0)

    async def test_hung_periodic_callback_has_bounded_flush(self):
        raw = self.raw("/slow")
        raw["test"].update(duration=.13,report_flush_timeout=.06)
        release = threading.Event()
        entered = threading.Event()
        calls = []
        def sink(event):
            calls.append(event["type"])
            entered.set()
            release.wait(2)
        started = time.monotonic()
        try:
            with self.assertRaisesRegex(ReportDeliveryError,"final delivery not confirmed"):
                await run(parse_config(raw),sink)
            self.assertTrue(entered.is_set())
            self.assertLess(time.monotonic()-started,.40)
        finally:
            release.set()
        await asyncio.sleep(.03)
        self.assertEqual(calls,["periodic"])

    async def test_final_callback_failure_is_not_retried(self):
        raw = self.raw()
        raw["groups"][0]["iterations"] = 1
        calls = []
        def sink(event):
            calls.append(event["type"])
            raise OSError("sink closed")
        with self.assertRaisesRegex(OSError,"sink closed"):
            await run(parse_config(raw),sink)
        self.assertEqual(calls,["final"])

    async def test_generator_loop_stall_is_visible_and_fails_criterion(self):
        raw = self.raw()
        raw["acceptance"]["max_event_loop_lag_ms"] = 25
        async def stall():
            await asyncio.sleep(.04)
            time.sleep(.075)
        task = asyncio.create_task(stall())
        result = await run(parse_config(raw))
        await task
        self.assertGreater(result["generator_health"]["event_loop_lag"]["max_ms"],25)
        self.assertTrue(any(v["metric"]=="event_loop_lag_max_ms" for v in result["acceptance"]["global_violations"]))
        self.assertGreater(result["generator_health"]["probe_ticks_skipped"],0)

    async def test_missing_lag_evidence_is_incomplete(self):
        raw = self.raw()
        raw["groups"][0]["iterations"] = 1
        raw["test"]["health_sample_interval"] = 1
        raw["acceptance"]["max_event_loop_lag_ms"] = 200
        result = await run(parse_config(raw))
        self.assertIsNone(result["generator_health"]["event_loop_lag"]["max_ms"])
        self.assertEqual(result["acceptance"]["verdict"],"incomplete")
        self.assertEqual(result["acceptance"]["global_insufficient_evidence"][0]["metric"],"event_loop_lag_max_ms")

    async def test_invalid_phase3_config(self):
        for key, value in (("report_queue_capacity",0),("report_queue_capacity",17),
                           ("report_queue_capacity",1.5),("report_flush_timeout",0),
                           ("health_sample_interval",0)):
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                raw = self.raw()
                raw["test"][key] = value
                parse_config(raw)
        for key,value in (("max_event_loop_lag_ms",-1),("max_dropped_periodic_reports",1.5)):
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                raw = self.raw()
                raw["acceptance"][key] = value
                parse_config(raw)


if __name__ == "__main__":
    unittest.main()
