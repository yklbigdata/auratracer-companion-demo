# D6 评测与离线 RSI 阈值调优报告

- 生成时间（UTC）：`2026-12-18T14:56:52.116163+00:00`
- openJiuwen 版本：`0.1.20.post1`
- 评测器：`openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`（真实 `batch_evaluate` 调用）
- 数据集：`64` 条（train `40` / test `24`），按 `event_id` 划分：train `13` 个事件 / test `8` 个事件，事件重叠 `0` 个，零泄漏验证 `True`
- 数据集来源：`data/seed_events.json` 的 21 个真实多源公开事件（真实 event_id / report_id / URL / 时间戳 / 来源角色 / 公开投影 claims），不含私有 `content_text`。

## 上游说明（如实记录）

- 直接使用真实 `openjiuwen.agent_evolving.evaluator.evaluator.MetricEvaluator`、`Case`、`Metric` 子类完成离线评测与阈值调优。
- `openjiuwen==0.1.20.post1` 中的 `openjiuwen.rsi` 存在未声明的可选依赖 `opentelemetry.exporter`，直接导入会报 `ModuleNotFoundError`（已提交上游 Issue [GitHub #4366](https://github.com/openJiuwen-ai/agent-core/issues/4366) / [#4193](https://github.com/openJiuwen-ai/agent-core/issues/4193)），未伪造执行轨迹。

## 指标定义
- **match_accuracy**：probe URL/title resolves to expected event id (or null)
- **substantive_false_dup_rate**：share of substantive (non-duplicate) cases wrongly classified as duplicate/abstained; lower is better
- **correction_miss_rate**：share of correction cases where correction is not detected; lower is better
- **repeat_open_reduction**：0.5 * suppressed/(suppressed_already_read + surfaced) from the actual diff/cursor suppression output + 0.5 * probe-level decision outcome (duplicate probe suppressed vs surfaced; substantive probe surfaced vs withheld); computed per case, never hardcoded

## 阈值

| 阈值 | Baseline | Tuned（仅 train 网格搜索） |
|---|---:|---:|
| `url_title_match_threshold` | `0.6` | `0.35` |
| `diff_novelty_threshold` | `0.38` | `0.5` |
| `abstain_confidence_threshold` | `0.35` | `0.65` |

网格候选数：`80`；选择依据：`train_only_composite_goodness`；`test_used_for_tuning=False`。

## 上线闭环（运行时接入说明）

- 后端启动时默认调用 `evolving.py::load_default_thresholds()` 加载本报告 `thresholds.tuned`，并强制 `strict_numeric_grounding=True`；报告文件缺失或损坏时才回退基线并在 `thresholds_meta.profile` 标为 `fallback_baseline`。
- 映射到在线差分 `DiffThresholds`：`diff_novelty_threshold=0.5` 映射为 `novelty_threshold=0.5`、`fact_overlap_threshold = 1 - 0.5 = 0.5`（未接入本报告前 `DiffThresholds.fact_overlap_threshold` 默认为 `0.62`）。在线差分 `compute_version_diff` 直接使用 `fact_overlap_threshold` 做 token 覆盖判定。
- `url_title_match_threshold=0.35` 与 `abstain_confidence_threshold=0.65` 用于 `evolving.py` 内的探针级事件匹配与重复抑制/弃答判定逻辑。
- 运行时实际生效配置可通过 `GET /health` 的 `thresholds` 字段直接核验（当前为 `profile=tuned_eval_report`、`fact_overlap_threshold=0.5`、`strict_numeric_grounding=true`）。

## 指标对比（train / held-out test）

| 指标 | 方向 | Train Baseline | Train Tuned | Test Baseline | Test Tuned | Test Δ |
|---|---|---:|---:|---:|---:|---:|
| `match_accuracy` | ↑ 越高越好 | 0.825 | 1.0 | 0.7917 | 1.0 | +0.2083 |
| `substantive_false_dup_rate` | ↓ 越低越好 | 0.0 | 0.0 | 0.0 | 0.0 | +0.0 |
| `correction_miss_rate` | ↓ 越低越好 | 0.0 | 0.0 | 0.0 | 0.0 | +0.0 |
| `repeat_open_reduction` | ↑ 越高越好 | 0.585 | 0.6724 | 0.616 | 0.6992 | +0.0832 |
| **composite_goodness** | ↑ | 0.8525 | 0.9181 | 0.8519 | 0.9248 | +0.0729 |

### 各指标计数（held-out test，baseline → tuned）

- 匹配正确：19/24 → 24/24
- 实质进展误判为重复/弃答：0/11 → 0/11
- 更正漏报：0/3 → 0/3
- 重复打开降低率（由实际 diff/cursor 抑制输出计算，非硬编码）：0.616 → 0.6992 (test suppressed_total 94→94, surfaced_total 221→222)

## 复现方式

```powershell
.venv\Scripts\python.exe scripts\run_eval_rsi.py
```

## 标注协议与局限

- 标注规则：{"new_fact": "Probe is a post-cursor claim from a report published after the read cursor that is not a duplicate of any already-read claim and does not use explicit correction/official-update wording.", "duplicate": "Either (a) a post-cursor claim whose wording closely restates an already-read claim (best similarity pair for that event), or (b) a claim belonging to an already-read report. It must not be surfaced as new progress.", "correction": "A post-cursor claim that explicitly corrects/revises earlier reporting, or an official/formal announcement (官方/正式/定档/公布/披露/宣布) with numeric/date detail that supersedes earlier speculative reporting in the read cursor.", "match_negative": "An unrelated URL + unrelated generic English title that belongs to no event in the corpus; expected_event_id is null."}
- Labels are rules-based annotations over real public reports, not human double-blind labels; each case carries provenance so disputes can be audited.
- Correction labels cover explicit correction wording and formal official updates present in the seed events; only a subset of events contain them.
- openjiuwen.rsi is not importable in 0.1.20.post1 due to an undeclared opentelemetry.exporter dependency (GitHub #4193 / #4366); MetricEvaluator / Case / Metric from openjiuwen.agent_evolving are used directly instead.
