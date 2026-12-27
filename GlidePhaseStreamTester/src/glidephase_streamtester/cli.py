# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Validate and run an authorized HTTP media workload."""
import argparse
import asyncio
import json
from pathlib import Path
import sys

import yaml

from . import __version__
from .config import load_config
from .engine import run
from .diagnostics import DiagnosticError, DiagnosticSession, LoggingOptions
from .policy import is_loopback, require_target  # retain existing CLI import compatibility


def main(argv=None):
    parser = argparse.ArgumentParser(prog="glidephase-streamtester", description="GlidePhase Networks media load tester")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("config", type=Path, help="YAML configuration")
    parser.add_argument("--validate", action="store_true", help="Check configuration without network traffic")
    parser.add_argument("--allow-remote", action="store_true", help="Confirm authorization to load-test a non-loopback server")
    parser.add_argument("--output", type=Path, help="Write JSON Lines reports to a new file (no overwrite)")
    parser.add_argument("--log-profile", type=str.upper, default="OFF",
                        choices=("OFF", "DEVELOPMENT", "STANDARD", "PRODUCTION", "FATAL_ONLY"),
                        help="Optional GlidePhaseLogger profile (default OFF)")
    parser.add_argument("--log-level", type=str.upper, choices=("DEBUG","INFO","WARNING","ERROR","CRITICAL"))
    parser.add_argument("--log-detail", type=str.upper, choices=("MINIMAL","STANDARD","VERBOSE"))
    parser.add_argument("--log-destination", type=str.upper, choices=("STDERR","FILE","BOTH"),
                        help="Diagnostics never use stdout")
    parser.add_argument("--log-dir")
    parser.add_argument("--log-max-lines", type=int)
    parser.add_argument("--log-max-files", type=int)
    parser.add_argument("--log-max-bytes", type=int)
    parser.add_argument("--log-durability", type=str.upper, choices=("FLUSH","SYNC"))
    parser.add_argument("--log-queue-capacity", type=int)
    parser.add_argument("--log-start-timeout", type=float)
    parser.add_argument("--log-flush-timeout", type=float)
    args = parser.parse_args(argv)
    diagnostics = None
    try:
        overrides = {name: getattr(args, "log_" + name.removeprefix("log_"))
                     for name in LoggingOptions.__dataclass_fields__
                     if name != "profile" and getattr(args, "log_" + name.removeprefix("log_")) is not None}
        if args.log_profile == "OFF" and overrides:
            raise ValueError("Select an enabled --log-profile before specifying diagnostic options")
        if args.log_profile != "OFF":
            diagnostics = DiagnosticSession(LoggingOptions(profile=args.log_profile, **overrides))
        config = load_config(args.config)
        if args.validate:
            print(f"Valid configuration: {sum(g.clients for g in config.groups)} clients")
            return 0
        require_target(config.origin, args.allow_remote)
        def execute(stream):
            def emit(event):
                print(json.dumps(event, allow_nan=False), file=stream, flush=True)
            result = asyncio.run(run(config, emit, allow_remote=args.allow_remote,
                                     diagnostics=diagnostics))
            return result["acceptance"]["exit_code"]
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                return execute(stream)
        return execute(sys.stdout)
    except DiagnosticError as exc:
        print(f"glidephase-streamtester: {exc}", file=sys.stderr)
        return 2
    except (ValueError, OSError, yaml.YAMLError) as exc:
        # The diagnostic integration never prints uncontrolled configuration,
        # file or exception text when explicitly enabled.
        message = ("configuration or output error" if args.log_profile != "OFF" else str(exc))
        print(f"glidephase-streamtester: {message}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except Exception:
        if args.log_profile == "OFF":
            raise
        print("glidephase-streamtester: execution failed", file=sys.stderr)
        return 2
    finally:
        if diagnostics is not None:
            status = diagnostics.status()
            health = status["logger_health"] or {}
            if (status["periodic_dropped"] or status["periodic_discarded_for_critical"]
                    or status["periodic_unavailable"] or status["periodic_unconfirmed"]
                    or status["delivery_failed"] or status["partial"]
                    or status["worker_failed"] or status["startup_failed"] or status["timed_out"]
                    or status["projection_failed"] or status["terminal_failed"] or status["shutdown_failed"]
                    or status["schema_suppressed"] or health.get("critical_persistence_failed")
                    or health.get("shutdown_failed") or health.get("dropped_records")):
                print("glidephase-streamtester: diagnostics degraded or incomplete", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
