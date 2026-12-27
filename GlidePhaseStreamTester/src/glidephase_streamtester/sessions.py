# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Finite media session lifecycle, integrity verification and playback accounting."""
import asyncio
import hashlib
import hmac
import time

import aiohttp

from .budget import BudgetStop
from .config import Group
from .metrics import Stats
from .playback import Playback
from .protocols import Cursor, MediaError
from .transport import transfer


async def run_session(http, url, group: Group, stats: Stats, timeout_seconds: float, budget,
                      adapter, expected_sha256=None):
    started = time.monotonic()
    playback = Playback(group.media_bitrate_bps, group.startup_buffer_seconds,
                        group.max_buffer_seconds, started)
    stats.sessions_started += 1
    cursor = Cursor()
    stats.active_sessions += 1
    stats.peak_active_sessions = max(stats.peak_active_sessions, stats.active_sessions)
    transfer_outcome = None
    projected = False
    hasher = hashlib.sha256() if expected_sha256 is not None else None
    hash_checked = False
    if hasher is not None:
        stats.hash_verification_requested += 1
    try:
        while cursor.offset < group.max_session_bytes:
            result = await transfer(http, url, playback, stats, cursor,
                                    group.max_session_bytes - cursor.offset, adapter,
                                    timeout_seconds, budget, hasher)
            cursor = result.cursor
            if result.complete:
                if hasher is not None:
                    hash_checked = True
                    if not hmac.compare_digest(hasher.hexdigest(), expected_sha256):
                        stats.hash_mismatches += 1
                        stats.errors["content_sha256_mismatch"] += 1
                        raise MediaError("content_sha256_mismatch")
                    stats.hash_verified += 1
                stats.sessions_completed += 1
                transfer_outcome = "completed"
                playback.finish_transfer(time.monotonic())
                if group.playback_completion == "realtime":
                    while not playback.played_to_eof:
                        await asyncio.sleep(max(playback.buffer, 1e-9))
                        playback.advance(time.monotonic())
                else:
                    playback.project_remaining(time.monotonic())
                    projected = True
                return transfer_outcome
            if result.byte_limited:
                break
        stats.sessions_byte_limited += 1
        transfer_outcome = "byte_limited"
        return transfer_outcome
    except BudgetStop:
        stats.sessions_budget_limited += 1
        transfer_outcome = "budget_limited"
        return transfer_outcome
    except asyncio.CancelledError:
        if transfer_outcome == "completed":
            stats.playback_drain_cancelled += 1
        else:
            stats.sessions_cancelled += 1
        raise
    except (MediaError, aiohttp.ClientError, TimeoutError):
        stats.sessions_failed += 1
        return "failed"
    except Exception:
        if transfer_outcome is None:
            stats.sessions_internal_error += 1
        raise
    finally:
        stats.active_sessions -= 1
        if hasher is not None and not hash_checked:
            stats.hash_unverified += 1
        if not projected:
            playback.advance(time.monotonic())
        if not playback.threshold_reached:
            stats.startup_threshold_not_reached += 1
        if playback.eof_startup:
            stats.startup_eof_fallback += 1
        if playback.startup_latency is None:
            stats.startup_not_reached += 1
            stats.playback_not_started += 1
        else:
            stats.playback_started += 1
            stats.latencies["startup"].add(playback.startup_latency)
            if playback.played_to_eof:
                stats.playback_completed_observed += 1
            elif projected:
                stats.playback_completed_projected += 1
                stats.post_eof_projected_seconds += playback.projected_tail
            else:
                stats.playback_incomplete += 1
                stats.unplayed_buffer_seconds += playback.buffer
        stats.played_seconds += playback.played
        stats.stalled_seconds += playback.stalled
        stats.stall_events += playback.stall_events


