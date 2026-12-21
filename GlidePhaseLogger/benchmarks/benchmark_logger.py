"""Reproducible local measurements; no external dependencies or pass/fail thresholds."""
import argparse
import contextlib
from concurrent.futures import ThreadPoolExecutor
import os
import platform
import tempfile
import time

from glidephase_logger import Event, GlidePhaseLogger

EVENTS = {"BENCH": Event("Benchmark record.", ("count",))}


def measure(name, count, action):
    start = time.perf_counter()
    action()
    elapsed = time.perf_counter() - start
    print(f"{name:35s} {count:9,d} {elapsed:9.4f} {count/elapsed:12,.0f} {elapsed/count*1e6:12.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=20000)
    parser.add_argument("--sync-events", type=int, default=500)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    if min(args.events, args.sync_events, args.workers) < 1:
        parser.error("all counts must be positive")
    print(f"Python {platform.python_version()} | {platform.system()} {platform.machine()} | {args.workers} workers")
    print(f"{'Scenario':35s} {'Calls':>9s} {'Seconds':>9s} {'Calls/s':>12s} {'us/call':>12s}")
    with tempfile.TemporaryDirectory() as folder, open(os.devnull, "w", encoding="utf-8") as null, contextlib.redirect_stderr(null):
        def exercise(log, level, count):
            for i in range(count):
                log.log(level, "BENCH", count=i)
        for name, profile, level in (
                ("OFF / INFO suppressed", "STANDARD", "OFF"),
                ("FATAL_ONLY / DEBUG suppressed", "FATAL_ONLY", None)):
            log = GlidePhaseLogger("Benchmark", events=EVENTS, profile=profile, level=level)
            with log:
                measure(name, args.events, lambda: exercise(log, "DEBUG" if profile=="FATAL_ONLY" else "INFO", args.events))
        with GlidePhaseLogger("Benchmark", events=EVENTS, profile="FATAL_ONLY") as log:
            measure("FATAL_ONLY / stderr (null device)", args.events,
                    lambda: exercise(log, "CRITICAL", args.events))
        with GlidePhaseLogger("Benchmark", events=EVENTS, destination="FILE",
                              log_dir=folder, max_files=10) as log:
            measure("FILE / INFO / FLUSH", args.events,
                    lambda: exercise(log, "INFO", args.events))
        with GlidePhaseLogger("Benchmark", events=EVENTS, destination="FILE",
                              log_dir=folder, max_files=10) as log:
            def threaded():
                counts = [args.events // args.workers + (i < args.events % args.workers)
                          for i in range(args.workers)]
                with ThreadPoolExecutor(args.workers) as pool:
                    list(pool.map(lambda n: exercise(log, "INFO", n), counts))
            measure("FILE / INFO / FLUSH (threads)", args.events, threaded)
        with GlidePhaseLogger("Benchmark", events=EVENTS, profile="PRODUCTION", log_dir=folder) as log:
            measure("PRODUCTION / CRITICAL / SYNC", args.sync_events,
                    lambda: exercise(log, "CRITICAL", args.sync_events))


if __name__ == "__main__":
    main()
