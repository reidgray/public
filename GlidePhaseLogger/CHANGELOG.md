# Changelog

## 0.3.1

- Check console short/zero writes and flushes, recover safely, and expose explicit DeliveryResult.
- Reject contradictory critical persistence configuration and preserve NEW lifecycle on pre-initialization destination changes.
- Lazily create normal files; finalize and count unrecoverable pending records on close, retain the last recovery location.
- Separate ApplicationBoundary and shared LoggerConfiguration; retain existing bool log and run APIs.
- Document bounded-supervision and cross-session storage requirements and add fault-injection tests.


## 0.3.0 — Production deployment and architectural drivers

- Document extensibility and production performance alongside security, reliability and lightweight deployment as architectural drivers.
- Add locked `FATAL_ONLY` profile: CRITICAL/MINIMAL on stderr only, with no filesystem storage or temporary recovery even on failure. Add `fatal()` alias.
- Avoid duplicate level-lock acquisition in the suppressed-event fast path; add reproducible local benchmark harness.
- Add six regression tests for fatal-only filtering, no storage, failure behavior, configuration and fast-path isolation.

See [ARCHITECTURE.md](ARCHITECTURE.md) for current implementation versus proposed extension interface and benchmark guidance.

## 0.2.0 — Security and reliability hardening

Remediation of the v0.1.0 audit (commit abe6883).

| Finding | Change |
|---|---|
| HIGH-01 | Normalize return values and SystemExit codes; fixed critical reporting for unsafe exits. |
| HIGH-02 | Scoped thread/unraisable hooks and a worker wrapper; worker failures latch nonzero exit status. |
| HIGH-03 | Private LogRecord creation and explicit safe formatting; no global factory or cached exception text. |
| HIGH-04 | Independent fixed stderr last-resort reporting; protected cleanup. |
| HIGH-05 | Reentrant lifecycle/dispatch lock; close prevents accidental reopening; explicit reopen supported. |
| HIGH-06 | Delivery results, health counters, bounded priority recovery, nonzero production status on critical persistence failure. |
| MED-01 | PID ownership guard and fork-child reset of the run-scope lock. |
| MED-02 | Per-session file/byte limits and bounded atomically replaced recovery journals. Cross-session quotas remain operational policy. |
| MED-03 | POSIX descriptor-anchored private directory validation and exclusive files; Windows ACL review remains deployment work. |
| MED-04 | Immutable event catalog, strict identifiers and optional typed/ranged metrics. Catalog authors still must exclude sensitive data. |
| MED-05 | Private severity decisions independent of native global disable/cache and record factory. |

Regression suite: 26 tests on Linux/Python 3.12 (8 prior tests and 18 new regression tests). This is not a security certification. No proof of recovery across power loss, arbitrary native process crashes, or malicious code inside the application. Windows/macOS and the two downstream application integrations remain unverified.

## 0.1.0

Initial standalone implementation with severity and detail controls, production profile, rotation, allowlisted events and best-effort recovery.
