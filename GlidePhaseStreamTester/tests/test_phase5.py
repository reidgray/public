# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Verify benchmark plan safety and independent measurement calculations."""
import copy
import unittest

from benchmarks.plan import Scenario, profiles, smoke, soak, sweep
from glidephase_streamtester.config import parse_config
from glidephase_streamtester.metrics import Stats

try:
    from benchmarks.run_benchmarks import process_window, summarize
    HAS_OBSERVER = True
except ImportError as exc:
    if exc.name != "psutil":
        raise
    HAS_OBSERVER = False


class BenchmarkPlanTests(unittest.TestCase):
    def test_plan_is_bounded_valid_and_loopback_only(self):
        cases = sweep()+profiles()+smoke()+soak(512,"range")
        self.assertEqual(len(sweep()),20)
        self.assertEqual(len(profiles()),10)
        self.assertEqual(len({s.name for s in cases}),len(cases))
        for case in cases:
            with self.subTest(case=case.name):
                cfg=parse_config(case.config(8888))
                self.assertEqual(cfg.origin,"http://127.0.0.1:8888")
                self.assertLessEqual(cfg.test.max_clients,1024)
                self.assertLessEqual(cfg.test.duration,60)
                self.assertLessEqual(cfg.test.max_payload_bytes,8*1024**3)
                self.assertLessEqual(cfg.test.max_requests,500_000)
                self.assertEqual(cfg.groups[0].playback_completion,"realtime")
                self.assertTrue(cfg.acceptance.allow_duration_cancellations)

    def test_plan_rejects_out_of_bounds_values(self):
        for case in (Scenario("x","range",1025,"OFF",1,10),Scenario("x","range",1,"OFF",1,61),
                     Scenario("x","unsupported",1,"OFF",1,10),Scenario("x","range",1,"X",1,10)):
            with self.subTest(case=case),self.assertRaises(ValueError):
                case.config(8888)


@unittest.skipUnless(HAS_OBSERVER,"optional psutil benchmark observer not installed")
class BenchmarkSummaryTests(unittest.TestCase):
    def setUp(self):
        self.case=Scenario("test","progressive",16,"OFF",1,10)
        self.config=self.case.config(8888)
        stats=Stats(1)
        stats.bytes_received=40_000_000
        stats.requests_started=stats.requests_completed=80
        stats.sessions_started=stats.sessions_completed=80
        stats.playback_completed_observed=stats.playback_started=80
        stats.peak_active_clients=16
        group=stats.snapshot(10)
        health={"event_loop_lag":{"p95_ms":1,"max_ms":3},
                "probe_ticks_skipped":0,"process_cpu_percent":40,
                "process_lifetime_peak_rss_bytes":40*1024**2}
        report={"delivery_lag_seconds":0,"periodic_dropped":0,"periodic_ticks_skipped":0,
                "max_capture_seconds":.001,"max_format_seconds":.001,"max_sink_seconds":.001}
        self.events=[]
        for start,end,requests in ((0,3,24),(3,9,48),(9,10,8)):
            event={"type":"periodic" if end<10 else "final","elapsed_seconds":end,
                   "benchmark_sink_monotonic_seconds":100+end,"reporting":dict(report),
                   "interval":{"start_elapsed_seconds":start,"end_elapsed_seconds":end,
                     "duration_seconds":end-start,"total_payload_bytes":(end-start)*4_000_000,
                     "groups":{"media":{"requests_completed":requests}}}}
            self.events.append(event)
        self.events[-1].update(groups={"media":group},generator_health=health,
            acceptance={"verdict":"pass","exit_code":0},run_state="duration_elapsed",
            workload_budget={"stop_reasons":[]} ,total_payload_bytes=40_000_000,deadline_overrun_seconds=0)
        self.samples=[{"monotonic_seconds":100+t,
                       "generator":{"cpu_seconds":.4*t,"rss_bytes":1024**2,"open_fds":16},
                       "fixture":{"cpu_seconds":.2*t,"rss_bytes":2*1024**2,"open_fds":17}}
                      for t in range(11)]

    def result(self,events=None,samples=None,exit_code=0):
        return summarize(self.case,self.config,self.events if events is None else events,
                         self.samples if samples is None else samples,exit_code,10.5,None)

    def test_steady_payload_and_reconciliation(self):
        result=self.result()
        self.assertTrue(result["screen_pass"],result["screen_reasons"])
        self.assertEqual(result["steady_window_seconds"],6)
        self.assertEqual(result["steady_payload_mbps"],32)
        self.assertAlmostEqual(result["generator_steady_cpu_percent"],40)
        self.assertAlmostEqual(result["fixture_steady_cpu_percent"],20)
        self.assertTrue(result["intervals_reconcile"])

    def test_missing_final_and_unreconciled_bytes_fail(self):
        self.assertIn("missing_or_duplicate_final_report",self.result(events=self.events[:-1])["screen_reasons"])
        events=copy.deepcopy(self.events)
        events[0]["interval"]["total_payload_bytes"]-=1
        self.assertIn("measurement_reconciliation",self.result(events=events)["screen_reasons"])

    def test_cpu_headroom_is_separate_from_workload_acceptance(self):
        samples=copy.deepcopy(self.samples)
        for s in samples:
            s["fixture"]["cpu_seconds"]=s["monotonic_seconds"]-100
        result=self.result(samples=samples)
        self.assertEqual(result["workload_verdict"],"pass")
        self.assertIn("fixture_cpu_headroom",result["screen_reasons"])
        self.assertFalse(result["screen_pass"])

    def test_observer_missing_samples_not_treated_as_zero(self):
        self.assertIsNone(process_window([],"generator",1,2)["cpu"])
        result=self.result(samples=[])
        self.assertIn("generator_cpu_headroom",result["screen_reasons"])
        self.assertIn("fixture_cpu_headroom",result["screen_reasons"])


if __name__=="__main__":
    unittest.main()
