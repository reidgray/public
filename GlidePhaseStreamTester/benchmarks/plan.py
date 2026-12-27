# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Fixed, bounded loopback scenarios and prespecified screening criteria."""
from dataclasses import dataclass
import math

OBJECT_BYTES = 512 * 1024
BITRATE = 2_000_000
PROFILES = ("OFF", "STANDARD", "DEVELOPMENT", "PRODUCTION", "FATAL_ONLY")
TIERS = (16, 64, 256, 512, 1024)
DURATION = 10
SCREEN = {"minimum_steady_payload_fraction": .80,
          "maximum_generator_cpu_percent_one_core": 90.,
          "maximum_fixture_cpu_percent_one_core": 90.,
          "maximum_event_loop_lag_ms": 50.,
          "maximum_run_overrun_seconds": .5,
          "maximum_range_deadline_miss_ratio": .01,
          "maximum_rebuffering_ratio": .01,
          "maximum_startup_latency_ms": 500.,
          "maximum_primary_report_drops": 0}


@dataclass(frozen=True, slots=True)
class Scenario:
    suite: str
    mode: str
    clients: int
    profile: str
    repeat: int
    duration: int

    @property
    def name(self):
        return f"{self.suite}-{self.mode}-{self.clients:04d}-{self.profile.lower()}-r{self.repeat}"

    def config(self, port):
        if self.mode not in ("progressive", "range") or self.profile not in PROFILES:
            raise ValueError("Unsupported benchmark mode/profile")
        if not 1 <= self.clients <= 1024 or not 5 <= self.duration <= 60 or not 1 <= port <= 65535:
            raise ValueError("Benchmark limits exceeded")
        demand = self.clients * BITRATE * self.duration / 8
        budget = min(8 * 1024**3, math.ceil(demand * 2 + 2 * self.clients * OBJECT_BYTES))
        return {
            "test": {"duration": self.duration, "ramp_up": min(2, self.duration/4),
                     "statistics_interval": .5, "request_timeout": 3, "seed": 42,
                     "max_clients": self.clients, "max_requests": min(500_000, max(1000,math.ceil(budget/65536)*2)),
                     "max_payload_bytes": budget, "max_inflight_read_bytes": 64*1024**2,
                     "request_rate_per_second": 10000, "request_burst": 2048,
                     "max_failures": 100, "health_sample_interval": .02,
                     "report_queue_capacity": 4, "report_flush_timeout": 5},
            "server": {"url": f"http://127.0.0.1:{port}"},
            "groups": [{"id": "media", "clients": self.clients, "paths": ["/media.bin"],
                        "mode": self.mode, "media_bitrate_bps": BITRATE, "range_bytes": 65536,
                        "startup_buffer_seconds": .25, "max_buffer_seconds": .75,
                        "max_session_bytes":OBJECT_BYTES, "iterations":0, "session_delay":.05,
                        "playback_completion":"realtime"}],
            "acceptance": {"allow_duration_cancellations":True,"min_completed_sessions":self.clients,
                "max_session_failure_ratio":0,"max_request_failure_ratio":0,
                "max_range_deadline_miss_ratio":SCREEN["maximum_range_deadline_miss_ratio"],
                "max_rebuffering_ratio":SCREEN["maximum_rebuffering_ratio"],
                "max_startup_latency_ms":SCREEN["maximum_startup_latency_ms"],
                "max_event_loop_lag_ms":SCREEN["maximum_event_loop_lag_ms"],
                "max_run_overrun_seconds":SCREEN["maximum_run_overrun_seconds"],
                "max_dropped_periodic_reports":SCREEN["maximum_primary_report_drops"]}}


def sweep():
    return [Scenario("sweep", mode, clients, "OFF", rep, DURATION) for clients in TIERS
            for rep in (1,2) for mode in (("progressive","range") if rep==1 else ("range","progressive"))]


def profiles():
    return [Scenario("profile","range",256,profile,rep,DURATION)
            for rep,order in ((1,PROFILES),(2,tuple(reversed(PROFILES)))) for profile in order]


def smoke():
    return [Scenario("smoke","range",16,"OFF",1,8)]


def soak(clients, mode):
    return [Scenario("soak",mode,clients,"STANDARD",1,60)]
