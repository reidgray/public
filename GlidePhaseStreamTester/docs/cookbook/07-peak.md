# 07. Peak concurrency testing

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Start 32 finite real-time clients at once and verify successful completion under a small, bounded peak.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. The client cap is 64, but this workload deliberately starts only 32 clients.

## Runnable configuration

- [`07-peak.yaml`](../../examples/scenarios/07-peak.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 7 --output recipe-07-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/07-peak.yaml --output peak.jsonl
```

## Acceptance criteria and expected results

Exit 0; peak_active_clients=32, 32 completed sessions and requests, 16,777,216 received bytes, 32 observed playback completions.

## Interpret the evidence

Peak virtual clients are not peak TCP connections or physical users. Look at active_requests and generator CPU/lag to distinguish load demand from generator saturation.

## Operational considerations

This is a bounded concurrency demonstration. Use the calibration recipe and server monitoring before raising the peak. Stop if resource or service headroom deteriorates.
