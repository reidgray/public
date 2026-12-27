# 01. First HTTP load test

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Verify installation, configuration parsing, connectivity, and one fully delivered synthetic object.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture and validate the configuration before running it.

## Runnable configuration

- [`01-first-http.yaml`](../../examples/scenarios/01-first-http.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 1 --output recipe-01-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/01-first-http.yaml --validate
glidephase-streamtester examples/scenarios/01-first-http.yaml --output first-http.jsonl
```

## Acceptance criteria and expected results

Exit 0; one HTTP 200, one completed session, one completed request, 524,288 payload bytes; no failed operations.

## Interpret the evidence

Use the final event, not the last periodic snapshot. A pass proves the application could reach the origin and receive the object; it does not establish capacity or latency SLA compliance.

## Operational considerations

Keep the first test small and local. For a real target use an authorized origin and verify the payload size, encoded bitrate, DNS and TLS before increasing load.
