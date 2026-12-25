# 系统架构设计（AuraTracer Companion v9）

[AuraTracer Companion](https://github.com/yklbigdata/auratracer-companion-demo)（Apache-2.0，提交前为私有仓库，最终提交时计划公开）。离线验证 `pytest -v`：**60 passed**。

本文档描述「智迹闻·伴读」的三层架构、openJiuwen `0.1.20.post1` 工作流与 Rail 生命周期，
以及面向 **2 vCPU / 2 GB RAM** ECS 的轻量部署拓扑。所有组件均可在仓库中定位到真实源码与测试。

## 1. 架构总览：语料层 / Agent 层 / 交互层

```mermaid
flowchart TB
    subgraph DATA["① 公开语料与核验层（无私有正文）"]
        SEED["data/seed_events.json<br/>21 个真实多源公开事件<br/>build_id=20261218-3b893a5a920b22c7"]
        SQLITE_SRC["可选 SQLite 公开投影<br/>public_event_projection / historical_event_projection"]
        CORPUS["corpus.py :: AuraTracerCorpus<br/>normalize_event / list_events / search_events<br/>resolve_version / list_reports_window"]
        SANITIZE["corpus.py :: sanitize_public_payload<br/>递归剥离 content_text / *_content_text"]
        DIFF["diff_engine.py<br/>extract_claims / compute_version_diff<br/>fact_is_covered / annotate_event"]
        OPML["opml_audit.py<br/>parse_opml / audit_opml<br/>match_count 与 sample_size 分离"]
        SEED --> CORPUS
        SQLITE_SRC --> CORPUS
        CORPUS --> SANITIZE
        CORPUS --> DIFF
        CORPUS --> OPML
    end

    subgraph AGENT["② openJiuwen Agent 与记忆层"]
        TEAM["team.py :: CompanionAgentSystem<br/>ReActAgent x3: Reader / Verifier / Critic"]
        WORKFLOW["openjiuwen.Workflow<br/>Start -> reader -> verifier -> critic -> End"]
        TOOLS["tools.py :: build_companion_tools<br/>4 个真实 LocalFunction / ToolCard"]
        RAIL["rails.py :: CompanionHarnessRail(AgentRail)<br/>R1 保留报道 | R2 引用必填<br/>R3 最多3条标注 | R4 禁泄 content_text"]
        MEM["memory.py :: CompanionMemory<br/>LongTermMemory + SQLiteKVStore<br/>SQLiteVectorStore + SQLiteMessageStore"]
        LLM["llm_config.py :: UsageLedgerModel(Model)<br/>provider=antdigital, model=ling-3.2-air（MAAS_API_KEY）"]
        TEAM --> WORKFLOW
        TEAM --> TOOLS
        TEAM --> RAIL
        TEAM --> MEM
        TEAM --> LLM
    end

    subgraph WEB["③ FastAPI 服务与可安装 PWA 层"]
        SERVER["server.py :: create_app()<br/>/health /api/companion/* 静态与 PWA 路由"]
        UI["web/index.html + app.css + app.js<br/>v9_logic.js · 双态信息流/简报/标注/追问/全景/模型/机会/体检"]
        PWA["manifest.json + sw.js + icons/*.png<br/>私有 API 仅 network-only"]
        SERVER --> UI
        SERVER --> PWA
    end

    DATA --> AGENT
    AGENT --> WEB
    SANITIZE -. "所有 JSON 响应二次净化" .-> SERVER
```

**分层职责：**

| 层 | 关键文件 / 类 | 职责 | 关键测试 |
|---|---|---|---|
| 公开语料与核验层 | `src/auratracer_companion/corpus.py`（`AuraTracerCorpus`、`sanitize_public_payload`）、`diff_engine.py`、`opml_audit.py`、`schema.py` | 只读加载公开事件投影；URL 规范化；逐句 claim 抽取；已读版本差分；OPML 30 天窗口审计；永不读取/返回 `content_text` | `tests/test_corpus_diff.py`(7)、`tests/test_opml_audit.py`(4) |
| Agent 与记忆层 | `team.py`（`CompanionAgentSystem`）、`tools.py`（`build_companion_tools`）、`rails.py`（`CompanionHarnessRail`）、`memory.py`（`CompanionMemory`）、`llm_config.py` | 3 个真实 `ReActAgent` + `Workflow` 编排 + 4 个 `LocalFunction` 工具 + `AgentRail` 硬规则 + `LongTermMemory` 持久化；无密钥时问答 fail-closed | `tests/test_rails_and_team.py`(7)、`tests/test_memory_persistence.py`(3) |
| 服务与 PWA 层 | `server.py`（`create_app`）、`web/index.html`、`web/app.js`、`web/v9_logic.js`、`web/manifest.json`、`web/sw.js`、`web/icons/*.png` | 提供 REST API、用户隔离（`X-Companion-User`）、静态前端与可安装 PWA；无外部 CDN 依赖 | `tests/test_api_server.py`(4)、`tests/test_web_pwa.py`(6) |

## 2. openJiuwen Workflow 与 Rail 生命周期

```mermaid
sequenceDiagram
    autonumber
    participant U as 评委浏览器 / PWA
    participant API as FastAPI server.py
    participant SYS as team.py CompanionAgentSystem
    participant WF as openjiuwen.Workflow
    participant RE as ReActAgent Reader
    participant VE as ReActAgent Verifier
    participant CR as ReActAgent Critic
    participant RAIL as CompanionHarnessRail (R1-R4)
    participant TOOL as LocalFunction 工具 x4
    participant MEM as LongTermMemory (SQLite)
    participant LLM as 模型 (MaaS live 或 Scripted test)

    U->>API: GET /api/companion/events, /events/{id}
    API-->>U: 公开投影（claims/reports/event_versions，无 content_text）

    U->>API: POST /api/companion/read (X-Companion-User)
    API->>MEM: get_variables / add_memories 保存 ReadCursor
    API-->>U: cursor + diff + diff_status

    U->>API: POST /api/companion/qa
    API->>SYS: qa(user_id, question, event_id)
    SYS->>MEM: get_read_cursor / search_qa_notes
    SYS->>WF: invoke({payload}, create_workflow_session())
    Note over WF: Start -> reader -> verifier -> critic -> End

    WF->>RE: invoke(query, conversation_id)
    RE->>RAIL: before_invoke -> sets harness_rules
    loop Reader ReAct loop (<=6 iters)
        RE->>RAIL: before_model_call / after_model_call
        RE->>TOOL: event_search / event_version_diff / evidence_lookup / source_stats
        TOOL->>RAIL: before_tool_call / after_tool_call（R4 剥离私有字段）
        TOOL-->>RE: 工具结果（净化后 tool_msg.content）
    end
    RE-->>WF: 候选事实句 + [evidence: <report_id>|<url>]
    RE->>RAIL: after_invoke（R4 再净化 result）

    WF->>VE: invoke(候选题面 + valid evidence ids)
    VE->>RAIL: before_invoke / before_model_call
    VE->>TOOL: evidence_lookup
    VE-->>WF: JSON verdicts（缺失证据/非法 URL 必须 reject）
    VE->>RAIL: after_invoke

    WF->>CR: invoke(候选 + excluded_already_read + report_roles)
    CR->>RAIL: before_invoke / before_model_call
    CR->>TOOL: source_stats / evidence_lookup
    CR-->>WF: JSON verdicts（旧事实伪装新进展/转载冒充一手必须 reject）
    CR->>RAIL: after_invoke

    WF-->>SYS: final payload（candidates/verifier/critic）
    SYS->>RAIL: enforce_qa (R2/R4) + validate_report_preservation (R1)
    SYS->>MEM: record_qa_turn（消息 + 24 字符 id 情景笔记）
    SYS-->>API: QAResponse(team_audit + rail_trace + memory_trace)
    API-->>U: 仅保留 Verifier=accept AND Critic=accept AND Rail 通过的句子
```

### Rail 钩子与四条硬规则

```mermaid
flowchart LR
    subgraph HOOKS["CompanionHarnessRail (AgentRail) 真实生命周期钩子"]
        BI[before_invoke<br/>注入 harness_rules] --> BMC[before_model_call]
        BMC --> AMC[after_model_call<br/>R4 扫描模型响应]
        AMC --> BTC[before_tool_call]
        BTC --> ATC[after_tool_call<br/>R4 同步净化 tool_result 与 tool_msg.content]
        ATC --> BMC
        AMC --> AI[after_invoke<br/>R4 净化 result]
    end
    subgraph RULES["R1-R4 确定性执行器"]
        R1[R1 validate_report_preservation<br/>禁止删除/隐藏任何报道]
        R2[R2 enforce_annotations / enforce_qa<br/>evidence_id + http(s) URL 必填]
        R3[R3 enforce_annotations<br/>每篇最多 3 条标注]
        R4[R4 enforce_qa / enforce_diff / strip_private_content_text<br/>禁泄内容 + 非 primary 不得称一手]
    end
    HOOKS --> RULES
    RULES --> OUT[annotate_event / qa / briefing 输出]
```

- 钩子由 openJiuwen `ReActAgent` 运行时真实调用，测试
  `tests/test_rails_and_team.py::test_harness_rail_hooks_invoked_by_openjiuwen_react_agent`
  断言 `hooks_observed == ["before_invoke", "before_model_call", "after_model_call",
  "before_tool_call", "after_tool_call", "before_model_call", "after_model_call", "after_invoke"]`。
- `after_tool_call` 同时净化 `ctx.inputs.tool_result` 与 `ctx.inputs.tool_msg.content`
  （上游 0.1.20.post1 只改 `tool_result` 不会同步到模型上下文，见
  `ecosystem/upstream_contributions/03-agent-rail-after-tool-call-msg-sync/`）。
- 轨迹通过 `CompanionHarnessRail.snapshot_trace()` 写入
  `QAResponse.rail_trace` / `TeamAuditTrace.rails`，前端与评测均可审计。

## 3. 数据流与隐私边界

```mermaid
flowchart TB
    A["data/seed_events.json / SQLite 公开投影 / 远程只读 API"] --> B["sanitize_public_payload（入口净化）"]
    B --> C["normalize_event -> EventRecord / ReportRecord / claims"]
    C --> D1["读取: /events, /events/{id}"]
    C --> D2["游标: /read -> ReadCursor -> LongTermMemory"]
    C --> D3["差分: compute_version_diff -> VersionDiff"]
    C --> D4["标注: annotate_event -> InlineAnnotation (<=3)"]
    C --> D5["OPML: audit_opml -> OPMLAuditResponse"]
    C --> D6["问答: Reader -> Verifier -> Critic -> 共识门"]
    D1 --> E["FastAPI sanitize_public_payload（出口净化）"]
    D2 --> E
    D3 --> E
    D4 --> E
    D5 --> E
    D6 --> E
    E --> F["浏览器 / MCP 客户端 / 评委"]
    X["私有 content_text / full_text / article_body"] -. "始终被剥离，不入 EventRecord、不入响应、不入模型上下文" .-> B
```

- `schema.py` 中所有模型均无 `content_text` 字段；
- 输入源如被误写入私有正文，`corpus.sanitize_public_payload` 与
  `rails.strip_private_content_text` 双重递归剥离；
- 测试 `tests/test_corpus_diff.py::test_seed_corpus_loading_and_public_safety`、
  `tests/test_memory_persistence.py`、`tests/test_ecosystem_assets.py` 均断言无 `content_text` 泄漏。

## 4. v9 前端与部署

v9 双态界面区分访客与体验账号。Scheme A 行内发布方胶囊与「信息来源 Sources」展示出处，每日简报上限 40 条。模型榜包含 30px 官方状态条与 720px 详情抽屉，机会 / CFP 中心支持导出 `.ics`，移动端底部面板保留 44px 触控目标。

浏览器在普通 HTTP 演示站 <http://139.9.140.104> 上不会注册 Service Worker。请在 HTTPS 或 localhost 下验证离线外壳，私有 API 始终走网络。

线上使用非 editable wheel，由 systemd 管理。下图为 2 GB ECS 的 Docker Compose 复现方案。

```mermaid
flowchart TB
    USER["评委浏览器 / PWA<br/>手机或桌面"] -->|"HTTP :8000（或 COMPANION_PORT）"| ECS

    subgraph ECS["2 vCPU / 2 GB RAM ECS<br/>Docker Engine + Compose v2"]
        subgraph DC["docker compose 项目: auratracer-companion"]
            APP["容器 companion<br/>python:3.12-slim + openjiuwen==0.1.20.post1<br/>非 root appuser<br/>uvicorn --factory --host 0.0.0.0 --port 8000 --workers 1<br/>mem_limit: 1200m / restart: unless-stopped"]
            VOL[("bind mount<br/>./data/runtime:/app/data/runtime<br/>companion_memory.db WAL<br/>demo-usage.jsonl")]
        end
        HEALTH["HEALTHCHECK 每 30s<br/>GET http://127.0.0.1:8000/health"]
    end

    APP --> VOL
    APP --> HEALTH
    APP -. "MAAS_API_KEY" .-> MAAS["https://maas-api.antdigital.com/v1<br/>ling-3.2-air"]
    APP -. "备用 SUBQ_API_KEY" .-> SUBQ["https://api.subq.ai/v1<br/>model: subq-savant-1.4<br/>HTTPS 出站"]
```

**轻量要点（均对应真实文件）：**

- `Dockerfile` 使用 `python:3.12-slim`，通过 `pip install -e .` 安装 `openjiuwen==0.1.20.post1`
  与 FastAPI/uvicorn；非 root 用户 `appuser`（uid 10001）；`EXPOSE 8000`；
  内置 `HEALTHCHECK` 探测 `/health`；`CMD` 固定 `--workers 1`。
- `docker-compose.yml` 限制 `mem_limit: 1200m`、`restart: unless-stopped`，
  挂载 `./data/runtime:/app/data/runtime` 持久化 SQLite，注入
  `MAAS_API_KEY`、`SUBQ_API_KEY`、`COMPANION_DATA_DIR`、`COMPANION_MEMORY_DB`、`COMPANION_SEED_PATH`。
- 无 Milvus / Chroma / Redis / PostgreSQL 等外部服务：
  `memory.py` 以 `SQLiteKVStore`、`SQLiteVectorStore`、`SQLiteMessageStore`、`HashEmbedding`
  满足 `LongTermMemory` 的全部存储接口，单文件 SQLite（WAL + busy_timeout=15s）即可承载。
- 单 worker 限制内存开销，容量需通过实际压力测试确认。
  如需更大模型并发可横向扩容或接入外部 LLM 网关。

线上 30 分钟压测（2026-12-24，`1800.0s`、`concurrency=4`、`34,244` 请求）已完成：客户端 `ok_2xx=29,349`、`4,892` 预期故障注入 `400`、`3` 次 `502`（均约 `5.01s`，`99.991%`，严格门禁 `passed=false`）；压测窗口内服务端 nginx 未见 5xx（`MainPID=418571`、`NRestarts=0`），详见 [docs/deployment.md](deployment.md)。

D6 使用 `data/seed_events.json` 中 21 个真实公开事件（不含 `content_text` 正文键或正文值，仅保留字段名审计元数据）生成规则标注，直接调用 `openjiuwen.agent_evolving` 绕过 `openjiuwen.rsi` 缺少导出器依赖的问题。

上游已提交 Issue：RSI 依赖 [#4366](https://github.com/openJiuwen-ai/agent-core/issues/4366)、记忆 ID 长度 [#4367](https://github.com/openJiuwen-ai/agent-core/issues/4367)、工具消息同步 [#4368](https://github.com/openJiuwen-ai/agent-core/issues/4368)。
