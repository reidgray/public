# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Execution-boundary target policy; local-by-default DNS resolution."""
import ipaddress
import socket
from urllib.parse import urlsplit

from aiohttp.abc import AbstractResolver
from aiohttp.resolver import DefaultResolver

from .config import validate_origin


def is_loopback(origin: str) -> bool:
    host = urlsplit(origin).hostname
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_target(origin: str, allow_remote: bool):
    validate_origin(origin)
    if type(allow_remote) is not bool:
        raise ValueError("allow_remote must be a boolean")
    if not allow_remote and not is_loopback(origin):
        raise ValueError("non-loopback tests require explicit allow_remote authorization")


class TargetResolver(AbstractResolver):
    """Check the actual addresses handed to aiohttp, not just the DNS name."""
    def __init__(self, allow_remote: bool, delegate=None):
        self.allow_remote = allow_remote
        self.delegate = delegate if delegate is not None else DefaultResolver()

    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        rows = await self.delegate.resolve(host, port, family)
        if not self.allow_remote:
            try:
                allowed = bool(rows) and all(ipaddress.ip_address(row["host"]).is_loopback for row in rows)
            except (ValueError, KeyError):
                allowed = False
            if not allowed:
                raise OSError("target resolution rejected by loopback policy")
        return rows

    async def close(self):
        await self.delegate.close()
