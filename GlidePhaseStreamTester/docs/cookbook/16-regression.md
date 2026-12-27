# 16. Performance regression testing

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Compare identical finite workloads against a baseline and a deliberately delayed candidate, with a 200 ms maximum-increase threshold.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. Both workloads contain three identical-sized transfers and the same rate, group, settings and acceptance criteria; /slow.bin adds a fixed 650 ms header delay.

## Runnable configuration

- [`16-baseline.yaml`](../../examples/scenarios/16-baseline.yaml)
- [`16-candidate.yaml`](../../examples/scenarios/16-candidate.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 16 --output recipe-16-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/16-baseline.yaml --output baseline.jsonl
glidephase-streamtester examples/scenarios/16-candidate.yaml --output candidate.jsonl
python examples/scenarios/compare_runs.py baseline.jsonl baseline.jsonl --max-startup-increase-ms 200
python examples/scenarios/compare_runs.py baseline.jsonl candidate.jsonl --max-startup-increase-ms 200
```

## Acceptance criteria and expected results

Both workload runs exit 0. Self-comparison exits 0; candidate comparison exits 1 with a detected increase greater than 200 ms. Invalid or incompatible comparisons exit 2.

## Interpret the evidence

The comparator uses maximum observed startup per group, not an estimate of tail significance. It requires matching group IDs, criteria, completed work and startup counts. Check configurations and host conditions yourself; matching telemetry alone does not prove identical experiments.

## Operational considerations

Use multiple controlled repetitions, representative data and comparable resources for actual regression decisions. Keep baseline artifacts immutable; a single synthetic A/B pair is a detector demonstration, not statistical certification.
