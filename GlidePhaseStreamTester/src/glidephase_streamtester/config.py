# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Strict configuration parsing; all durations are seconds, rates are bits/s."""
from dataclasses import dataclass, asdict
from pathlib import Path
import math
import ipaddress
import re
from urllib.parse import urlsplit

import yaml


@dataclass(frozen=True, slots=True)
class TestConfig:
    duration: float = 30.0
    ramp_up: float = 0.0
    statistics_interval: float = 5.0
    request_timeout: float = 30.0
    seed: int = 1
    max_clients: int = 1000
    max_requests: int = 100000
    max_payload_bytes: int = 1073741824
    max_inflight_read_bytes: int = 16777216
    request_rate_per_second: float = 500.0
    request_burst: int = 50
    max_failures: int = 100
    failure_backoff_initial: float = 0.1
    failure_backoff_max: float = 5.0
    report_queue_capacity: int = 4
    report_flush_timeout: float = 10.0
    health_sample_interval: float = 0.05


@dataclass(frozen=True, slots=True)
class Group:
    id: str
    clients: int
    paths: tuple[str, ...]
    media_bitrate_bps: int
    mode: str = "progressive"
    startup_buffer_seconds: float = 2.0
    max_buffer_seconds: float = 8.0
    range_bytes: int = 262144
    max_session_bytes: int = 1073741824
    iterations: int = 1  # zero repeats until duration
    session_delay: float = 1.0
    selection: str = "sequential"
    playback_completion: str = "projected"
    expected_sha256: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, slots=True)
class Acceptance:
    """Per-group criteria; None disables an optional measurement threshold."""
    max_session_failure_ratio: float = 0.0
    max_request_failure_ratio: float = 0.0
    max_range_deadline_miss_ratio: float | None = None
    max_rebuffering_ratio: float | None = None
    max_startup_latency_ms: float | None = None
    max_run_overrun_seconds: float | None = None
    max_event_loop_lag_ms: float | None = None
    max_dropped_periodic_reports: int | None = None
    min_playback_started_ratio: float | None = None
    min_completed_sessions: int = 1
    allow_byte_limited: bool = False
    allow_duration_cancellations: bool = False


@dataclass(frozen=True, slots=True)
class Config:
    test: TestConfig
    origin: str
    groups: tuple[Group, ...]
    acceptance: Acceptance = Acceptance()


def mapping(value, name):
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise ValueError(f"{name} must be a mapping")
    return value


def reject_unknown(data, allowed, context):
    unexpected = set(data) - set(allowed)
    if unexpected:
        raise ValueError(f"{context}: unknown fields: {', '.join(sorted(unexpected))}")


def number(value, name, low, high, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    if integer and not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if not low <= value <= high or not math.isfinite(value):
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def parse_config(raw):
    root = mapping(raw, "configuration")
    reject_unknown(root, {"test", "server", "groups", "acceptance"}, "configuration")
    t = mapping(root.get("test", {}), "test")
    reject_unknown(t, TestConfig.__dataclass_fields__, "test")
    test = TestConfig(**t)
    for name, lo, hi, integer in [
        ("duration", 0.05, 86400, False),
        ("ramp_up", 0, test.duration if isinstance(test.duration, (int, float)) else 0, False),
        ("statistics_interval", 0.05, 3600, False),
        ("request_timeout", 0.05, 3600, False),
        ("seed", 0, 2**32 - 1, True),
        ("max_clients", 1, 10000, True),
        ("max_requests", 1, 10000000, True),
        ("max_payload_bytes", 1, 2**40, True),
        ("max_inflight_read_bytes", 1024, 64*1024**2, True),
        ("request_rate_per_second", 0.1, 100000, False),
        ("request_burst", 1, 10000, True),
        ("max_failures", 1, 100000, True),
        ("failure_backoff_initial", 0.001, 60, False),
        ("failure_backoff_max", 0.001, 300, False),
        ("report_queue_capacity", 1, 16, True),
        ("report_flush_timeout", 0.05, 300, False),
        ("health_sample_interval", 0.01, 10, False),
    ]:
        number(getattr(test, name), f"test.{name}", lo, hi, integer)
    if test.ramp_up >= test.duration:
        raise ValueError("test.ramp_up must be less than test.duration")
    if test.failure_backoff_initial > test.failure_backoff_max:
        raise ValueError("test.failure_backoff_initial cannot exceed failure_backoff_max")
    s = mapping(root.get("server"), "server")
    reject_unknown(s, {"url"}, "server")
    origin = validate_origin(s.get("url"))
    rows = root.get("groups")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 128:
        raise ValueError("groups must contain 1 to 128 groups")
    groups = []
    ids = set()
    for row in rows:
        row = mapping(row, "group")
        reject_unknown(row, Group.__dataclass_fields__, "group")
        for required in ("id", "clients", "paths", "media_bitrate_bps"):
            if required not in row:
                raise ValueError(f"group missing {required}")
        paths = row["paths"]
        if not isinstance(paths, list) or not 1 <= len(paths) <= 2048:
            raise ValueError("group.paths must contain 1 to 2048 paths")
        for path in paths:
            if (not isinstance(path, str) or len(path) > 8192
                or not path.startswith("/") or path.startswith("//")
                or "\\" in path or "#" in path
                or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in path)):
                raise ValueError("paths must be origin-relative, start with /, and omit fragments and whitespace")
        hashes = mapping(row.get("expected_sha256", {}), "group.expected_sha256")
        for path, digest in hashes.items():
            if path not in paths or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                raise ValueError("expected_sha256 keys must be group paths and values must be 64 hex digits")
        group = Group(**{**row, "paths": tuple(paths),
                        "expected_sha256": tuple(sorted((path, digest.lower()) for path, digest in hashes.items()))})
        if not isinstance(group.id, str) or not group.id.strip() or len(group.id) > 128 or group.id in ids or any(ord(ch) < 32 or ord(ch) == 127 for ch in group.id):
            raise ValueError("group IDs must be nonempty and unique")
        ids.add(group.id)
        for name, lo, hi, integer in [
            ("clients", 1, test.max_clients, True),
            ("media_bitrate_bps", 1, 10**10, True),
            ("startup_buffer_seconds", 0.01, 600, False),
            ("max_buffer_seconds", 0.01, 600, False),
            ("range_bytes", 1024, 16 * 1024**2, True),
            ("max_session_bytes", 1, 16 * 1024**3, True),
            ("iterations", 0, 1000000, True),
            ("session_delay", 0, 3600, False),
        ]:
            number(getattr(group, name), f"group.{name}", lo, hi, integer)
        if group.startup_buffer_seconds > group.max_buffer_seconds:
            raise ValueError("startup_buffer_seconds cannot exceed max_buffer_seconds")
        if group.mode not in ("progressive", "range"):
            raise ValueError("group.mode must be progressive or range")
        if group.playback_completion not in ("projected", "realtime"):
            raise ValueError("group.playback_completion must be projected or realtime")
        if group.selection not in ("sequential", "random"):
            raise ValueError("group.selection must be sequential or random")
        groups.append(group)
    if sum(g.clients for g in groups) > test.max_clients:
        raise ValueError("total clients exceed test.max_clients")
    a = mapping(root.get("acceptance", {}), "acceptance")
    reject_unknown(a, Acceptance.__dataclass_fields__, "acceptance")
    acceptance = Acceptance(**a)
    for field in ("max_session_failure_ratio", "max_request_failure_ratio"):
        number(getattr(acceptance, field), f"acceptance.{field}", 0, 1)
    for field in ("max_range_deadline_miss_ratio", "max_rebuffering_ratio", "min_playback_started_ratio"):
        value = getattr(acceptance, field)
        if value is not None:
            number(value, f"acceptance.{field}", 0, 1)
    if acceptance.max_startup_latency_ms is not None:
        number(acceptance.max_startup_latency_ms, "acceptance.max_startup_latency_ms", 0, 86400000)
    if acceptance.max_run_overrun_seconds is not None:
        number(acceptance.max_run_overrun_seconds, "acceptance.max_run_overrun_seconds", 0, 86400)
    if acceptance.max_event_loop_lag_ms is not None:
        number(acceptance.max_event_loop_lag_ms, "acceptance.max_event_loop_lag_ms", 0, 86400000)
    if acceptance.max_dropped_periodic_reports is not None:
        number(acceptance.max_dropped_periodic_reports, "acceptance.max_dropped_periodic_reports", 0, 10000000, True)
    number(acceptance.min_completed_sessions, "acceptance.min_completed_sessions", 0, 10000000000, True)
    for field in ("allow_byte_limited", "allow_duration_cancellations"):
        if type(getattr(acceptance, field)) is not bool:
            raise ValueError(f"acceptance.{field} must be boolean")
    return Config(test, origin, tuple(groups), acceptance)


def validate_origin(origin):
    """Accept only an unambiguous HTTP(S) origin; DNS names use ASCII IDNA form."""
    if (not isinstance(origin, str) or len(origin) > 2048 or not origin.isascii()
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in origin)
        or any(ch in origin for ch in ("?", "#", "%", "\\"))):
        raise ValueError("server.url must be an unambiguous ASCII HTTP(S) origin")
    u = urlsplit(origin)
    if (u.scheme not in {"http", "https"} or not u.hostname or
        u.username is not None or u.password is not None or
        u.path not in {"", "/"} or u.query or u.fragment or
        u.netloc.endswith(":") or u.port == 0):
        raise ValueError("server.url must be an HTTP(S) origin without credentials, path, query or fragment")
    host = u.hostname
    netloc_format = r"\[[0-9a-fA-F:.]+\](?::[0-9]+)?" if ":" in host else r"[A-Za-z0-9.-]+(?::[0-9]+)?"
    if not re.fullmatch(netloc_format, u.netloc):
        raise ValueError("invalid server authority")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        labels = host.rstrip(".").split(".")
        if len(host) > 253 or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                  for label in labels):
            raise ValueError("invalid server DNS name") from None
    return origin.rstrip("/")


def validate_config(config: Config) -> Config:
    """Revalidate public dataclass input at the execution boundary."""
    if not isinstance(config, Config):
        raise ValueError("run requires a Config")
    try:
        groups = [{**asdict(g), "paths": list(g.paths), "expected_sha256": dict(g.expected_sha256)}
                  for g in config.groups]
        return parse_config({"test": asdict(config.test), "server": {"url": config.origin}, "groups": groups, "acceptance": asdict(config.acceptance)})
    except (TypeError, AttributeError) as exc:
        raise ValueError("invalid Config object") from exc


class StrictLoader(yaml.SafeLoader):
    """Avoid implicit mapping overrides, alias expansion and deep YAML trees."""
    def __init__(self, stream):
        super().__init__(stream)
        self._depth = 0
        self._nodes = 0

    def compose_node(self, parent, index):
        self._depth += 1
        self._nodes += 1
        try:
            event = self.peek_event()
            if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None) is not None:
                raise ValueError("YAML anchors and aliases are not supported")
            if self._depth > 32 or self._nodes > 50000:
                raise ValueError("YAML nesting or node limit exceeded")
            return super().compose_node(parent, index)
        finally:
            self._depth -= 1

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ValueError("YAML mapping keys must be strings")
            if key in result:
                raise ValueError(f"duplicate YAML key: {key}")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def load_config(path: Path):
    with path.open("rb") as stream:
        data = stream.read(1_000_001)
    if len(data) > 1_000_000:
        raise ValueError("configuration exceeds 1 million bytes")
    return parse_config(yaml.load(data.decode("utf-8-sig"), Loader=StrictLoader))
