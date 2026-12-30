# 华为云首次正式提交回执（2026-12-30）

记录时间：`2026-12-30 20:19:45`（Asia/Shanghai）。核验页面：[华为云大赛提交作品页](https://developer.huaweicloud.com/competition/information/1300000328/submission)（登录团队账号 `hw_008617580663867_01`，团队名 `智迹闻`）。

## 1. 提交结果核验

| 核验项 | 实测结果 |
|---|---|
| 上传文件名（即作品列表显示名称） | `DEMO-智迹闻-智迹闻伴读.zip` |
| 本地文件大小 | `8,105,613` 字节（`7.73 MiB`，远低于 500 MiB 限制） |
| 本地 SHA-256 | `90b8b1aeb963f1d37d489d9e11c634cb7e03106506da4edb9416d392384d6cee` |
| ZIP 完整性与结构 | `zipfile.testzip()` 返回 `None`；根目录 `DEMO-智迹闻-智迹闻伴读/`，严格 7 个文件 |
| 包内文件清单 | `README.md`、`docs/architecture.md`、`docs/technical_solution.md`、`docs/deployment.md`、`demo/demo_video.mp4`、`ecosystem/ecosystem_report.md`、`presentation/defense.pptx`（零代码文件、零子压缩包、`.md` 全部纯 LF UTF-8） |
| 上传通道与网络状态 | 华为云组件分片上传（5 个分片）全部 HTTP 200；`upload-file-confirm`、`get-competition-works`、`works/count` 全部 HTTP 200 |
| 作品列表新增记录 | `DEMO-智迹闻-智迹闻伴读.zip` ｜ 阶段 `DEMO提交` ｜ 提交时间 `2026-12-30 20:19:45` ｜ 作品分数 `评分中` ｜ 反馈信息 `无` |
| 累计提交次数 | `团队已经上传 1 次（1/10）`（剩余 9 次额度） |
| 平台参数 | `competition_id=099d1ce2e260432eb298901d93a3f278`，`stage_id=55ac004132384c509a4f7e6089500b25`；上传确认 trace id `6c83fe6045624fa2a306e4e329cfac7d` |

## 2. 排期与平台维护期规则交叉核对

- **官方群【重要通知】原文**（用户于 2026-12-28 提供）：
  - 「复赛DEMO提交截止时间调整至1月3日 24:00。」
  - 「复赛评审时间调整为：1月4日—1月10日。」
  - 「⚠️ 重要提醒：12月30日之后华为云大赛官网将进行维护，临时关闭。此期间请将作品提交至赛事邮箱：`contest@openjiuwen.com`；**已经在官网完成提交的队伍无需重复提交**。」
- **今晚（2026-12-30）24:00 平台公告口径**：华为云开发者活动平台存在平台级业务下线/维护公告（下线时间 `2026-12-30 24:00`），与本赛事群通知中「12月30日之后官网维护临时关闭」相互印证。
- **本队合规状态**：已于官网维护/下线窗口前（`20:19:45`）完成正式提交，直接落入「**已经在官网完成提交的队伍无需重复提交**」条款，**无需在维护期向 `contest@openjiuwen.com` 重复发送相同版本**，也不受官网临时关闭影响。
- **AtomGit 迁移核查**：`https://competitions.atomgit.com/competition/2101924684006498306/intro` 当前仅为赛事展示页（赛事介绍 / 赛题发布 / 作品投票 / 获奖名单 / 赛事QA），未开放作品上传入口；因此维护期间若需提交优化更新版，唯一确认的官方备用通道是邮箱 `contest@openjiuwen.com`。

## 3. 后续可选优化版提交策略（1 月 3 日 24:00 前）

1. **已在 GitHub `main` 实时生效、无需重传 ZIP 的改进**：公开仓源码、文档链接修正、生态贡献说明、PPT 生成脚本等直接推送 `main`（提交包 `README.md` 已指向 GitHub `main` 源码仓）。
2. **必须打进 ZIP 才生效的改动**（例如 3 个 Hub 插件审核通过后回填 `APPROVED` 状态与公开链接到 `ecosystem_report.md` / `defense.pptx`）：
   - 若官网仍开放且团队已登录：可直接使用剩余 9 次额度在官网重新上传同名 ZIP（会生成新的提交记录）。
   - 若官网已进入维护关闭期：经队长确认后，将新版 `DEMO-智迹闻-智迹闻伴读.zip` 发送至 `contest@openjiuwen.com`，邮件标题建议 `【DEMO更新提交】智迹闻 - 智迹闻伴读 - 优化更新版`，正文注明首次官网提交时间 `2026-12-30 20:19:45` 与本版新增改进点。
3. **代码版本与包内材料一致性**：每次重新打包前确认 `presentation/defense.pptx` 尾页标注的代码版本 SHA 与包内 `README.md` 所述 `main` 提交一致。
