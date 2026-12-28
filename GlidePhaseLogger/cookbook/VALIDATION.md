# Cookbook validation

**Result:** 12/12 cookbook scenarios passed; 42/42 existing logger regression tests passed.

- Date: 2026-12-27
- Environment: Linux, Python 3.12.16
- Logger: 0.3.1, unchanged runtime source from repository base commit `409458f45a72a1dbf1b359bcdbdecadca3493381`.
- Raw machine-readable scenario results: [validation-results.json](validation-results.json).

Run from the `GlidePhaseLogger` directory:

```sh
python -m cookbook.scenarios all --json
python -m unittest discover -s tests -v
```

| Scenario | Result | Observed evidence |
| --- | --- | --- |
| development | PASS | DEBUG reached both file and stderr; approved count and exception class; raw exception absent. |
| standard | PASS | DEBUG suppressed; one INFO stderr record; no log directory. |
| production | PASS | Zero quiet-session normal files; one critical file; SYNC and required critical persistence configured. |
| diskless | PASS | One minimal fatal record; failed stderr run exit 2; zero storage objects and no created directory. |
| off | PASS | Critical suppressed; no configured stderr records or log directory. |
| temporary-verbosity | PASS | One temporary DEBUG; level INFO and STANDARD detail restored. |
| rotation-retention | PASS | Two retained line-limited files, three newest records; prior session preserved. Byte-limited trial produced three files, 100 retained records, cap 4,096 bytes. |
| destination-failure | PASS | RECOVERED via fallback console; one delivery failure; invalid file destination exit 2. |
| recovery-after-failure | PASS | Exit 2; one recovered record, actual journal present after close; raw private token absent. |
| monitor-health | PASS | PARTIAL disposition, close false, DEGRADED, zero final pending, one dropped, one shutdown-dropped, critical persistence and shutdown failure true. |
| cli-configuration | PASS | Three invalid configurations rejected; explicit console-only opt-out preserves status 7; disk fallback allowed. |
| supervisor | PASS | Controlled sleeping child timeout detected at configured 0.25 seconds. |

All existing unit tests completed successfully (42 tests). These are local reproducible fixture results, not target-environment release qualification. Sink failures are deliberately injected except the invalid-directory case; normal writes/rotation and recovered journal creation use real temporary files. The external timeout is a controlled subprocess fixture. No blocked physical device, concurrent production workload, collector congestion, power loss, live integrations, or Windows/macOS deployment was tested. Continue with the [deployment checklist](../OPERATIONS.md#8-qualify-the-deployment).
