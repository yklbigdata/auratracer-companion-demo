# News Verifier + Critic Expert Team (openJiuwen SwarmSkill)

A reusable openJiuwen **Expert Team** package that adds a strict binary
Verifier + Critic consensus gate, backed by the real `CompanionHarnessRail`
(R1–R4), to any news / RAG / RSS agent pipeline.

It blocks three high-risk failure modes:

1. **Uncited claims** — missing / unknown `evidence_id` or non-`http(s)` source URL.
2. **Old facts disguised as new progress** — recycled already-read facts wrapped
   in "最新进展 / 首次突破" wording.
3. **Syndicated / rewrite role laundering** — `syndicated`, `generated_rewrite`
   or `unconfirmed` reports labelled as "一手材料 / primary source".

## What is inside

- `verifier_critic_pack.py` — exports `build_verifier_critic_team()`,
  `abuild_verifier_critic_team()`, `run_fixture()`, `load_fixture()`,
  `deterministic_verify()`, `deterministic_critic()`.
- Builds two real `openjiuwen.core.single_agent.agents.react_agent.ReActAgent`
  instances (Verifier card `news-verifier`, Critic card `news-critic`).
- Registers a real `CompanionHarnessRail` on each agent via
  `await agent.register_rail(rail)` (R1 report preservation, R2 citation
  requirement, R3 max 3 annotations, R4 no private `content_text`).
- Exposes two real `openjiuwen.core.foundation.tool.LocalFunction` tools:
  `verify_citation` (Verifier) and `inspect_source_role` (Critic).
- `fixtures/consensus_cases.json` — self-contained 10-case fixture.

## 快速运行

在专家团 ZIP 解压根目录使用 Python 3.12。包内 `src/` 附带核验所需的伴读模块。

```bash
python -m pip install openjiuwen==0.1.20.post1 'httpx>=0.27.0' 'pydantic>=2.7.0'
python verifier_critic_pack.py
```

已安装项目依赖时，也可在仓库根目录运行以下命令。

```bash
python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py
```

The CLI prints pure JSON (`all_passed: true`, 10/10 cases; 8 blocked,
2 accepted). Exit code is `0` only when all 10 cases match expected outcomes.

## Drop-in usage

```python
import sys
# 在解压目录中直接导入；从仓库根目录调用时先添加资产目录。
sys.path.insert(0, "ecosystem/assets/news-verifier-critic-team")
from verifier_critic_pack import build_verifier_critic_team, load_fixture

team = build_verifier_critic_team()          # sync constructor (no running loop)
fixture = load_fixture()                      # 10 cases
summary = team.evaluate_fixture(fixture)
assert summary["all_passed"] and summary["case_count"] == 10
assert summary["blocked_by"]["verifier"] >= 1  # uncited blocked
assert summary["blocked_by"]["critic"] >= 1    # old-fact / role laundering blocked
```

Inside async code use `team = await abuild_verifier_critic_team(model=your_openjiuwen_model)`.

To gate your own candidates, build a case dict with `valid_report_ids`,
`report_roles`, `excluded_already_read` and `candidates` (each candidate has
`text`, `evidence_id`, `source_url`), then call `team.evaluate_case(case)`.
A sentence survives only when **Verifier accepts AND Critic accepts AND the
Harness rail accepts it**; otherwise it is rejected with explicit reasons.

## Compatibility & license

- `openjiuwen>=0.1.20.post1`, Python >= 3.11.
- Apache-2.0.

[publish_status] 待上架 / 仓库内附完整源码与验证脚本
