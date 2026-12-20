"""Regenerate the trusted Gatsby console allowlist; contains no runtime data."""
import json
from .diagnostics import create_logger

if __name__ == "__main__":
    print(json.dumps(create_logger().diagnostic_schema(), indent=2))
