# Phase 1 security remediation — v0.1.1

## Scope

Preserve v0.1.0 and address audit items S-01 through S-06 and the overlapping R-01 HTTP integrity defect. This release does not attempt to complete Phase 2's playback/deadline semantics, final-result acceptance policy or reporting isolation.

| Audit ID | Implemented change | Verification / remaining limitations |
|---|---|---|
| S-01 | aiohttp >=3.14.5,<4; PyYAML >=6.0.3,<7; tested constraints; CI dependency scan. | Environment versions and package install tested. Current complete vulnerability scan not executed locally; workflow must run in repository. |
| S-02 | ASCII length-bounded Content-Range integers; strict response headers; reject oversized or invalid lengths as session failures. | Malformed-number and duplicate-range-header tests. |
| S-03 | Shared token bucket, admission ceiling, failure limit and capped exponential backoff for repeat clients. | Rate, request-cap and repeat-failure tests. Already admitted operations can fail after threshold. |
| S-04 | Engine-level revalidation and authorization flag, plus actual loopback DNS-result checks. | Non-loopback input rejected without network traffic; mock mixed DNS answer rejected; original HTTPS and redirect tests pass. |
| S-05 | Strict SafeLoader: duplicate keys, aliases, excessive depth/node count and non-string map keys rejected; byte limit. | Duplicate/nested YAML/anchor/unsafe tag tests; ambiguous origin tests. |
| S-06 | Shared request and application-read budgets, per-read reservations, group/URL ceilings, bounded sample reservoirs, socket pool ceiling. | Concurrent budget and reservation tests. OS/TLS/aiohttp buffers and total process RSS are not globally capped. |
| R-01 | Read no more than declared response length; check EOF with a single bounded validation byte for ambiguous chunked lengths. | The original overlong-body case now fails, while a valid chunked response succeeds; malformed ranges no longer abort the run. |

## Dependency decision

The cited parser issue in aiohttp was fixed in 3.14.3; subsequent advisory fixes include 3.14.4. The selected floor is the actual tested 3.14.5 version, not a claim that every current or future advisory has been eliminated.

- https://github.com/advisories/GHSA-cq5v-8q36-5273
- https://github.com/advisories/GHSA-24c4-3p7v-29cm

Use `python -m pip install -c constraints-tested.txt .` for the tested dependency set. The constraints record exact runtime version resolution for the tested Python 3.12 environment, not a hash-locked platform-independent supply-chain manifest. Re-resolve, audit and test before updating. The supplied GitHub Actions workflow can run when installed at repository root; if incorporated in a monorepo, adapt working directories and the workflow location.

## Operational behavior

Default rate and volume limits intentionally govern workload admission. This may change request timing and achieved throughput relative to v0.1.0. The admission wait is excluded from transport latency. Pacing and buffer-model delay remain included in transfer-duration semantics. Applications may configure explicit budgets for authorized tests. A budget stop is not a completed session; in the absence of recorded failed sessions, a budget-limited run exits with code 3.

Application read budgets cannot prevent a server or OS from buffering more bytes than the tester reads. Aggregate network traffic and physical socket/packet rates require external network accounting. No remote test targets were contacted during test verification.

## Remaining work

Phase 2: deadline accounting for failed/cancelled ranges, transfer vs. playback outcome, incomplete-test status, end-of-media playback semantics and partial final reports. Phase 3: formal protocol adapters, reporter separation, generator health measurements and interval statistics. Production throughput, multi-host execution, HLS/DASH and runtime logging integration remain unverified or unimplemented.
