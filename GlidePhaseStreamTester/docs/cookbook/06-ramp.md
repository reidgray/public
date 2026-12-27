# 06. Gradual load ramp-up

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Stagger eight continuous real-time clients over 1.5 seconds, then observe their cumulative arrival and phase timing.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Start the HTTP fixture. Use the 0.25 s periodic reports and final event.

## Runnable configuration

- [`06-ramp.yaml`](../../examples/scenarios/06-ramp.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 6 --output recipe-06-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/06-ramp.yaml --output ramp.jsonl
```

## Acceptance criteria and expected results

Exit 0; peak_active_clients=8 and at least one periodic event shows a nonzero clients_started value smaller than eight; completed work exists.

## Interpret the evidence

Plot clients_started, active_clients, payload Mbps and generator lag against elapsed_seconds. A ramp that is too short may conceal resource saturation. Deadline cancellations are allowed explicitly for the repeating clients.

## Operational considerations

In real tests increase concurrency in reviewed steps; observe server health as well as generator capacity. Do not extrapolate this small ramp to production scale.
