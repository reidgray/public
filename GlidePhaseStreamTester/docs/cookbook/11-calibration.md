# 11. Generator capacity calibration

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Measure generator versus fixture resource use and a controlled steady-state range workload using the Phase 5 benchmark harness.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). No separately started fixture; the supervisor creates an isolated loopback server. Install psutil using benchmarks/requirements.txt.

## Runnable configuration

The benchmark creates the complete configuration at `calibration/smoke-range-0016-off-r1/config.yaml`; see [benchmark plan](../../benchmarks/plan.py).

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 11 --output recipe-11-verification
```

To run the underlying commands manually:

```bash
python -m pip install -r benchmarks/requirements.txt
python benchmarks/run_benchmarks.py smoke --output calibration
python benchmarks/verify_results.py calibration
```

## Acceptance criteria and expected results

Both commands exit 0 with valid evidence: one 16-client eight-second range case, successful workload acceptance and complete accounting. The independent capacity screen may pass or fail; read summary.json.

## Interpret the evidence

Use the generated complete workload YAML in calibration/smoke-range-0016-off-r1/config.yaml and process-samples.json. Compare steady Mbps against nominal demand, generator versus fixture CPU/RSS, lag, range deadlines and rebuffering. A nonpassing screen is a measurement, not a harness success claim.

## Operational considerations

Repeat the controlled sweep on a representative, isolated host before selecting usable capacity. A one-core-equivalent CPU percentage is not machine-wide utilization; also characterize real network and origin headroom.
