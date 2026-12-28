"""Controlled exploratory workload screen: same 80 Mbps serialized loopback fixture, three profiles.
Run from repository root: PYTHONPATH=GlidePhaseStreamTester/src python Portfolio/tools/stream_profile_screen.py --output <new-path>
Requires StreamTester runtime dependencies. All targets are explicit IPv4 loopback.
"""
import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import platform
import re
import random
from unittest.mock import patch
import subprocess
import sys
import time

from aiohttp import web

LOW=500_000
MEDIUM=1_500_000
HIGH=2_500_000
MIX_WEIGHTS=(17,47,36)
MIX_RATES=(("light",LOW),("medium",MEDIUM),("heavy",HIGH))
RAMP=3.0
HEAVY_WINDOW=RAMP
MIX_REPEATS=3
SOURCE_URL="https://people.cs.umass.edu/~ramesh/Site/PUBLICATIONS_files/paper.pdf"
CAP=80_000_000
TIERS=(4,8,16,32,40,48,64,128,256)
PROFILE_ORDER=("light","mixed","heavy")
DURATION=5
STARTUP_LIMIT=500
LOOP_LIMIT=50
OBJECT_SECONDS=10
MEDIA_RANGE_SECONDS=0.5
RANGE=re.compile(r"bytes=(\d+)-(\d+)")

async def fixture(ready):
    # Ten seconds of deterministic bytes at each modeled bit rate, not a media codec.
    payloads={name:(bytes(range(256))*math.ceil(bps*OBJECT_SECONDS/8/256))[:bps*OBJECT_SECONDS//8]
              for name,bps in MIX_RATES}
    busy_until=0.
    async def media(request):
        nonlocal busy_until
        name=request.match_info["name"]
        if name not in payloads:return web.Response(status=404)
        payload=payloads[name]
        raw=RANGE.fullmatch(request.headers.get("Range",""))
        if raw is None:return web.Response(status=416,headers={"Content-Range":f"bytes */{len(payload)}"})
        first,last=map(int,raw.groups());last=min(last,len(payload)-1)
        if not 0<=first<=last:return web.Response(status=416,headers={"Content-Range":f"bytes */{len(payload)}"})
        body=payload[first:last+1]
        # One FIFO serial reservation per response on a shared, synthetic bandwidth budget.
        # Reservation time is simulated at application level; not a real NIC throughput claim.
        loop=asyncio.get_running_loop()
        busy_until=max(loop.time(),busy_until)+len(body)*8/CAP
        await asyncio.sleep(max(0.,busy_until-loop.time()))
        return web.Response(status=206,body=body,headers={"ETag":f'"profile-{name}-v1"',"Accept-Ranges":"bytes",
               "Content-Range":f"bytes {first}-{last}/{len(payload)}"})
    app=web.Application();app.router.add_get("/{name}.bin",media)
    runner=web.AppRunner(app,access_log=None,shutdown_timeout=.1);await runner.setup()
    site=web.TCPSite(runner,"127.0.0.1",0);await site.start()
    port=site._server.sockets[0].getsockname()[1]
    tmp=ready.with_suffix(".tmp");tmp.write_text(json.dumps({"port":port}));tmp.replace(ready)
    await asyncio.Event().wait()

def mixed_counts(n):
    """Nearest integer apportionment with at least one client in each class."""
    if n < 3: raise ValueError("Mixed workload needs at least three clients")
    quotas = [n*w/100 for w in MIX_WEIGHTS]
    counts = [max(1, math.floor(q)) for q in quotas]
    while sum(counts) < n:
        i = max(range(3), key=lambda j: quotas[j]-counts[j])
        counts[i] += 1
    while sum(counts) > n:
        i = max((j for j in range(3) if counts[j]>1), key=lambda j: counts[j]-quotas[j])
        counts[i] -= 1
    return counts

def configuration(profile,n,port,seed=42):
    split=[("light",n,LOW)] if profile=="light" else [("heavy",n,HIGH)] if profile=="heavy" else [(name,count,bps) for (name,bps),count in zip(MIX_RATES,mixed_counts(n))]
    return {"test":{"duration":DURATION,"ramp_up":RAMP,"statistics_interval":.5,
                   "request_timeout":3.0,"seed":seed,"max_clients":n,"max_requests":100000,
                   "max_payload_bytes":256*1024**2,"max_inflight_read_bytes":64*1024**2,
                   "request_rate_per_second":10000,"request_burst":2048,"max_failures":n+10,
                   "health_sample_interval":.02,"report_queue_capacity":4},
            "server":{"url":f"http://127.0.0.1:{port}"},
            "groups":[{"id":name,"clients":count,"paths":[f"/{name}.bin"],"mode":"range",
                       "media_bitrate_bps":bps,"range_bytes":int(bps*MEDIA_RANGE_SECONDS/8),"startup_buffer_seconds":.25,
                       "max_buffer_seconds":.75,"max_session_bytes":bps*OBJECT_SECONDS//8,
                       "iterations":0,"session_delay":.05,"playback_completion":"realtime"}
                      for name,count,bps in split],
            "acceptance":{"max_session_failure_ratio":0,"max_request_failure_ratio":0,
                          "max_range_deadline_miss_ratio":.01,"max_rebuffering_ratio":.01,
                          "max_startup_latency_ms":STARTUP_LIMIT,"max_event_loop_lag_ms":LOOP_LIMIT,
                          "max_run_overrun_seconds":.5,"max_dropped_periodic_reports":0,
                          "min_playback_started_ratio":1,"min_completed_sessions":0,
                          "allow_duration_cancellations":True}}

def write_json(path,obj):
    p=path.with_suffix(path.suffix+".tmp")
    p.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n");p.replace(path)

async def run_case(profile,n,root,repeat=0):
    # Import here so the fixture process does not import the generator.
    from glidephase_streamtester.config import parse_config
    from glidephase_streamtester import engine
    target=root/f"{profile}-{n}-r{repeat+1}";target.mkdir()
    ready=target/"ready.json"
    proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--fixture",str(ready)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        deadline=time.monotonic()+5
        while not ready.exists():
            if proc.poll() is not None:raise RuntimeError("Fixture exited: "+proc.stderr.read().decode(errors="replace")[:500])
            if time.monotonic()>deadline:raise TimeoutError("Fixture not ready")
            await asyncio.sleep(.025)
        port=json.loads(ready.read_text())["port"]
        seed=42+n*100+repeat
        cfg=configuration(profile,n,port,seed);write_json(target/"config.json",cfg)
        records=[]
        scheduled={}
        dispatched={}
        original=engine.run_client
        if profile=="mixed":
            rng=random.Random(seed)
            scheduled={i:rng.uniform(0,HEAVY_WINDOW) for i in range(mixed_counts(n)[2])}

        async def stagger(http, config, group, index, group_index, stats, start, stop, budget, adapter):
            if profile=="mixed" and group.id=="heavy":
                offset=scheduled[index]
                await asyncio.sleep(max(0,start+offset-time.monotonic()))
                dispatched[index]=time.monotonic()-start
                # Preserve the core client's session machinery; offset its own deterministic ramp.
                start += offset-config.test.ramp_up*index/group.clients
            return await original(http,config,group,index,group_index,stats,start,stop,budget,adapter)

        with patch.object(engine,"run_client",stagger):
            final=await asyncio.wait_for(engine.run(parse_config(cfg),lambda event:records.append(event)),timeout=DURATION+8)
        write_json(target/"final.json",final)
        groups=[]
        for gid,g in final["groups"].items():
            groups.append({"id":gid,"peak":g["peak_active_clients"],"started":g["sessions_started"],
              "playback_started":g["playback_started"],"startup_max_ms":g["latency"]["startup"]["max_ms"],
              "startup_p95_ms":g["latency"]["startup"]["p95_ms"],"requests_started":g["requests_started"],"requests_completed":g["requests_completed"],"request_failures":g["requests_failed"],
              "session_failures":g["sessions_failed"],"rebuffering_ratio":g["rebuffering_ratio"],
              "range_deadline_miss_ratio":g["range_deadline_miss_ratio"],
              "mean_payload_mbps":g["mean_payload_mbps"],"accounted":g["active_clients"]==0 and g["active_sessions"]==0 and g["active_requests"]==0})
        maxes=[g["startup_max_ms"] for g in groups if g["startup_max_ms"] is not None]
        all_started=all(g["playback_started"]==g["started"] and g["started"]>=g["peak"] for g in groups)
        reached=sum(g["peak"] for g in groups)==n
        # Deliberately do not turn a missing/censored startup into an acceptable latency.
        playback_ok=all(g["request_failures"]==0 and g["session_failures"]==0 and g["accounted"] and g["rebuffering_ratio"] is not None and g["rebuffering_ratio"]<=.01 and g["range_deadline_miss_ratio"] is not None and g["range_deadline_miss_ratio"]<=.01 for g in groups)
        return {"profile":profile,"clients":n,"repeat":repeat+1,"seed":seed,"group_clients":{g["id"]:g["clients"] for g in cfg["groups"]},"heavy_starts":[{"client":i,"planned_s":offset,"dispatch_s":dispatched.get(i)} for i,offset in sorted(scheduled.items())],"nominal_mbps":sum(x["clients"]*x["media_bitrate_bps"] for x in cfg["groups"])/1e6,
                "max_startup_ms":max(maxes) if maxes else None,"all_started":all_started,"target_concurrency_reached":reached,
                "latency_target_met":bool(maxes and max(maxes)<=STARTUP_LIMIT and all_started and reached),
                "startup_playback_target_met":bool(maxes and max(maxes)<=STARTUP_LIMIT and all_started and reached and playback_ok),"verdict":final["acceptance"]["verdict"],"loop_max_ms":final["generator_health"]["event_loop_lag"]["max_ms"],
                "groups":groups,"acceptance":final["acceptance"],"run_state":final["run_state"]}
    finally:
        proc.terminate()
        try: await asyncio.to_thread(proc.wait,3)
        except subprocess.TimeoutExpired:proc.kill();await asyncio.to_thread(proc.wait,3)
        proc.stderr.close()

async def screen(root,smoke=False,tiers=None):
    tiers=(8,) if smoke else tuple(tiers or TIERS)
    root.mkdir(parents=True,exist_ok=False)
    from glidephase_streamtester import __version__ as version
    info={"scope":"exploratory same-host serialized byte-range fixture, not production capacity",
          "source_version":version,"profiles":{"light_bps":LOW,"medium_bps":MEDIUM,"heavy_bps":HIGH,"mixed_client_weights_pct":dict(zip(("light","medium","heavy"),MIX_WEIGHTS))},
          "mixed_basis":{"source":"Krishnappa, Zink & Sitaraman (MMSys 2015), Fig. 2(b), June 2014 Akamai CDN segment request CDF","url":SOURCE_URL,"approx_cdf_cutoffs_mbps":[1.25,2.0],"approx_cdf_percent":[17,64],"interpretation":"Approximate segment-request distribution mapped to fixed-rate virtual client counts with equal 0.5-second media chunks; realized request mix varies with start times and playback. Not current traffic or exact ABR replay."},
          "mixed_heavy_start_window_s":HEAVY_WINDOW,"mixed_repetitions":MIX_REPEATS,"selection":"First seeded repetition plotted; other mixed repetitions retained for sensitivity.",
          "shaped_mbps":CAP/1e6,"duration_s":DURATION,"ramp_s":RAMP,"media_range_s":MEDIA_RANGE_SECONDS,"range_bytes_by_rate":{name:int(bps*MEDIA_RANGE_SECONDS/8) for name,bps in MIX_RATES},
          "startup_buffer_s":.25,"startup_limit_ms":STARTUP_LIMIT,"loop_max_limit_ms":LOOP_LIMIT,
          "tiers":list(tiers),"pure_repetitions":1,"python":platform.python_version(),"platform":platform.platform()}
    write_json(root/"environment.json",info)
    results=[]; repeats=[]
    for n in tiers:
        for profile in (PROFILE_ORDER if (TIERS.index(n)%2==0) else PROFILE_ORDER[::-1]):
            print("START",profile,n,flush=True)
            row=await run_case(profile,n,root)
            results.append(row);write_json(root/"results.json",{"experiment":info,"results":results,"mixed_additional_trials":repeats})
            print("RESULT",profile,n,"startup",row["max_startup_ms"],"all_started",row["all_started"],"verdict",row["verdict"],flush=True)
    if not smoke:
        for rep in range(1,MIX_REPEATS):
            for n in tiers:
                print("START mixed",n,"repetition",rep+1,flush=True)
                row=await run_case("mixed",n,root,rep);repeats.append(row)
                write_json(root/"results.json",{"experiment":info,"results":results,"mixed_additional_trials":repeats})
                print("RESULT mixed",n,"repetition",rep+1,"target",row["startup_playback_target_met"],flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--fixture",type=Path);p.add_argument("--output",type=Path);p.add_argument("--smoke",action="store_true");p.add_argument("--tiers",nargs="+",type=int,choices=TIERS);a=p.parse_args()
    if a.fixture:asyncio.run(fixture(a.fixture))
    elif a.output:asyncio.run(screen(a.output,a.smoke,a.tiers))
    else:p.error("--output is required")
