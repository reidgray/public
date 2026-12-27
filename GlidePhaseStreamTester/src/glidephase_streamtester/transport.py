# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Shared asynchronous HTTP/1.1 transport; protocol decisions are delegated."""
import asyncio
from dataclasses import dataclass
import time

import aiohttp

from .budget import BudgetStop
from .playback import Playback
from .protocols import Cursor, MediaError

_CHUNK = 64 * 1024


@dataclass(frozen=True, slots=True)
class TransferResult:
    received: int
    complete: bool
    byte_limited: bool
    cursor: Cursor


async def pace(model: Playback):
    delay = model.delay(time.monotonic())
    if delay:
        await asyncio.sleep(delay)


async def bounded_read(response, requested, timeout_seconds, budget):
    """Account application bytes without exceeding concurrent/global read budgets."""
    reserved = await budget.reserve_read(requested)
    data = b""
    try:
        async with asyncio.timeout(timeout_seconds):
            data = await response.content.read(reserved)
        return data
    finally:
        budget.release_read(reserved, len(data))


async def transfer(http, url, model, stats, cursor, max_bytes, adapter, timeout_seconds,
                   budget, hasher=None):
    """Execute one planned HTTP operation without embedding protocol selection."""
    await pace(model)
    # Determine playback deadline when demand is expressed, before admission.
    # Report HTTP latency from admission; queue wait still consumes playback time.
    plan = adapter.plan(cursor, max_bytes)
    deadline = model.deadline(time.monotonic()) if adapter.tracks_deadlines else None
    await budget.admit_request()
    start = time.monotonic()
    if deadline is not None:
        stats.range_deadlines += 1
    outcome = "internal_error"
    terminal_at = None
    headers = dict(plan.headers)
    stats.requests_started += 1
    got = 0
    first = True
    expected = None
    try:
        async with asyncio.timeout(timeout_seconds):
            response = await http.get(url, headers=headers, allow_redirects=False)
        async with response:
            stats.statuses[str(response.status)] += 1
            validation = adapter.validate(response.status, response.headers, plan, cursor)
            expected = validation.expected_bytes

            # Cap reads at the declared response length as well as session limit.
            target = min(max_bytes, expected) if expected is not None else max_bytes
            while got < target:
                if response.content.at_eof():
                    break
                await pace(model)
                chunk = await bounded_read(response, min(_CHUNK, target - got),
                                           timeout_seconds, budget)
                if not chunk:
                    break
                now = time.monotonic()
                if first:
                    stats.latencies["first_body"].add(now - start)
                    first = False
                got += len(chunk)
                stats.bytes_received += len(chunk)
                if hasher is not None:
                    hasher.update(chunk)
                model.receive(len(chunk), now)

            # A chunked range can lie about its body size. Check for EOF even at
            # the exact session limit; one extra validation byte is never media.
            if expected is not None and got == expected and not response.content.at_eof():
                extra = await bounded_read(response, 1, timeout_seconds, budget)
                if extra:
                    stats.validation_bytes += len(extra)
                    raise MediaError("response_length_mismatch")

            limited = got >= max_bytes and (
                expected is None and not response.content.at_eof() or
                expected is not None and got < expected)
            if limited:
                stats.requests_byte_limited += 1
                outcome = "byte_limited"
                return TransferResult(got, False, True, adapter.advance(cursor,validation,got))
            if expected is not None and got != expected:
                raise MediaError("response_length_mismatch")
            if not got:
                raise MediaError("empty_response")
            finish = time.monotonic()
            terminal_at = finish
            stats.requests_completed += 1
            stats.latencies["request"].add(finish - start)
            outcome = "completed"
            next_cursor = adapter.advance(cursor,validation,got)
            complete = adapter.object_complete(next_cursor)
            return TransferResult(got, complete, not complete and got >= max_bytes,next_cursor)
    except BudgetStop:
        terminal_at = time.monotonic()
        outcome = "budget_limited"
        stats.requests_budget_limited += 1
        raise
    except asyncio.CancelledError:
        terminal_at = time.monotonic()
        outcome = "cancelled"
        stats.requests_cancelled += 1
        raise
    except (MediaError, aiohttp.ClientError, TimeoutError) as exc:
        terminal_at = time.monotonic()
        outcome = "failed"
        stats.requests_failed += 1
        stats.errors[str(exc) if isinstance(exc, MediaError) else type(exc).__name__] += 1
        budget.record_failure()
        raise
    except Exception:
        stats.requests_internal_error += 1
        raise
    finally:
        stats.finish_deadline(deadline, terminal_at if terminal_at is not None else time.monotonic(), outcome)


