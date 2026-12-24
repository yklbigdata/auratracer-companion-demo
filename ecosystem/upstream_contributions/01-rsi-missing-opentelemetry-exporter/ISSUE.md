# `import openjiuwen.rsi` fails with `ModuleNotFoundError: No module named 'opentelemetry.exporter'` in a clean install

**Status:** 已提交 https://github.com/openJiuwen-ai/agent-core/issues/4366 / 仓库内附完整复现脚本与验证输出
**Target upstream:** `github.com/openJiuwen-ai/agent-core` (openJiuwen core)
**Observed version:** `openjiuwen==0.1.20.post1`, Python 3.12

## Summary

In a clean `pip install openjiuwen==0.1.20.post1` environment, importing the
top-level `openjiuwen.rsi` package raises:

```text
ModuleNotFoundError: No module named 'opentelemetry.exporter'
```

The `observability` OpenTelemetry exporter packages are declared only under the
optional `extra == "observability"` in package metadata, but `rsi` imports the
observability stack unconditionally. Users who install the default package get
an unimportable `openjiuwen.rsi` module.

## Environment

- `openjiuwen==0.1.20.post1`
- Python 3.12
- Clean virtual environment installed without the `observability` extra
- `importlib.metadata.requires("openjiuwen")` lists
  `opentelemetry-exporter-otlp-proto-grpc` / `opentelemetry-exporter-otlp-proto-http`
  with marker `extra == 'observability'`; `opentelemetry-exporter-otlp-proto-common`
  is not installed in the default environment.

## Steps to reproduce

```bash
python -c "import openjiuwen.rsi"
```

Or run the standalone repro in this folder:

```bash
python ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/repro.py
```

## Actual result

```text
Traceback (most recent call last):
  ...
  File ".../openjiuwen/rsi/harness_rsi/evaluator/case_backend.py", line 21, in <module>
    from openjiuwen.extensions.observability.setup import get_config, init_observability
  File ".../openjiuwen/extensions/observability/setup.py", line 15, in <module>
    from openjiuwen.extensions.observability.runtime import ObservabilityRuntime
  File ".../openjiuwen/extensions/observability/runtime.py", line 29, in <module>
    from openjiuwen.extensions.observability.callback_handler import OtelCallbackHandler
  File ".../openjiuwen/extensions/observability/callback_handler.py", line 44, in <module>
    from openjiuwen.extensions.observability.span_record_processor import StreamFrameRecord
  File ".../openjiuwen/extensions/observability/span_record_processor.py", line 20, in <module>
    from openjiuwen.extensions.observability.otlp_codec import (
  File ".../openjiuwen/extensions/observability/otlp_codec.py", line 14, in <module>
    from opentelemetry.exporter.otlp.proto.common._internal.trace_encoder import encode_spans
ModuleNotFoundError: No module named 'opentelemetry.exporter'
```

## Expected result

Either:

1. `import openjiuwen.rsi` succeeds in a default install (lazy/guarded import of
   the observability exporter), or
2. package metadata installs the required exporter modules by default
   (or the import error clearly instructs the user to install the
   `openjiuwen[observability]` extra).

## Impact

- The `openjiuwen.rsi` package is unusable in default installs despite shipping
  in the wheel.
- Downstream projects (including AuraTracer Companion) must avoid
  `openjiuwen.rsi` and call `openjiuwen.agent_evolving` evaluator APIs directly,
  or install undeclared optional dependencies manually.

## Workaround used downstream

Import and use `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`,
`openjiuwen.agent_evolving.dataset.Case`, and
`openjiuwen.agent_evolving.evaluator.metrics.base.Metric` directly (see
`src/auratracer_companion/evolving.py`). This is documented honestly in
`docs/eval_report.md` and `ecosystem/ecosystem_report.md`.
