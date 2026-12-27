# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Idle same-host event-loop control: no workload, server, reporter or diagnostics."""
import argparse
import asyncio
import json
from pathlib import Path
import time

from glidephase_streamtester.health import HealthProbe


async def probe(duration):
    start=time.monotonic()
    health=HealthProbe(start,.02,42)
    monitor=asyncio.create_task(health.sample())
    try:
        await asyncio.sleep(duration)
    finally:
        now=time.monotonic()
        health.observe_due(now)
        monitor.cancel()
        await asyncio.gather(monitor,return_exceptions=True)
    result=health.capture(now)
    result["event_loop_lag"]=result["event_loop_lag"].summary()
    return {"configured_duration_seconds":duration,"elapsed_seconds":now-start,
            "screen_lag_limit_ms":50.0,"health":result,
            "lag_screen_pass":result["event_loop_lag"]["max_ms"] is not None
                and result["event_loop_lag"]["max_ms"]<=50}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration",type=int,choices=(30,60),default=30)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists(): parser.error("Output must be new")
    result=asyncio.run(probe(args.duration))
    with args.output.open("x") as stream:
        print(json.dumps(result,indent=2,allow_nan=False),file=stream)
    print("IDLE lag max(ms):",result["health"]["event_loop_lag"]["max_ms"],
          "screen:",result["lag_screen_pass"],flush=True)
