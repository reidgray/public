# 03. Progressive media streaming

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Exercise one ordinary GET with a trusted SHA-256 and real-time modeled playback.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. Its payload is deterministic; the configured hash is computed from those original synthetic bytes.

## Runnable configuration

- [`03-progressive.yaml`](../../examples/scenarios/03-progressive.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 3 --output recipe-03-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/03-progressive.yaml --output progressive.jsonl
```

## Acceptance criteria and expected results

Exit 0; one completed HTTP request and session, 524,288 bytes, hash_verified=1 and playback_completed_observed=1.

## Interpret the evidence

At 4 Mb/s the object represents about 1.049 seconds of virtual media. Real-time mode holds the session until modeled playback drains; it is not a media decoder.

## Operational considerations

For real content calculate or obtain the digest independently over the exact expected representation. Update the CBR model for its real bitrate. Do not claim codec-level correctness.
