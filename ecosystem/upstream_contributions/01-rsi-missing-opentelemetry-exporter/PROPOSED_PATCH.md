# Proposed patch — lazy/guarded observability import for `openjiuwen.rsi`

**Status:** 待提交 / 仓库内附完整源码与验证脚本

## Root cause

`openjiuwen/rsi/harness_rsi/evaluator/case_backend.py` imports the
observability setup module at module import time, which transitively imports
`openjiuwen/extensions/observability/otlp_codec.py`. That file imports
`opentelemetry.exporter.otlp.proto.common._internal.trace_encoder.encode_spans`
unconditionally, while the exporter distribution is only declared under the
optional `observability` extra in package metadata. A default install therefore
fails on `import openjiuwen.rsi`.

## Minimal patch (option A: lazy optional import in `otlp_codec.py`)

Make the exporter import lazy and degrade gracefully when observability extras
are absent:

```diff
--- a/openjiuwen/extensions/observability/otlp_codec.py
+++ b/openjiuwen/extensions/observability/otlp_codec.py
@@ -11,10 +11,17 @@
-from opentelemetry.exporter.otlp.proto.common._internal.trace_encoder import encode_spans
+try:
+    from opentelemetry.exporter.otlp.proto.common._internal.trace_encoder import (
+        encode_spans,
+    )
+except ModuleNotFoundError:  # observability extra not installed
+    encode_spans = None
+
+
+def _require_exporter() -> None:
+    if encode_spans is None:
+        raise RuntimeError(
+            "OpenTelemetry exporter is not installed; "
+            "install `openjiuwen[observability]` to enable RSI observability."
+        )
```

Then guard the function that calls `encode_spans` with `_require_exporter()`.
This keeps `import openjiuwen.rsi` working in a default install while giving a
clear, actionable error only when an observability code path is actually used.

## Alternative patch (option B: declare dependencies)

If RSI is expected to always require observability, move the exporter
dependencies out of `extra == 'observability'` into the default dependency list
in `pyproject.toml` (or install them from the `rsi` extra and document it):

```diff
 dependencies = [
     ...
+    "opentelemetry-exporter-otlp-proto-common>=1.25.0",
+    "opentelemetry-exporter-otlp-proto-grpc>=1.25.0",
+    "opentelemetry-exporter-otlp-proto-http>=1.25.0",
 ]
```

Option A is preferred because default users should not pay the observability
dependency weight just to import `openjiuwen.rsi`.

## Regression test

Add a test that runs in a clean environment (no observability extra):

```python
def test_import_rsi_without_observability_extra():
    import importlib
    module = importlib.import_module("openjiuwen.rsi")
    assert module is not None
```

And a unit test for the guarded code path:

```python
def test_rsi_observability_reports_actionable_error(monkeypatch):
    import openjiuwen.extensions.observability.otlp_codec as codec
    monkeypatch.setattr(codec, "encode_spans", None)
    with pytest.raises(RuntimeError, match="openjiuwen\\[observability\\]"):
        codec._require_exporter()
```

## Verification in this repository

- `repro.py` reproduces `ModuleNotFoundError: No module named 'opentelemetry.exporter'`
  against `openjiuwen==0.1.20.post1`; observed output is saved in
  `VERIFIED_OUTPUT.txt`.
- Downstream workaround: `src/auratracer_companion/evolving.py` uses
  `openjiuwen.agent_evolving` directly and documents the upstream issue in
  `data/eval_report.json` (`upstream_notes`) and `docs/eval_report.md`.
