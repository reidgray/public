# GlidePhaseStreamTester

**GlidePhase Networks | Reid Gray | MIT License**

An asynchronous, playback-aware HTTP/HTTPS load generator for engineers testing time-sensitive media delivery. It runs independent virtual client groups, measures application-observed delivery timing, and estimates buffer depletion and playback interruptions using a constant-bit-rate model.

This is an original Python implementation informed by the functional capabilities described in the author's Vividon Windows Media Swamper user guide. It is not affiliated with Vividon, does not contain its software, and is not a drop-in replacement for the MMS load tester.

**Status:** v0.1.6 — Phase 6 executable operational cookbook and verification harness. Phase 5 scalability calibration and its evidence are retained. Local HTTP and HTTPS integration tests passed, including accepted trusted and rejected untrusted certificates. See the measured benchmark results, scope and screening limits before scaling a workload. HLS, MPEG-DASH, HTTP/2, and HTTP/3 are planned, not implemented.

## Quick start

Requires Python 3.11 or later. Create an isolated environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-tested.txt .
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`.

Start the included local HTTP server in one terminal:

```bash
python examples/media_server.py
```

Run the test in another terminal:

```bash
glidephase-streamtester examples/local.yaml --validate
glidephase-streamtester examples/local.yaml --output results.jsonl
```

The fixture generates deterministic bytes and supports byte-range requests. It is not a playable media file. To test real media, specify your own constant-bit-rate content and an authorized HTTP or HTTPS origin. Non-loopback targets require the explicit `--allow-remote` flag (Python API: `run(config, allow_remote=True)`). The execution engine validates its configuration and requires loopback DNS results unless remote execution is explicitly enabled. Do not direct traffic to systems without permission.

## Operational cookbook

The [16-scenario cookbook](docs/cookbook/README.md) includes complete runnable YAML, controlled local fault fixtures, commands, expected outcomes, and automated verification. See [operational responsibilities](docs/operations.md) and [Phase 6 verification](docs/phase6-cookbook-verification.md).

## Capabilities

- Asynchronous, independently scheduled virtual clients; staggered starts and repeatable URL selection.
- Progressive GET and exact-length validated byte ranges; HTTPS with normal certificate and hostname verification.
- Shared request admission, application-byte and concurrent-read budgets, rate limiting, failure thresholds, and failure backoff.
- Strict YAML configuration with duplicate-key, alias, nesting and size checks.
- Normal completion, timeout, HTTP/response-validation failure, configured byte limit, and run-duration cancellation reported separately.
- Configurable playback startup target, read-ahead buffer, and nominal encoded bit rate.
- Explicit validated end-of-media handling; observed real-time drain or separately labeled projected tail.
- Optional per-object streaming SHA-256 verification, including multi-range representations.
- Deadline outcomes for successful, failed, cancelled and limited requests; configurable per-group acceptance criteria.
- Final/partial run reports with pass, fail, incomplete, interrupted or internal-error verdicts.
- Per-group payload throughput, first-body latency, completed-request duration, playback startup, range deadlines, and estimated rebuffering.
- Bounded-memory latency reservoirs and cumulative plus interval JSON Lines reports.
- Protocol adapters separated from shared HTTP transport, client scheduling and playback.
- Bounded asynchronous report delivery, with explicitly counted periodic drops, final-delivery timeout and generator health metrics (event-loop lag, process CPU and peak RSS where supported).
- Optional integration with the standalone GlidePhaseLogger v0.3.1: secure event catalog, independent bounded diagnostic dispatch, severity profiles, file rotation/recovery and diskless fatal-only operation.

## Optional application diagnostics

By default, logging is **OFF**: the tester needs no GlidePhaseLogger installation and produces only its workload reports. To enable it, install the separately maintained [GlidePhaseLogger 0.3.1](https://github.com/reidgray/public/tree/707df6f520940ab19fd8e8e983061aa2ac3b8766/GlidePhaseLogger) package from a trusted checkout:

```bash
python -m pip install /path/to/public/GlidePhaseLogger
glidephase-streamtester examples/local.yaml --log-profile STANDARD
glidephase-streamtester examples/local.yaml --log-profile DEVELOPMENT --log-dir ./logs --output results.jsonl
glidephase-streamtester examples/local.yaml --log-profile FATAL_ONLY
```

Use a fresh output filename for each run. The logger is not vendored or automatically fetched from a package index. Use `FATAL_ONLY` when log storage is unavailable; it never creates normal or recovery files. Use `PRODUCTION` for required critical persistence, subject to a private, writeable log directory. JSONL workload reports and diagnostic logs are independent. See [diagnostics configuration and event catalog](docs/diagnostics.md).

## Scalability calibration

A separate loopback benchmark harness measures steady application payload throughput, completed request rates, generator and fixture CPU/RSS/descriptor usage, cumulative latency, deadline outcomes, report loss and diagnostic health. It supports a repeated concurrency sweep, all logger profiles, initial endurance screens and a no-HTTP event-loop control. Results and complete run evidence are provided in the release benchmark record.

See [benchmark procedure and criteria](docs/benchmarking.md) and [Phase 5 results](docs/phase5-benchmark-results.md). The optional observer dependency is isolated from the production runtime. The measurements describe a specific shared-host synthetic workload, not guaranteed throughput or the maximum supported client count.

## Configuration

See [examples/local.yaml](examples/local.yaml) and [examples/realtime.yaml](examples/realtime.yaml). The [configuration reference](docs/configuration.md) explains acceptance criteria, including opt-in thresholds; a default pass is not a guarantee that every deadline was met.

## Architectural decisions

- [Architecture](docs/architecture.md)
- [Requirements traceability](docs/requirements.md)
- [Phase 1 security remediation record](docs/phase1-remediation.md)
- [Phase 2 measurement-integrity remediation record](docs/phase2-remediation.md)
- [Phase 3 architecture and telemetry remediation record](docs/phase3-remediation.md)
- [Phase 4 diagnostic integration and remediation record](docs/phase4-remediation.md)
- [Phase 5 benchmark procedure](docs/benchmarking.md)
- [Phase 5 measured results](docs/phase5-benchmark-results.md)
- [Verification record](docs/verification.md)

## Verification

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

Tests use a local HTTP server and deterministic synthetic data. Phase 4 tests for the real logger are skipped when the optional dependency is not installed; install the pinned logger and rerun the suite to exercise the integration. No external load targets are contacted. The TLS integration test uses the openssl CLI (skipped if unavailable) and verifies both rejection of an untrusted certificate and acceptance after explicit trust is established. The library uses Python's standard TLS validation; do not bypass it. The included CI workflow runs base tests, a separate pinned-logger integration job, and a dependency-advisory scan when installed at the root of a GitHub repository; it has not run in GitHub Actions for this release. Tested dependency constraints do not certify the absence of advisories. Results are application-level measurements, not proof of packet loss or decoder performance. The implementation is still a single-process prototype: benchmark its CPU, network, socket and scheduling limits before scaling a workload.

## Roadmap

1. Phase 6: operational documentation and publication.
2. Phase 7: HLS/DASH support, followed by distributed workers and further transport adapters.
3. Follow-up calibration: dedicated generator and target hosts, long-duration and HTTPS/real-media workloads.

## License

Original source code and accompanying project documentation are MIT-licensed. The [LICENSE](LICENSE) does not cover third-party code, trademarks, or the historical Vividon documentation. Dependencies have their own licenses.
