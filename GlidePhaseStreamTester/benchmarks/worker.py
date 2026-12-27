# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Instrumented workload process; observations occur in the reporter thread."""
import asyncio
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

from glidephase_streamtester.config import load_config
from glidephase_streamtester.diagnostics import DiagnosticSession, LoggingOptions
from glidephase_streamtester.engine import run


async def execute(config_file, profile, result_file, diag_file, log_dir):
    config = load_config(config_file)
    if urlsplit(config.origin).hostname != "127.0.0.1":
        raise ValueError("Benchmark worker only accepts explicit IPv4 loopback")
    diagnostics = None if profile == "OFF" else DiagnosticSession(
        LoggingOptions(profile=profile, log_dir=str(log_dir)))
    try:
        with result_file.open("x", encoding="utf-8") as stream:
            def emit(event):
                record = {**event, "benchmark_sink_monotonic_seconds": time.monotonic()}
                print(json.dumps(record, allow_nan=False), file=stream, flush=True)
            result = await run(config, emit, diagnostics=diagnostics)
        return result["acceptance"]["exit_code"]
    finally:
        if diagnostics is not None:
            diag_file.write_text(json.dumps(diagnostics.status(), allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    config, profile, result, diag, log = sys.argv[1:]
    raise SystemExit(asyncio.run(execute(Path(config), profile, Path(result), Path(diag), Path(log))))
