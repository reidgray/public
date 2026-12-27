# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Shared, single-event-loop workload admission and byte reservations."""
import asyncio
import time

from .config import TestConfig


class BudgetStop(Exception):
    """A configured workload guard has stopped this operation."""


class WorkloadBudget:
    def __init__(self, config: TestConfig):
        self.config = config
        self.requests = 0
        self.bytes_received = 0
        self.bytes_reserved = 0
        self.peak_reserved = 0
        self.failed_requests = 0
        self.reasons: set[str] = set()
        self.tokens = float(config.request_burst)
        self.updated_at = time.monotonic()
        self._lock = asyncio.Lock()
        self._changed = asyncio.Event()
        self._stop_new = asyncio.Event()

    def _check_failure_limit(self):
        if self.failed_requests >= self.config.max_failures:
            self.reasons.add("failure_limit")
            raise BudgetStop("failure_limit")

    async def admit_request(self):
        # Admission and token-bucket update are atomic on the event loop.
        async with self._lock:
            while True:
                self._check_failure_limit()
                if self.requests >= self.config.max_requests:
                    self.reasons.add("request_limit")
                    raise BudgetStop("request_limit")
                if self.bytes_received >= self.config.max_payload_bytes:
                    self.reasons.add("payload_limit")
                    raise BudgetStop("payload_limit")
                now = time.monotonic()
                self.tokens = min(float(self.config.request_burst), self.tokens +
                                  (now - self.updated_at) * self.config.request_rate_per_second)
                self.updated_at = now
                if self.tokens >= 1:
                    self.tokens -= 1
                    self.requests += 1
                    return
                try:
                    async with asyncio.timeout((1 - self.tokens) / self.config.request_rate_per_second):
                        await self._stop_new.wait()
                except TimeoutError:
                    pass

    async def reserve_read(self, requested):
        while True:
            self._check_failure_limit()
            remaining = self.config.max_payload_bytes - self.bytes_received
            if remaining <= 0:
                self.reasons.add("payload_limit")
                raise BudgetStop("payload_limit")
            allowed = min(requested, remaining - self.bytes_reserved,
                          self.config.max_inflight_read_bytes - self.bytes_reserved)
            if allowed > 0:
                self.bytes_reserved += allowed
                self.peak_reserved = max(self.peak_reserved, self.bytes_reserved)
                return allowed
            self._changed.clear()
            await self._changed.wait()

    def release_read(self, reserved, actual):
        self.bytes_reserved -= reserved
        self.bytes_received += actual
        if self.bytes_received >= self.config.max_payload_bytes:
            self._stop_new.set()
        self._changed.set()

    def record_failure(self):
        self.failed_requests += 1
        if self.failed_requests >= self.config.max_failures:
            self.reasons.add("failure_limit")
            self._stop_new.set()
            self._changed.set()

    def snapshot(self):
        return {"requests_admitted": self.requests, "application_bytes_read": self.bytes_received,
                "failed_requests": self.failed_requests, "peak_inflight_read_bytes": self.peak_reserved,
                "stop_reasons": sorted(self.reasons),
                "limits": {"max_requests": self.config.max_requests,
                           "max_payload_bytes": self.config.max_payload_bytes,
                           "max_failures": self.config.max_failures,
                           "max_inflight_read_bytes": self.config.max_inflight_read_bytes,
                           "request_rate_per_second": self.config.request_rate_per_second,
                           "request_burst": self.config.request_burst}}
