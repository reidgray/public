# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Run orchestration: workload timing, lifecycle, and final report delivery."""
import asyncio
import time
from typing import Callable

import aiohttp

from .budget import WorkloadBudget
from .clients import run_client
from .config import Config, validate_config
from .diagnostics import DiagnosticError, DiagnosticSession, project_event
from .health import HealthProbe
from .metrics import Stats
from .policy import TargetResolver, require_target
from .protocols import adapter_for
from .reporting import Reporter, capture_frame


async def run(config: Config, emit: Callable[[dict], None] = lambda _: None,
              *, allow_remote: bool = False, diagnostics: DiagnosticSession | None = None):
    """Run a validated workload. Reporter callbacks are serialized off-loop.
    Optional diagnostics use a separate worker and never modify acceptance.
    """
    config = validate_config(config)
    require_target(config.origin, allow_remote)
    if diagnostics is None:
        return await _run(config, emit, allow_remote=allow_remote)
    if not isinstance(diagnostics, DiagnosticSession):
        raise ValueError("Expected a DiagnosticSession")
    await diagnostics.start(config)

    def report(event):
        final = event["type"] == "final"
        filtered = not final and not diagnostics.periodic_enabled
        observation = None
        if not filtered:
            try:
                observation = project_event(event)
            except Exception:
                diagnostics.projection_failed()
        event["diagnostics"] = diagnostics.status()
        emit(event)
        if filtered:
            diagnostics.filter_periodic()
        elif observation is not None:
            diagnostics.observe(observation, final)

    try:
        result = await _run(config, report, allow_remote=allow_remote)
    except asyncio.CancelledError:
        try:
            await diagnostics.finish("interrupted")
        except DiagnosticError:
            pass  # original cancellation takes precedence
        raise
    except Exception:
        try:
            await diagnostics.finish("failed")
        except DiagnosticError:
            pass  # original execution/report error takes precedence
        raise
    else:
        try:
            await diagnostics.finish()
        except DiagnosticError:
            # A confirmed workload verdict is not rewritten by diagnostics.
            # On a workload pass explicitly requested diagnostic failure is
            # separately surfaced as an operational failure.
            if result["acceptance"]["exit_code"] == 0:
                raise
        return result


async def _run(config, emit, *, allow_remote):

    budget = WorkloadBudget(config.test)
    stats = {g.id: Stats(config.test.seed + i * 17) for i, g in enumerate(config.groups)}
    adapters = {g.id: adapter_for(g) for g in config.groups}
    reporter = Reporter(config, emit)
    start = time.monotonic()
    health = HealthProbe(start, config.test.health_sample_interval, config.test.seed)
    state, error_type, interrupted = "completed", None, False
    task_errors = []
    resolver = None
    sequence = 0
    try:
        try:
            resolver = TargetResolver(allow_remote)
            connector = aiohttp.TCPConnector(limit=sum(g.clients for g in config.groups), resolver=resolver)
            timeout = aiohttp.ClientTimeout(total=None, connect=config.test.request_timeout)
            async with aiohttp.ClientSession(connector=connector, timeout=timeout,
                                             auto_decompress=False, trust_env=False,
                                             cookie_jar=aiohttp.DummyCookieJar()) as http:
                start = time.monotonic()
                stop = start + config.test.duration
                health = HealthProbe(start, config.test.health_sample_interval, config.test.seed)
                monitor = asyncio.create_task(health.sample())
                tasks = [asyncio.create_task(run_client(http, config, group, i, gi,
                            stats[group.id], start, stop, budget, adapters[group.id]))
                         for gi, group in enumerate(config.groups) for i in range(group.clients)]
                pending = set(tasks)
                next_report = start + config.test.statistics_interval
                try:
                    while pending and time.monotonic() < stop:
                        wait = max(0.0, min(stop, next_report) - time.monotonic())
                        done, waiting = await asyncio.wait(pending | {reporter.failure, monitor},
                            timeout=wait, return_when=asyncio.FIRST_COMPLETED)
                        pending = waiting - {reporter.failure, monitor}
                        if reporter.failure in done:
                            raise reporter.failure.result()
                        if monitor in done:
                            monitor.result()
                            raise RuntimeError("health monitor ended unexpectedly")
                        for task in done:
                            task.result()
                        now = time.monotonic()
                        if now >= next_report and now < stop and pending:
                            skipped = int((now - next_report) / config.test.statistics_interval)
                            reporter.skip_ticks(skipped)
                            sequence += skipped + 1
                            reporter.offer_periodic(lambda: capture_frame(stats, start,
                                "periodic", budget, health, sequence))
                            next_report += (skipped + 1) * config.test.statistics_interval
                    if pending or (time.monotonic() >= stop and any(g.iterations == 0 for g in config.groups)):
                        state = "duration_elapsed"
                finally:
                    for task in pending:
                        task.cancel()
                    outcomes = await asyncio.gather(*tasks, return_exceptions=True)
                    task_errors = [outcome for outcome in outcomes if isinstance(outcome, Exception)]
                    health.observe_due(time.monotonic())
                    monitor.cancel()
                    await asyncio.gather(monitor, return_exceptions=True)
        except asyncio.CancelledError:
            state, interrupted = "interrupted", True
        except Exception as exc:
            state, error_type = "internal_error", type(exc).__name__
        finally:
            if resolver is not None:
                try:
                    await resolver.close()
                except asyncio.CancelledError:
                    state, interrupted = "interrupted", True
                except Exception as exc:
                    if not interrupted:
                        state, error_type = "internal_error", type(exc).__name__

        if reporter.failure.done():
            raise reporter.failure.result()  # never retry a failed output sink
        if state in ("completed", "duration_elapsed") and task_errors:
            state, error_type = "internal_error", type(task_errors[0]).__name__
        if state in ("completed", "duration_elapsed") and any(s.sessions_budget_limited for s in stats.values()):
            state = "budget_limited"
        frame = capture_frame(stats, start, "final", budget, health, sequence + 1)
        frame.update(run_state=state, error_type=error_type,
                     deadline_overrun_seconds=max(0.0, frame["elapsed_seconds"] - config.test.duration))
        result = await reporter.finish(frame)
        if interrupted:
            raise asyncio.CancelledError
        return result
    finally:
        reporter.close()
