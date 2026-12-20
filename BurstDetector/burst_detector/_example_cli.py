"""Protected command-line boundary for the two supplied example programs."""
from glidephase_logger import ApplicationBoundary, LoggerConfiguration
from glidephase_logger.config import SafeArgumentParser, add_logging_arguments
from time import perf_counter
import warnings

from .diagnostics import BatchSampler, create_logger, elapsed, enabled


def _parser(default_profile):
    p = SafeArgumentParser(description="BurstDetector example logging options")
    add_logging_arguments(p, default_profile=default_profile)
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
            result = program(logger=logger, log_every_n_batches=args.log_every_n_batches)
    except Exception as exc:
        # The example program has no recovery policy; this is a terminal failure.
        logger.fatal("BD-5002", exc=exc)
        return 2
    finally:
        if warning_count and enabled(logger, "WARNING"):
            logger.warning("BD-3000", warnings=warning_count)
    if start is not None:
        logger.info("BD-1001", elapsed_ms=elapsed(start))
    return result


def run_example(program, argv=None, *, default_profile="STANDARD"):
    """Parse safe options, own the session, and return a portable exit status."""
    try:
        args = _parser(default_profile).parse_args(argv)
        BatchSampler(args.log_every_n_batches)
        config = LoggerConfiguration.from_namespace(args)
        logger = config.create(create_logger)
    except SystemExit as exc:
        return 0 if type(exc.code) is int and exc.code == 0 else _configuration_failure()
    except Exception:
        return _configuration_failure()
    return ApplicationBoundary(logger, timestamp=config.timestamp).run(_execute, program, args, logger)
