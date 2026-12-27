# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Pure HTTP media protocol adapters: request planning and response validation."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
import re

_RANGE = re.compile(r"bytes ([0-9]{1,19})-([0-9]{1,19})/([0-9]{1,19})")
_MAX_HTTP_SIZE = 2**63 - 1


class MediaError(Exception):
    """Response did not satisfy the requested media transfer."""


@dataclass(frozen=True, slots=True)
class Cursor:
    offset: int = 0
    object_size: int | None = None
    strong_etag: str | None = None


@dataclass(frozen=True, slots=True)
class RequestPlan:
    headers: tuple[tuple[str, str], ...]
    offset: int
    end: int | None = None


@dataclass(frozen=True, slots=True)
class ResponsePlan:
    expected_bytes: int | None
    object_size: int | None = None
    strong_etag: str | None = None


def one_header(headers, name, default=None):
    values = headers.getall(name, [])
    if len(values) > 1:
        raise MediaError(f"duplicate_{name.lower().replace('-', '_')}")
    return values[0] if values else default


def identity_length(headers):
    if one_header(headers, "Content-Encoding", "identity").lower() != "identity":
        raise MediaError("content_encoding")
    raw = one_header(headers, "Content-Length")
    if raw is None:
        return None
    if not re.fullmatch(r"[0-9]{1,19}", raw):
        raise MediaError("invalid_content_length")
    length = int(raw)
    if length > _MAX_HTTP_SIZE:
        raise MediaError("invalid_content_length")
    return length


class MediaProtocolAdapter(ABC):
    """Stateless protocol rules; no networking, scheduling, logging or playback.

    Adapters are selected from a trusted, explicit registry. The transport
    owns HTTP I/O, common byte caps, timeouts and application measurements.
    """
    tracks_deadlines = False

    @abstractmethod
    def plan(self, cursor: Cursor, remaining: int) -> RequestPlan:
        ...

    @abstractmethod
    def validate(self, status: int, headers, plan: RequestPlan, cursor: Cursor) -> ResponsePlan:
        ...

    @abstractmethod
    def object_complete(self, cursor: Cursor) -> bool:
        ...

    def advance(self, cursor: Cursor, response: ResponsePlan, received: int) -> Cursor:
        return Cursor(cursor.offset + received, response.object_size, response.strong_etag)


class ProgressiveAdapter(MediaProtocolAdapter):
    def plan(self, cursor, remaining):
        if cursor.offset != 0 or remaining <= 0:
            raise MediaError("invalid_progressive_cursor")
        return RequestPlan((("Accept-Encoding", "identity"),), 0)

    def validate(self, status, headers, plan, cursor):
        length = identity_length(headers)
        if status != 200:
            raise MediaError("expected_200")
        return ResponsePlan(length)

    def object_complete(self, cursor):
        return True  # only called after validating the complete HTTP body


@dataclass(frozen=True, slots=True)
class ByteRangeAdapter(MediaProtocolAdapter):
    range_bytes: int
    tracks_deadlines = True

    def plan(self, cursor, remaining):
        if cursor.offset < 0 or remaining <= 0 or self.range_bytes <= 0:
            raise MediaError("invalid_range_cursor")
        end = cursor.offset + min(self.range_bytes, remaining) - 1
        headers = [("Accept-Encoding","identity"),("Range",f"bytes={cursor.offset}-{end}")]
        if cursor.strong_etag is not None:
            headers.append(("If-Range", cursor.strong_etag))
        return RequestPlan(tuple(headers),cursor.offset,end)

    def validate(self, status, headers, plan, cursor):
        length = identity_length(headers)
        if status != 206:
            raise MediaError("expected_206")
        match = _RANGE.fullmatch(one_header(headers, "Content-Range", ""))
        if not match:
            raise MediaError("invalid_content_range")
        a,b,total = map(int,match.groups())
        if (plan.end is None or total > _MAX_HTTP_SIZE or a != plan.offset
            or not a <= b < total or b != min(plan.end,total-1)):
            raise MediaError("invalid_content_range")
        if cursor.object_size is not None and total != cursor.object_size:
            raise MediaError("range_object_size_changed")
        etag = one_header(headers,"ETag","")
        strong_etag = etag if re.fullmatch(r'"[!#-~\x80-\xff]*"',etag) else None
        if cursor.strong_etag is not None and strong_etag != cursor.strong_etag:
            raise MediaError("range_etag_changed")
        expected = b-a+1
        if length is not None and length != expected:
            raise MediaError("range_length_mismatch")
        return ResponsePlan(expected,total,strong_etag)

    def object_complete(self,cursor):
        return cursor.offset == cursor.object_size


def adapter_for(group) -> MediaProtocolAdapter:
    """Select built-in implementations only; YAML cannot execute plug-in code."""
    if group.mode == "progressive":
        return ProgressiveAdapter()
    if group.mode == "range":
        return ByteRangeAdapter(group.range_bytes)
    raise ValueError("unsupported media protocol")
