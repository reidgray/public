# 12. Failure and recovery testing

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Exercise four independently controlled failures: header timeout, malformed range, truncated body, and a temporary 503 followed by a successful retry session.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the fault fixture. Restart it before recovery and before subsequent repetitions so its first-request counter is reset. It delays /slow.bin 650 ms, sends an invalid range on /bad-range.bin, closes /short.bin early, and returns 503 only on the first /recover.bin request.

## System context

```mermaid
sequenceDiagram
    participant G as Repeating virtual client
    participant F as Loopback fault origin
    G->>F: First GET
    F-->>G: HTTP 503
    Note over G: Record failure and wait for backoff
    G->>F: New session / GET
    F-->>G: HTTP 200 + full object
    Note over G: Record successful completion separately
```

## Runnable configuration

- [`12-timeout.yaml`](../../examples/scenarios/12-timeout.yaml)
- [`12-malformed-range.yaml`](../../examples/scenarios/12-malformed-range.yaml)
- [`12-truncated.yaml`](../../examples/scenarios/12-truncated.yaml)
- [`12-recover.yaml`](../../examples/scenarios/12-recover.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 12 --output recipe-12-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/12-timeout.yaml --output timeout.jsonl
glidephase-streamtester examples/scenarios/12-malformed-range.yaml --output malformed-range.jsonl
glidephase-streamtester examples/scenarios/12-truncated.yaml --output truncated.jsonl
# Restart fixture, then:
glidephase-streamtester examples/scenarios/12-recover.yaml --output recovery.jsonl
```

## Acceptance criteria and expected results

First three cases: exit 1, one failed request and session, zero completed sessions, corresponding timeout/range/payload errors. Recovery: exit 0, exactly one 503/failed session, later successful sessions and at least 280 ms measured between the first and second fixture requests (configured initial backoff 300 ms).

## Interpret the evidence

Error categories separate transport failure from timing gates. Recovery is by a new session, not by pretending the failed request completed. This recipe explicitly tolerates up to 50% resolved failures in the recovery control.

## Operational considerations

Never inject faults into a production service without an agreed fault plan. Backoff mitigates retry amplification but does not replace workload caps or incident response.
