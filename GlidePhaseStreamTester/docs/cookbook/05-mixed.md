# 05. Mixed media workloads

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Run two virtual client groups concurrently with different modes, encoded rates and paths.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. Both paths provide the same deterministic bytes; the two rates deliberately model different client playback demand.

## Runnable configuration

- [`05-mixed.yaml`](../../examples/scenarios/05-mixed.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 5 --output recipe-05-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/05-mixed.yaml --output mixed.jsonl
```

## Acceptance criteria and expected results

Exit 0; two completed progressive sessions / two requests and two completed range sessions / sixteen requests. Each group receives 1,048,576 bytes.

## Interpret the evidence

Compare group-specific failures, startup and stalls. The acceptance engine evaluates each cohort separately; a healthy cohort cannot mask a failing one.

## Operational considerations

Choose groups from actual workload demographics rather than arbitrary averages. Keep total client count and shared budgets in scope.
