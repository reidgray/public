# 09. Playback starvation

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Induce a mid-transfer delivery gap after startup and show a measurable virtual playback stall.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the fault fixture. /starve.bin delivers 64 KiB, waits 0.8 s, then sends the remainder. At 4 Mb/s the first portion represents about 0.131 s.

## System context

```mermaid
sequenceDiagram
    participant G as Virtual client
    participant F as Fault fixture
    G->>F: GET /starve.bin
    F-->>G: HTTP 200 + first 64 KiB
    Note over G: Start playback; buffer drains
    Note over F: Deliberate 0.8 s delivery gap
    Note over G: Playback stalls after buffer depletion
    F-->>G: Remaining bytes, EOF
    Note over G: Resume; observe drain and evaluate rebuffering
```

## Runnable configuration

- [`09-starvation.yaml`](../../examples/scenarios/09-starvation.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 9 --output recipe-09-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/09-starvation.yaml --output starvation.jsonl
```

## Acceptance criteria and expected results

Expected exit 1; successful full transfer but at least one stall, more than 0.3 modeled stalled seconds, and a violation of the 5% maximum observed rebuffering ratio.

## Interpret the evidence

A transport-successful result can fail playback acceptance. Compare stalled_seconds, played_seconds, stall_events and rebuffering_ratio; projected post-EOF time is excluded.

## Operational considerations

The fixture injects a deliberate gap; do not simulate outages against an unapproved service. The virtual model is constant-rate and does not directly measure decoded playback.
