# 14. Operational and production diagnostics

[Cookbook index](README.md) · [Configuration reference](../configuration.md)

## Objective

Verify real GlidePhaseLogger integration under development, default production, and a deliberate production INFO override.

## Prerequisites

Complete the [common setup](README.md#before-you-begin). Install GlidePhaseLogger v0.3.1 from the pinned source described in diagnostics.md; start the HTTP fixture. Use a separate new private directory for each diagnostic run.

## Runnable configuration

- [`14-diagnostics.yaml`](../../examples/scenarios/14-diagnostics.yaml)

The linked YAML files are complete runnable configurations, not excerpts.

## Execute

For automatic, isolated execution and assertions:

```bash
python examples/scenarios/run_cookbook.py --recipe 14 --output recipe-14-verification
```

To run the underlying commands manually:

```bash
glidephase-streamtester examples/scenarios/14-diagnostics.yaml --log-profile DEVELOPMENT --log-dir ./logs-development --log-max-lines 100 --log-max-files 3 --output development.jsonl
glidephase-streamtester examples/scenarios/14-diagnostics.yaml --log-profile PRODUCTION --log-level INFO --log-dir ./logs-production-info --log-max-lines 100 --log-max-files 3 --output production-info.jsonl
glidephase-streamtester examples/scenarios/14-diagnostics.yaml --log-profile PRODUCTION --log-dir ./logs-production-default --log-max-lines 100 --log-max-files 3 --output production-default.jsonl
```

## Acceptance criteria and expected results

All three exit 0 with completed work and independent valid reports. DEVELOPMENT records startup ST-100 and terminal ST-190. PRODUCTION at INFO records terminal ST-190. Default PRODUCTION validates a private directory but creates no normal log file. No more than three diagnostic files per populated directory.

## Interpret the evidence

A normal quiet PRODUCTION run is intentional: the default threshold is CRITICAL. Increase severity detail only for a diagnosed need. Logs are not acceptance/measurement data; stdout and report content remain separate.

## Operational considerations

Protect directories, configure retention appropriate for storage budget, monitor diagnostic degradation, and reset overrides after investigation. This exercise checks bounded retention settings and real log delivery, not a forced rotation stress test.
