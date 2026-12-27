# 10. Performance acceptance testing

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Run matching acceptance gates against a normal and intentionally delayed endpoint.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. The delayed endpoint waits 650 ms before responding; both gates require maximum startup <=300 ms and every started session to start playback.

## Runnable configuration

- [`10-accept-pass.yaml`](../../examples/scenarios/10-accept-pass.yaml)
- [`10-accept-fail.yaml`](../../examples/scenarios/10-accept-fail.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 10 --output recipe-10-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/10-accept-pass.yaml --output acceptance-pass.jsonl
glidephase-streamtester examples/scenarios/10-accept-fail.yaml --output acceptance-fail.jsonl
```

## Acceptance criteria and expected results

Normal: exit 0, one complete transfer. Delayed: exit 1, one complete transfer and startup_latency_max_ms violation. The failed acceptance is a successful negative control.

## Interpret the evidence

Read acceptance.groups.*.violations and insufficient_evidence, not just a shell status. An undefined metric cannot satisfy an enabled threshold.

## Operational considerations

Select service-specific limits before executing. Shared-host scheduling can affect startup; the generous local positive-control limit is not a universal SLA. In CI, preserve nonzero exits rather than suppressing them.
