# 13. Workload resource protection

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Demonstrate shared request count/rate, application-byte, planned-client and failure-stop limits.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. The deliberately invalid client-count configuration is validation-only and must not send requests.

## System context

```mermaid
flowchart LR
    C[Virtual clients] --> A{Shared admission}
    A -->|Allowed| T[HTTP request]
    A -->|Request cap or failure stop| S[Stop new work]
    T --> B{Byte reservation}
    B -->|Allowed| R[Read response]
    B -->|Budget exhausted| S
    R --> E[Final budget and acceptance evidence]
```

## Runnable configuration

- [`13-request-limit.yaml`](../../examples/scenarios/13-request-limit.yaml)
- [`13-byte-limit.yaml`](../../examples/scenarios/13-byte-limit.yaml)
- [`13-client-limit.yaml`](../../examples/scenarios/13-client-limit.yaml)
- [`13-failure-limit.yaml`](../../examples/scenarios/13-failure-limit.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 13 --output recipe-13-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/13-request-limit.yaml --output request-cap.jsonl
glidephase-streamtester examples/scenarios/13-byte-limit.yaml --output byte-cap.jsonl
glidephase-streamtester examples/scenarios/13-client-limit.yaml --validate
glidephase-streamtester examples/scenarios/13-failure-limit.yaml --output failure-cap.jsonl
```

## Acceptance criteria and expected results

Request cap: exit 3, exactly three admissions at two requests/s, burst one; at least 0.95 s elapsed and request_limit stop. Byte cap: exit 3, exactly 100,000 application bytes and payload_limit stop. Client cap: exit 2, invalid configuration. Failure cap: exit 1, one observed failure and failure_limit stop.

## Interpret the evidence

Inspect workload_budget.stop_reasons and the incomplete verdict. A budget-limited run is not evidence of service failure unless acceptance independently fails. The request-rate limit is a token-bucket ceiling, not a throughput commitment.

## Operational considerations

Limits count application operations and bytes; socket buffers, network packets and remote side effects are different. Use independent infrastructure controls and stop procedures.
