"""Stdlib-only CLI bootstrap: do not disclose dependency initialization errors."""
import os
import warnings


def main(argv=None):
    try:
        with warnings.catch_warnings():
            # Startup dependency warnings may contain paths; the configured
            # application's scoped warning handler takes over after import.
            warnings.simplefilter("ignore")
            from .cli import main as execute
        return execute(argv)
    except BaseException:
        # No imported application/logger dependency is required for this fallback.
        try:
            os.write(2, b"CRITICAL SCL-5006: Application initialization or boundary failed.\n")
        except BaseException:
            pass
        return 2
