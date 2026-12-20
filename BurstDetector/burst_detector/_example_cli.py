"""Protected command-line boundary for the two supplied example programs."""
import argparse
from datetime import datetime
from time import perf_counter
import warnings

from .diagnostics import BatchSampler, create_logger, elapsed, enabled


class _SafeParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default error can contain unchecked argument values.
        raise ValueError("Invalid command-line options")


def _parser(default_profile):
    p = _SafeParser(description="BurstDetector example logging options")
    p.add_argument("--log-profile", type=str.upper,
                   choices=["DEVELOPMENT", "STANDARD", "PRODUCTION", "FATAL_ONLY"],
                   default=default_profile)
    p.add_argument("--log-level", type=str.upper,
                   choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "OFF"])
    p.add_argument("--log-detail", type=str.upper, choices=["MINIMAL", "STANDARD", "VERBOSE"])
    p.add_argument("--log-destination", type=str.upper, choices=["STDOUT", "STDERR", "FILE", "BOTH"])
    p.add_argument("--log-console", type=str.upper, choices=["STDOUT", "STDERR"], default="STDERR")
    p.add_argument("--log-dir", default="logs")
    p.add_argument("--log-max-lines", type=int, default=10000)
    p.add_argument("--log-max-files", type=int, default=10)
    p.add_argument("--log-max-bytes", type=int, default=10*1024*1024)
    p.add_argument("--log-recovery-max-records", type=int, default=128)
    p.add_argument("--log-recovery-max-bytes", type=int, default=1024*1024)
    p.add_argument("--log-durability", type=str.upper, choices=["FLUSH", "SYNC"])
    p.add_argument("--log-require-critical-persistence", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument("--log-timestamp", type=datetime.fromisoformat)
    p.add_argument("--log-every-n-batches", type=int, default=100,
                   help="Sample one successful DEBUG batch per interval")
    return p


def _configuration_failure():
    with create_logger(profile="FATAL_ONLY") as logger:
        logger.fatal("BD-5001")
    return 2


def _execute(program, args, logger):
    start = perf_counter() if enabled(logger, "INFO") else None
    if start is not None:
        logger.info("BD-1000")
    warning_count = 0

    def count_warning(*args, **kwargs):
        nonlocal warning_count
        warning_count += 1

    try:
        with warnings.catch_warnings():
            warnings.showwarning = count_warning
            program(logger=logger, log_every_n_batches=args.log_every_n_batches)
    except Exception as exc:
        # The example program has no recovery policy; this is a terminal failure.
        logger.fatal("BD-5002", exc=exc)
        return 2
    finally:
        if warning_count and enabled(logger, "WARNING"):
            logger.warning("BD-3000", warnings=warning_count)
    if start is not None:
        logger.info("BD-1001", elapsed_ms=elapsed(start))
    return 0


def run_example(program, argv=None, *, default_profile="STANDARD"):
    """Parse safe options, own the session, and return a portable exit status."""
    try:
        args = _parser(default_profile).parse_args(argv)
        BatchSampler(args.log_every_n_batches)
        if args.log_timestamp is not None and args.log_timestamp.utcoffset() is None:
            raise ValueError("Timestamp must include timezone")
        logger = create_logger(profile=args.log_profile, level=args.log_level,
            detail=args.log_detail, destination=args.log_destination, console=args.log_console,
            log_dir=args.log_dir, max_lines=args.log_max_lines, max_files=args.log_max_files,
            max_bytes=args.log_max_bytes, recovery_max_records=args.log_recovery_max_records,
            recovery_max_bytes=args.log_recovery_max_bytes, durability=args.log_durability,
            require_critical_persistence=args.log_require_critical_persistence)
        if args.log_timestamp is not None:
            logger.open(args.log_timestamp)
    except SystemExit as exc:
        return 0 if type(exc.code) is int and exc.code == 0 else _configuration_failure()
    except Exception:
        return _configuration_failure()
    return logger.run(_execute, program, args, logger)
