# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Virtual client schedule, repeated session selection and failure backoff."""
import asyncio
import random
import time

from .sessions import run_session


async def run_client(http, config, group, index, group_index, stats, start, stop, budget, adapter):
    delay = config.test.ramp_up * index / group.clients
    await asyncio.sleep(max(0, start + delay - time.monotonic()))
    stats.active_clients += 1
    stats.peak_active_clients = max(stats.peak_active_clients, stats.active_clients)
    try:
        stats.clients_started += 1
        rng = random.Random(config.test.seed + group_index * 100003 + index)
        iteration = 0
        consecutive_failures = 0
        hashes = dict(group.expected_sha256)
        while time.monotonic() < stop and (group.iterations == 0 or iteration < group.iterations):
            path = (rng.choice(group.paths) if group.selection == "random"
                    else group.paths[(index + iteration) % len(group.paths)])
            outcome = await run_session(http, config.origin + path, group, stats, config.test.request_timeout, budget, adapter, hashes.get(path))
            iteration += 1
            if outcome == "budget_limited":
                return
            consecutive_failures = consecutive_failures + 1 if outcome == "failed" else 0
            if group.iterations == 0 or iteration < group.iterations:
                delay = group.session_delay
                if consecutive_failures:
                    delay = max(delay, min(config.test.failure_backoff_max,
                                config.test.failure_backoff_initial * 2**min(consecutive_failures - 1, 30)))
                await asyncio.sleep(delay)
        if group.iterations > 0 and iteration == group.iterations:
            stats.client_plans_completed += 1
    finally:
        stats.active_clients -= 1
