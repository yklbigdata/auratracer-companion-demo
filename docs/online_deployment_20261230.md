# P0 生产上线记录（2026-12-30）

## 1. 变更范围与版本
- 仓库：`https://github.com/yklbigdata/auratracer-companion-demo`
- 本地验证代码提交：`ee48d20`（文档/PPT v2 同步在 `8810326`、`cbe9316`）
- 目标主机：华为云演示机 `139.9.140.104`，systemd 服务 `auratracer-companion.service`
- 部署时间：2026-12-30 22:44:04（Asia/Shanghai）
- 本地门禁：`pytest` **66 passed**；隔离预热真模型缓存 `ce-b529285c262b` 1/1 通过核验门禁。

## 2. 备份与回滚
- 部署前完整备份：`/opt/auratracer-companion/backups/pre-p0-20261230-224245`（软链 `backups/latest-pre-p0`）
  - `app-pre-p0.tar.gz`、`sitepkg-pre-p0.tar.gz`
  - SQLite 在线一致性备份 `companion_memory_pre_p0.db`（`integrity_check=ok`）
  - `demo-usage.jsonl`、`health-pre-p0.json`、`systemd-pre-p0.txt`
- 一键回滚脚本：备份目录内 `ROLLBACK.sh`（700，恢复 app、site-packages 并重启服务）。

## 3. 上线后指标
- 新 MainPID=`861210`，`NRestarts=0`，`active`，内存约 225 MB（上限 1200 MB）。
- `/health.thresholds`：`profile=tuned_eval_report`（`fact_overlap_threshold=0.5`、`strict_numeric_grounding=true`）。
- `/cached-qa` 返回 `llm_invoked=false`、`answer_origin=prewarmed_live_model_verified`、`citation_links` 真链接。

## 4. 真机浏览器 E2E（Playwright Chrome，SSH 本地转发验证后隧道已关闭）
1. 访客预置缓存问答：明确标注 `预热缓存 · 真模型预生成 · 本次未调用模型`，BleepingComputer/Axios 引文可点击。
2. 访客行内提问未登录拦截：正确跳转登录页、不发起模型调用；登录流程成功。
3. 登录态行内提问实时模型：徽标 `实时模型问答 · 已核验引证 · 本次真实调用模型`；正确答出 Firefox 81 个 / Linux 948 个漏洞并附 BleepingComputer 与 IT之家原文链接；`citations` 映射为可点击 `a.cite-pill`。
4. 登录态切换缓存模式：徽标 `预热缓存 · 真模型预生成（本次 0 模型调用）`，核验记录 JSON 为 `request_mode=user_selected_cache`、`llm_invoked=false`、`response_origin=preset_cache`、`answer_origin=prewarmed_live_model_verified`，弹出诚实 toast 提示。
5. 页面与 JS 均无 `12.40` / `金额示意` 等虚假余额文案；BYOK 标注为预览草稿、不冒充已切换。

## 5. 待办（需单独授权或外部审核）
- v2 更新包 `DEMO-智迹闻-智迹闻伴读-v2-20261230.zip` 发送 `contest@openjiuwen.com`：等待用户明确确认后再发送。
- 3 个 `agent-plugin`（`memory-safe-plugin`、`eval-holdout-plugin`、`snapshot-paginator-plugin`）仍处 Hub `PENDING` 审核；审核通过后回填文档/PPT 的「已上架」状态。
