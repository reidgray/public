"""Stdlib-only wrapper around example program startup."""
import os
import warnings


def run(program, *, default_profile="STANDARD"):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from burst_detector._example_cli import run_example
        return run_example(program, default_profile=default_profile)
    except BaseException:
        try:
            os.write(2, b"CRITICAL BD-5003: Application initialization or boundary failed.\n")
        except BaseException:
            pass
        return 2
