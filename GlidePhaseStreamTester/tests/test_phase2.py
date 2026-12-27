# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Measurement-integrity and end-of-run regression cases; loopback only."""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import sys
import signal
import os
import time
import tempfile
import unittest
from unittest.mock import patch

import yaml
from aiohttp import web

from glidephase_streamtester.config import parse_config
from glidephase_streamtester.engine import run
from glidephase_streamtester.metrics import Stats
from glidephase_streamtester.playback import Playback

PAYLOAD = b"a" * 4096 + b"b" * 4096
BASE = {"test":{"duration":1.0,"request_timeout":0.5,"statistics_interval":0.05},
        "server":{"url":"http://127.0.0.1:8765"},
        "groups":[{"id":"g","clients":1,"paths":["/media"],"media_bitrate_bps":2_000_000,
                   "startup_buffer_seconds":0.01,"max_buffer_seconds":10,
                   "max_session_bytes":8192,"range_bytes":4096}]}


class PlaybackAndDeadlineTests(unittest.TestCase):
    def test_short_valid_eof_fallback(self):
        p=Playback(8000,2,3,0)
        p.receive(500,0.1)
        self.assertIsNone(p.startup_latency)
        p.finish_transfer(0.2)
        self.assertTrue(p.eof_startup)
        self.assertFalse(p.threshold_reached)
        self.assertAlmostEqual(p.startup_latency,0.2)
        self.assertAlmostEqual(p.project_remaining(0.2),0.5)
        self.assertEqual(p.played,0)
        self.assertEqual(p.stalled,0)

    def test_eof_drain_does_not_stall_after_end(self):
        p=Playback(8000,0.1,3,0)
        p.receive(500,0.1)
        p.finish_transfer(0.2)
        p.advance(1.2)
        self.assertTrue(p.played_to_eof)
        self.assertAlmostEqual(p.played,0.5)
        self.assertEqual(p.stalled,0)
        self.assertEqual(p.stall_events,0)

    def test_no_projection_for_unvalidated_transfer(self):
        p=Playback(8000,1,3,0)
        p.receive(500,0.1)
        with self.assertRaises(ValueError):
            p.project_remaining(0.2)

    def test_projection_excludes_tail_from_observed_play_time(self):
        p=Playback(8000,0.1,3,0)
        p.receive(1000,1)
        p.advance(1.25)
        p.finish_transfer(1.25)
        self.assertAlmostEqual(p.project_remaining(1.25),0.75)
        self.assertAlmostEqual(p.played,0.25)
        self.assertEqual(p.stalled,0)

    def test_deadline_outcomes_cover_all_eligible_requests(self):
        s=Stats(1)
        values=[(1.0,"completed"),(1.1,"completed"),(0.5,"failed"),
                (0.5,"cancelled"),(1.2,"cancelled"),(0.5,"budget_limited"),
                (1.2,"byte_limited"),(0.5,"internal_error")]
        for when,outcome in values:
            s.range_deadlines+=1
            s.finish_deadline(1.0,when,outcome)
        data=s.snapshot(1.2)
        self.assertEqual(data["range_deadlines"],8)
        self.assertEqual(data["range_deadline_met"],1)
        self.assertEqual(data["range_deadline_misses"],5)
        self.assertEqual(data["range_deadline_censored"],2)
        self.assertEqual(data["range_deadlines_pending"],0)
        self.assertAlmostEqual(data["range_deadline_miss_ratio"],5/6)

    def test_reject_invalid_acceptance_and_digest(self):
        for a in ({"max_range_deadline_miss_ratio":1.1},
                  {"min_completed_sessions":-1},
                  {"allow_byte_limited":1},{"max_startup_latency_ms":float("nan")}):
            raw=copy.deepcopy(BASE);raw["acceptance"]=a
            with self.subTest(a=a), self.assertRaises(ValueError):
                parse_config(raw)
        raw=copy.deepcopy(BASE);raw["groups"][0]["expected_sha256"]={"/media":"not-a-sha"}
        with self.assertRaises(ValueError):
            parse_config(raw)


class MeasurementTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.media_hits=0
        self.range_second_delay=0
        self.change_second=False
        self.request_seen=asyncio.Event()
        app=web.Application()
        app.router.add_get("/media",self.media)
        app.router.add_get("/ranges",self.ranges)
        app.router.add_get("/slow",self.slow)
        app.router.add_get("/first_fast",self.first_fast)
        self.runner=web.AppRunner(app,shutdown_timeout=.05)
        await self.runner.setup()
        site=web.TCPSite(self.runner,"127.0.0.1",0)
        await site.start()
        self.port=self.runner.addresses[0][1]

    async def asyncTearDown(self):
        await self.runner.cleanup()

    async def media(self,request):
        self.request_seen.set()
        self.media_hits+=1
        return web.Response(body=PAYLOAD[:4096])

    async def slow(self,request):
        self.request_seen.set()
        await asyncio.sleep(.25)
        return web.Response(body=PAYLOAD[:4096])

    async def first_fast(self,request):
        self.media_hits+=1
        if self.media_hits>1:
            await asyncio.sleep(.25)
        return web.Response(body=PAYLOAD[:4096])

    async def ranges(self,request):
        raw=request.headers["Range"].removeprefix("bytes=")
        a,b=map(int,raw.split("-"))
        b=min(b,len(PAYLOAD)-1)
        if a:
            await asyncio.sleep(self.range_second_delay)
        content=PAYLOAD[a:b+1]
        if a and self.change_second:
            content=b"z"*len(content)
        return web.Response(status=206,body=content,
                            headers={"Content-Range":f"bytes {a}-{b}/{len(PAYLOAD)}"})

    def config(self,path="/media",test=None,acceptance=None,**group):
        raw=copy.deepcopy(BASE)
        raw["server"]["url"]=f"http://127.0.0.1:{self.port}"
        raw["groups"][0].update({"paths":[path],**group})
        raw["test"].update(test or {})
        raw["acceptance"]=acceptance or {}
        return parse_config(raw)

    async def scenario(self,path="/media",test=None,acceptance=None,**group):
        events=[]
        r=await run(self.config(path,test,acceptance,**group),events.append)
        self.assertEqual(sum(e["type"]=="final" for e in events),1)
        self.assertIs(r,events[-1])
        return r,r["groups"]["g"]

    async def test_failed_post_startup_range_counts_as_miss(self):
        self.range_second_delay=.15
        r,g=await self.scenario("/ranges",test={"request_timeout":.05},mode="range")
        self.assertEqual(g["range_deadline_misses"],1)
        self.assertEqual(g["range_deadline_miss_ratio"],1)
        self.assertEqual(g["range_deadline_outcomes"],{"failed":1})
        self.assertEqual(r["acceptance"]["verdict"],"fail")

    async def test_completed_late_range_fails_configured_sla(self):
        self.range_second_delay=.06
        r,g=await self.scenario("/ranges",mode="range",acceptance={"max_range_deadline_miss_ratio":0})
        self.assertEqual(g["sessions_completed"],1)
        self.assertEqual(g["range_deadline_misses"],1)
        self.assertEqual(r["acceptance"]["verdict"],"fail")

    async def test_admission_delay_consumes_playback_deadline(self):
        r,g=await self.scenario("/ranges",mode="range",
            test={"request_burst":1,"request_rate_per_second":10})
        self.assertEqual(g["sessions_completed"],1)
        self.assertEqual(g["range_deadline_misses"],1)
        self.assertEqual(g["range_deadline_outcomes"],{"late":1})

    async def test_cancelled_range_before_deadline_is_visible_censored(self):
        self.range_second_delay=.25
        r,g=await self.scenario("/ranges",mode="range",media_bitrate_bps=8000,test={"duration":.08})
        self.assertEqual(g["range_deadline_censored"],1)
        self.assertIsNone(g["range_deadline_miss_ratio"])
        self.assertEqual(g["range_deadline_outcomes"],{"cancelled_before_deadline":1})
        self.assertEqual(r["acceptance"]["verdict"],"incomplete")

    async def test_cancelled_range_after_deadline_is_miss(self):
        self.range_second_delay=.25
        r,g=await self.scenario("/ranges",mode="range",test={"duration":.08})
        self.assertEqual(g["range_deadline_misses"],1)
        self.assertEqual(g["range_deadline_outcomes"],{"cancelled_late":1})
        self.assertEqual(r["acceptance"]["verdict"],"incomplete")

    async def test_short_media_eof_starts_and_projects(self):
        r,g=await self.scenario(startup_buffer_seconds=2)
        self.assertEqual(g["sessions_completed"],1)
        self.assertEqual(g["startup_eof_fallback"],1)
        self.assertEqual(g["startup_threshold_not_reached"],1)
        self.assertEqual(g["playback_completed_projected"],1)
        self.assertGreater(g["post_eof_projected_seconds"],0)
        self.assertAlmostEqual(g["modeled_played_plus_projected_seconds"],4096*8/2_000_000)
        self.assertEqual(r["acceptance"]["verdict"],"pass")

    async def test_real_time_end_of_media(self):
        r,g=await self.scenario(playback_completion="realtime")
        self.assertEqual(g["playback_completed_observed"],1)
        self.assertEqual(g["playback_completed_projected"],0)
        self.assertAlmostEqual(g["played_seconds"],4096*8/2_000_000,places=6)
        self.assertLess(g["stalled_seconds"],.01)
        self.assertEqual(r["acceptance"]["verdict"],"pass")

    async def test_duration_during_drain_keeps_transfer_success_distinct(self):
        r,g=await self.scenario(playback_completion="realtime",media_bitrate_bps=8000,test={"duration":.08})
        self.assertEqual(g["sessions_completed"],1)
        self.assertEqual(g["sessions_cancelled"],0)
        self.assertEqual(g["playback_drain_cancelled"],1)
        self.assertEqual(g["playback_incomplete"],1)
        self.assertEqual(r["acceptance"]["verdict"],"incomplete")

    async def test_all_cancelled_cli_exits_incomplete(self):
        cfg=self.config("/slow",test={"duration":.06})
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"scenario.yaml"
            raw=copy.deepcopy(BASE)
            raw["server"]["url"]=cfg.origin
            raw["groups"][0]["paths"]=["/slow"]
            raw["test"]["duration"]=.06
            path.write_text(yaml.safe_dump(raw))
            proc=await asyncio.create_subprocess_exec(sys.executable,"-m",
                "glidephase_streamtester.cli",str(path),stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            stdout,stderr=await asyncio.wait_for(proc.communicate(),8)
            self.assertEqual(stderr,b"")
            self.assertEqual(proc.returncode,3)
            final=json.loads(stdout.splitlines()[-1])
            self.assertEqual(final["groups"]["g"]["sessions_cancelled"],1)
            self.assertEqual(final["acceptance"]["verdict"],"incomplete")

    async def test_continuous_duration_cancellation_can_be_explicitly_accepted(self):
        r,g=await self.scenario("/first_fast",test={"duration":.1},iterations=0,
            session_delay=0,acceptance={"allow_duration_cancellations":True})
        self.assertGreaterEqual(g["sessions_completed"],1)
        self.assertEqual(g["sessions_cancelled"],1)
        self.assertEqual(r["run_state"],"duration_elapsed")
        self.assertEqual(r["acceptance"]["verdict"],"pass")

    async def test_missing_samples_cannot_pass_configured_range_sla(self):
        r,g=await self.scenario("/ranges",mode="range",startup_buffer_seconds=2,
                                acceptance={"max_range_deadline_miss_ratio":0})
        self.assertEqual(g["sessions_completed"],1)
        self.assertIsNone(g["range_deadline_miss_ratio"])
        self.assertEqual(r["acceptance"]["verdict"],"incomplete")

    async def test_per_group_startup_threshold_checks_exact_maximum(self):
        r,g=await self.scenario(acceptance={"max_startup_latency_ms":0})
        self.assertGreater(g["latency"]["startup"]["max_ms"],0)
        self.assertEqual(r["acceptance"]["verdict"],"fail")

    async def test_hash_verification_across_ranges(self):
        digest=hashlib.sha256(PAYLOAD).hexdigest()
        r,g=await self.scenario("/ranges",mode="range",expected_sha256={"/ranges":digest})
        self.assertEqual(g["hash_verified"],1)
        self.assertEqual(g["hash_mismatches"],0)
        self.assertEqual(r["acceptance"]["verdict"],"pass")

    async def test_same_size_changed_range_fails_digest(self):
        self.change_second=True
        r,g=await self.scenario("/ranges",mode="range",
            expected_sha256={"/ranges":hashlib.sha256(PAYLOAD).hexdigest()})
        self.assertEqual(g["requests_completed"],2)
        self.assertEqual(g["sessions_completed"],0)
        self.assertEqual(g["hash_mismatches"],1)
        self.assertEqual(r["acceptance"]["verdict"],"fail")

    async def test_cancelled_hash_is_unverified_not_pass(self):
        r,g=await self.scenario("/slow",test={"duration":.06},
                                 expected_sha256={"/slow":hashlib.sha256(PAYLOAD[:4096]).hexdigest()})
        self.assertEqual(g["hash_unverified"],1)
        self.assertEqual(r["acceptance"]["verdict"],"incomplete")

    async def test_unexpected_fault_emits_final_error_summary(self):
        with patch("glidephase_streamtester.transport.bounded_read",side_effect=RuntimeError("fixture")):
            r,g=await self.scenario()
        self.assertEqual(r["run_state"],"internal_error")
        self.assertEqual(r["error_type"],"RuntimeError")
        self.assertEqual(g["requests_internal_error"],1)
        self.assertEqual(g["sessions_internal_error"],1)
        self.assertEqual(r["acceptance"]["exit_code"],4)

    async def test_task_interruption_emits_partial_final_and_reraises(self):
        events=[]
        task=asyncio.create_task(run(self.config("/slow"),events.append))
        await asyncio.wait_for(self.request_seen.wait(),.5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        final=[e for e in events if e["type"]=="final"]
        self.assertEqual(len(final),1)
        self.assertEqual(final[0]["run_state"],"interrupted")
        self.assertEqual(final[0]["acceptance"]["exit_code"],130)
        self.assertEqual(final[0]["groups"]["g"]["sessions_cancelled"],1)

    @unittest.skipUnless(os.name == "posix", "POSIX SIGINT subprocess test")
    async def test_cli_sigint_reports_partial_final(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"scenario.yaml"
            raw=copy.deepcopy(BASE)
            raw["server"]["url"]=f"http://127.0.0.1:{self.port}"
            raw["groups"][0]["paths"]=["/slow"]
            path.write_text(yaml.safe_dump(raw))
            proc=await asyncio.create_subprocess_exec(sys.executable,"-m",
                "glidephase_streamtester.cli",str(path),stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            try:
                await asyncio.wait_for(self.request_seen.wait(),2)
                proc.send_signal(signal.SIGINT)
                stdout,stderr=await asyncio.wait_for(proc.communicate(),8)
                self.assertEqual(stderr,b"")
                self.assertEqual(proc.returncode,130)
                finals=[json.loads(line) for line in stdout.splitlines() if json.loads(line)["type"]=="final"]
                self.assertEqual(len(finals),1)
                self.assertEqual(finals[0]["run_state"],"interrupted")
                self.assertEqual(finals[0]["groups"]["g"]["sessions_cancelled"],1)
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()

    async def test_group_failures_are_not_masked_by_other_groups(self):
        raw=copy.deepcopy(BASE)
        raw["server"]["url"]=f"http://127.0.0.1:{self.port}"
        raw["groups"]=[{**raw["groups"][0],"id":"good","paths":["/media"]},
                       {**raw["groups"][0],"id":"bad","paths":["/slow"]}]
        raw["test"]["request_timeout"]=.075
        r=await run(parse_config(raw))
        self.assertEqual(r["acceptance"]["groups"]["good"]["verdict"],"pass")
        self.assertEqual(r["acceptance"]["groups"]["bad"]["verdict"],"fail")
        self.assertEqual(r["acceptance"]["verdict"],"fail")

    async def test_blocking_telemetry_is_isolated_from_workload_deadline(self):
        def sink(event):
            if event["type"]=="periodic":
                time.sleep(.09)
        r=await run(self.config("/slow",test={"duration":.08},
                                acceptance={"max_run_overrun_seconds":.02}),sink)
        self.assertLess(r["deadline_overrun_seconds"],.02)
        self.assertGreaterEqual(r["reporting"]["max_sink_seconds"],.08)
        self.assertFalse(any(v["metric"]=="deadline_overrun_seconds" for v in r["acceptance"]["global_violations"]))

    async def test_broken_sink_is_not_retried(self):
        calls=[]
        def sink(event):
            calls.append(event["type"])
            raise OSError("unwritable report")
        with self.assertRaises(OSError):
            await run(self.config("/slow"),sink)
        self.assertEqual(calls,["periodic"])


if __name__ == "__main__":
    unittest.main()
