# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Recompute recorded case summaries from retained local workload evidence."""
import argparse
import json
from pathlib import Path

import yaml

if __package__:
    from .plan import Scenario
    from .run_benchmarks import summarize
else:
    from plan import Scenario
    from run_benchmarks import summarize


def verify_suite(root):
    plan=json.loads((root/"plan.json").read_text())
    recorded=json.loads((root/"summary.json").read_text())
    if len(plan)!=len(recorded):
        raise ValueError(f"Incomplete suite: {root.name}")
    for config,expected in zip(plan,recorded):
        scenario=Scenario(**config)
        directory=root/scenario.name
        if expected["name"]!=scenario.name:
            raise ValueError(f"Unexpected case order: {scenario.name}")
        events=[json.loads(line) for line in (directory/"reports.jsonl").read_text().splitlines() if line.strip()]
        samples=json.loads((directory/"process-samples.json").read_text())
        workload=yaml.safe_load((directory/"config.yaml").read_text())
        diagnostic_file=directory/"diagnostics.json"
        diag=json.loads(diagnostic_file.read_text()) if diagnostic_file.exists() else None
        result=summarize(scenario,workload,events,samples,expected["exit_code"],expected["process_wall_seconds"],diag)
        if result!=expected or expected!=json.loads((directory/"summary.json").read_text()):
            raise ValueError(f"Case summary mismatch: {scenario.name}")
    return len(recorded)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suites",type=Path,nargs="+")
    args=parser.parse_args()
    total=sum(verify_suite(p) for p in args.suites)
    print(f"Verified {total} case summaries against retained workload reports and process samples")
