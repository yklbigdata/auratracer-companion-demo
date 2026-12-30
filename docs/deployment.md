# 部署与运维手册（Docker Compose / 本地 Python / 浸泡测试）

[AuraTracer Companion](https://github.com/yklbigdata/auratracer-companion-demo)（Apache-2.0，已公开开源）。离线验证 `pytest -v`：**60 passed**。

本手册面向 **2 vCPU / 2 GB RAM** 云主机（如华为云 ECS）与本地评委复现环境，
所有命令与配置均与仓库中 `Dockerfile`、`docker-compose.yml`、`.env.example`、
`scripts/soak_test.py` 保持一致。

---

## 1. 前置条件

| 项目 | 要求 |
|---|---|
| 操作系统 | Linux（推荐 Ubuntu 22.04+ / EulerOS）或 Windows 11 / macOS |
| Docker 方案 | Docker Engine 24+、Docker Compose v2（`docker compose version` 可用） |
| 本地 Python 方案 | Python **3.12**（`pyproject.toml` 要求 `>=3.11`）+ pip |
| 网络 | 默认实时问答访问 `https://maas-api.antdigital.com/v1`，旧渠道访问 `https://api.subq.ai/v1` |
| 端口 | 默认 8000（可通过 `COMPANION_PORT` 修改宿主机映射端口） |
| 公开数据 | 仓库内已含 `data/seed_events.json`（21 个真实公开事件）、`data/eval_report.json`、`data/sample_feeds.opml`，无需额外下载 |

线上使用非 editable wheel，由 systemd 管理。更新前端后需重新构建、安装 wheel 并重启服务。
部署时将 `COMPANION_REPO_ROOT` 指向含公开 data 目录的项目根目录，显式设置
`COMPANION_SEED_PATH` 和可写的 `COMPANION_MEMORY_DB` 路径。下面提供 Compose 与本地复现方式。

浏览器在普通 HTTP 演示站 <http://139.9.140.104> 上不会注册 Service Worker。请在 HTTPS 或 localhost 下验证离线外壳，私有 API 始终走网络。

---

## 2. Docker Compose 一键部署（推荐）

```bash
cd auratracer-companion-demo

# 1) 准备环境变量文件（不填两种密钥 也可运行；问答接口会 503 fail-closed）
cp .env.example .env
# 可选：启用真实 LLM 问答
# edit .env -> MAAS_API_KEY=<YOUR_API_KEY>

# 2) 构建并启动
docker compose up -d --build

# 3) 健康检查
curl http://127.0.0.1:8000/health

# 4) 查看日志 / 停止
docker compose logs -f --tail=100
docker compose down
```

### 2.1 镜像与容器要点（对应 `Dockerfile` / `docker-compose.yml`）

- 基础镜像：`FROM python:3.12-slim`；
- 安装：`pip install -e .` 自动安装 `pyproject.toml` 中的
  `openjiuwen==0.1.20.post1`、FastAPI、uvicorn、httpx、Pydantic v2 等；
- 非 root 运行：创建 `appuser`（uid 10001）并 `USER appuser`；
- 只拷贝公开数据：`data/seed_events.json`、`data/eval_dataset.json`、
  `data/eval_report.json`、`data/sample_feeds.opml`，**不拷贝** `data/runtime` 或任何 `.db`；
- 启动命令：

```bash
uvicorn auratracer_companion.server:create_app --factory \
  --host 0.0.0.0 --port 8000 --workers 1
```

单 worker 设计避免多进程重复加载 openJiuwen 与 SQLite 内存翻倍；异步 FastAPI 足以服务多评委并发；

- `HEALTHCHECK`：每 30s 探测 `http://127.0.0.1:8000/health`（`start-period=20s`）；
- `docker-compose.yml`：
  - `mem_limit: 1200m`（为 2 GB ECS 预留系统内存）；
  - `restart: unless-stopped`；
  - 端口 `${COMPANION_PORT:-8000}:8000`；
  - 卷 `./data/runtime:/app/data/runtime` 持久化 `companion_memory.db`（SQLite WAL）与
    `demo-usage.jsonl`；
  - 环境变量 `MAAS_API_KEY`、`SUBQ_API_KEY`、`COMPANION_DATA_DIR`、`COMPANION_MEMORY_DB`、
    `COMPANION_SEED_PATH`；
  - Compose 会自动读取当前目录 `.env` 做 `${VAR}` 插值（若 `.env` 不存在，所有
    `${VAR:-default}` 仍使用默认值，可零配置启动）。

### 2.2 验证服务

```bash
curl http://127.0.0.1:8000/health
```

关键字段应包含：

- `"ok": true`、`"status": "ok"`；
- `"openjiuwen_version": "0.1.20.post1"`；
- `"seed_build_id": "20261218-3b893a5a920b22c7"`、`"event_count": 21`；
- `"source_bodies_included": false`；
- `"memory_backend": "sqlite+openjiuwen.LongTermMemory"`；
- `"llm_configured": true/false`（取决于所选渠道是否有密钥），且响应中**不含 API Key**。

---

## 3. 本地 Python 3.12 部署

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -v

# 启动服务（默认读取 data/seed_events.json，记忆库写入 data/runtime/companion_memory.db）
.\.venv\Scripts\python.exe -m uvicorn auratracer_companion.server:create_app `
    --factory --host 127.0.0.1 --port 8000
```

### Linux / macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
pytest -v
uvicorn auratracer_companion.server:create_app --factory --host 127.0.0.1 --port 8000
```

### 环境变量（本地与容器通用）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MAAS_API_KEY` | 空 | 线上默认 antdigital/ling-3.2-air 的密钥 |
| `SUBQ_API_KEY` | 空 | 旧渠道备用密钥，两者均为空时实时追问返回 `503 LLM_NOT_CONFIGURED` |
| `COMPANION_PORT` | `8000` | 仅 compose 宿主机端口映射使用 |
| `COMPANION_DATA_DIR` | 仓库 `data/runtime`（容器 `/app/data/runtime`） | 运行期数据目录；未显式设 DB 路径时使用其中 `companion_memory.db` |
| `COMPANION_MEMORY_DB` | `${COMPANION_DATA_DIR}/companion_memory.db` | SQLite 记忆库路径 |
| `COMPANION_SEED_PATH` | 仓库 `data/seed_events.json` | 公开语料种子路径（也兼容旧名 `AURATRACER_SEED_PATH`） |
| `COMPANION_REPO_ROOT` | 源码上两级目录（容器 `/app`） | 定位 `data/eval_report.json`、`data/sample_feeds.opml` |
| `SUBQ_BASE_URL` / `SUBQ_MODEL` | `https://api.subq.ai/v1` / `subq-savant-1.4` | 可选覆盖 SUBQ 接口 |

---

## 4. `MAAS_API_KEY` 配置与 fail-closed 行为

- **不配置（默认）**：`load_llm_config()` 得到空 `api_key`，
  `CompanionAgentSystem.model` 为 `None`；`POST /api/companion/qa` 明确返回
  HTTP **503**，detail 以 `LLM_NOT_CONFIGURED:` 开头，**绝不编造 LLM 回答**。
  其余功能（事件查询、已读游标、增量简报、语义标注、OPML 审计、记忆导出/删除、
  D6 评测摘要、PWA 首页）全部可用且不调用任何模型。
- **配置 MaaS 后**：`build_subq_model()` 构造真实 `UsageLedgerModel`（openJiuwen `Model`），
  `model_name=ling-3.2-air`、`base_url=https://maas-api.antdigital.com/v1`、
  `temperature=0.2`、`max_tokens=4096`，关闭推理模式；
  每次调用记录到独立用量账本 `data/runtime/demo-usage.jsonl`（容器内为挂载卷）；
  模型调用失败时接口返回 502 `LLM_CALL_FAILED`，不返回伪造输出。
- **渠道选择**：默认优先 MaaS，未配置时回退到 SUBQ。BYOK 仅保留本地配置预览（界面标注「未接入后端」，点击不切换通道），实时问答统一使用服务端渠道。
- **问答缓存与预热**：默认加载 `data/qa_cache.json`（由 `scripts/prewarm_qa_cache.py` 用真模型生成并经核验通过），访客默认走「缓存问答」（不实时调用模型、明确标注），登录用户可在界面显式选择「缓存问答 / 实时模型」。运行时差分阈值默认读取 `data/eval_report.json` 的 tuned 阈值（`fact_overlap_threshold=0.5`、`strict_numeric_grounding=true`）。
- **密钥安全**：`MAAS_API_KEY` 与 `SUBQ_API_KEY` 仅从环境变量读取；`.env` 被 `.gitignore` 忽略；
  仓库、镜像层、日志与 `/health` 均不写入密钥；错误信息如包含密钥会被替换为 `[REDACTED]`。

---

## 5. 30 分钟并发稳定性与故障注入测试

`scripts/soak_test.py` 模拟多名评委并发访问下列端点（不含实时问答），并注入两类故障：

1. 畸形 OPML（未闭合 XML）必须返回 4xx，绝不能 5xx；
2. 缺少 `X-Companion-User` 请求头的 `/api/companion/briefing` 必须返回 400，绝不能 5xx。

测试覆盖端点：

- `GET /health`、`/`、`/manifest.json`、`/sw.js`；
- `GET /api/companion/events`、`POST /api/companion/read`、`GET /api/companion/briefing`、
  `GET /api/companion/annotate/{event_id}`、`POST /api/companion/opml-audit`、
  `GET /api/companion/eval-summary`、`GET /api/companion/memory/export`、
  `DELETE /api/companion/memory`；
- 故障注入：畸形 OPML、缺请求头；
- 每个 worker 使用独立用户（`{user_prefix}-{worker}`），互不污染已读记忆。

### 30 分钟测试命令

线上 30 分钟实测（2026-12-24 16:39:41–17:09:50 CST，`python scripts/soak_test.py --base-url http://139.9.140.104 --minutes 30 --concurrency 4`）：

- **客户端汇总**：`1800.0s`、`2,446` 轮、`34,244` 请求，`ok_2xx=29,349`、`client_4xx=4,892`（均为预期故障注入 400）、`connection_errors=0`、`unexpected_status=0`；客户端记录 `3` 次 `502`（`/sw.js`、`/health`、`/api/companion/memory` 各 1 次，均约 `5.01s`，成功率 `99.991%`），`mean=210.52ms`、`p50=69.93ms`、`p95=1090.73ms`、`max=5016.43ms`；`passed=false`（严格门禁要求客户端 `unhandled_5xx == 0`）。
- **服务端取证**：`auratracer-companion.service` 全程 `MainPID=418571`、`NRestarts=0`（内存 `622 MiB / 1.7 GiB`，Swap `0 B`）；`/var/log/nginx/access.log` 与 `error.log` 在压测窗口内 **`0` 次 5xx**（当日唯一 1 次 `502` 为 `16:39:15` 重启预热窗口）。客户端 3 次 `5.01s` 的 `502` 未抵达服务端 nginx，具体网络/代理环节原因待查。

```powershell
# 先启动本地或 Docker 服务后执行
.\.venv\Scripts\python.exe scripts\soak_test.py `
    --base-url http://127.0.0.1:8000 `
    --duration-seconds 1800 `
    --concurrency 4
```

短时冒烟（5 秒）：

```powershell
.\.venv\Scripts\python.exe scripts\soak_test.py --duration-seconds 5 --concurrency 2
```

输出 JSON 字段：`passed`、`total_requests`、`ok_2xx`、`client_4xx`、
`unhandled_5xx`、`unexpected_status`、`connection_errors`、`fault_injection`
（`malformed_opml` / `missing_header` 的状态码分布）、`per_endpoint`、
`latency_ms`（mean/p50/p95/max）。退出码 0 当且仅当：
`total_requests > 0` 且 `unhandled_5xx == 0` 且 `unexpected_status == 0` 且
`connection_errors == 0`。

自动化测试 `tests/test_ecosystem_assets.py::test_soak_script_in_process_smoke`
通过 `httpx.ASGITransport(app=create_app(...))` 在进程内执行短时并发冒烟，
断言 0 个 5xx、故障注入均为 400、全部 14 个端点探针均被覆盖。

---

## 6. 隐私与数据管理

- **零私有正文**：`schema.py` 无 `content_text` 字段；`corpus.sanitize_public_payload`
  与 `rails.strip_private_content_text` 递归剥离 `content_text` / `*_content_text` /
  `full_text` / `article_body` / `body_html`；`/health` 显式返回
  `source_bodies_included: false`。
- **零数据库入库**：`.gitignore` 忽略 `data/runtime/`、`*.db`、`*.db-wal`、`*.db-shm`、
  `.env`、`.env.*`（但保留 `.env.example`）。
- **用户数据导出/删除**：
  - `GET /api/companion/memory/export`（需 `X-Companion-User`）：返回游标、变量、
    历史消息、笔记与 `memory_trace`；
  - `DELETE /api/companion/memory`（需 `X-Companion-User`）：删除该用户全部记忆数据；
  - `POST /api/companion/read/sync` 必须显式 `consent=true` 才导入本地已读数据。
- **持久化卷**：仅 `./data/runtime` 需要备份；容器重建不丢记忆库。
- **许可证**：Apache-2.0（根目录 `LICENSE`）。

---

## 7. 故障排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| `docker compose up` 提示端口占用 | 8000 被占用 | 在 `.env` 设 `COMPANION_PORT=8080`，访问 `http://127.0.0.1:8080` |
| `/health` 中 `llm_configured: false` | 所选渠道缺少密钥 | 正常 fail-closed；配置 `.env` 后 `docker compose up -d` 重启即可启用问答 |
| `/api/companion/qa` 返回 503 | 所选渠道缺少密钥 且未注入测试模型 | 配置密钥或按测试方式注入 `ScriptedCompanionModel` |
| `/api/companion/qa` 返回 502 | 模型上游失败或密钥错误 | 检查所选渠道的 Base URL、密钥与网络出站；日志中密钥已脱敏 |
| `/api/companion/eval-summary` 返回 404 | 镜像/部署缺少 `data/eval_report.json` | 确认使用仓库 `Dockerfile`（已 COPY 该文件）或本地运行于仓库根目录；重新生成可跑 `scripts/run_eval_rsi.py` |
| OPML 上传返回 400 | XML 畸形、含 `DOCTYPE/ENTITY` 或非 UTF-8 | 使用标准 OPML 2.0 UTF-8 文件，勿含 DTD/ENTITY |
| OPML 上传返回 413 | 文件超过 1,000,000 字节 | 精简订阅源后重试 |
| 容器被 OOM kill | 并发过高或模型响应过大 | 保持单 worker；`mem_limit: 1200m`；降低并发；必要时升级内存 |
| 写入记忆报 `database is locked` | 多进程同时写同一 SQLite | 保持 `--workers 1`；SQLite 已配置 WAL 与 `busy_timeout=15000` |
| 本地运行找不到 `auratracer_companion` | 未安装包 | 在仓库根目录执行 `pip install -e ".[dev]"` |
| `import openjiuwen.rsi` 失败 | 上游 `0.1.20.post1` 未声明 `opentelemetry.exporter` | 评测直接使用 `openjiuwen.agent_evolving`；见 `ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/` |
| 上传/展示中文乱码 | 终端编码非 UTF-8 | 设置 `PYTHONIOENCODING=utf-8`，HTTP 均为 UTF-8 JSON |
| 健康检查一直 unhealthy | 启动慢于 20s 或端口非 8000 | 查看 `docker compose logs`；容器内固定监听 8000，不要改容器端口 |

上游已提交 Issue：RSI 依赖 [#4366](https://github.com/openJiuwen-ai/agent-core/issues/4366)、记忆 ID 长度 [#4367](https://github.com/openJiuwen-ai/agent-core/issues/4367)、工具消息同步 [#4368](https://github.com/openJiuwen-ai/agent-core/issues/4368)。
