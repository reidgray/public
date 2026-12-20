# SmartCrossLinker logging integration

SmartCrossLinker 0.2.1 consumes GlidePhaseLogger >=0.3.1, <0.4 as an independent package. See the sibling project's README and architecture document for the logger's general API, performance, rotation and recovery semantics. The cross-linker owns only its trusted event catalog and processing instrumentation.

## Architecture and lifecycle

- The command-line parser validates arguments without reflecting untrusted values. Failed argument or logger initialization uses a diskless, fixed critical diagnostic. Help remains available on stdout.
- The CLI creates one logger per run, attaches the trusted SmartCrossLinker event catalog, then passes that logger by reference to corpus extraction, the ranking engine and the optional Ollama provider. The protected run boundary closes it, converts failures to a nonzero status and scopes worker/unraisable exception hooks.
- Library callers can import `create_logger` and pass their own session instance via the optional keyword-only `logger` argument. The library does not open or close an externally supplied logger, configure global logging, or install its own process hooks; the logger may lazily open on its first event. The caller must use a protected execution boundary to avoid raw exceptions outside the CLI.
- Severity checks precede expensive metric preparation and timing. No log call occurs in the per-document similarity scoring loop or the per-neighbor ranking loop. Stage metrics are aggregated; there are no per-page contents or scores in diagnostic output.
- The JSON report remains the product data output. No log data is inserted into it, and it still contains its original metadata, terms and routes. Keep that report and generated Gatsby artifacts appropriately protected. The CLI no longer prints a separate raw success summary including the output path; progress goes to the logger on stderr by default.

## Options

| CLI flag | Default / values |
|---|---|
| --log-profile | STANDARD; DEVELOPMENT, PRODUCTION, FATAL_ONLY |
| --log-level | Profile default; DEBUG, INFO, WARNING, ERROR, CRITICAL, OFF |
| --log-detail | Profile default; MINIMAL, STANDARD, VERBOSE |
| --log-destination | Profile default; STDOUT, STDERR, FILE, BOTH |
| --log-console | STDERR; STDOUT or STDERR for BOTH |
| --log-dir | logs (private directory for file output) |
| --log-max-lines | 10000 physical lines per file |
| --log-max-files | 10 normal files per session |
| --log-max-bytes | 10485760 bytes per normal file |
| --log-recovery-max-records | 128 records |
| --log-recovery-max-bytes | 1048576 bytes |
| --log-durability | FLUSH; SYNC in PRODUCTION |
| --log-require-critical-persistence | Profile default; enabled in PRODUCTION |
| --no-log-require-critical-persistence | Explicitly disables persistence enforcement |
| --log-timestamp | Optional timezone-aware ISO 8601 session filename timestamp |

Profile, level, detail, destination and console values are case-insensitive. FATAL_ONLY locks CRITICAL/MINIMAL/STDERR and disables files, including recovery. Conflicting overrides fail safely with exit 2. OFF suppresses events after valid configuration; invalid command-line/configuration errors still produce a fixed diskless critical event.

```bash
python -m smart_cross_linker --content docs --output related-links.json \
  --log-profile DEVELOPMENT --log-dir ./logs --log-max-lines 1000
```

POSIX file destinations require a private log directory (0700); the logger creates it when absent. It refuses linked or unsafe directories. Existing cross-session files are not deleted by rotation; use an operational retention quota. FATAL_ONLY needs no directory at all.

## Event identifiers

| Event | Severity | Meaning / safe metrics |
|---|---|---|
| SCL-1000 | INFO | Run started |
| SCL-1001–1002 | INFO | Corpus extraction; topic/skipped counts and elapsed ms |
| SCL-1003–1004 | INFO | Ranking; page count and elapsed ms |
| SCL-1005–1006 | INFO | Atomic serialization; pages, suggestions, skipped and elapsed ms |
| SCL-1007 | INFO | Run completed; elapsed ms |
| SCL-1100 | DEBUG | Candidate file count and manifest-use Boolean |
| SCL-1200–1201 | DEBUG | TF-IDF stage; document/feature/nonzero counts and elapsed ms |
| SCL-1300–1301 | DEBUG | LSI stage; dimensions and elapsed ms |
| SCL-1400–1402 | DEBUG | Embedding stage; document/dimension/chunk/batch counts and elapsed ms |
| SCL-1500–1501 | DEBUG | Similarity scoring; page count and elapsed ms |
| SCL-3001 | WARNING | Empty vocabulary |
| SCL-3002 | WARNING | LSI fallback to TF-IDF |
| SCL-3003 | WARNING | No eligible topics |
| SCL-3004 | WARNING | Dependency warnings suppressed; count only |
| SCL-5001 | CRITICAL | Invalid CLI options or logging configuration |
| SCL-5002 | CRITICAL | Corpus extraction failed |
| SCL-5003 | CRITICAL | Similarity ranking (including embedding) failed |
| SCL-5004 | CRITICAL | Atomic report serialization failed |
| SCL-5005 | CRITICAL | Input/output validation failed |
| SCL-5006 | CRITICAL | Fixed bootstrap failure (ordinary dependency import/boundary) |

GlidePhaseLogger may also produce its own GP-prefixed lifecycle, suppression and failure events. For example, a failed corpus stage emits a stage-specific CRITICAL followed by the generic nonzero status event. MINIMAL omits metrics; VERBOSE includes only the allowlisted exception class and frame count, not a traceback. No raw model name, URL, query, document content, source title, route, path, file name, argument value, shared lexical term, or exception message is registered as a diagnostic field.

## Gatsby

The example createPages helper invokes Python with FATAL_ONLY by default and a log directory under its cache directory (unused in FATAL_ONLY). It preserves existing page context and does not create pages if Python fails. A fixed Node error prevents the subprocess command and raw arguments being echoed by the helper. For a prebuild pipeline, explicitly add `--log-profile FATAL_ONLY` or select another profile. Standard diagnostic output is stderr; if the user explicitly selects STDOUT the CLI still writes the JSON artifact to its output file.

## Scope and limitations

The security boundary is diagnostic output produced by the CLI and shared logger, not the contents of the requested JSON report, direct Python API exceptions, native/interpreter startup failures, arbitrary third-party output or OS-level crashes. Python dependency warnings emitted within the CLI execution are counted rather than printed. Application callers must review additional instrumentation and third-party components. No external alert transport, cloud logging, or live Ollama validation is included.

The regression suite verifies output invariance across retrieval modes/profiles, scoped warnings, failure sanitization, no-disk operation, line rotation, atomic output preservation, mocked neural embeddings and the example Gatsby adapter. Real Gatsby installation, deployment filesystem performance, Windows/macOS and live Ollama remain deployment-specific validation tasks.


### Release hardening (0.2.1)

Both applications share the logger's safe CLI parser, immutable configuration and protected ApplicationBoundary. UTC Z timestamps and timezone-aware offsets are supported. Console-only PRODUCTION requires explicit `--no-log-require-critical-persistence`; otherwise select FATAL_ONLY for diskless critical-only logging. Quiet PRODUCTION does not create empty normal log files. See [production operations](../../GlidePhaseLogger/OPERATIONS.md) for collector deadlines and cross-session retention.

The stdlib-only CLI bootstrap emits fixed SCL-5006 on ordinary dependency import or boundary errors. Gatsby captures stdout/stderr with a bounded buffer and forwards only complete records matching its static Python catalog projection (plus fixed emergency messages). Unknown raw output is discarded. The full helper sanitizes preparatory, subprocess, report-validation, and page creation exceptions. A unique private run directory prevents stale-report consumption; fresh validated cache artifacts replace previous ones. The default subprocess deadline is 600000 ms and capture limit is 1 MiB per stream; configure positive `timeoutMs` and `maxDiagnosticBytes` (maximum 16 MiB each stream) as needed. Forwarded diagnostics arrive after child exit, not live. Cache directories must remain trusted and access-controlled; Gatsby page creation is not transactional if the host callback fails.

The catalog projection `gatsby/diagnostic-catalog.json` is source-controlled; regenerate it from the SmartCrossLinker directory with `python -m smart_cross_linker._catalog_projection > gatsby/diagnostic-catalog.json` after changing the trusted catalog; tests require exact agreement with Python's trusted event definitions and exception classes. The filter is an allowlist, not authentication of malicious code running inside the child.
