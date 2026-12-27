# 08. Sustained workload testing

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Repeat real-time sessions across four clients for twelve seconds and verify continuous progress.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. One-second telemetry intervals make progress and boundary cancellations visible.

## Runnable configuration

- [`08-sustained.yaml`](../../examples/scenarios/08-sustained.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 8 --output recipe-08-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/08-sustained.yaml --output sustained.jsonl
```

## Acceptance criteria and expected results

Exit 0; about twelve seconds of workload time, peak four clients, at least twelve transfers and observed playback completions, no failed requests or sessions. Boundary cancellations are permitted.

## Interpret the evidence

Review interval throughput and failure counts, startup and lag, and resource usage trends. Cancellation at the planned deadline is distinguished from transfer failure.

## Operational considerations

Twelve seconds exercises session repetition and continuing work, not production endurance; plan longer controlled runs and sufficient report/log space, with independent CPU, memory, FD and server trends.
