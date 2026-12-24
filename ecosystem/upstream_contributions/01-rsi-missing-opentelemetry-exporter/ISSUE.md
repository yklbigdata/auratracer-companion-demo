# 默认安装下 `import openjiuwen.rsi` 报 `ModuleNotFoundError: No module named 'opentelemetry.exporter'`

双向同步： [GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) ↔ [GitCode #2937](https://gitcode.com/openJiuwen/agent-core/issues/2937)

**发现场景：** 智迹闻伴读（AuraTracer Companion，基于 `openjiuwen==0.1.20.post1` 构建）
**目标仓库：** `openJiuwen-ai/agent-core`
**复现版本：** `openjiuwen==0.1.20.post1`，Python 3.12

> **补充核查（2026-12-24，`develop@0.1.23`）：** `develop` 分支中 `openjiuwen/extensions/observability/otlp_codec.py` 已移除对 `opentelemetry.exporter` 的直接导入，且 `pyproject.toml` 已将 `opentelemetry-sdk>=1.45.1` 移入基础依赖；但 `openjiuwen/extensions/observability/runtime.py`、`telemetry_logs.py`、`exporters/langfuse.py` 仍在模块顶层无条件导入 `opentelemetry.exporter.otlp.proto.*`，导致未安装 `observability` extra 的默认环境在导入 `openjiuwen.rsi`（及部分测试收集）时仍存在缺包风险。

## 问题摘要

在干净的 `pip install openjiuwen==0.1.20.post1` 环境中（未安装 `observability` 可选依赖），直接执行 `import openjiuwen.rsi` 会抛出：

```text
ModuleNotFoundError: No module named 'opentelemetry.exporter'
```

包元数据中 `opentelemetry-exporter-otlp-proto-grpc` 与 `opentelemetry-exporter-otlp-proto-http` 仅声明在可选依赖 `extra == "observability"` 下（且 `opentelemetry-exporter-otlp-proto-common` 未单独声明），而 `openjiuwen.rsi` 在模块导入阶段无条件引入了 observability 链路，导致默认安装用户无法导入 `openjiuwen.rsi`。

## 复现环境

- `openjiuwen==0.1.20.post1`
- Python 3.12
- 未安装 `openjiuwen[observability]` extra 的干净虚拟环境
- `importlib.metadata.requires("openjiuwen")` 显示 `opentelemetry-exporter-otlp-proto-grpc` / `opentelemetry-exporter-otlp-proto-http` 均仅在 `extra == 'observability'` 下声明；`opentelemetry-exporter-otlp-proto-common` 未安装。

## 复现步骤

在仓库根目录运行，实测输出见 [VERIFIED_OUTPUT.txt](VERIFIED_OUTPUT.txt)。

```bash
python ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/repro.py
python -c "import openjiuwen.rsi"
```

## 实际结果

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

## 期望结果

1. 默认安装（不带 `observability` extra）时，`import openjiuwen.rsi` 可以成功执行（对可选 exporter 做延迟/保护导入）；或
2. 将必需依赖移入基础依赖，或在导入异常时给出明确提示（如提示安装 `openjiuwen[observability]`）。

## 影响与下游绕过方式

- 默认安装下 `openjiuwen.rsi` 无法直接导入使用。
- 下游项目（如智迹闻伴读）目前绕开 `openjiuwen.rsi`，直接调用 `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`、`openjiuwen.agent_evolving.dataset.Case` 和 `openjiuwen.agent_evolving.evaluator.metrics.base.Metric` 完成评测与阈值调优。

## 建议修复方向

- 对 `runtime.py`、`telemetry_logs.py` 等处的 `opentelemetry.exporter` 导入采用延迟/保护导入，仅在真正启用 OTLP 导出路径时检查依赖并抛出含 `openjiuwen[observability]` 安装指引的明确异常；
- 增加一条干净环境下的回归测试：`importlib.import_module("openjiuwen.rsi")` 不依赖 `observability` extra。

应用层实现见 `src/auratracer_companion/evolving.py`。
