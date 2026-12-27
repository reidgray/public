# 04. Byte-range media retrieval

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Verify eight exact 64 KiB HTTP ranges, representation continuity, HTTP 206 responses and full-object digest.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the range-capable HTTP fixture. It returns a stable ETag and Content-Range for valid requests.

## Runnable configuration

- [`04-byte-range.yaml`](../../examples/scenarios/04-byte-range.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 4 --output recipe-04-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/04-byte-range.yaml --output range.jsonl
```

## Acceptance criteria and expected results

Exit 0; one completed session, eight completed HTTP 206 requests, 524,288 bytes, one verified hash and resolved eligible range deadlines.

## Interpret the evidence

Inspect range_deadline_misses, met, censored and pending separately. The recipe checks accounting and integrity rather than requiring a zero-miss SLA. A full transfer is not necessarily an on-time transfer.

## Operational considerations

Range size trades request overhead against scheduling and buffering. A server returning unexpected full bodies or invalid Content-Range is not silently accepted as a valid range.
