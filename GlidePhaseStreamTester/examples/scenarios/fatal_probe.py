# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Reid Gray, GlidePhase Networks
"""Controlled Python API exercise: deliberately reject final report delivery."""
import argparse
import asyncio
from pathlib import Path
from glidephase_streamtester.config import load_config
from glidephase_streamtester.diagnostics import DiagnosticSession, LoggingOptions
from glidephase_streamtester.engine import run



class SyntheticSinkFailure(OSError):
    """Only the deliberately injected final-sink error."""


def fail_final(event):
    if event["type"] == "final":
        raise SyntheticSinkFailure("synthetic report sink failure")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    parser.add_argument("--log-dir",required=True)
    args=parser.parse_args()
    try:
        asyncio.run(run(load_config(args.config), fail_final, diagnostics=DiagnosticSession(
            LoggingOptions(profile="FATAL_ONLY",log_dir=args.log_dir))))
    except SyntheticSinkFailure:
        return 2  # expected failure: the final report was not acknowledged
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
