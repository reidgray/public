"""Optional stdlib CLI configuration shared by independent applications."""
import argparse
from dataclasses import dataclass, fields
from datetime import datetime


class SafeArgumentParser(argparse.ArgumentParser):
    """Never reflect unchecked argument values in an error."""
    def error(self, message):
        raise ValueError("Invalid command-line options")


def parse_timestamp(value):
    # Python 3.10 does not support the ISO 8601 Z suffix in fromisoformat.
    stamp = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if stamp.utcoffset() is None:
        raise ValueError("Timestamp must include timezone")
    return stamp


def add_logging_arguments(parser, *, default_profile="STANDARD"):
    parser.add_argument("--log-profile", type=str.upper,
                        choices=["DEVELOPMENT", "STANDARD", "PRODUCTION", "FATAL_ONLY"],
                        default=default_profile)
    parser.add_argument("--log-level", type=str.upper,
                        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "OFF"])
    parser.add_argument("--log-detail", type=str.upper, choices=["MINIMAL", "STANDARD", "VERBOSE"])
    parser.add_argument("--log-destination", type=str.upper, choices=["STDOUT", "STDERR", "FILE", "BOTH"])
    parser.add_argument("--log-console", type=str.upper, choices=["STDOUT", "STDERR"], default="STDERR")
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument("--log-max-lines", type=int, default=10000)
    parser.add_argument("--log-max-files", type=int, default=10)
    parser.add_argument("--log-max-bytes", type=int, default=10*1024*1024)
    parser.add_argument("--log-recovery-max-records", type=int, default=128)
    parser.add_argument("--log-recovery-max-bytes", type=int, default=1024*1024)
    parser.add_argument("--log-durability", type=str.upper, choices=["FLUSH", "SYNC"])
    parser.add_argument("--log-require-critical-persistence", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--log-timestamp", type=parse_timestamp, help="Timezone-aware ISO 8601 session timestamp")


@dataclass(frozen=True)
class LoggerConfiguration:
    profile: str
    level: str | None
    detail: str | None
    destination: str | None
    console: str
    log_dir: str
    max_lines: int
    max_files: int
    max_bytes: int
    recovery_max_records: int
    recovery_max_bytes: int
    durability: str | None
    require_critical_persistence: bool | None
    timestamp: datetime | None

    @classmethod
    def from_namespace(cls, args):
        return cls(**{field.name: getattr(args, "log_dir" if field.name == "log_dir" else "log_"+field.name)
                      for field in fields(cls)})

    def create(self, factory):
        # Constructor remains the authoritative profile/parameter validator.
        return factory(**{field.name: getattr(self, field.name) for field in fields(self)
                          if field.name != "timestamp"})
