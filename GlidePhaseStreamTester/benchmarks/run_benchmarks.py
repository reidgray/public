# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Sequential loopback driver; psutil is an optional benchmarking-only dependency."""
import argparse
import csv
from dataclasses import asdict
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import psutil
import yaml
if __package__:
    from .plan import BITRATE, SCREEN, profiles, smoke, soak, sweep
else:
    from plan import BITRATE, SCREEN, profiles, smoke, soak, sweep

HERE = Path(__file__).resolve().parent


def write_json(path, obj):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def stop(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def sample(process):
    try:
        proc = psutil.Process(process.pid)
        with proc.oneshot():
            cpu = proc.cpu_times()
            data = {"cpu_seconds":cpu.user+cpu.system,"rss_bytes":proc.memory_info().rss}
            if hasattr(proc,"num_fds"):
                data["open_fds"] = proc.num_fds()
            return data
    except (psutil.Error,OSError):
        return None


def process_window(samples,name,start,end):
    selected = [s for s in samples if start <= s["monotonic_seconds"] <= end and s.get(name)]
    all_samples = [s[name] for s in samples if s.get(name)]
    cpu = None
    if len(selected)>=2:
        first,last=selected[0],selected[-1]
        elapsed=last["monotonic_seconds"]-first["monotonic_seconds"]
        if elapsed>0:
            cpu=100*(last[name]["cpu_seconds"]-first[name]["cpu_seconds"])/elapsed
    return {"cpu":cpu,
            "rss":max(s["rss_bytes"] for s in all_samples)/1024**2 if all_samples else None,
            "fds":max(s["open_fds"] for s in all_samples if "open_fds" in s)
                   if any("open_fds" in s for s in all_samples) else None,
            "samples":len(selected)}


def summarize(scenario,config,events,samples,exit_code,elapsed,diagnostics):
    row={**asdict(scenario),"name":scenario.name,"exit_code":exit_code,"process_wall_seconds":elapsed}
    if not events or events[-1].get("type")!="final" or sum(e.get("type")=="final" for e in events)!=1:
        return {**row,"screen_pass":False,"screen_reasons":["missing_or_duplicate_final_report"]}
    final=events[-1]; group=final["groups"]["media"]; health=final["generator_health"]
    begin=config["test"]["ramp_up"]+1; end=config["test"]["duration"]-1
    steady=[e["interval"] for e in events if e["interval"]["start_elapsed_seconds"]>=begin
            and e["interval"]["end_elapsed_seconds"]<=end]
    seconds=sum(s["duration_seconds"] for s in steady)
    mbps=sum(s["total_payload_bytes"] for s in steady)*8/seconds/1e6 if seconds else None
    rps=sum(s["groups"]["media"]["requests_completed"] for s in steady)/seconds if seconds else None
    # Same-host monotonic clocks: approximate the capture origin from the earliest
    # sink receipt minus workload elapsed and reported queue wait.
    origin=min(e["benchmark_sink_monotonic_seconds"]-e["elapsed_seconds"]-
               e["reporting"]["delivery_lag_seconds"] for e in events)
    window_start=steady[0]["start_elapsed_seconds"] if steady else begin
    window_end=steady[-1]["end_elapsed_seconds"] if steady else end
    gen=process_window(samples,"generator",origin+window_start,origin+window_end)
    srv=process_window(samples,"fixture",origin+window_start,origin+window_end)
    nominal=scenario.clients*BITRATE/1e6
    reconciled=(sum(e["interval"]["total_payload_bytes"] for e in events)==final["total_payload_bytes"]==
                group["bytes_received"] and sum(e["interval"]["groups"]["media"]["requests_completed"] for e in events)==group["requests_completed"])
    active_zero=all(group[k]==0 for k in ("active_clients","active_sessions","active_requests",
                                        "range_deadlines_pending","playback_outcomes_pending"))
    diag_loss=bool(diagnostics and (any(diagnostics.get(k) for k in (
           "periodic_dropped","periodic_discarded_for_critical","periodic_unavailable","periodic_unconfirmed",
           "delivery_failed","partial","schema_suppressed","projection_failed","worker_failed",
           "startup_failed","terminal_failed","timed_out","shutdown_failed")) or not diagnostics.get("closed")
           or not (diagnostics.get("terminal_delivered") or diagnostics.get("terminal_suppressed"))))
    reasons=[]
    def check(condition,reason):
        if not condition: reasons.append(reason)
    check(final["acceptance"]["verdict"]=="pass","workload_acceptance")
    check(exit_code==final["acceptance"]["exit_code"]==0,"process_status")
    check(final["run_state"]=="duration_elapsed","duration_not_reached")
    check(not final["workload_budget"]["stop_reasons"],"budget_stop")
    check(reconciled and active_zero,"measurement_reconciliation")
    check(group["peak_active_clients"]==scenario.clients,"concurrency_not_reached")
    check(seconds>=max(1.,(end-begin)*.75),"insufficient_steady_window")
    check(mbps is not None and mbps>=nominal*SCREEN["minimum_steady_payload_fraction"],"steady_payload_below_screen")
    for name,obs in (("generator",gen),("fixture",srv)):
        check(obs["cpu"] is not None and obs["cpu"]<=SCREEN[f"maximum_{name}_cpu_percent_one_core"],
              name+"_cpu_headroom")
    check(scenario.profile=="OFF" or diagnostics is not None,"missing_diagnostic_status")
    check(not diag_loss,"diagnostic_health")
    return {**row,"workload_verdict":final["acceptance"]["verdict"],"run_state":final["run_state"],
        "elapsed_seconds":final["elapsed_seconds"],"steady_window_seconds":seconds,"nominal_mbps":nominal,
        "steady_payload_mbps":mbps,"steady_payload_fraction":mbps/nominal if mbps is not None else None,
        "steady_requests_per_second":rps,"total_payload_bytes":final["total_payload_bytes"],
        "total_requests_completed":group["requests_completed"],"total_sessions_completed":group["sessions_completed"],
        "request_failures":group["requests_failed"],"session_failures":group["sessions_failed"],
        "request_cancellations":group["requests_cancelled"],"session_cancellations":group["sessions_cancelled"],
        "peak_active_clients":group["peak_active_clients"],"active_operations_zero":active_zero,
        "intervals_reconcile":reconciled,"budget_stop_reasons":final["workload_budget"]["stop_reasons"],
        "request_latency_p95_ms":group["latency"]["request"]["p95_ms"],
        "request_latency_sample_size":group["latency"]["request"]["sample_size"],
        "request_latency_approximate":group["latency"]["request"]["approximate_percentiles"],
        "startup_latency_p95_ms":group["latency"]["startup"]["p95_ms"],
        "startup_latency_max_ms":group["latency"]["startup"]["max_ms"],
        "startup_latency_approximate":group["latency"]["startup"]["approximate_percentiles"],
        "range_deadline_miss_ratio":group["range_deadline_miss_ratio"],"rebuffering_ratio":group["rebuffering_ratio"],
        "generator_loop_lag_p95_ms":health["event_loop_lag"]["p95_ms"],"generator_loop_lag_max_ms":health["event_loop_lag"]["max_ms"],
        "generator_probe_ticks_skipped":health["probe_ticks_skipped"],
        "generator_cpu_percent_full_workload":health["process_cpu_percent"],
        "generator_peak_rss_mib_lifetime":health["process_lifetime_peak_rss_bytes"]/1024**2 if health["process_lifetime_peak_rss_bytes"] else None,
        "generator_steady_cpu_percent":gen["cpu"],"generator_sampled_peak_rss_mib":gen["rss"],
        "generator_sampled_peak_fds":gen["fds"],"generator_steady_cpu_samples":gen["samples"],
        "fixture_steady_cpu_percent":srv["cpu"],"fixture_sampled_peak_rss_mib":srv["rss"],
        "fixture_sampled_peak_fds":srv["fds"],"fixture_steady_cpu_samples":srv["samples"],
        "overrun_seconds":final["deadline_overrun_seconds"],"primary_report_drops":final["reporting"]["periodic_dropped"],
        "primary_report_ticks_skipped":final["reporting"]["periodic_ticks_skipped"],
        "max_primary_capture_seconds":final["reporting"]["max_capture_seconds"],
        "max_primary_format_seconds":final["reporting"]["max_format_seconds"],
        "max_primary_sink_seconds":final["reporting"]["max_sink_seconds"],
        "diagnostic_status":diagnostics,"diagnostic_loss":diag_loss,"acceptance":final["acceptance"],
        "screen_pass":not reasons,"screen_reasons":reasons}


def run_case(scenario, root):
    directory = root / scenario.name
    directory.mkdir(exist_ok=False)
    ready = directory / "ready.json"
    fixture = generator = None
    samples = []
    timed_out = False
    try:
        with (directory / "fixture.stderr").open("x") as err, (
            directory / "generator.stderr"
        ).open("x") as gen_err:
            fixture = subprocess.Popen(
                [sys.executable, str(HERE / "fixture.py"), str(ready)],
                stdout=subprocess.DEVNULL,
                stderr=err,
            )
            until = time.monotonic() + 8
            while not ready.exists():
                if fixture.poll() is not None or time.monotonic() > until:
                    raise RuntimeError("Fixture failed to start")
                time.sleep(.025)

            port = json.loads(ready.read_text())["port"]
            config = scenario.config(port)
            (directory / "config.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
            generator_command = [
                sys.executable,
                str(HERE / "worker.py"),
                str(directory / "config.yaml"),
                scenario.profile,
                str(directory / "reports.jsonl"),
                str(directory / "diagnostics.json"),
                str(directory / "logs"),
            ]
            started = time.monotonic()
            generator = subprocess.Popen(
                generator_command, stdout=subprocess.DEVNULL, stderr=gen_err
            )
            deadline = started + scenario.duration + 20
            while generator.poll() is None:
                stamp = time.monotonic()
                samples.append({
                    "monotonic_seconds": stamp,
                    "generator": sample(generator),
                    "fixture": sample(fixture),
                })
                if stamp > deadline:
                    timed_out = True
                    stop(generator)
                    break
                if fixture.poll() is not None:
                    stop(generator)
                    raise RuntimeError("Fixture exited during workload")
                time.sleep(.25)
            exit_code = generator.wait()
            elapsed = time.monotonic() - started
    finally:
        # Both processes belong to this case. Never terminate another case or
        # an externally managed target.
        stop(generator)
        stop(fixture)
        write_json(directory / "process-samples.json", samples)

    try:
        events = [
            json.loads(line)
            for line in (directory / "reports.jsonl").read_text().splitlines()
            if line.strip()
        ]
    except (FileNotFoundError, json.JSONDecodeError):
        events = []
    diag_path = directory / "diagnostics.json"
    diag = json.loads(diag_path.read_text()) if diag_path.exists() else None
    result = summarize(scenario, config, events, samples, exit_code, elapsed, diag)
    if timed_out:
        result["screen_pass"] = False
        result["screen_reasons"].append("supervisor_timeout")
    write_json(directory / "summary.json", result)
    return result


def environment():
    try: affinity=len(os.sched_getaffinity(0))
    except AttributeError: affinity=None
    try:
        import resource
        nofile=list(resource.getrlimit(resource.RLIMIT_NOFILE))
    except ImportError: nofile=None
    import glidephase_streamtester
    deps={}
    for name in ("aiohttp","PyYAML","psutil","glidephase-logger"):
        try: deps[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: deps[name]=None
    try: model=next(line.split(":",1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name"))
    except (OSError,StopIteration): model=None
    return {"platform":platform.platform(),"architecture":platform.machine(),"cpu_model":model,
        "logical_cpus":os.cpu_count(),"affinity_cpus":affinity,"visible_memory_bytes":psutil.virtual_memory().total,
        "file_descriptor_limits":nofile,"python":platform.python_version(),"streamtester":glidephase_streamtester.__version__,
        "dependencies":deps,"observer_sample_interval_seconds":.25,"screen":SCREEN,"loopback_only":True}


def save_summary(root, results):
    write_json(root / "summary.json", results)
    structured = {key for row in results for key, value in row.items()
                  if isinstance(value, (dict, list))}
    columns = sorted({key for row in results for key in row if key not in structured})
    columns += ["screen_reasons", "budget_stop_reasons"]
    # Keep nested evidence in JSON. CSV is deliberately flat and spreadsheet-friendly.
    with (root / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in results:
            record = {key: value for key, value in row.items() if key in columns}
            for key in ("screen_reasons", "budget_stop_reasons"):
                record[key] = "; ".join(row.get(key, ()))
            writer.writerow(record)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite",choices=("smoke","sweep","profiles","soak"))
    parser.add_argument("--output",type=Path,required=True,help="New output directory")
    parser.add_argument("--soak-clients",type=int,choices=(16,64,256,512),default=256)
    parser.add_argument("--soak-mode",choices=("range","progressive"),default="range")
    args=parser.parse_args(); root=args.output.resolve(); root.mkdir(parents=True,exist_ok=False)
    plan={"smoke":smoke,"sweep":sweep,"profiles":profiles,"soak":lambda:soak(args.soak_clients,args.soak_mode)}[args.suite]()
    write_json(root/"environment.json",environment()); write_json(root/"plan.json",[asdict(s) for s in plan])
    results=[]
    for scenario in plan:
        print(f"START {scenario.name} duration={scenario.duration}s",flush=True)
        try: row=run_case(scenario,root)
        except Exception as exc:
            row={**asdict(scenario),"name":scenario.name,"screen_pass":False,"screen_reasons":["harness_error"],
                 "harness_error_type":type(exc).__name__}
            write_json(root/scenario.name/"summary.json",row)
        results.append(row); save_summary(root,results)
        print(f"END {scenario.name} screen={row['screen_pass']} Mbps={row.get('steady_payload_mbps')} "
              f"lag_max_ms={row.get('generator_loop_lag_max_ms')} reason={','.join(row['screen_reasons'])}",flush=True)
    return int(any(any(reason in r["screen_reasons"] for reason in ("harness_error","missing_or_duplicate_final_report","supervisor_timeout"))
                   for r in results))


if __name__=="__main__":
    raise SystemExit(main())
