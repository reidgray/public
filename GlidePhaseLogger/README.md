# GlidePhaseLogger

A standalone, dependency-free Python 3.10+ package for application diagnostics, intended for reuse by SmartCrossLinker, BurstDetector and other projects. It wraps Python's standard logging library instead of modifying the root logger.

## Install and use

From the repository root:

```sh
python -m pip install ./GlidePhaseLogger
```

```python
from datetime import datetime, timezone
from glidephase_logger import Event, GlidePhaseLogger

events = {
    "INDEX-100": Event("Indexing completed.", ("documents",)),
    "INDEX-500": Event("Indexing failed."),
}
log = GlidePhaseLogger("SmartCrossLinker", events=events,
                       profile="STANDARD", destination="BOTH",
                       log_dir="logs", max_lines=10000)
log.open(datetime.now(timezone.utc))
log.info("INDEX-100", documents=42)
log.close()
```

For BurstDetector, use the same package with the application name "BurstDetector" and a separate trusted event catalog.

## Configuration

| Setting | Choices / default |
|---|---|
| profile | DEVELOPMENT, STANDARD (default), PRODUCTION |
| level | DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF |
| detail | MINIMAL, STANDARD, VERBOSE |
| destination | STDOUT, STDERR, FILE, BOTH |
| console | STDERR (default) or STDOUT for BOTH |
| log_dir | logs |
| max_lines | 10000, positive integer |
| durability | FLUSH (default), SYNC |

Profile defaults: DEVELOPMENT = DEBUG/VERBOSE/BOTH; STANDARD = INFO/STANDARD/STDERR; PRODUCTION = CRITICAL/MINIMAL/BOTH. Explicit settings override profile defaults. The minimum severity is independent of detail. PRODUCTION emits critical events only unless explicitly overridden; no external email/webhook alerts are included.

MINIMAL contains timestamp, severity, application and event ID/message. STANDARD adds allowlisted numeric or boolean metrics. VERBOSE additionally adds an allowlisted exception type and traceback frame count, never actual stack frames or messages.

The public API includes open(timestamp=None), close(), flush(), rotate(), recover(), set_level(), set_detail(), set_destination(), log(), debug(), info(), warning(), error(), critical(), exception() and run(). Passing a timezone-aware datetime to open establishes a UTC session timestamp. Changing destination starts a new session. OFF creates no logs.

## File output and recovery

Filenames combine the UTC timestamp, process ID, random session suffix and sequential rotation number. Files are created exclusively and never overwrite existing ones. POSIX files use mode 0600; new directories use 0700 (permissions on existing directories are not changed; configure Windows ACLs separately). Rotation preserves complete records and limits physical lines. Files are retained until an administrator removes them.

Synchronous writes flush each record; SYNC requests fsync for each record; CRITICAL events request fsync even in FLUSH mode. On a write failure the handler retains up to 128 pending sanitized records and attempts to report them to stderr and save them in a securely created emergency file, first in the log directory and then the OS temporary directory. Recovery can duplicate a partially written record; the original application exception is not serialized. If recovery storage fails, pending records remain only in memory until overwritten or shutdown. Disk exhaustion, SIGKILL, power loss, and crashes during the write cannot be guaranteed recoverable.

## Security contract and safe CLI boundary

Only register **trusted source-code constants** as event IDs, descriptions, application names and metric names. Never register user input, document text, URLs, paths, credentials, or generated exception messages. Metrics must be specifically approved numeric/boolean values; do not pass account numbers, tokens or other sensitive numbers. Unregistered events and fields or nonnumeric values cause a fixed suppression record. No raw exception str/repr, locals, stack frames, environment variables or traceback text is emitted by this package. Recovery only receives sanitized records.

Use `log.run(main, ...)` as the outer application CLI boundary (for example, `raise SystemExit(log.run(main))`). It converts ordinary uncaught exceptions and KeyboardInterrupt into a sanitized CRITICAL record and exit status 2. A context manager closes handlers but intentionally propagates exceptions; the caller must catch them to prevent Python's default traceback output. Native crashes, third-party loggers, application prints, OS crash dumps, or exceptions outside this boundary are not controlled by this library. No global exception hooks or core dumps are installed. Protect log directories and review all event definitions before deploying.

## Testing

```sh
cd GlidePhaseLogger
python -m unittest discover -s tests -v
```

Version 0.1.0 is an initial standalone implementation. Application integrations and deployment-specific security validation are separate work.
