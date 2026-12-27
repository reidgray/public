# GlidePhaseStreamTester operational cookbook

**GlidePhase Networks · v0.1.6 · MIT License**

This cookbook is task-oriented. The configuration reference defines each field; these recipes explain what to do, why, and how to determine whether the observed evidence matches expectations.

## Before you begin

Run commands from the project root, using Python 3.11 or later in an isolated environment.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints-tested.txt .
```

Windows PowerShell: activate with `.venv\Scripts\Activate.ps1`. The commands below use POSIX shell syntax. OpenSSL is required for recipe 02. Recipes 14–15 require the separate [pinned GlidePhaseLogger installation](../diagnostics.md); recipe 11 requires `python -m pip install -r benchmarks/requirements.txt`. Install these prerequisites before running all recipes.

### Execute and verify automatically

```bash
python examples/scenarios/run_cookbook.py --output cookbook-run
python examples/scenarios/run_cookbook.py --recipe 2 --recipe 12 --output cookbook-selected
```

Use a new output directory for every invocation. The runner starts and stops fresh loopback fixtures, selects unused ports, substitutes only the origin in each YAML, checks final exit codes and counters, and saves evidence. A verified recipe may intentionally produce a failed or incomplete workload verdict. The runner returns 0 only if all selected recipes are verified. See [Phase 6 verification](../phase6-cookbook-verification.md).

### Run recipes manually

Except for TLS recipe 02 and self-contained benchmark recipe 11, start the loopback fixture in a separate terminal:

```bash
python examples/scenarios/fixture.py --port 8765
```

Then execute the recipe commands from the project root in another terminal. Stop the fixture with Ctrl-C when finished. If port 8765 is occupied, select an unused local port and change the YAML origin accordingly. Report files and runner output directories must not already exist. Shell commands with expected nonzero status should be run individually (not under a shell setting that exits on error).

```mermaid
flowchart LR
  O[Operator] -->|YAML and CLI| G[Stream tester]
  G <-->|HTTP / HTTPS on loopback| F[Synthetic origin]
  G -->|JSONL| R[Workload evidence]
  G -.->|Optional diagnostics| L[GlidePhaseLogger]
```

The fixture uses synthetic bytes resembling an object transfer, not a playable video. All bundled scenarios use loopback; the harness never enables remote execution. Performance thresholds are instructional and local. Review [operational responsibilities](../operations.md) before adapting anything to an authorized remote target.

## Scenario index

| Recipe | What it demonstrates |
|---|---|
| [01. First HTTP load test](01-first-http.md) | Connectivity; one complete HTTP 200 transfer |
| [02. Verified HTTPS media delivery](02-https.md) | Untrusted TLS rejected; explicitly trusted TLS succeeds |
| [03. Progressive media streaming](03-progressive.md) | Complete GET, digest and observed playback |
| [04. Byte-range media retrieval](04-byte-range.md) | Eight valid ranges and full-object digest |
| [05. Mixed media workloads](05-mixed.md) | Separate progressive and range cohorts |
| [06. Gradual load ramp-up](06-ramp.md) | Eight staggered clients |
| [07. Peak concurrency testing](07-peak.md) | 32 finite real-time virtual clients |
| [08. Sustained workload testing](08-sustained.md) | Four repeating clients for 12 seconds |
| [09. Playback starvation](09-starvation.md) | Successful transfer; intentional stall gate failure |
| [10. Performance acceptance testing](10-acceptance.md) | Normal pass; intentional startup-latency failure |
| [11. Generator capacity calibration](11-calibration.md) | Instrumented smoke benchmark and independent screen |
| [12. Failure and recovery testing](12-failure-recovery.md) | Timeout, malformed range, truncation and recovery |
| [13. Workload resource protection](13-resource-protection.md) | Request, rate, byte, client and failure caps |
| [14. Operational and production diagnostics](14-diagnostics.md) | Development, production default and INFO override |
| [15. Storage-constrained operation](15-fatal-only.md) | No routine logs; critical report-sink failure |
| [16. Performance regression testing](16-regression.md) | Matched baseline and injected startup regression |
