# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Explicit final-run acceptance decisions, evaluated per client group."""
from dataclasses import asdict

from .config import Config


def assess(config: Config, groups: dict, run_state: str, overrun_seconds: float = 0.0, *, health=None, reporting=None):
    policy = config.acceptance
    results = {}
    for group in config.groups:
        row = groups[group.id]
        failed, incomplete = [], []
        def at_most(metric, actual, limit):
            if limit is None:
                return
            if actual is None:
                incomplete.append({"metric": metric, "observed": None, "limit": limit})
            elif actual > limit:
                failed.append({"metric": metric, "observed": actual, "limit": limit})

        started = row["sessions_started"]
        requests = row["requests_started"]
        terminal = sum(row[k] for k in ("sessions_completed","sessions_failed","sessions_cancelled",
                                       "sessions_byte_limited","sessions_budget_limited","sessions_internal_error"))
        request_terminal = sum(row[k] for k in ("requests_completed","requests_failed","requests_cancelled",
                                               "requests_byte_limited","requests_budget_limited","requests_internal_error"))
        at_most("session_failure_ratio", row["session_failure_ratio"],
                policy.max_session_failure_ratio)
        at_most("request_failure_ratio", row["request_failure_ratio"],
                policy.max_request_failure_ratio)
        if group.mode == "range":
            at_most("range_deadline_miss_ratio", row["range_deadline_miss_ratio"],
                    policy.max_range_deadline_miss_ratio)
        at_most("rebuffering_ratio", row["rebuffering_ratio"], policy.max_rebuffering_ratio)
        at_most("startup_latency_max_ms", row["latency"]["startup"]["max_ms"], policy.max_startup_latency_ms)
        rate = row["playback_started_ratio"]
        if policy.min_playback_started_ratio is not None:
            if rate is None:
                incomplete.append({"metric": "playback_started_ratio", "observed": None,
                                   "minimum": policy.min_playback_started_ratio})
            elif rate < policy.min_playback_started_ratio:
                failed.append({"metric": "playback_started_ratio", "observed": rate,
                               "minimum": policy.min_playback_started_ratio})
        if row["sessions_completed"] < policy.min_completed_sessions:
            incomplete.append({"metric":"completed_sessions","observed":row["sessions_completed"],
                               "minimum":policy.min_completed_sessions})
        if not row["playback_started"]:
            incomplete.append({"reason":"no_playback_started"})
        if row["hash_mismatches"]:
            failed.append({"reason":"content_sha256_mismatch","count":row["hash_mismatches"]})
        if row["hash_unverified"]:
            incomplete.append({"reason":"requested_content_hash_not_verified","count":row["hash_unverified"]})
        if row["sessions_budget_limited"] or row["requests_budget_limited"]:
            incomplete.append({"reason":"workload_budget_interrupted"})
        if row["sessions_byte_limited"] and not policy.allow_byte_limited:
            incomplete.append({"reason":"session_byte_limit"})
        if terminal != started or request_terminal != requests or row["range_deadlines_pending"] or row["playback_outcomes_pending"]:
            incomplete.append({"reason":"unaccounted_operations"})
        if group.iterations > 0:
            expected = group.clients * group.iterations
            if row["client_plans_completed"] != group.clients or started != expected:
                incomplete.append({"reason":"finite_plan_incomplete","expected_sessions":expected,
                                   "started_sessions":started})
            if row["sessions_cancelled"] or row["playback_drain_cancelled"]:
                incomplete.append({"reason":"finite_session_cancelled"})
        elif run_state != "duration_elapsed":
            incomplete.append({"reason":"duration_plan_ended_early"})
        elif (row["sessions_cancelled"] or row["playback_drain_cancelled"]) and not policy.allow_duration_cancellations:
            incomplete.append({"reason":"duration_cancellation_not_allowed"})
        if row["sessions_internal_error"] or row["requests_internal_error"]:
            incomplete.append({"reason":"internal_operation_error"})
        results[group.id] = {"verdict":"fail" if failed else "incomplete" if incomplete else "pass",
                             "violations":failed,"insufficient_evidence":incomplete}

    global_violations, global_incomplete = [], []
    for metric, actual, limit in (
        ("event_loop_lag_max_ms", (health or {}).get("event_loop_lag", {}).get("max_ms"), policy.max_event_loop_lag_ms),
        ("dropped_periodic_reports", (reporting or {}).get("periodic_dropped"), policy.max_dropped_periodic_reports),
    ):
        if limit is not None:
            evidence = {"metric": metric, "observed": actual, "limit": limit}
            if actual is None:
                global_incomplete.append(evidence)
            elif actual > limit:
                global_violations.append(evidence)
    if policy.max_run_overrun_seconds is not None and overrun_seconds > policy.max_run_overrun_seconds:
        global_violations.append({"metric":"deadline_overrun_seconds","observed":overrun_seconds,
                                  "limit":policy.max_run_overrun_seconds})
    if run_state == "internal_error":
        verdict, code = "error", 4
    elif run_state == "interrupted":
        verdict, code = "interrupted", 130
    elif global_violations or any(x["verdict"] == "fail" for x in results.values()):
        verdict, code = "fail", 1
    elif global_incomplete or run_state == "budget_limited" or any(x["verdict"] == "incomplete" for x in results.values()):
        verdict, code = "incomplete", 3
    else:
        verdict, code = "pass", 0
    return {"verdict":verdict,"exit_code":code,"criteria":asdict(policy),"global_violations":global_violations,"global_insufficient_evidence":global_incomplete,"groups":results}
