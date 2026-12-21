# Changelog

## 0.2.1

- Require GlidePhaseLogger 0.3.1+, share its validated CLI configuration and protected application boundary.
- Add a stdlib-only CLI bootstrap for sanitized dependency initialization failure.
- Harden Gatsby's full exception boundary, bound child capture and execution, forward only allowlisted diagnostics, and avoid stale reports via private staging.
- Preserve report/ranking outputs; add release-audit regression tests.


## 0.2.0 — Shared diagnostic logging

- Integrate the independently installable GlidePhaseLogger 0.3.x package; use one protected CLI session and optional injected logging in the library API.
- Add CLI profile, severity, detail, destination, rotation, recovery, synchronization and session-timestamp controls.
- Instrument aggregate corpus extraction, TF-IDF, LSI, neural embeddings, scoring and atomic output. Use a fixed application event catalog, sanitized stage failures and dependency-warning counts.
- Keep schema-version-1 product JSON and retrieval mathematics unchanged. Replace the raw CLI summary/errors with secure diagnostics; default console stream is stderr.
- Default the illustrative Gatsby helper to diskless FATAL_ONLY mode and stop on a failed Python subprocess with a fixed error.
- Add nine integration tests and one Gatsby failure test. Linux/Python 3.12 validation: 24 SmartCrossLinker Python tests, 32 GlidePhaseLogger tests, four Node adapter tests, byte-identical TF-IDF/LSI/hybrid sample reports compared with the pre-integration commit, and local wheel installation.

See [logging integration](docs/logging.md) for the configuration and security contract.

## 0.1.0

Initial build-time corpus extraction, TF-IDF/LSI/hybrid and optional neural retrieval, JSON index and Gatsby adapter.
