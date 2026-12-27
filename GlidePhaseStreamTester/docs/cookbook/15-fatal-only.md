# 15. Storage-constrained operation

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Verify fatal-only diagnostics preserve critical failure visibility without routine log files.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Install the same pinned logger, start the HTTP fixture, and use new nonexistent log directories. The second command uses a controlled Python API sink that deliberately raises on final report delivery.

## System context

```mermaid
flowchart LR
    G[StreamTester] --> R[Primary JSONL report or report sink]
    G --> D{Fatal diagnostic event?}
    D -->|No| N[No routine diagnostic files]
    D -->|Yes| S[CRITICAL on stderr]
```

## Runnable configuration

- [`15-fatal-only.yaml`](../../examples/scenarios/15-fatal-only.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 15 --output recipe-15-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/15-fatal-only.yaml --log-profile FATAL_ONLY --log-dir ./fatal-normal-logs --output fatal-normal.jsonl
python examples/scenarios/fatal_probe.py examples/scenarios/15-fatal-only.yaml --log-dir ./fatal-probe-logs
```

## Acceptance criteria and expected results

Normal: exit 0, full transfer, no stderr diagnostic and no log directory. Probe: exit 2, CRITICAL ST-491 on stderr, no log directory. It intentionally cannot acknowledge the final report.

## Interpret the evidence

FATAL_ONLY is not a substitute for primary telemetry or monitoring. Ordinary acceptance violations are not fatal. Capture stderr via an external collector if fatal evidence must survive process termination.

## Operational considerations

Run the artificial sink failure only in a controlled environment. Without report storage, stream the primary report to a suitable consumer; a quiet fatal-only logger is not proof of a successful performance test.
