# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Execute and verify the cookbook, using only fresh loopback fixtures.

A recipe passes when its observed outcomes match the specified contract,
including deliberately failing workloads. Output directories must be new.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback
import yaml

from compare_runs import read_final
from make_certificate import make_certificate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON = sys.executable
CLI = [PYTHON, "-m", "glidephase_streamtester.cli"]
NAMES = ["First HTTP test","HTTPS verification","Progressive streaming","Byte ranges",
         "Mixed workloads","Gradual ramp","Peak concurrency","Sustained workload",
         "Playback starvation","Acceptance testing","Generator calibration",
         "Failure and recovery","Resource protection","Production diagnostics",
         "Fatal-only diagnostics","Regression comparison"]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False)+"\n", encoding="utf-8")


def execute(argv, directory, name="command", env=None, timeout=30, expected=0):
    with (directory/f"{name}.stdout").open("wb") as out, (directory/f"{name}.stderr").open("wb") as err:
        result = subprocess.run(argv, cwd=ROOT, env=env, stdout=out, stderr=err, timeout=timeout)
    write_json(directory/f"{name}.exit.json", {"expected":expected, "actual":result.returncode})
    require(result.returncode == expected,
            f"{name}: exit {result.returncode}, expected {expected}; see {directory}")
    return result.returncode


@contextmanager
def fixture(directory, tls=False):
    with tempfile.TemporaryDirectory(prefix="glidephase-cookbook-") as tmp:
        tmp = Path(tmp)
        ready = tmp/"ready"
        command = [PYTHON, str(HERE/"fixture.py"), "--port", "0", "--ready-file", str(ready)]
        cert = None
        if tls:
            cert,key = make_certificate(tmp/"tls")
            command += ["--tls-cert",str(cert),"--tls-key",str(key)]
        with (directory/"fixture.stdout").open("wb") as out, (directory/"fixture.stderr").open("wb") as err:
            proc = subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=err)
            try:
                deadline=time.monotonic()+8
                while not ready.exists() or not ready.read_text().strip():
                    require(proc.poll() is None and time.monotonic()<deadline, "Fixture did not become ready")
                    time.sleep(.02)
                yield ready.read_text().strip(), cert
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=3)


def reconcile(report, directory):
    events=[json.loads(line) for line in (directory/"reports.jsonl").read_text().splitlines()]
    require(sum(e["interval"]["total_payload_bytes"] for e in events)==report["total_payload_bytes"],
            "Delivered interval bytes do not reconcile")
    budget=report["workload_budget"]
    require(sum(g["requests_started"] for g in report["groups"].values()) == budget["requests_admitted"],
            "Request admissions do not reconcile")
    require(sum(g["bytes_received"]+g["validation_bytes"] for g in report["groups"].values())
            ==budget["application_bytes_read"],"Application reads do not reconcile")
    for row in report["groups"].values():
        require(all(row[k]==0 for k in ("active_clients","active_requests","active_sessions",
                "range_deadlines_pending","playback_outcomes_pending")), "Active or pending work remains")
        for prefix in ("sessions","requests"):
            total=sum(row[f"{prefix}_{state}"] for state in
                      ("completed","failed","cancelled","byte_limited","budget_limited","internal_error"))
            require(total==row[f"{prefix}_started"], f"{prefix} accounting mismatch")
    require(report["reporting"]["periodic_dropped"]==0,"Periodic report dropped")


def workload(root, name, *, expected=0, label=None, tls=False, trusted=False, flags=(), validate=False):
    directory=root/(label or name)
    directory.mkdir()
    with fixture(directory, tls) as (origin,cert):
        data=yaml.safe_load((HERE/(name+".yaml")).read_text())
        data["server"]["url"]=origin
        cfg=directory/"config.yaml"
        cfg.write_text(yaml.safe_dump(data,sort_keys=False))
        env=os.environ.copy()
        if tls:
            env.pop("SSL_CERT_FILE",None)
            env.pop("SSL_CERT_DIR",None)
            if trusted:
                env["SSL_CERT_FILE"]=str(cert)
        argv=CLI+[str(cfg)]+list(flags)
        if validate:
            execute(argv+["--validate"],directory,env=env,expected=expected)
            require(not (directory/"reports.jsonl").exists(), "Validation emitted report")
            return None
        execute(argv+["--output",str(directory/"reports.jsonl")],directory,env=env,expected=expected)
        require(not (directory/"command.stdout").stat().st_size,"Stdout was contaminated")
        report=read_final(directory/"reports.jsonl")
        require(report["acceptance"]["exit_code"]==expected,"CLI/final verdict mismatch")
        reconcile(report,directory)
        write_json(directory/"case-summary.json", {"exit_code":expected,"run_state":report["run_state"],
                   "verdict":report["acceptance"]["verdict"],"elapsed_seconds":report["elapsed_seconds"],
                   "groups":{k:{f:v[f] for f in ("sessions_completed","sessions_failed","requests_completed",
                       "requests_failed","bytes_received","peak_active_clients","stalled_seconds",
                       "rebuffering_ratio","errors","http_statuses","latency")} for k,v in report["groups"].items()},
                   "budget":report["workload_budget"]})
        return report


def media(report):
    return report["groups"]["media"]


def completed(report, sessions, requests=None):
    row=media(report)
    require(row["sessions_completed"]==sessions and row["sessions_failed"]==0,"Wrong completed session count")
    require(row["bytes_received"]==sessions*524288,"Incorrect delivered payload")
    if requests is not None:
        require(row["requests_completed"]==requests,"Wrong completed request count")
    return row


def violations(report):
    return {v["metric"] for g in report["acceptance"]["groups"].values() for v in g["violations"]}


def run_recipe(number, root):
    if number == 1:
        row=completed(workload(root,"01-first-http"),1,1)
        require(row["http_statuses"].get("200")==1,"Missing HTTP 200")
    elif number == 2:
        rejected=media(workload(root,"02-https",label="untrusted",tls=True,expected=1))
        require(rejected["requests_failed"]==1 and rejected["bytes_received"]==0
                and any("Certificate" in e for e in rejected["errors"]), "Untrusted certificate was not rejected")
        completed(workload(root,"02-https",label="trusted",tls=True,trusted=True),1,1)
    elif number == 3:
        row=completed(workload(root,"03-progressive"),1,1)
        require(row["hash_verified"]==1 and row["playback_completed_observed"]==1,
                "Digest/observed playback missing")
    elif number == 4:
        row=completed(workload(root,"04-byte-range"),1,8)
        require(row["http_statuses"].get("206")==8 and row["hash_verified"]==1
                and row["range_deadlines_resolved"]>0,"Range or integrity evidence missing")
    elif number == 5:
        report=workload(root,"05-mixed")
        for name,requests in [("progressive",2),("range",16)]:
            row=report["groups"][name]
            require(row["sessions_completed"]==2 and row["requests_completed"]==requests
                    and row["bytes_received"]==1048576,"Mixed cohort did not finish")
    elif number in (6,7,8):
        name={6:"06-ramp",7:"07-peak",8:"08-sustained"}[number]
        report=workload(root,name)
        row=media(report)
        require(row["peak_active_clients"]=={6:8,7:32,8:4}[number],"Peak concurrency mismatch")
        if number == 6:
            events=[json.loads(x) for x in (root/name/"reports.jsonl").read_text().splitlines()]
            require(any(0<media(e)["clients_started"]<8 for e in events[:-1]),"No staggered admissions observed")
        elif number == 7:
            completed(report,32,32)
            require(row["playback_completed_observed"]==32,"Real-time drain incomplete")
        else:
            require(report["elapsed_seconds"]>=11.9 and row["sessions_completed"]>=12
                    and row["playback_completed_observed"]>=12,"Sustained workload evidence missing")
    elif number == 9:
        report=workload(root,"09-starvation",expected=1)
        row=completed(report,1,1)
        require(row["stall_events"]>=1 and row["stalled_seconds"]>0.3
                and "rebuffering_ratio" in violations(report),"Expected starvation threshold failure missing")
    elif number == 10:
        completed(workload(root,"10-accept-pass"),1,1)
        report=workload(root,"10-accept-fail",expected=1)
        completed(report,1,1)
        require("startup_latency_max_ms" in violations(report),"Expected startup violation missing")
    elif number == 11:
        execute([PYTHON,str(ROOT/"benchmarks/run_benchmarks.py"),"smoke","--output",str(root/"benchmark")],
                root,"benchmark",timeout=45)
        execute([PYTHON,str(ROOT/"benchmarks/verify_results.py"),str(root/"benchmark")],root,"verify")
        rows=json.loads((root/"benchmark/summary.json").read_text())
        require(len(rows)==1,"Unexpected benchmark case count")
        row=rows[0]
        require(row["exit_code"]==0 and row["workload_verdict"]=="pass" and row["active_operations_zero"]
                and row["intervals_reconcile"] and row["total_requests_completed"]>0
                and row["generator_steady_cpu_samples"]>0,"Capacity evidence incomplete")
        return {"screen_pass":row["screen_pass"],"screen_reasons":row["screen_reasons"],
                "steady_payload_mbps":row["steady_payload_mbps"]}
    elif number == 12:
        for name, expected_error in [("12-timeout","Timeout"),("12-malformed-range","range"),("12-truncated","Payload")]:
            row=media(workload(root,name,expected=1))
            require(row["requests_failed"]==1 and row["sessions_failed"]==1 and row["sessions_completed"]==0
                    and any(expected_error.lower() in e.lower() for e in row["errors"]),
                    f"{name}: specific failure evidence absent: {row['errors']}")
        row=media(workload(root,"12-recover"))
        server_events=[json.loads(s) for s in (root/"12-recover/fixture.stdout").read_text().splitlines()
                       if s.startswith("{")]
        require(row["http_statuses"].get("503")==1 and row["sessions_failed"]==1 and row["sessions_completed"]>=1
                and server_events and server_events[0]["seconds_since_first"]>=.28,"Recovery/backoff not observed")
    elif number == 13:
        report=workload(root,"13-request-limit",expected=3)
        require(report["workload_budget"]["requests_admitted"]==3
                and "request_limit" in report["workload_budget"]["stop_reasons"]
                and report["elapsed_seconds"]>=.95,"Request/rate ceiling mismatch")
        report=workload(root,"13-byte-limit",expected=3)
        require(report["workload_budget"]["application_bytes_read"]==100000
                and "payload_limit" in report["workload_budget"]["stop_reasons"],"Byte limit mismatch")
        workload(root,"13-client-limit",expected=2,validate=True)
        report=workload(root,"13-failure-limit",expected=1)
        require(report["workload_budget"]["failed_requests"]==1
                and "failure_limit" in report["workload_budget"]["stop_reasons"],"Failure stop mismatch")
    elif number == 14:
        for profile,level,label in (("DEVELOPMENT","DEBUG","development"),("PRODUCTION","INFO","production-info"),
                                    ("PRODUCTION","CRITICAL","production-default")):
            logdir=root/label/"logs"
            report=workload(root,"14-diagnostics",label=label,flags=("--log-profile",profile,
                     "--log-level",level,"--log-dir",str(logdir),"--log-max-lines","100","--log-max-files","3"))
            require(media(report)["sessions_completed"]>0,"Diagnostic workload did not complete")
            logs=[p for p in logdir.rglob("*") if p.is_file()]
            if level=="CRITICAL":
                require(logdir.is_dir() and not logs,"Default production profile should have no routine files")
                continue
            require(0<len(logs)<=3,"Missing or excessive retained diagnostic files")
            content="".join(p.read_text() for p in logs)
            require("ST-190" in content,"Missing terminal diagnostics")
            if profile=="DEVELOPMENT":
                require("ST-100" in content,"Missing startup diagnostics")
    elif number == 15:
        logdir=root/"normal"/"logs"
        completed(workload(root,"15-fatal-only",label="normal",flags=("--log-profile","FATAL_ONLY",
                           "--log-dir",str(logdir))),1,1)
        require(not logdir.exists() and (root/"normal/command.stderr").stat().st_size==0,
                "Fatal-only emitted normal-run diagnostics")
        directory=root/"fatal-probe"
        directory.mkdir()
        with fixture(directory) as (origin,_):
            data=yaml.safe_load((HERE/"15-fatal-only.yaml").read_text())
            data["server"]["url"]=origin
            cfg=directory/"config.yaml"
            cfg.write_text(yaml.safe_dump(data))
            execute([PYTHON,str(HERE/"fatal_probe.py"),str(cfg),"--log-dir",str(directory/"logs")],
                    directory,expected=2)
        err=(directory/"command.stderr").read_text()
        require("ST-491" in err and "CRITICAL" in err and not (directory/"logs").exists(),"Fatal-only delivery missing")
    elif number == 16:
        baseline=workload(root,"16-baseline")
        candidate=workload(root,"16-candidate")
        completed(baseline,3,3)
        completed(candidate,3,3)
        a=root/"16-baseline/reports.jsonl"
        b=root/"16-candidate/reports.jsonl"
        compare_cmd=[PYTHON,str(HERE/"compare_runs.py")]
        execute(compare_cmd+[str(a),str(a),"--max-startup-increase-ms","200"],root,"control")
        execute(compare_cmd+[str(a),str(b),"--max-startup-increase-ms","200"],root,"regression",expected=1)
        comparison=json.loads((root/"regression.stdout").read_text())
        return {"startup_increase_ms":comparison["groups"]["media"]["increase_ms"]}
    return {}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--recipe",type=int,choices=range(1,17),action="append")
    args=p.parse_args()
    selected=sorted(set(args.recipe or range(1,17)))
    root=args.output.resolve()
    root.mkdir(parents=True,exist_ok=False)
    results=[]
    for number in selected:
        directory=root/f"{number:02d}"
        directory.mkdir()
        print(f"START {number:02d} {NAMES[number-1]}",flush=True)
        start=time.monotonic()
        result={"recipe":number,"name":NAMES[number-1]}
        try:
            result.update(run_recipe(number,directory))
            result["verified"]=True
        except Exception as exc:
            result.update(verified=False,error=f"{type(exc).__name__}: {exc}")
            (directory/"verification-error.txt").write_text(traceback.format_exc())
        result["wall_seconds"]=round(time.monotonic()-start,3)
        results.append(result)
        write_json(root/"results.json",results)
        print(f"END {number:02d} {'VERIFIED' if result['verified'] else result['error']}",flush=True)
    print(f"Verified {sum(x['verified'] for x in results)}/{len(results)} recipes",flush=True)
    return int(not all(x["verified"] for x in results))


if __name__=="__main__":
    raise SystemExit(main())
