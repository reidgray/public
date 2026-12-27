# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Compare matched passing runs on per-group maximum observed startup latency."""
import argparse
import json
import math
from pathlib import Path
import sys


def read_final(path):
    events = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    if not events or events[-1]["type"] != "final" or sum(e["type"] == "final" for e in events) != 1:
        raise ValueError("Expected one terminal final JSONL event")
    return events[-1]


def compare(baseline, candidate, max_increase_ms):
    if not math.isfinite(max_increase_ms) or max_increase_ms < 0:
        raise ValueError("Threshold must be finite and nonnegative")
    if baseline["acceptance"]["verdict"] != "pass" or candidate["acceptance"]["verdict"] != "pass":
        raise ValueError("Both workload runs must pass before latency comparison")
    if not baseline["groups"] or set(baseline["groups"]) != set(candidate["groups"]):
        raise ValueError("Group IDs must match")
    if baseline["acceptance"]["criteria"] != candidate["acceptance"]["criteria"]:
        raise ValueError("Acceptance criteria must match")
    rows = {}
    for group, b in baseline["groups"].items():
        c = candidate["groups"][group]
        if not b["sessions_completed"] or any(b[k] != c[k] for k in
                ("sessions_completed", "requests_completed", "bytes_received", "playback_started")):
            raise ValueError("Completed work and startup sample counts must match")
        old, new = (row["latency"]["startup"]["max_ms"] for row in (b, c))
        if any(not isinstance(x, (int, float)) or not math.isfinite(x) or x < 0 for x in (old, new)):
            raise ValueError("Missing or invalid startup samples")
        delta = new-old
        rows[group] = {"baseline_max_ms":old,"candidate_max_ms":new,"increase_ms":delta,
                       "regression":delta > max_increase_ms}
    return {"verdict":"regression" if any(r["regression"] for r in rows.values()) else "pass",
            "max_startup_increase_ms":max_increase_ms,"groups":rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    p.add_argument("--max-startup-increase-ms",type=float,required=True)
    args=p.parse_args()
    try:
        result=compare(read_final(args.baseline),read_final(args.candidate),args.max_startup_increase_ms)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(f"Invalid comparison: {exc}",file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2,allow_nan=False))
    return int(result["verdict"] == "regression")


if __name__ == "__main__":
    raise SystemExit(main())
