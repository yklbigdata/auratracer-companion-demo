/* 智迹闻 · AuraTracer v9「群青纪要 · Editorial Monograph」双态前端
 * Vanilla ES module, ZERO build step, ZERO external CDN.
 * Talks strictly to local FastAPI /api/companion/* & /health endpoints.
 * v9: Scheme A inline publisher pills + evidence popover/bottom sheet,
 *     40-cap important-only briefing, 30px status ribbon + 720px model drawer,
 *     AI Opportunities & CFP hub with client-side .ics export.
 */

import {
  BRIEFING_MAX_IMPORTANT,
  SOURCE_FILTER_DEFS,
  BRIEFING_CADENCES,
  BRIEFING_DENSITIES,
  OPP_CATEGORIES,
  sourceCategory,
  sourceCategoryCounts,
  sourceRoleBadge,
  shortPublisher,
  resolveCiteEntries,
  buildCitePillLabel,
  reportExcerpt,
  selectBriefingImportant,
  briefingIssueKey,
  briefingProgress,
  briefingSourcePreview,
  benchmarkBadge,
  compareProviderCosts,
  buildEnvTemplate,
  countdownInfo,
  filterOpportunities,
  opportunityCategoryCounts,
  buildIcs,
} from './v9_logic.js?v=v9-4';

const READING_KEY = 'auratracer-reading-v1';
const MIGRATED_KEY = 'auratracer_migrated_v1';
const BRIEFING_PROGRESS_KEY = 'auratracer-briefing-progress-v1';
const OPP_SUBMISSIONS_KEY = 'auratracer-opportunity-submissions-v1';
const OPP_SAVED_KEY = 'auratracer-opportunity-saved-v1';
const DEFAULT_EVENT_ID = 'ce-b529285c262b';
const IT_HOME_READ_AT = '2026-11-06T12:00:00+00:00';
const VALID_USER_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const BRIEFING_ISSUE_NO = '042';
const BRIEFING_MAX_CAP = BRIEFING_MAX_IMPORTANT; // hard cap 40

const ROLE_LABELS = {
  primary: '一手',
  reported_evidence: '一线',
  commentary: '观点',
  syndicated: '转载',
  generated_rewrite: '改写',
  unconfirmed: '待核',
};

const OPP_CAT_LABELS = {
  contest: '竞赛',
  hackathon: '黑客松',
  cfp: 'CFP 征稿',
  event: '会议与活动',
  compute: '算力与资助',
};

// ---------------------------------------------------------------------------
// Demo model directory (clearly labelled 示意数据 · guanlan model_body fields)
// ---------------------------------------------------------------------------
const DEMO_MODELS = [
  {
    id: 'deepseek-v4', name: 'DeepSeek-V4', org: 'DeepSeek', ctx: '128K · 文/代码', score: '80.9',
    price: '¥2.0 起 / M', change: '补充复现误差表', alert: false, open: true, tab: 'eval', followed: true,
    releaseDate: '2026-11-28', independentUrl: '/models/deepseek-v4/',
    description: '开源权重通用与代码主力模型（复用 model_body.html 全部原生字段 · 示意数据）',
    currency: '¥', inputPrice: 2.00, outputPrice: 8.00,
    baseUrl: 'https://api.deepseek.com/v1', modelId: 'deepseek-chat',
    providers: [
      { name: 'DeepSeek 官方 API', inputPrice: 2.00, outputPrice: 8.00, currency: '¥' },
      { name: '第三方托管 B', note: '标注非官方', inputPrice: 2.40, outputPrice: 9.60, currency: '¥' },
      { name: '某云企业版', note: '缺缓存报价', inputPrice: null, outputPrice: null, currency: '¥' },
    ],
    benchmarks: [
      { name: 'SWE-bench Verified (2026)', category: '代码', score: '71.4%', n: 14, percentile: 84, source: '官方评测', date: '12-02' },
      { name: 'AIME 2026 (pass@1)', category: '数学', score: '88.0%', n: 12, percentile: 79, source: '第三方复现', date: '12-06' },
      { name: 'FrontierCode 2.0', category: '代码', score: '39.2%', n: 3, percentile: null, source: '社区评测', date: '12-12' },
      { name: 'LongBench v2', category: '长文本', score: '62.5%', n: 8, percentile: 72, source: '第三方复现', date: '12-10' },
      { name: 'GPQA Diamond', category: '推理', score: '68.9%', n: 9, percentile: 71, source: '第三方复现', date: '12-09' },
    ],
    community: {
      n: 12, positive: 7, mixed: 3, negative: 2, tags: ['代码', '长文本', '工具调用'],
      reviews: [
        { author: 'X · @dev_lin', platform: 'X', date: '12-14', tag: '代码', tagText: '代码 · 工具调用', sentiment: '正面', text: '在多文件重构下函数签名一致性稳定，但超长上下文偶发重复检查，建议配合显式测试门禁。', url: 'https://x.com/' },
        { author: 'X · @eval_notes', platform: 'X', date: '12-13', tag: '长文本', tagText: '长文本', sentiment: '混合', text: '128K 上下文内检索尚可，极长输入成本仍需按实际调用频次测算。', url: 'https://x.com/' },
        { author: '社区评测汇总', platform: '社区', date: '12-12', tag: '工具调用', tagText: '工具调用', sentiment: '负面', text: '复杂工具链下偶发格式漂移，需要额外重试与校验层。', url: 'https://example.com/' },
      ],
    },
  },
  {
    id: 'o3-pro', name: 'OpenAI o3-pro', org: 'OpenAI', ctx: '200K · 文/图', score: '86.4',
    price: '输入 ¥145 / 输出 ¥580', change: '批处理缓存延至 24h', alert: true, open: false, tab: 'composite', followed: true,
    releaseDate: '2026-11-18', independentUrl: '/models/openai-o3-pro/',
    description: '高推理预算通用模型，面向复杂科学与代码任务（示意数据）',
    currency: '¥', inputPrice: 145, outputPrice: 580,
    baseUrl: 'https://api.openai.com/v1', modelId: 'o3-pro',
    providers: [
      { name: 'OpenAI 官方 API', inputPrice: 145, outputPrice: 580, currency: '¥' },
      { name: '第三方托管 A', note: '标注非官方', inputPrice: 158, outputPrice: 632, currency: '¥' },
    ],
    benchmarks: [
      { name: 'GPQA Diamond', category: '推理', score: '85.2%', n: 9, percentile: 88, source: '官方评测', date: '11-20' },
      { name: 'SWE-bench Verified (2026)', category: '代码', score: '74.1%', n: 7, percentile: 86, source: '第三方复现', date: '11-24' },
      { name: 'AIME 2026 (pass@1)', category: '数学', score: '91.4%', n: 3, percentile: null, source: '社区评测', date: '12-01' },
    ],
    community: {
      n: 8, positive: 4, mixed: 2, negative: 2, tags: ['推理', '代码'],
      reviews: [
        { author: 'X · @sci_bench', platform: 'X', date: '12-11', tag: '推理', tagText: '推理', sentiment: '正面', text: '多步科学推理链条完整，适合高价值离线任务。', url: 'https://x.com/' },
        { author: '社区评测汇总', platform: '社区', date: '12-09', tag: '代码', tagText: '代码', sentiment: '负面', text: '单价偏高，日常代码补全性价比一般。', url: 'https://example.com/' },
      ],
    },
  },
  {
    id: 'seed-2-2', name: 'Seed 2.2 Turbo', org: '字节跳动', ctx: '256K · 文/图', score: '84.2',
    price: '输入 ¥6.0 / 输出 ¥18.0', change: '较上周 +2.1', alert: false, open: false, tab: 'composite', followed: true,
    releaseDate: '2026-11-25', independentUrl: '/models/seed-2-2-turbo/',
    description: '长上下文中英双语模型，性价比均衡（示意数据）',
    currency: '¥', inputPrice: 6.0, outputPrice: 18.0,
    baseUrl: 'https://ark.cn-beijing.volces.com/api/v3', modelId: 'seed-2.2-turbo',
    providers: [
      { name: '火山方舟官方', inputPrice: 6.0, outputPrice: 18.0, currency: '¥' },
      { name: '第三方托管 B', note: '标注非官方', inputPrice: 7.2, outputPrice: 21.6, currency: '¥' },
    ],
    benchmarks: [
      { name: 'C-Eval 2.0', category: '推理', score: '82.6%', n: 11, percentile: 80, source: '官方评测', date: '11-28' },
      { name: 'LongBench v2', category: '长文本', score: '66.2%', n: 6, percentile: 77, source: '第三方复现', date: '12-03' },
      { name: 'SWE-bench Verified (2026)', category: '代码', score: '61.8%', n: 4, percentile: null, source: '社区评测', date: '12-07' },
    ],
    community: {
      n: 10, positive: 5, mixed: 3, negative: 2, tags: ['长文本', '中文'],
      reviews: [
        { author: 'X · @cn_llm', platform: 'X', date: '12-12', tag: '长文本', tagText: '长文本', sentiment: '正面', text: '中文长文档摘要稳定，价格友好。', url: 'https://x.com/' },
        { author: '社区评测汇总', platform: '社区', date: '12-10', tag: '长文本', tagText: '长文本', sentiment: '混合', text: '长上下文后段召回略有衰减。', url: 'https://example.com/' },
      ],
    },
  },
  {
    id: 'mistral-5', name: 'Mistral 5 Flash', org: 'Mistral AI', ctx: '1M · 文/图', score: '81.7',
    price: '输入 ¥3.5 / 输出 ¥10.5', change: '接入首批云平台', alert: false, open: false, tab: 'eval', followed: false,
    releaseDate: '2026-11-21', independentUrl: '/models/mistral-5-flash/',
    description: '超长上下文轻量推理模型，适合批量文档流水线（示意数据）',
    currency: '¥', inputPrice: 3.5, outputPrice: 10.5,
    baseUrl: 'https://api.mistral.ai/v1', modelId: 'mistral-5-flash',
    providers: [
      { name: 'Mistral 官方 API', inputPrice: 3.5, outputPrice: 10.5, currency: '¥' },
      { name: '第三方托管 C', note: '标注非官方', inputPrice: 4.2, outputPrice: 12.6, currency: '¥' },
    ],
    benchmarks: [
      { name: 'MMLU-Pro', category: '推理', score: '78.4%', n: 13, percentile: 74, source: '第三方复现', date: '12-04' },
      { name: 'LongBench v2', category: '长文本', score: '70.1%', n: 5, percentile: 83, source: '第三方复现', date: '12-08' },
      { name: 'HumanEval+', category: '代码', score: '81.0%', n: 3, percentile: null, source: '社区评测', date: '12-11' },
    ],
    community: {
      n: 7, positive: 3, mixed: 2, negative: 2, tags: ['长文本', '代码'],
      reviews: [
        { author: 'X · @docpipe', platform: 'X', date: '12-13', tag: '长文本', tagText: '长文本', sentiment: '正面', text: '百万上下文流水线吞吐表现稳定。', url: 'https://x.com/' },
        { author: '社区评测汇总', platform: '社区', date: '12-10', tag: '代码', tagText: '代码', sentiment: '负面', text: '复杂代码修复时容易遗漏边界条件。', url: 'https://example.com/' },
      ],
    },
  },
  {
    id: 'claude-4', name: 'Claude 4 Sonnet', org: 'Anthropic', ctx: '200K · 文/图', score: '80.3',
    price: '输入 ¥21.5 / 输出 ¥108', change: '无近期变动', alert: false, open: false, tab: 'composite', followed: false,
    releaseDate: '2026-10-30', independentUrl: '/models/claude-4-sonnet/',
    description: '长文写作与代码审查模型，工具调用稳健（示意数据）',
    currency: '¥', inputPrice: 21.5, outputPrice: 108,
    baseUrl: 'https://api.anthropic.com/v1', modelId: 'claude-4-sonnet',
    providers: [
      { name: 'Anthropic 官方 API', inputPrice: 21.5, outputPrice: 108, currency: '¥' },
      { name: '第三方托管 A', note: '标注非官方', inputPrice: 23.5, outputPrice: 118, currency: '¥' },
    ],
    benchmarks: [
      { name: 'SWE-bench Verified (2026)', category: '代码', score: '73.2%', n: 10, percentile: 82, source: '官方评测', date: '11-15' },
      { name: 'GPQA Diamond', category: '推理', score: '74.6%', n: 8, percentile: 76, source: '第三方复现', date: '11-29' },
      { name: 'AIME 2026 (pass@1)', category: '数学', score: '64.0%', n: 2, percentile: null, source: '社区评测', date: '12-04' },
    ],
    community: {
      n: 11, positive: 6, mixed: 3, negative: 2, tags: ['代码', '长文本'],
      reviews: [
        { author: 'X · @review_bot', platform: 'X', date: '12-12', tag: '代码', tagText: '代码', sentiment: '正面', text: '代码评审意见具体，能指出隐藏回归风险。', url: 'https://x.com/' },
        { author: '社区评测汇总', platform: '社区', date: '12-08', tag: '长文本', tagText: '长文本', sentiment: '混合', text: '长文改写风格自然，但输出价格偏高。', url: 'https://example.com/' },
      ],
    },
  },
  {
    id: 'jev-1-16', name: 'Jev 1.16', org: '开源社区', ctx: '64K · 文本', score: '—',
    price: '开源权重 · 价格待核', change: '12-16 刚发布 · 待测', alert: false, open: true, tab: 'recent', followed: false,
    releaseDate: '2026-12-16', independentUrl: '/models/jev-1-16/',
    description: '刚发布的开源权重模型，评测样本尚不足（示意数据）',
    currency: '¥', inputPrice: null, outputPrice: null,
    baseUrl: 'https://huggingface.co/', modelId: 'jev-1.16',
    providers: [
      { name: '社区权重自托管', note: '缺托管报价', inputPrice: null, outputPrice: null, currency: '¥' },
    ],
    benchmarks: [
      { name: 'MMLU-Pro (社区初测)', category: '推理', score: '—', n: 2, percentile: null, source: '社区评测', date: '12-16' },
      { name: 'HumanEval+ (社区初测)', category: '代码', score: '—', n: 1, percentile: null, source: '社区评测', date: '12-16' },
    ],
    community: {
      n: 2, positive: 1, mixed: 1, negative: 0, tags: ['推理'],
      reviews: [
        { author: 'X · @oss_watch', platform: 'X', date: '12-16', tag: '推理', tagText: '推理', sentiment: '混合', text: '权重已放出，复现脚本仍在补齐。', url: 'https://x.com/' },
      ],
    },
  },
];

// 8 official API providers (slimmed into the 30px expandable Status Ribbon)
const DEMO_SERVICES = [
  { id: 'openai', name: 'OpenAI API', status: '正常', verified: '14:00', note: '近期无未恢复事故', comps: [['Chat & Responses API', '正常'], ['Batch API', '正常']], url: 'https://status.openai.com', followed: true },
  { id: 'anthropic', name: 'Anthropic API', status: '正常', verified: '14:00', note: '09:15 延迟已恢复', comps: [['Messages API', '正常'], ['Claude Console', '正常']], url: 'https://status.anthropic.com', followed: true },
  { id: 'deepseek', name: 'DeepSeek API', status: '正常', verified: '13:58', note: '近期无未恢复事故', comps: [['Chat Completions', '正常'], ['Reasoner 端点', '正常']], url: 'https://status.deepseek.com', followed: true },
  { id: 'google', name: 'Google AI Studio', status: '正常', verified: '13:59', note: '近期无未恢复事故', comps: [['Gemini API', '正常'], ['Batch Inference', '正常']], url: 'https://status.cloud.google.com', followed: true },
  { id: 'mistral', name: 'Mistral La Plateforme', status: '正常', verified: '13:57', note: '近期无未恢复事故', comps: [['Inference API', '正常'], ['Fine-tuning', '正常']], url: 'https://status.mistral.ai', followed: false },
  { id: 'xai', name: 'xAI API', status: '正常', verified: '13:57', note: '近期无未恢复事故', comps: [['Grok API', '正常'], ['Console Billing', '正常']], url: 'https://status.x.ai', followed: false },
  { id: 'cohere', name: 'Cohere API', status: '正常', verified: '13:56', note: '近期无未恢复事故', comps: [['Chat & Embed', '正常'], ['Rerank', '正常']], url: 'https://status.cohere.com', followed: false },
  { id: 'groq', name: 'Groq Cloud', status: '正常', verified: '13:56', note: '近期无未恢复事故', comps: [['Inference API', '正常'], ['Batch Queue', '正常']], url: 'https://groqstatus.com', followed: false },
];

// 12 clearly-labelled demo opportunities (4 竞赛 / 3 黑客松 / 2 CFP 征稿 / 2 会议与活动 / 1 算力与资助)
const DEMO_OPPORTUNITIES = [
  {
    id: 'openjiuwen-hackathon-2026', cat: 'hackathon', title: 'openJiuwen 智能体创新大赛（复赛）',
    organizer: 'openJiuwen 社区 / 华为技术有限公司', mode: 'online', format: '线上 · 个人/团队',
    deadline: '2026-12-27T16:00:00Z', deadlineLabel: '2026-12-27 24:00（北京时间）',
    statusVerb: '复赛提交', reward: '总奖金 ¥38.5 万',
    tags: ['Agent', '工作流', '记忆与工具调用', 'Apache-2.0'],
    requirement: '提交可复现部署的开源 DEMO 与技术文档，面向高校与社会开发者开放。',
    tier: 1, tierLabel: '官方来源 · 核验于 12-24',
    url: 'https://developer.huaweicloud.com/competition/information/1300000328/html5',
  },
  {
    id: 'acl-2027-cfp', cat: 'cfp', title: 'ACL 2027 · NLP 与多智能体评测 Track',
    organizer: 'Association for Computational Linguistics', mode: 'hybrid', format: '学术会议 · 混合',
    deadline: '2027-01-14T07:59:00Z', deadlineLabel: '2027-01-14 15:59（北京时间）',
    statusVerb: '可投稿', reward: '顶会主会录用',
    tags: ['LLM 评测', 'Citation Grounding', 'Agent 安全'],
    requirement: '双盲审稿格式（8 页正文），附可复现实验代码或评测集链接。',
    tier: 1, tierLabel: 'Tier 1 官方 CFP · 核验于 12-20',
    url: 'https://2027.aclweb.org/',
  },
  {
    id: 'anthropic-claude-conjectures', cat: 'compute', title: 'Anthropic Claude Conjectures 生物学验证资助',
    organizer: 'Anthropic', mode: 'online', format: '开放申请',
    rolling: true, deadline: null, deadlineLabel: '滚动评审 · 首批窗口至 2027-03', rollingLabel: '长期开放',
    statusVerb: '开放申请', reward: '$120K 资助 + $100K 额度',
    tags: ['AI for Science', '基因组学', '湿实验验证'],
    requirement: '合格学术机构与非营利研究者，需承诺推进实验验证与公开数据共享。',
    tier: 1, tierLabel: 'Tier 1 官方公告 · 核验于 12-20',
    url: 'https://www.anthropic.com/',
  },
  {
    id: 'tianchi-modelscope-agent', cat: 'contest', title: '天池 / 魔搭 开源智能体基准挑战赛（示意）',
    organizer: '阿里云天池 / ModelScope', mode: 'online', format: '线上 · 全球',
    deadline: '2027-01-08T10:00:00Z', deadlineLabel: '2027-01-08 18:00（北京时间）',
    statusVerb: '可报名', reward: '奖金池 + 算力券',
    tags: ['RAG 溯源', '工具调用', '中文长文本'],
    requirement: '仅存结构化字段与官方入口链接，规则与赛程以主办方页面为准。',
    tier: 2, tierLabel: 'Tier 2 公开平台 · 核验于 12-20',
    url: 'https://tianchi.aliyun.com/competition/',
  },
  {
    id: 'datafountain-llm-apps', cat: 'contest', title: 'DataFountain 大模型应用创新赛（示意）',
    organizer: 'DataFountain', mode: 'online', format: '线上 · 团队',
    deadline: '2027-01-20T15:59:00Z', deadlineLabel: '2027-01-20 23:59（北京时间）',
    statusVerb: '可报名', reward: '奖金池 + 算力支持',
    tags: ['行业应用', '多模态', '可复现'],
    requirement: '需提交方案说明、可运行原型与合规数据说明；规则以主办方为准。',
    tier: 2, tierLabel: 'Tier 2 公开平台 · 核验于 12-20',
    url: 'http://www.datafountain.cn/competitions',
  },
  {
    id: 'ai-safety-redteam-cup', cat: 'contest', title: '全国 AI 安全红队攻防赛（示意）',
    organizer: '社区安全工作组', mode: 'hybrid', format: '线下 · 混合',
    deadline: '2026-12-30T15:59:00Z', deadlineLabel: '2026-12-30 23:59（北京时间）',
    statusVerb: '可报名', reward: '证书 + 专项奖金',
    tags: ['安全对齐', '越狱评测', 'Agent 防护'],
    requirement: '提交可复现的评测方法与脱敏报告，禁止针对真实线上服务攻击。',
    tier: 3, tierLabel: 'Tier 3 社区提交 · 已核验',
    url: 'https://example.com/ai-safety-cup',
  },
  {
    id: 'multimodal-agent-cup', cat: 'contest', title: '多模态 Agent 工具调用挑战赛（示意）',
    organizer: 'ModelScope 社区', mode: 'online', format: '线上 · 全球',
    deadline: '2027-02-01T15:59:00Z', deadlineLabel: '2027-02-01 23:59（北京时间）',
    statusVerb: '可报名', reward: '算力券 + 展示位',
    tags: ['多模态', '工具调用', '评测集'],
    requirement: '提交基准脚本与可复现实验结果，评测集遵循开源协议。',
    tier: 2, tierLabel: 'Tier 2 公开平台 · 核验于 12-20',
    url: 'https://modelscope.cn/',
  },
  {
    id: 'emnlp-2027-demo-cfp', cat: 'cfp', title: 'EMNLP 2027 System Demonstrations CFP',
    organizer: 'EMNLP 2027 Organizing Committee', mode: 'hybrid', format: '学术会议 · 混合',
    deadline: '2027-02-10T07:59:00Z', deadlineLabel: '2027-02-10 15:59（北京时间）',
    statusVerb: '可投稿', reward: '系统演示录用',
    tags: ['系统演示', 'NLP', '可复现'],
    requirement: '提交系统演示论文与视频链接，说明与现有系统的差异。',
    tier: 1, tierLabel: 'Tier 1 官方 CFP · 核验于 12-20',
    url: 'https://example.com/emnlp-2027-demos',
  },
  {
    id: 'lablab-agent-hackathon', cat: 'hackathon', title: 'Lablab AI Agent Hackathon（示意）',
    organizer: 'Lablab.ai', mode: 'online', format: '线上 · 全球',
    deadline: '2027-01-05T15:59:00Z', deadlineLabel: '2027-01-05 23:59（北京时间）',
    statusVerb: '可报名', reward: '云资源券 + 奖项',
    tags: ['Agent', '快速原型', '演示视频'],
    requirement: '48 小时内提交可演示原型与项目说明，遵守平台规则。',
    tier: 2, tierLabel: 'Tier 2 公开平台 · 核验于 12-20',
    url: 'https://lablab.ai/event',
  },
  {
    id: 'huggingface-open-agent-jam', cat: 'hackathon', title: 'Hugging Face 开源 Agent 创作营（示意）',
    organizer: 'Hugging Face Community', mode: 'online', format: '线上 · 开源社区',
    deadline: '2027-01-12T15:59:00Z', deadlineLabel: '2027-01-12 23:59（北京时间）',
    statusVerb: '可报名', reward: '社区展示 + 算力额度',
    tags: ['开源权重', 'Space 演示', 'Agent'],
    requirement: '项目须开源并附可运行 Space 或代码仓库链接。',
    tier: 2, tierLabel: 'Tier 2 公开平台 · 核验于 12-20',
    url: 'https://huggingface.co/',
  },
  {
    id: 'icml-2027-conference', cat: 'event', title: 'ICML 2027 国际机器学习大会（示意）',
    organizer: 'ICML Organizing Committee', mode: 'offline', format: '线下 · 国际会议',
    deadline: '2027-05-02T23:59:00Z', deadlineLabel: '2027-05-02 23:59（UTC）',
    statusVerb: '可参会', reward: '主会与 Workshop',
    tags: ['机器学习', 'Workshop', '论文交流'],
    requirement: '以主办方官网日程与注册政策为准；本页仅作日历提醒。',
    tier: 1, tierLabel: 'Tier 1 官方会议 · 核验于 12-20',
    url: 'https://icml.cc/',
  },
  {
    id: 'waic-2027', cat: 'event', title: 'WAIC 2027 世界人工智能大会（示意）',
    organizer: 'WAIC Organizing Committee', mode: 'offline', format: '线下 · 上海',
    deadline: '2027-07-04T15:59:00Z', deadlineLabel: '2027-07-04 23:59（北京时间）',
    statusVerb: '可预约', reward: '论坛与展区',
    tags: ['产业', '论坛', '展区'],
    requirement: '参会与展位信息以主办方公告为准。',
    tier: 1, tierLabel: 'Tier 1 官方公告 · 核验于 12-20',
    url: 'https://www.worldaic.com.cn/',
  },
];

function emptyLocal() { return { schema: READING_KEY, read: {}, saved: {} }; }

function loadLocalReading() {
  try {
    const raw = localStorage.getItem(READING_KEY);
    if (!raw) return emptyLocal();
    const parsed = JSON.parse(raw);
    if (parsed && parsed.schema === READING_KEY && parsed.read && parsed.saved) return parsed;
  } catch { /* ignore corrupt */ }
  return emptyLocal();
}

function saveLocalReading(next) {
  state.localReading = next;
  try { localStorage.setItem(READING_KEY, JSON.stringify(next)); } catch { /* ignore */ }
}

function loadBriefingProgress() {
  const empty = { schema: BRIEFING_PROGRESS_KEY, issues: {} };
  try {
    const raw = localStorage.getItem(BRIEFING_PROGRESS_KEY);
    if (!raw) return empty;
    const parsed = JSON.parse(raw);
    if (parsed && parsed.schema === BRIEFING_PROGRESS_KEY && parsed.issues && typeof parsed.issues === 'object') return parsed;
  } catch { /* ignore corrupt */ }
  return empty;
}

function saveBriefingProgress(next) {
  state.briefingProgress = next;
  try { localStorage.setItem(BRIEFING_PROGRESS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
}

function loadOppSubmissions() {
  try {
    const parsed = JSON.parse(localStorage.getItem(OPP_SUBMISSIONS_KEY) || '[]');
    return Array.isArray(parsed) ? parsed : [];
  } catch { return []; }
}

function saveOppSubmissions(next) {
  state.oppsSubmissions = next;
  try { localStorage.setItem(OPP_SUBMISSIONS_KEY, JSON.stringify(next)); } catch { /* ignore */ }
}

function loadOppSaved() {
  try {
    const parsed = JSON.parse(localStorage.getItem(OPP_SAVED_KEY) || '[]');
    return new Set(Array.isArray(parsed) ? parsed.map(String) : []);
  } catch { return new Set(); }
}

function saveOppSaved(next) {
  state.oppsSaved = next;
  try { localStorage.setItem(OPP_SAVED_KEY, JSON.stringify(Array.from(next))); } catch { /* ignore */ }
}

const state = {
  user: null, // null = Guest; string = Authenticated account ID
  activeView: 'feed',
  feedFilter: 'all',
  feedQuery: '',
  feedUnreadOnly: false,
  briefingUnreadOnly: false,
  briefingCadence: 'daily',
  briefingDensity: 'compact',
  briefingProgress: loadBriefingProgress(),
  modelsTab: 'composite',
  modelsFollowOnly: false,
  modelDrawerId: null,
  modelDrawerTab: 'overview',
  modelCompareIds: new Set(),
  modelCompareOpen: false,
  modelEvalDim: 'all',
  modelReviewSentiment: 'all',
  modelReviewTag: 'all',
  costCalc: { inputTokens: 2000, outputTokens: 500, dailyCalls: 50 },
  statusRibbonOpen: false,
  oppsCategory: 'all',
  oppsMode: 'all',
  oppsDeadline: 'all',
  oppsSubmitOpen: false,
  oppsSubmissions: loadOppSubmissions(),
  oppsSaved: loadOppSaved(),
  auditTab: 'channels',
  takeawayMode: 'all', // 'all' | 'new' (NEVER mutates read state)
  roleFilter: 'all',
  health: null,
  events: [],
  briefing: null,
  selectedEventId: DEFAULT_EVENT_ID,
  eventDetail: null,
  annotate: null,
  cachedQa: null,
  cachedQaSelectedIdx: 0,
  undoAvailable: {}, // eventId -> boolean
  qaDraft: '',
  qaThread: [],
  qaConversationId: `web-${Date.now().toString(36)}`,
  channelMode: 'default', // requests always use server default channel; BYOK is preview-only
  byokPreviewOpen: false, // visual preview card selection only
  qaMode: 'live', // 'live' | 'cached' (guest is always coerced to 'cached')
  byokSession: { baseUrl: '', model: '', apiKey: '' }, // strictly in-memory, NEVER persisted
  evalSummary: null,
  drawerEventId: null,
  citeCtx: null,
  citeSheetScrollY: 0,
  tourBusy: false,
  localReading: loadLocalReading(),
};

const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;').replaceAll("'", '&#39;');
const safeUrl = (u) => (/^https?:\/\//i.test(String(u || '').trim()) ? String(u).trim() : '#');
const fmtTime = (s) => {
  const m = String(s || '').match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
  return m ? `${m[1]} ${m[2]}` : (String(s || '').slice(0, 16) || '日期待核');
};
const fmtShortDate = (s) => {
  const m = String(s || '').match(/^\d{4}-(\d{2}-\d{2})/);
  return m ? m[1] : (String(s || '').slice(0, 10) || '—');
};
const domainOf = (u) => {
  const m = String(u || '').match(/^https?:\/\/(?:www\.)?([^/:?#]+)/i);
  return m ? m[1].toLowerCase() : '';
};

function toast(msg, isErr = false) {
  const el = $('toast');
  if (!el) return;
  el.textContent = msg;
  el.classList.toggle('is-err', Boolean(isErr));
  el.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { el.hidden = true; }, 3400);
}

function setTourStatus(msg, kind = '') {
  const el = $('tour-status');
  if (!el) return;
  el.textContent = msg;
  el.classList.remove('is-ok', 'is-err');
  if (kind) el.classList.add(`is-${kind}`);
}

function normalizeUser(raw) {
  const s = String(raw || '').trim().toLowerCase();
  if (!s) return 'demo-xiaolin';
  const cleaned = s.replace(/@/g, '-at-').replace(/[^A-Za-z0-9_.-]/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '').slice(0, 64);
  if (!cleaned || !VALID_USER_RE.test(cleaned)) return 'demo-xiaolin';
  return cleaned;
}

function factText(item) {
  if (!item) return '';
  return typeof item === 'string' ? item : String(item.text || item.summary || '');
}

function resetChannelUiToDefault() {
  state.channelMode = 'default';
  state.byokSession = { baseUrl: '', model: '', apiKey: '' };
  if ($('byok-base-url')) $('byok-base-url').value = '';
  if ($('byok-model')) $('byok-model').value = '';
  if ($('byok-key')) $('byok-key').value = '';
  if ($('radio-ch-default')) $('radio-ch-default').checked = true;
  if ($('radio-ch-byok')) $('radio-ch-byok').checked = false;
  if ($('panel-ch-default')) $('panel-ch-default').classList.add('selected');
  if ($('panel-ch-byok')) $('panel-ch-byok').classList.remove('selected');
  if ($('badge-ch-default')) $('badge-ch-default').textContent = '当前使用 · 按量计费';
  if ($('badge-ch-byok')) $('badge-ch-byok').textContent = '平台 0 功能费';
}

async function api(path, { method = 'GET', body, formData, requireUser = false } = {}) {
  const headers = {};
  if (state.user && path.startsWith('/api/companion/')) {
    headers['X-Companion-User'] = state.user;
  } else if (requireUser && !state.user) {
    throw new Error('请先登录后使用此功能');
  }
  const opts = { method, headers };
  if (formData) opts.body = formData;
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const ct = res.headers.get('content-type') || '';
  const data = ct.includes('application/json') ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = data && typeof data === 'object' && data.detail ? data.detail : data;
    const err = new Error(typeof detail === 'string' ? detail : JSON.stringify(detail || `HTTP ${res.status}`));
    err.status = res.status;
    throw err;
  }
  return data;
}

// ---------------------------------------------------------------------------
// Dual-State Chrome (Guest <-> Auth)
// ---------------------------------------------------------------------------
function updateAuthChrome() {
  const isAuth = Boolean(state.user);
  const navReading = $('nav-reading');
  const authBtn = $('btn-auth-action');
  const syncPill = $('mast-sync-pill');
  if (navReading) navReading.textContent = isAuth ? '我的情报台' : '我的阅读';
  if (authBtn) {
    authBtn.hidden = isAuth;
    authBtn.textContent = '登录';
  }
  if (syncPill) {
    const syncedOk = isAuth && Boolean(state.briefing);
    syncPill.hidden = !syncedOk;
    if (syncedOk) syncPill.innerHTML = `<i aria-hidden="true"></i>已同步`;
  }
  const tabUpdated = $('tab-feed-updated');
  const btnUnread = $('btn-feed-unread');
  const briefUnread = $('btn-briefing-unread-only');
  const modelsFol = $('btn-models-follow-filter');
  if (tabUpdated) tabUpdated.hidden = !isAuth;
  if (btnUnread) btnUnread.hidden = !isAuth;
  if (briefUnread) briefUnread.hidden = !isAuth;
  if (modelsFol) modelsFol.hidden = !isAuth;
  if ($('audit-guest-wrap')) $('audit-guest-wrap').hidden = isAuth;
  if ($('audit-auth-wrap')) $('audit-auth-wrap').hidden = !isAuth;
  if ($('auth-user-lead') && isAuth) $('auth-user-lead').textContent = `当前账号：${state.user}（阅读、同步与提醒全部免费）`;
  const savedCount = Object.keys(state.localReading.saved || {}).length;
  if ($('merge-local-label')) {
    $('merge-local-label').textContent = savedCount > 0
      ? `首次登录后手动合并本机 ${savedCount} 条收藏到当前账号（默认不勾选，可跳过，登出不串号）`
      : '首次登录后不会自动导入任何其他账号记录，登出不串号';
  }
  const qaCh = $('qa-channel-label');
  if (qaCh) {
    if (!isAuth) qaCh.textContent = '当前状态：未登录（预置公共缓存免费体验）';
    else if (state.byokSession.model) qaCh.textContent = `当前通道：网站默认模型（BYOK 预览草稿「${state.byokSession.model}」仅存本机内存、未接入后端）`;
    else qaCh.textContent = '当前通道：网站默认模型（服务端 MAAS 账本承担 · 演示站不计费）';
  }
}

async function loginAs(rawAccount, { mergeLocal = false } = {}) {
  const nextUser = normalizeUser(rawAccount);
  state.authGen = (state.authGen || 0) + 1;
  const gen = state.authGen;
  state.user = nextUser;
  state.qaThread = [];
  state.qaConversationId = `conv-${nextUser}-${Date.now().toString(36)}`;
  state.briefing = null;
  state.annotate = null;
  state.cursorByEvent = {};
  state.undoAvailable = {};
  resetChannelUiToDefault();
  if ($('qa-inline-login')) $('qa-inline-login').hidden = true;
  if ($('qa-audit-trace')) $('qa-audit-trace').textContent = '';
  if ($('user-input')) $('user-input').value = nextUser;

  // Anti-cross-account one-way migration guard (NEVER auto-merge without explicit checkbox;
  // once claimed by an account, a foreign account cannot claim that same local batch)
  if (mergeLocal) {
    let migrated = null;
    try { migrated = JSON.parse(localStorage.getItem(MIGRATED_KEY) || 'null'); } catch { migrated = { invalid: true }; }
    const savedEntries = Object.entries(state.localReading.saved || {}).map(([id, v]) => ({
      event_id: id,
      read_at: new Date(v.at || Date.now()).toISOString(),
    }));
    const claimedByOther = Boolean(migrated && (migrated.invalid || (migrated.accountId && migrated.accountId !== nextUser)));
    if (claimedByOther) {
      toast('本机收藏已归属其他账号或标记损坏，已跳过自动合并以防串号', true);
    } else if (savedEntries.length && (!migrated || !migrated.mergedAt)) {
      try {
        const res = await api('/api/companion/read/sync', {
          method: 'POST',
          body: { consent: true, payload: { schema: READING_KEY, cursors: savedEntries } },
          requireUser: true,
        });
        if (gen !== state.authGen) return;
        const imported = Number(res.imported_count || 0);
        const skippedCount = Array.isArray(res.skipped) ? res.skipped.length : 0;
        if (imported > 0) {
          localStorage.setItem(MIGRATED_KEY, JSON.stringify({ accountId: nextUser, mergedAt: new Date().toISOString(), importedCount: imported }));
        }
        toast(`合并完成：导入 ${imported} 条${skippedCount ? `，跳过 ${skippedCount} 条` : ''}`);
      } catch (err) {
        toast(`合并未完成：${err.message}`, true);
      }
    }
  }
  updateAuthChrome();
  await refreshActiveAccountData();
  if (gen !== state.authGen) return;
  // IMPORTANT: NEVER auto-submit draft QA question after login (avoid unexpected paid call)
  if (state.qaDraft && $('qa-input')) $('qa-input').value = state.qaDraft;
  updateAuthChrome();
  renderAllCurrent();
}

function logout() {
  state.authGen = (state.authGen || 0) + 1;
  state.eventReqGen = (state.eventReqGen || 0) + 1;
  state.user = null;
  state.briefing = null;
  state.annotate = null;
  state.cursorByEvent = {};
  state.undoAvailable = {};
  state.qaThread = [];
  state.qaConversationId = '';
  state.feedUnreadOnly = false;
  state.briefingUnreadOnly = false;
  if (state.feedFilter === 'updated') state.feedFilter = 'all';
  if ($('qa-inline-login')) $('qa-inline-login').hidden = true;
  if ($('qa-audit-trace')) $('qa-audit-trace').textContent = '';
  if ($('auth-opml-result')) $('auth-opml-result').innerHTML = '';
  if ($('login-account-input')) $('login-account-input').value = '';
  closeCitationPopover();
  closeCiteSheet({ restoreScroll: false });
  closeModelDrawer();
  resetChannelUiToDefault();
  updateAuthChrome();
  renderAllCurrent();
  toast('已退出登录，不会把上个账号状态带入后续会话');
}

async function refreshActiveAccountData() {
  if (!state.user) return;
  try {
    state.briefing = await api('/api/companion/briefing?limit=100', { requireUser: true });
    if ($('auth-sync-time')) $('auth-sync-time').textContent = `上次同步 · ${new Date().toTimeString().slice(0, 5)}`;
  } catch (err) {
    toast(`简报加载失败：${err.message}`, true);
  }
  if (state.selectedEventId) {
    try {
      state.annotate = await api(`/api/companion/annotate/${encodeURIComponent(state.selectedEventId)}`, { requireUser: true });
    } catch { state.annotate = null; }
  }
}

// ---------------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------------
const VIEWS = ['feed', 'briefing', 'reader', 'qa', 'panorama', 'models', 'apps', 'audit'];

function switchView(view, { push = true } = {}) {
  if (view === 'opportunities') view = 'apps'; // backward compatibility alias
  if (!VIEWS.includes(view)) view = 'feed';
  state.activeView = view;
  for (const name of VIEWS) {
    const el = $(`view-${name}`);
    if (el) el.hidden = name !== view;
  }
  document.querySelectorAll('[data-nav]').forEach((btn) => {
    const active = btn.dataset.nav === view || (view === 'reader' && btn.dataset.nav === 'feed');
    btn.classList.toggle('active', active);
    if (active) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  });
  $('mast-nav')?.classList.remove('open');
  $('btn-mobile-menu')?.setAttribute('aria-expanded', 'false');
  if (push) {
    try { history.replaceState(null, '', `#${view}`); } catch { /* ignore */ }
  }
  if (view === 'reader' && state.selectedEventId) openEventPage(state.selectedEventId, { switchToView: false });
  if (view === 'qa') renderQaView();
  if (view === 'audit') renderAuditView();
  if (view === 'briefing') renderBriefing();
  if (view === 'models') renderModels();
  if (view === 'apps') renderApps();
  if (view === 'panorama') renderPanorama();
  window.scrollTo({ top: 0, behavior: 'auto' });
}

// ---------------------------------------------------------------------------
// Health & Events Load
// ---------------------------------------------------------------------------
async function loadHealth() {
  const el = $('health-chips');
  try {
    const h = await api('/health');
    state.health = h;
    if (el) {
      el.innerHTML = [
        `<span class="chip">openJiuwen ${esc(h.openjiuwen_version || 'unknown')}</span>`,
        `<span class="chip">语料 ${esc(h.event_count)} 事件</span>`,
        `<span class="chip">不存正文 content_text</span>`,
        h.llm_configured
          ? `<span class="chip chip-ok">LLM ${esc(h.llm_execution_mode)}</span>`
          : `<span class="chip chip-warn">实时追问不可用（503）· 默认 antdigital/ling-3.2-air 需 MAAS_API_KEY</span>`,
      ].join('');
    }
    if ($('feed-date-meta')) $('feed-date-meta').textContent = `数据截至 ${fmtShortDate(h.data_as_of)} · 共 ${h.event_count} 件事件`;
  } catch (err) {
    if (el) el.innerHTML = `<span class="chip chip-warn">健康检查失败：${esc(err.message)}</span>`;
  }
}

async function loadEvents() {
  const data = await api('/api/companion/events?limit=100');
  state.events = data.events || [];
  if (!state.events.some((e) => e.id === state.selectedEventId)) {
    state.selectedEventId = state.events.some((e) => e.id === DEFAULT_EVENT_ID) ? DEFAULT_EVENT_ID : (state.events[0]?.id || '');
  }
  const sel = $('event-select');
  if (sel) {
    sel.innerHTML = state.events.map((e) => `<option value="${esc(e.id)}"${e.id === state.selectedEventId ? ' selected' : ''}>${esc(e.title.slice(0, 38))}</option>`).join('');
  }
}

function briefingEntryMap() {
  const map = new Map();
  for (const e of (state.briefing?.entries || [])) map.set(e.event_id, e);
  return map;
}

// ---------------------------------------------------------------------------
// G1 / A1: Feed Ledger
// ---------------------------------------------------------------------------
function renderFeed() {
  const isAuth = Boolean(state.user);
  const bMap = briefingEntryMap();
  const leadEl = $('feed-lead');
  if (leadEl) {
    if (!isAuth) {
      leadEl.innerHTML = `每条 AI 情报均带多源核验与更正。阅读与同步免费，<button type="button" class="inline-link" id="btn-feed-login-hint">无密码登录开启读后差分 →</button>`;
      $('btn-feed-login-hint')?.addEventListener('click', () => switchView('audit'));
    } else {
      const updCount = (state.briefing?.entries || []).filter((e) => e.status === 'updated_since_read' || e.status === 'corrected_since_read').length;
      const newCount = (state.briefing?.entries || []).filter((e) => e.status === 'new_event').length;
      leadEl.innerHTML = `当前账号 ${esc(state.user)}：${updCount} 件已读有新进展 · ${newCount} 件未读新事件（真实游标计算） <button type="button" class="inline-link" id="btn-feed-go-brief">查看增量简报 →</button>`;
      $('btn-feed-go-brief')?.addEventListener('click', () => switchView('briefing'));
    }
  }

  // Focus strip (top 4 real events)
  const focus = $('focus-bar');
  if (focus && state.events.length) {
    const items = state.events.slice(0, 4).map((ev) => {
      const entry = bMap.get(ev.id);
      const cls = isAuth && entry && entry.status === 'updated_since_read' ? 'fol' : '';
      return `<button type="button" class="${cls}" data-open-ev="${esc(ev.id)}">${esc(ev.title.slice(0, 14))}</button>`;
    }).join('<span class="slash">/</span>');
    focus.innerHTML = `<strong>今日焦点</strong>${items}`;
    focus.querySelectorAll('[data-open-ev]').forEach((b) => b.addEventListener('click', () => openQuickDrawer(b.dataset.openEv)));
  }

  // Filtering
  const q = state.feedQuery.trim().toLowerCase();
  let rows = state.events.filter((ev) => {
    if (q && !(`${ev.title} ${ev.summary} ${ev.category} ${(ev.entities || []).join(' ')}`).toLowerCase().includes(q)) return false;
    if (state.feedFilter === 'primary' && !(ev.source_role_counts?.primary > 0)) return false;
    if (state.feedFilter === 'multi' && ev.report_count < 3) return false;
    if (state.feedFilter === 'updated' && isAuth) {
      const en = bMap.get(ev.id);
      return en && (en.status === 'updated_since_read' || en.status === 'corrected_since_read');
    }
    if (isAuth && state.feedUnreadOnly) {
      const en = bMap.get(ev.id);
      if (en && en.status === 'unchanged_since_read') return false;
    }
    return true;
  });

  const updEvents = isAuth ? rows.filter((ev) => {
    const st = bMap.get(ev.id)?.status;
    return st === 'updated_since_read' || st === 'corrected_since_read';
  }) : [];
  if ($('tab-feed-updated')) $('tab-feed-updated').textContent = `有新进展 ${updEvents.length}`;
  if ($('feed-count-meta')) $('feed-count-meta').textContent = `${rows.length} 件事件`;

  const ledger = $('feed-ledger');
  if (!ledger) return;
  if (!rows.length) {
    ledger.innerHTML = `<p style="padding:28px 0;color:var(--muted);">当前筛选下暂无匹配事件，可切换「精选」或清空关键词。</p>`;
  } else {
    let oxUsed = 0; // cap oxblood dots on first screen <= 2
    ledger.innerHTML = rows.slice(0, 12).map((ev) => {
      const en = isAuth ? bMap.get(ev.id) : null;
      let flagHtml = '';
      if (isAuth && en && (en.status === 'updated_since_read' || en.status === 'corrected_since_read')) {
        const showDot = oxUsed < 2;
        if (showDot) oxUsed++;
        flagHtml = `<span class="flag new">${showDot ? '<i class="ox-dot" aria-hidden="true"></i>' : ''}${en.status === 'corrected_since_read' ? '读后更正' : '读后新增'}</span>`;
      } else if (ev.source_role_counts?.primary > 0) {
        flagHtml = `<span class="flag ok">一手已核</span>`;
      } else {
        flagHtml = `<span class="flag">多源收录</span>`;
      }
      const desc = isAuth && en && en.status === 'updated_since_read' && en.top_new_facts?.[0]
        ? `你读到 ${en.last_read_source || en.cursor_source_name || '前次位置'} 之后：${factText(en.top_new_facts[0])}`
        : (ev.review_state ? '该条目正在复核或已退出收录。' : (ev.summary || ev.title));
      return `<article class="entry">
        <div class="gutter">
          <span>${esc(fmtShortDate(ev.latest_report_at || ev.news_time))}</span>
          <span class="cat">${esc(ev.category || '综合')}</span>
          ${flagHtml}
        </div>
        <div>
          <h2 class="entry-title"><button type="button" data-quick-ev="${esc(ev.id)}">${esc(ev.title)}</button></h2>
          <p class="entry-desc">${esc(desc)}</p>
          <div class="entry-foot">
            <span>${esc(ev.report_count)} 篇报道 · ${esc(ev.publisher_count)} 个发布方</span>
            <div class="entry-acts">
              <button type="button" class="muted-act" data-quick-ev="${esc(ev.id)}">快读预览</button>
              <button type="button" data-page-ev="${esc(ev.id)}">${isAuth && en?.status === 'updated_since_read' ? '增量核读 →' : '阅读档案 →'}</button>
            </div>
          </div>
        </div>
      </article>`;
    }).join('');
    ledger.querySelectorAll('[data-quick-ev]').forEach((b) => b.addEventListener('click', () => openQuickDrawer(b.dataset.quickEv)));
    ledger.querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
  }

  // Folded unchanged read items (Auth)
  const fold = $('feed-read-fold');
  if (fold) {
    const unchanged = isAuth ? (state.briefing?.entries || []).filter((e) => e.status === 'unchanged_since_read') : [];
    fold.hidden = !isAuth || !unchanged.length;
    if (!fold.hidden) {
      $('feed-read-summary').textContent = `已读 · 无新进展 (${unchanged.length}) — R1：不隐藏不删除`;
      $('feed-read-list').innerHTML = unchanged.map((u) => `<div style="padding:8px 0;border-bottom:1px solid var(--rule);"><button type="button" class="btn-plain" data-page-ev="${esc(u.event_id)}">${esc(u.title)}</button></div>`).join('');
      $('feed-read-list').querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
    }
  }
}

// ---------------------------------------------------------------------------
// G2 / A2: Shared Event Dossier Renderer (P0-1, P0-2, P1-1, P2-2, v9 Scheme A)
// ---------------------------------------------------------------------------
function fmtInlineText(raw) {
  const escaped = esc(raw || '');
  return escaped.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
}

function resolveEvidenceReportId(detail, claim) {
  const reports = Array.isArray(detail?.reports) ? detail.reports : [];
  const eid = String(claim?.evidence_id || '');
  if (eid) {
    const direct = reports.find((r) => String(r.id) === eid);
    if (direct) return String(direct.id);
    const peer = reports.find((r) => (
      (Array.isArray(r.item_ids) && r.item_ids.includes(eid))
      || (Array.isArray(r.links) && r.links.some((lk) => lk && String(lk.item_id) === eid))
    ));
    if (peer) return String(peer.id);
  }
  if (claim?.source_name) {
    const byName = reports.find((r) => r.source_name === claim.source_name);
    if (byName) return String(byName.id);
  }
  return '';
}

function fallbackSourceIds(detail, max = 2) {
  const reports = Array.isArray(detail?.reports) ? detail.reports : [];
  const ordered = [...reports].sort((a, b) => (
    (a.cite_num ?? 9999) - (b.cite_num ?? 9999)
    || String(a.published || '').localeCompare(String(b.published || ''))
  ));
  const ids = [];
  for (const rep of ordered) {
    if (rep.source_role === 'primary' && !ids.includes(String(rep.id))) ids.push(String(rep.id));
  }
  for (const rep of ordered) {
    if (!ids.includes(String(rep.id))) ids.push(String(rep.id));
  }
  return ids.slice(0, Math.max(1, max));
}

function renderCitePill(detail, reportIds, { singleSource = false, fallback = false } = {}) {
  const reports = Array.isArray(detail?.reports) ? detail.reports : [];
  const byId = new Map(reports.map((r) => [String(r.id), r]));
  const entries = [];
  const seen = new Set();
  for (const id of reportIds || []) {
    const rep = byId.get(String(id));
    if (rep && !seen.has(String(rep.id))) {
      seen.add(String(rep.id));
      entries.push(rep);
    }
  }
  if (!entries.length) return '';
  const label = buildCitePillLabel(entries, { singleSource });
  const firstShort = shortPublisher(entries[0].source_name);
  const ico = esc(Array.from(firstShort.replace(/^X·/, ''))[0] || 'S');
  const ids = entries.map((e) => String(e.id)).join(',');
  const cls = `cite-inline${singleSource ? ' cite-inline-single' : ''}${fallback ? ' cite-fallback' : ''}`;
  const display = fallback && !singleSource ? `来源：${buildCitePillLabel(entries)}` : label;
  const title = fallback
    ? (singleSource ? '单源提示' : '未映射到具体句子的来源组（段末降级）')
    : `查看 ${entries.length} 条证据摘录`;
  return `<button type="button" class="${cls}" data-cite-pill data-cite-event="${esc(detail.id)}" data-cite-reports="${esc(ids)}" aria-haspopup="dialog" title="${esc(title)}">${singleSource ? '' : `<span class="cite-ico" aria-hidden="true">${ico}</span>`}<span>${esc(display)}</span></button>`;
}

function renderCitesBlock(detail, cites, { evidenceIds = [], singleSource = false } = {}) {
  const reports = Array.isArray(detail?.reports) ? detail.reports : [];
  const entries = resolveCiteEntries(cites, reports, evidenceIds);
  if (!entries.length) return '';
  return renderCitePill(detail, entries.map((e) => e.id), { singleSource });
}

function renderFallbackPill(detail, singleSource = false, max = 2) {
  const ids = fallbackSourceIds(detail, singleSource ? 1 : max);
  if (!ids.length) return '';
  return renderCitePill(detail, ids, { singleSource, fallback: true });
}

function renderEventDossierHtml(detail, { annotate = null, cachedQa = null, isDrawer = false } = {}) {
  const isAuth = Boolean(state.user);
  // P0-1: HIGHEST-PRIORITY review_state gate (retired / under review)
  if (detail.review_state) {
    const retired = detail.review_state === 'reviewed_out_of_scope';
    const links = (detail.reports || []).map((r) => `<li><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.source_name || '来源')} — ${esc(r.title || r.url)}</a> <span class="date-meta">${esc(fmtShortDate(r.published_at || r.published))}</span></li>`).join('');
    return `<div class="ev-title-block">
      <h2>${esc(detail.title)}</h2>
    </div>
    <div class="review-gate-box">
      <strong>${retired ? '该条目已退出收录。' : '该条目正在复核。'}</strong>
      <p style="margin-top:6px;font-size:13px;color:var(--secondary);">按 P0-1 优先门禁，已隐藏分类事实、阅读控件、伴读差分、问答与关联右栏，仅保留来源入口。</p>
      <ul>${links || '<li>暂无外部来源链接。</li>'}</ul>
    </div>`;
  }

  const reports = Array.isArray(detail.reports) ? detail.reports : [];
  const singleSource = reports.length <= 1;
  const claims = Array.isArray(detail.claims) ? detail.claims : [];
  const versions = Array.isArray(detail.event_versions) ? detail.event_versions : [];
  const saved = Boolean(state.localReading.saved?.[detail.id]);
  const readLocal = Boolean(state.localReading.read?.[detail.id]);
  const diff = annotate?.diff || null;
  const serverHasCursorField = Boolean(annotate && ('cursor' in annotate || 'read_cursor' in annotate));
  const cursor = serverHasCursorField
    ? (annotate.cursor || annotate.read_cursor || null)
    : (state.cursorByEvent?.[detail.id] || null);
  const cursorSourceName = cursor
    ? (cursor.source_name || cursor.up_to_source_name || (cursor.up_to_report_id ? (reports.find((r) => r.id === cursor.up_to_report_id)?.source_name || '') : ''))
    : '';
  const hasDiffUpdates = isAuth && diff && (diff.status === 'updated_since_read' || diff.status === 'corrected_since_read');
  const newFactsAll = diff?.new_facts || [];
  const oldFactsAll = diff?.excluded_already_read || diff?.already_read_facts || [];
  const newFacts = newFactsAll.slice(0, 4);
  const oldFacts = oldFactsAll.slice(0, 4);
  const caveats = (diff?.caveats || []).slice(0, 3);
  const undoOk = Boolean(state.undoAvailable[detail.id]);
  const fallbackPill = renderFallbackPill(detail, singleSource, 2);

  // Companion top bar (Auth + existing baseline)
  let companionBar = '';
  if (isAuth && (hasDiffUpdates || undoOk)) {
    companionBar = `<div class="companion-bar">
      <span>${hasDiffUpdates
        ? `上次读到 <b>${esc(cursorSourceName || '历史位置')}</b> · 新增 ${newFactsAll.length} 条要点${caveats.length ? ` · ${caveats.length} 项口径提示` : ''}（全文完整保留）`
        : '已更新至最新报道游标（全文完整保留）'
      }</span>
      <div class="acts">
        ${hasDiffUpdates ? `<button type="button" class="btn btn-dark btn-sm" data-ev-latest="${esc(detail.id)}">我读到最新了</button>` : ''}
        ${undoOk ? `<button type="button" class="btn-plain" data-ev-undo="${esc(detail.id)}">撤销</button>` : ''}
      </div>
    </div>`;
  }

  // Block 2: Takeaways (native detail.article_takeaways first; Scheme A pills replace superscript citations)
  const nativeTakeaways = Array.isArray(detail.article_takeaways) ? detail.article_takeaways : [];
  const takeawayItems = [];
  const twPill = (tw) => renderCitesBlock(detail, tw.cites, { evidenceIds: tw.evidence_ids, singleSource })
    || renderFallbackPill(detail, singleSource, 1);
  if (isAuth && hasDiffUpdates) {
    newFacts.forEach((f, idx) => takeawayItems.push(`<li><span class="tag-new">${idx < 2 ? '● 新增' : '新增'}</span><ins class="companion-ann companion-ann-new_fact">${fmtInlineText(factText(f))}</ins></li>`));
    if (state.takeawayMode === 'all') {
      if (nativeTakeaways.length) {
        nativeTakeaways.forEach((tw) => {
          takeawayItems.push(`<li>${tw.lead ? `<strong class="tw-lead">${esc(tw.lead)}</strong> ` : ''}${fmtInlineText(tw.text)}${twPill(tw)}</li>`);
        });
      } else {
        oldFacts.slice(0, 2).forEach((f) => takeawayItems.push(`<li><span class="tag-read">已读</span><small class="companion-ann companion-ann-already_read">${fmtInlineText(factText(f))}</small></li>`));
      }
    }
  } else if (nativeTakeaways.length) {
    nativeTakeaways.forEach((tw) => {
      takeawayItems.push(`<li>${tw.lead ? `<strong class="tw-lead">${esc(tw.lead)}</strong> ` : ''}${fmtInlineText(tw.text)}${twPill(tw)}</li>`);
    });
  } else {
    claims.slice(0, 3).forEach((c) => {
      const rid = resolveEvidenceReportId(detail, c);
      const pill = rid ? renderCitePill(detail, [rid], { singleSource }) : renderFallbackPill(detail, singleSource, 1);
      takeawayItems.push(`<li>${fmtInlineText(c.text)}${pill}</li>`);
    });
  }
  if (!takeawayItems.length && detail.summary) {
    takeawayItems.push(`<li>${fmtInlineText(detail.summary)}${fallbackPill}</li>`);
  }

  // Block 3: KPI strip (native structured.key_figures when present, fallback to corpus stats)
  const nativeFigures = Array.isArray(detail.structured?.key_figures) ? detail.structured.key_figures : [];
  const primaryCount = reports.filter((r) => r.source_role === 'primary').length;
  const kpiHtml = nativeFigures.length
    ? `<section class="kpi-strip" aria-label="关键数据">${nativeFigures.slice(0, 6).map((f) => {
        const diffNote = Array.isArray(f.reported_values) && f.reported_values.length > 1
          ? `不同口径：${f.reported_values.slice(0, 2).map((rv) => `${rv.source_name || ''} ${rv.value || ''}`).join('；')}`
          : '';
        return `<div class="kpi"><span class="kpi-label">${esc(f.label || '关键指标')}</span><strong class="kpi-val">${esc(f.value || '—')}${renderCitesBlock(detail, f.cites, { evidenceIds: f.evidence_ids, singleSource })}</strong>${diffNote ? `<span class="kpi-sub">${esc(diffNote)}</span>` : ''}</div>`;
      }).join('')}</section>`
    : `<section class="kpi-strip" aria-label="关键数据">
    <div class="kpi"><span class="kpi-label">收录报道</span><strong class="kpi-val">${esc(reports.length)} 篇</strong><span class="kpi-sub">跨时间完整保留</span></div>
    <div class="kpi"><span class="kpi-label">发布方数</span><strong class="kpi-val">${esc(detail.publisher_count || 1)} 家</strong><span class="kpi-sub">${singleSource ? '单源收录' : '多源独立核对'}</span></div>
    <div class="kpi"><span class="kpi-label">一手来源</span><strong class="kpi-val">${esc(primaryCount)} 篇</strong><span class="kpi-sub">${primaryCount > 0 ? '含官方/首发依据' : '当前为二手报道'}</span></div>
    <div class="kpi"><span class="kpi-label">结构化事实</span><strong class="kpi-val">${esc(claims.length)} 条</strong><span class="kpi-sub">${caveats.length ? `含 ${caveats.length} 项口径提示` : '无异常口径冲突'}</span></div>
  </section>`;

  // Block 4: Native article_sections (paragraph / bullets / quote) with summary fallback
  const nativeSections = Array.isArray(detail.article_sections) ? detail.article_sections : [];
  const nativeProseHtml = nativeSections.length
    ? `<section class="ev-article" id="ev-article-body" aria-label="新闻正文">${nativeSections.map((sec) => {
        const heading = sec.heading && nativeSections.length > 1 ? `<h4 class="ev-article-h">${esc(sec.heading)}</h4>` : '';
        if (sec.kind === 'bullets') {
          const items = Array.isArray(sec.items) ? sec.items : [];
          return `${heading}<ul class="ev-article-bullets">${items.map((it) => {
            const mapped = renderCitesBlock(detail, it.cites, { evidenceIds: it.evidence_ids, singleSource });
            return `<li>${it.lead ? `<strong>${esc(it.lead)}</strong> ` : ''}${fmtInlineText(it.text)}${mapped || fallbackPill}</li>`;
          }).join('')}</ul>`;
        }
        if (sec.kind === 'quote') {
          const mapped = renderCitesBlock(detail, sec.cites, { evidenceIds: sec.evidence_ids, singleSource });
          return `${heading}<blockquote class="ev-article-quote"><p>${fmtInlineText(sec.text)}${mapped || fallbackPill}</p>${sec.attribution ? `<footer>—— ${esc(sec.attribution)}</footer>` : ''}</blockquote>`;
        }
        const sents = Array.isArray(sec.sentences) ? sec.sentences : [];
        if (sents.length) {
          let anyMapped = false;
          const body = sents.map((sn) => {
            const mapped = renderCitesBlock(detail, sn.cites, { evidenceIds: sn.evidence_ids, singleSource });
            if (mapped) anyMapped = true;
            return `${fmtInlineText(sn.text)}${mapped}`;
          }).join('');
          return `${heading}<p class="ev-article-p">${body}${anyMapped ? '' : fallbackPill}</p>`;
        }
        const secMapped = renderCitesBlock(detail, sec.cites, { evidenceIds: sec.evidence_ids, singleSource });
        return `${heading}<p class="ev-article-p">${fmtInlineText(sec.text || '')}${secMapped || fallbackPill}</p>`;
      }).join('')}</section>`
    : '';

  // Block 5: Native data comparison tables (article_tables / structured.tables)
  const nativeTables = Array.isArray(detail.article_tables) && detail.article_tables.length
    ? detail.article_tables
    : (Array.isArray(detail.structured?.tables) ? detail.structured.tables : []);
  const tablesHtml = nativeTables.length
    ? `<div class="ev-data-tables">${nativeTables.map((tbl) => {
        const headers = Array.isArray(tbl.headers) ? tbl.headers : [];
        const rows = Array.isArray(tbl.rows) ? tbl.rows : [];
        return `<figure class="ev-table-fig"><figcaption>${esc(tbl.caption || '数据对照')}${tbl.unit ? ` <span>${esc(tbl.unit)}</span>` : ''}</figcaption><div class="ev-table-scroll"><table class="ev-data-table"><thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join('')}${singleSource ? '' : '<th>出处</th>'}</tr></thead><tbody>${rows.map((row) => {
          const cells = Array.isArray(row.cells) ? row.cells : (Array.isArray(row) ? row : []);
          const citeHtml = renderCitesBlock(detail, row.cites, { evidenceIds: row.evidence_ids, singleSource }) || fallbackPill;
          return `<tr>${cells.map((cell) => `<td>${esc(cell)}</td>`).join('')}${singleSource ? '' : `<td>${citeHtml}</td>`}</tr>`;
        }).join('')}</tbody></table></div></figure>`;
      }).join('')}</div>`
    : '';

  // Semantic annotation HTML from real backend (preserves <small>/<ins>/<sup> + R1-R4)
  const annotatedBlock = isAuth && annotate?.html
    ? `<div class="prose-new-sec"><div class="new-sec-flag">CompanionHarnessRail 语义差分标注（R1：不隐藏任何报道）</div><div>${annotate.html}</div></div>`
    : '';

  // Data comparison table + clean cobalt/stone SVG chart
  const roleCounts = {};
  reports.forEach((r) => { const k = r.source_role || 'unconfirmed'; roleCounts[k] = (roleCounts[k] || 0) + 1; });
  const maxRoleVal = Math.max(1, ...Object.values(roleCounts));
  const chartRows = Object.entries(roleCounts).slice(0, 4).map(([role, count], idx) => {
    const w = Math.max(12, Math.round((count / maxRoleVal) * 320));
    const fill = idx === 0 ? 'var(--cobalt)' : (idx === 1 ? 'var(--chart-prev)' : 'var(--chart-base)');
    return `<g transform="translate(0,${idx * 28})"><text x="0" y="15" font-size="12" fill="var(--secondary)">${esc(ROLE_LABELS[role] || role)}</text><rect x="110" y="3" width="${w}" height="14" fill="${fill}" rx="1"/><text x="${118 + w}" y="15" font-size="12" font-weight="600" fill="var(--ink)">${count}</text></g>`;
  }).join('');

  // Block 6: Disagreement / caveats / corrections block
  const nativeDisagreements = Array.isArray(detail.disagreements) && detail.disagreements.length
    ? detail.disagreements
    : (Array.isArray(detail.structured?.disagreements) ? detail.structured.disagreements : []);
  const nativeCorrections = Array.isArray(detail.corrections) && detail.corrections.length
    ? detail.corrections
    : (Array.isArray(detail.structured?.corrections) ? detail.structured.corrections : []);
  const diffCorrections = Array.isArray(diff?.corrections) ? diff.corrections : [];
  const claimCaveats = claims.filter((c) => c.is_caveat || c.caveat);
  const claimCorrections = claims.filter((c) => c.is_correction);
  const mergedIssues = [
    ...diffCorrections,
    ...caveats,
    ...(caveats.length ? [] : claimCaveats),
    ...(diffCorrections.length ? [] : claimCorrections),
  ].slice(0, 4);
  const disItemsHtml = nativeDisagreements.map((d) => {
    const dClaims = Array.isArray(d.claims) ? d.claims : [];
    return `<div class="dis-box"><div class="dis-issue">${esc(d.issue || '表述分歧')}</div>${dClaims.map((cl) => `<p class="corr-line">${fmtInlineText(cl.text || '')}${renderCitesBlock(detail, cl.cites, { evidenceIds: cl.evidence_ids, singleSource }) || fallbackPill}${cl.excerpt ? `<span class="dis-excerpt">「${esc(cl.excerpt)}」</span>` : ''}</p>`).join('')}</div>`;
  }).join('');
  const corrItemsHtml = nativeCorrections.map((co) => `<p class="corr-line">更正：${fmtInlineText(co.text || factText(co))}${renderCitesBlock(detail, co.cites, { evidenceIds: co.evidence_ids, singleSource })}</p>`).join('');
  const disHtml = (nativeDisagreements.length || nativeCorrections.length || mergedIssues.length)
    ? `<section class="ev-block"><div class="block-head"><h3>分歧、口径提示与更正</h3><span>${singleSource ? '单源提示' : '多源核验'}</span></div>${disItemsHtml}${(nativeCorrections.length || mergedIssues.length) ? `<div class="dis-box">${nativeDisagreements.length ? '' : '<div class="dis-issue">需注意的自报、更正或适用范围前提</div>'}${corrItemsHtml}${mergedIssues.map((cv) => `<p class="corr-line">${esc(factText(cv) || cv.caveat || '')}</p>`).join('')}</div>` : ''}</section>`
    : '';

  // Inline Q&A panel (free cached-qa for Guest; live qa + channel hint for Auth)
  const qaItems = Array.isArray(cachedQa?.items) ? cachedQa.items : [];
  const activeQa = qaItems[state.cachedQaSelectedIdx] || qaItems[0];
  const activeOriginLabel = activeQa
    ? (activeQa.answer_origin === 'prewarmed_live_model_verified' ? '预热缓存 · 真模型预生成 · 本次未调用模型' : '预置缓存 · 规则模板生成 · 本次未调用模型')
    : '预置缓存';
  const activeLinkHtml = activeQa ? ((activeQa.citation_links || []).length
    ? activeQa.citation_links.map((l) => `<a class="cite-pill" href="${esc(safeUrl(l.url))}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">${esc(l.source_name || l.title || l.url)} ↗</a>`).join('')
    : (activeQa.citations || []).map((d) => `<span class="cite-pill">${esc(typeof d === 'string' ? d : (d.source_name || d.domain || ''))}</span>`).join('')) : '';
  const qaPanel = `<section class="qa-panel" aria-label="就这件事提问">
    <div class="qa-head"><b>就这件事提问</b><span>${isAuth ? '逐句核验引证 · 实时问答默认走模型' : '预置公共缓存 · 免费体验'}</span></div>
    ${qaItems.length ? `<div class="qa-chips">${qaItems.map((it, idx) => `<button type="button" class="qa-chip${idx === state.cachedQaSelectedIdx ? ' on' : ''}" data-qa-chip="${idx}" aria-pressed="${idx === state.cachedQaSelectedIdx}">${esc(it.question)}</button>`).join('')}</div>
      <p style="font-size:12px;color:var(--muted);margin:6px 0 0;">预置展示卡片：${esc(activeOriginLabel)}</p>
      <p class="qa-ans">${esc(activeQa.answer)}${activeLinkHtml}</p>` : ''}
    <form class="qa-input-row" data-inline-qa-form="${esc(detail.id)}">
      <input type="text" value="${esc(state.qaDraft)}" data-inline-qa-input aria-label="继续追问" placeholder="${isAuth ? '针对这条情报继续追问…' : '输入问题，回车行内无密码登录（不自动发起付费请求）…'}">
      <button type="submit" class="qa-send" aria-label="发送">↑</button>
    </form>
    <div class="qa-ch-bar">
      <span>${isAuth ? '当前通道：网站默认模型（服务端 MAAS 账本承担 · 演示站不计费）' : '上方展示卡片为预置缓存；输入追问登录后默认实时调用模型（也可在问答页选缓存模式）。'}</span>
      <button type="button" class="btn-plain" style="color:var(--cobalt);" data-nav-inline="${isAuth ? 'audit' : 'login'}">${isAuth ? '查看模型与渠道说明 →' : '无密码登录 →'}</button>
    </div>
    <p class="qa-note">阅读与预置公共缓存问答免费。<br>仅实时追问调用模型：网站默认模型按量计费，自有渠道 BYOK 平台 0 功能费（供应商可能另收费）。</p>
  </section>`;

  // v9: 信息来源 Sources (filter chips + Scheme A source rows; single-source degradation)
  const counts = sourceCategoryCounts(reports);
  const activeFilter = singleSource ? 'all' : state.roleFilter;
  const filteredReports = reports.filter((r) => {
    if (singleSource || activeFilter === 'all') return true;
    return sourceCategory(r) === activeFilter;
  });
  const singleNote = singleSource
    ? `<div class="single-source-note">来源：${esc(shortPublisher(reports[0]?.source_name || '来源'))} · 仅 1 个来源，暂无独立佐证</div>`
    : '';
  const filterHtml = !singleSource
    ? `<div class="source-chips" role="group" aria-label="来源类型筛选">
      ${SOURCE_FILTER_DEFS.map((def) => `<button type="button" class="${activeFilter === def.id ? 'on' : ''}" data-role-filter="${def.id}" aria-pressed="${activeFilter === def.id}">${def.label} ${counts[def.id]}</button>`).join('')}
    </div>`
    : '';
  const refsHtml = `<section class="ev-block" id="ev-sources">
    <div class="block-head"><h3>信息来源 Sources</h3><span>${singleSource ? '单源收录' : `${reports.length} 篇${isAuth ? ' · 仅点「设为读到这篇」移动游标' : ''}`}</span></div>
    <p class="date-meta" style="margin-bottom:10px;">本条内容依据的原始出处，按来源类型标注 · 行内胶囊可查看独立摘录</p>
    ${singleNote}
    ${filterHtml}
    <ol class="ref-list">
      ${filteredReports.map((r) => {
        const isCursor = isAuth && cursor && (cursor.up_to_report_id === r.id || (!cursor.up_to_report_id && cursorSourceName === r.source_name));
        const excerptList = Array.isArray(r.cited_excerpts) && r.cited_excerpts.length
          ? r.cited_excerpts.map((ex) => (typeof ex === 'string' ? ex : String(ex?.text || ''))).filter(Boolean)
          : ((r.excerpt || r.summary) ? [String(r.excerpt || r.summary)] : []);
        const badge = sourceRoleBadge(r);
        const cat = sourceCategory(r);
        return `<li class="ref-row${isCursor ? ' cursor' : ''}" id="report-${esc(r.id)}" data-source-row="${esc(r.id)}">
          <div>
            <div class="ref-meta">
              <div class="ref-meta-l"><span>${esc(r.source_name || '未知来源')}</span><span class="role-badge ${cat}">${esc(badge)}</span><span>${esc(fmtShortDate(r.published_at || r.published))}</span></div>
              ${isAuth && !singleSource ? `<button type="button" class="ref-cur-btn${isCursor ? ' on' : ''}" data-set-cursor-report="${esc(r.id)}" data-set-cursor-source="${esc(r.source_name || '')}">${isCursor ? '● 当前阅读游标' : '设为读到这篇'}</button>` : ''}
            </div>
            <div class="ref-title"><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.title || r.url)} ↗</a></div>
            ${excerptList.length ? `<details class="ref-excerpt"><summary>独立摘录（${excerptList.length}）</summary>${excerptList.map((txt) => `<p style="margin-top:4px;">${esc(txt)}</p>`).join('')}</details>` : ''}
          </div>
        </li>`;
      }).join('')}
    </ol>
    ${!singleSource && reports.length > 2 ? `<details class="same-src"><summary>同稿与版本关系（共 ${versions.length || reports.length} 个快照节点）</summary><p style="margin-top:6px;">按时间顺序保留全部报道，无隐藏或删除。</p></details>` : ''}
  </section>`;

  // Right aside (hidden inside narrow drawer to stay clean)
  const asideHtml = isDrawer ? '' : `<aside class="ev-aside" aria-label="进展与关联">
    ${isAuth ? `<section><h3>阅读游标</h3><div class="cursor-card"><strong>${cursor ? `你读到：${esc(cursorSourceName || '已标记版本')} · ${esc(fmtShortDate(cursor.read_at))}` : '尚未设定报道游标'}</strong>${cursor ? '打开详情或抽屉不会覆盖此基线；仅在信息来源中选择「设为读到这篇」才显式更新。' : '在左侧信息来源中选择「设为读到这篇」即可开启版本差分。'}</div></section>` : ''}
    <section><h3>进展脉络</h3>
      <ol class="stage-list">
        ${versions.slice(-5).reverse().map((v, idx) => `<li class="${idx === 0 ? 'now' : ''}"><div class="stage-date">${esc(fmtShortDate(v.timestamp || v.as_of || v.latest_report_at))}</div><h4>${esc(v.up_to_source_name || `版本 ${v.rev_index || v.version_index || idx + 1}`)}</h4><p>累计 ${esc((v.report_ids || []).length)} 篇报道</p></li>`).join('') || '<li><div class="stage-date">当前快照</div><h4>完整事件档案</h4></li>'}
      </ol>
    </section>
    <section><h3>关联实体</h3><div class="entities">${(detail.entities || []).slice(0, 8).map((ent) => `<button type="button" class="ent" data-ent-search="${esc(ent)}">${esc(ent)}</button>`).join('') || '<span class="date-meta">暂无提取实体</span>'}</div></section>
    <section><h3>相关进展</h3><ul class="related-list">${state.events.filter((e) => e.id !== detail.id).slice(0, 3).map((e) => `<li><button type="button" data-page-ev="${esc(e.id)}">${esc(e.title)}</button></li>`).join('')}</ul></section>
    ${!isAuth ? `<p style="font-size:12px;color:var(--muted);line-height:1.6;"><button type="button" class="btn-plain" style="color:var(--cobalt);padding:0;" data-nav-inline="login">登录</button>可免费记录读到哪篇、标亮读后新增要点，并跨设备同步收藏。</p>` : ''}
  </aside>`;

  return `<div class="${isDrawer ? '' : 'spread'}">
    <article>
      <div class="ev-title-block">
        <h1>${esc(detail.title)}</h1>
        <div class="byline">
          <div class="facts-line">
            <span>${esc(fmtTime(detail.latest_report_at || detail.news_time))}</span>
            <span>${esc(detail.category || '综合')}</span>
            <span>${esc(reports.length)} 篇报道</span>
            <span>${esc(detail.publisher_count || 1)} 个发布方</span>
          </div>
          <div class="ev-controls">
            <button type="button" class="ctrl-btn${saved ? ' on' : ''}" data-ev-save="${esc(detail.id)}" aria-pressed="${saved}">${saved ? (isAuth ? '★ 已收藏' : '★ 已收藏（本机）') : (isAuth ? '收藏' : '收藏（本机）')}</button>
            <button type="button" class="ctrl-btn" data-ev-toggle-read="${esc(detail.id)}">${readLocal ? '标为未读' : '标为已读'}</button>
          </div>
        </div>
      </div>
      ${companionBar}
      <section class="ev-block takeaways">
        <div class="tw-head">
          <span class="takeaways-label">核心要点</span>
          ${isAuth && hasDiffUpdates ? `<div class="tw-switch">
            <button type="button" data-tw-mode="all" aria-pressed="${state.takeawayMode === 'all'}">全文对照</button>
            <button type="button" data-tw-mode="new" aria-pressed="${state.takeawayMode === 'new'}">仅看新增</button>
          </div>` : ''}
        </div>
        <ul>${takeawayItems.join('')}</ul>
      </section>
      ${kpiHtml}
      <section class="ev-block ev-prose">
        <div class="block-head"><h3>新闻正文与摘要</h3><span>${nativeSections.length ? `原生 ${nativeSections.length} 节 · ` : ''}不存原文正文 · 仅结构化合成</span></div>
        ${nativeProseHtml || `<p>${fmtInlineText(detail.summary || detail.title)}${fallbackPill}</p>`}
        ${annotatedBlock}
      </section>
      <section class="ev-block">
        <div class="block-head"><h3>数据对照与来源构成</h3><span>${nativeTables.length ? `${nativeTables.length} 张对照表` : '当前快照'}</span></div>
        ${tablesHtml}
        <div class="ev-table-wrap"${nativeTables.length ? ' style="margin-top:14px;"' : ''}><table class="ev-table">
          <thead><tr><th>来源角色</th><th>篇数</th><th>说明</th></tr></thead>
          <tbody>${Object.entries(roleCounts).map(([role, count]) => `<tr><td>${esc(ROLE_LABELS[role] || role)}</td><td>${count}</td><td>${role === 'primary' ? '官方或首发来源' : '媒体/社区跟进'}</td></tr>`).join('')}</tbody>
        </table></div>
        <div class="chart-panel"><div class="chart-title">来源角色分布</div><svg width="100%" height="${Math.max(40, Object.keys(roleCounts).length * 28)}" viewBox="0 0 480 ${Math.max(40, Object.keys(roleCounts).length * 28)}" role="img" aria-label="来源角色分布图">${chartRows}</svg></div>
      </section>
      ${disHtml}
      ${qaPanel}
      ${refsHtml}
    </article>
    ${asideHtml}
  </div>`;
}

// ---------------------------------------------------------------------------
// v9: Citation popover (desktop) + bottom sheet (mobile <= 640px)
// Invariant P0-2: these helpers NEVER call /api/companion/read or move the cursor.
// ---------------------------------------------------------------------------
function renderCitePopoverHtml() {
  const ctx = state.citeCtx;
  if (!ctx || !ctx.entries.length) return '';
  const { entries, detail } = ctx;
  const idx = ((ctx.index % entries.length) + entries.length) % entries.length;
  const report = entries[idx];
  const single = ctx.singleSource || entries.length <= 1;
  const badge = sourceRoleBadge(report);
  const cat = sourceCategory(report);
  const excerpt = reportExcerpt(report);
  const pager = entries.length > 1
    ? `<div class="cite-pager"><button type="button" data-cite-nav="prev" ${idx === 0 ? 'disabled' : ''} aria-label="上一条证据">‹</button><span>${idx + 1}/${entries.length}</span><button type="button" data-cite-nav="next" ${idx === entries.length - 1 ? 'disabled' : ''} aria-label="下一条证据">›</button></div>`
    : '';
  const excerptHtml = excerpt
    ? `<div class="cite-pop-excerpt">${esc(excerpt)}<div class="cite-pop-excerpt-note">独立摘录字段 · 非原文正文</div></div>`
    : `<div class="cite-pop-excerpt">暂无独立摘录，仅提供来源标题与原文链接（不伪造原文正文）</div>`;
  return `<div class="cite-pop-head">
      <span class="cite-pop-src">${esc(report.source_name || '未知来源')} <span class="role-badge ${cat}">${esc(badge)}</span></span>
      <span class="cite-pop-date">${esc(fmtShortDate(report.published_at || report.published))}</span>
    </div>
    <div class="cite-pop-title">${esc(report.title || '来源标题待核')}</div>
    ${excerptHtml}
    <div class="cite-pop-foot">
      ${pager}
      <div class="cite-pop-acts">
        <button type="button" data-cite-locate="${esc(report.id)}">定位来源 ↓</button>
        <a href="${esc(safeUrl(report.url))}" target="_blank" rel="noopener noreferrer" data-cite-open>打开原文 ↗</a>
        <button type="button" class="cite-close-btn" data-cite-close>关闭</button>
      </div>
    </div>`;
}

function renderCiteSheetHtml() {
  const ctx = state.citeCtx;
  if (!ctx || !ctx.entries.length) return '';
  const { entries, detail } = ctx;
  const allReports = Array.isArray(detail.reports) ? detail.reports : [];
  const idx = ((ctx.index % entries.length) + entries.length) % entries.length;
  const current = entries[idx];
  const single = ctx.singleSource || entries.length <= 1;
  const tab = ctx.sheetTab === 'all' ? 'all' : 'sentence';
  const tabs = `<div class="cite-sheet-tabs" role="tablist">
    <button type="button" role="tab" data-sheet-tab="sentence" aria-pressed="${tab === 'sentence'}">本句依据 (${entries.length})</button>
    <button type="button" role="tab" data-sheet-tab="all" aria-pressed="${tab === 'all'}">全部来源 (${allReports.length})</button>
  </div>`;
  let body = '';
  if (tab === 'all') {
    body = `<ul class="cite-sheet-all-list">${allReports.map((rep) => {
      const badge = sourceRoleBadge(rep);
      const cat = sourceCategory(rep);
      const excerpt = reportExcerpt(rep);
      return `<li>
        <div class="cite-sheet-all-head"><span>${esc(rep.source_name || '未知来源')} <span class="role-badge ${cat}">${esc(badge)}</span></span><span class="date-meta">${esc(fmtShortDate(rep.published_at || rep.published))}</span></div>
        <div class="cite-sheet-card-title">${esc(rep.title || '来源标题待核')}</div>
        ${excerpt ? `<div class="cite-sheet-excerpt">${esc(excerpt)}<div class="cite-pop-excerpt-note">独立摘录字段 · 非原文正文</div></div>` : '<div class="cite-sheet-excerpt">暂无独立摘录</div>'}
        <a href="${esc(safeUrl(rep.url))}" target="_blank" rel="noopener noreferrer">打开原文 ↗</a>
      </li>`;
    }).join('')}</ul>
    <button type="button" class="cite-sheet-secondary" data-sheet-tab="sentence">返回本句依据 (${entries.length})</button>`;
  } else {
    const badge = sourceRoleBadge(current);
    const cat = sourceCategory(current);
    const excerpt = reportExcerpt(current);
    const pager = entries.length > 1
      ? `<div class="cite-sheet-pager">
          <button type="button" data-cite-nav="prev" ${idx === 0 ? 'disabled' : ''} aria-label="上一条证据">‹</button>
          <span>第 ${idx + 1}/${entries.length} 条 · 左右切换</span>
          <button type="button" data-cite-nav="next" ${idx === entries.length - 1 ? 'disabled' : ''} aria-label="下一条证据">›</button>
        </div>`
      : '';
    const excerptHtml = excerpt
      ? `<div class="cite-sheet-excerpt">摘录：${esc(excerpt)}<div class="cite-pop-excerpt-note">独立摘录字段 · 非原文正文</div></div>`
      : `<div class="cite-sheet-excerpt">暂无独立摘录，仅提供来源标题与原文链接（不伪造原文正文）</div>`;
    body = `<div class="cite-sheet-card">
        <div class="cite-sheet-card-head">
          <span>${esc(current.source_name || '未知来源')} <span class="role-badge ${cat}">${esc(badge)}</span></span>
          <span class="date-meta">${esc(fmtShortDate(current.published_at || current.published))}</span>
        </div>
        <div class="cite-sheet-card-title">${esc(current.title || '来源标题待核')}</div>
        ${excerptHtml}
      </div>
      ${pager}
      <a class="cite-sheet-primary" href="${esc(safeUrl(current.url))}" target="_blank" rel="noopener noreferrer">打开原文 ↗</a>
      <button type="button" class="cite-sheet-secondary" data-cite-locate="${esc(current.id)}">定位来源 ↓（不改动阅读游标）</button>
      <button type="button" class="cite-sheet-secondary" data-sheet-tab="all">查看全部 ${allReports.length} 个信息来源（触控区 ≥44px）</button>`;
  }
  return `<div class="cite-sheet-grip" aria-hidden="true"></div>
    <div class="cite-sheet-head"><b>信息来源（${entries.length} 条依据）</b><button type="button" data-cite-close>关闭</button></div>
    ${tabs}
    ${body}`;
}

function positionCitePopover() {
  const pop = $('cite-popover');
  const ctx = state.citeCtx;
  if (!pop || pop.hidden || !ctx) return;
  let rect = null;
  if (ctx.anchorEl && ctx.anchorEl.isConnected) rect = ctx.anchorEl.getBoundingClientRect();
  else if (ctx.anchorRect) rect = ctx.anchorRect;
  if (!rect) return;
  const pw = pop.offsetWidth || 360;
  const ph = pop.offsetHeight || 220;
  const left = Math.min(Math.max(8, rect.left), Math.max(8, window.innerWidth - pw - 8));
  let top = rect.bottom + 8;
  if (top + ph > window.innerHeight - 8) top = Math.max(8, rect.top - ph - 8);
  pop.style.left = `${left}px`;
  pop.style.top = `${top}px`;
}

function openCitationPopover() {
  const pop = $('cite-popover');
  if (!pop || !state.citeCtx) return;
  state.citeCtx.mode = 'popover';
  pop.hidden = false;
  pop.innerHTML = renderCitePopoverHtml();
  bindCitationControls(pop);
  positionCitePopover();
}

function closeCitationPopover() {
  const pop = $('cite-popover');
  if (!pop) return;
  const wasSheet = state.citeCtx?.mode === 'sheet';
  pop.hidden = true;
  pop.innerHTML = '';
  if (!wasSheet && state.citeCtx) state.citeCtx = null;
}

function openCiteSheet() {
  const sheet = $('cite-sheet');
  const backdrop = $('cite-sheet-backdrop');
  if (!sheet || !backdrop || !state.citeCtx) return;
  state.citeCtx.mode = 'sheet';
  state.citeSheetScrollY = window.scrollY;
  document.body.style.overflow = 'hidden';
  backdrop.hidden = false;
  sheet.hidden = false;
  sheet.innerHTML = renderCiteSheetHtml();
  bindCitationControls(sheet);
}

function closeCiteSheet({ restoreScroll = true } = {}) {
  const sheet = $('cite-sheet');
  const backdrop = $('cite-sheet-backdrop');
  const wasSheet = state.citeCtx?.mode === 'sheet';
  if (sheet) { sheet.hidden = true; sheet.innerHTML = ''; }
  if (backdrop) backdrop.hidden = true;
  if (wasSheet || document.body.style.overflow === 'hidden') document.body.style.overflow = '';
  const y = state.citeSheetScrollY;
  if (wasSheet) state.citeCtx = null;
  if (restoreScroll && wasSheet && Number.isFinite(y)) {
    window.scrollTo({ top: y, behavior: 'auto' });
  }
}

function rerenderCitationSurface() {
  const ctx = state.citeCtx;
  if (!ctx) return;
  if (ctx.mode === 'sheet') {
    const sheet = $('cite-sheet');
    if (!sheet || sheet.hidden) return;
    sheet.innerHTML = renderCiteSheetHtml();
    bindCitationControls(sheet);
  } else {
    const pop = $('cite-popover');
    if (!pop || pop.hidden) return;
    pop.innerHTML = renderCitePopoverHtml();
    bindCitationControls(pop);
    positionCitePopover();
  }
}

function locateSourceRow(detail, reportId, { root = null, isDrawer = false } = {}) {
  if (!detail || !reportId) return;
  const scope = root && root.isConnected ? root : document;
  const sel = `#report-${reportId}`;
  const apply = () => {
    const el = scope.querySelector(sel);
    if (!el) return;
    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    el.classList.remove('source-locate');
    void el.offsetWidth;
    el.classList.add('source-locate');
    setTimeout(() => el.classList.remove('source-locate'), 1500);
  };
  if (!scope.querySelector(sel)) {
    state.roleFilter = 'all';
    if (root) rerenderDossierContainer(root, detail, isDrawer);
    requestAnimationFrame(() => requestAnimationFrame(apply));
  } else {
    apply();
  }
}

function bindCitationControls(container) {
  if (!container) return;
  container.querySelectorAll('[data-cite-nav]').forEach((btn) => btn.addEventListener('click', (e) => {
    e.stopPropagation();
    const ctx = state.citeCtx;
    if (!ctx || !ctx.entries.length) return;
    const dir = btn.dataset.citeNav === 'prev' ? -1 : 1;
    ctx.index = (ctx.index + dir + ctx.entries.length) % ctx.entries.length;
    rerenderCitationSurface();
  }));
  container.querySelectorAll('[data-sheet-tab]').forEach((btn) => btn.addEventListener('click', (e) => {
    e.stopPropagation();
    const ctx = state.citeCtx;
    if (!ctx) return;
    ctx.sheetTab = btn.dataset.sheetTab === 'all' ? 'all' : 'sentence';
    rerenderCitationSurface();
  }));
  container.querySelectorAll('[data-cite-locate]').forEach((btn) => btn.addEventListener('click', (e) => {
    e.stopPropagation();
    const ctx = state.citeCtx;
    if (!ctx) return;
    const { detail, root, isDrawer, mode } = ctx;
    const reportId = btn.dataset.citeLocate;
    if (mode === 'sheet') closeCiteSheet({ restoreScroll: false });
    else closeCitationPopover();
    locateSourceRow(detail, reportId, { root, isDrawer });
  }));
  container.querySelectorAll('[data-cite-close]').forEach((btn) => btn.addEventListener('click', (e) => {
    e.stopPropagation();
    if (container.id === 'cite-sheet') closeCiteSheet();
    else closeCitationPopover();
  }));
}

function openCitationEvidence(detail, reportIds, { anchorEl = null, root = null, isDrawer = false } = {}) {
  const reports = Array.isArray(detail?.reports) ? detail.reports : [];
  const byId = new Map(reports.map((r) => [String(r.id), r]));
  const entries = [];
  const seen = new Set();
  for (const id of reportIds || []) {
    const rep = byId.get(String(id));
    if (rep && !seen.has(String(rep.id))) {
      seen.add(String(rep.id));
      entries.push(rep);
    }
  }
  if (!entries.length) return;
  const singleSource = reports.length <= 1;
  const isMobile = window.matchMedia('(max-width: 640px)').matches;
  closeCitationPopover();
  closeCiteSheet({ restoreScroll: false });
  state.citeCtx = {
    detail,
    entries,
    index: 0,
    singleSource,
    mode: isMobile ? 'sheet' : 'popover',
    sheetTab: 'sentence',
    anchorEl,
    anchorRect: anchorEl?.getBoundingClientRect?.() || null,
    root,
    isDrawer,
  };
  if (isMobile) openCiteSheet();
  else openCitationPopover();
}

function bindDossierEvents(root, detail, { isDrawer = false } = {}) {
  if (!root || !detail) return;
  root.querySelectorAll('[data-ev-save]').forEach((btn) => btn.addEventListener('click', () => {
    const next = structuredClone(state.localReading);
    if (next.saved[detail.id]) delete next.saved[detail.id];
    else next.saved[detail.id] = { title: detail.title, at: Date.now() };
    saveLocalReading(next);
    updateAuthChrome();
    rerenderDossierContainer(root, detail, isDrawer);
    toast(next.saved[detail.id] ? '已收藏' : '已取消收藏');
  }));
  root.querySelectorAll('[data-ev-toggle-read]').forEach((btn) => btn.addEventListener('click', () => {
    // P0-2: local event read toggle NEVER moves backend report cursor
    const next = structuredClone(state.localReading);
    if (next.read[detail.id]) delete next.read[detail.id];
    else next.read[detail.id] = { title: detail.title, at: Date.now(), version: 1, stages: [] };
    saveLocalReading(next);
    rerenderDossierContainer(root, detail, isDrawer);
    toast(next.read[detail.id] ? '已标为已读（未改动报道游标）' : '已标为未读（未改动报道游标）');
  }));
  root.querySelectorAll('[data-tw-mode]').forEach((btn) => btn.addEventListener('click', () => {
    state.takeawayMode = btn.dataset.twMode;
    rerenderDossierContainer(root, detail, isDrawer);
  }));
  root.querySelectorAll('[data-role-filter]').forEach((btn) => btn.addEventListener('click', () => {
    state.roleFilter = btn.dataset.roleFilter;
    closeCitationPopover();
    rerenderDossierContainer(root, detail, isDrawer);
  }));
  root.querySelectorAll('[data-cite-pill]').forEach((btn) => btn.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    const ids = String(btn.dataset.citeReports || '').split(',').filter(Boolean);
    openCitationEvidence(detail, ids, { anchorEl: btn, root, isDrawer });
  }));
  root.querySelectorAll('[data-qa-chip]').forEach((btn) => btn.addEventListener('click', () => {
    state.cachedQaSelectedIdx = Number(btn.dataset.qaChip) || 0;
    rerenderDossierContainer(root, detail, isDrawer);
  }));
  root.querySelectorAll('[data-inline-qa-input]').forEach((inp) => inp.addEventListener('input', () => { state.qaDraft = inp.value; }));
  root.querySelectorAll('[data-inline-qa-form]').forEach((form) => form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = (form.querySelector('[data-inline-qa-input]')?.value || '').trim();
    state.qaDraft = q;
    if (!state.user) {
      closeDrawer();
      switchView('audit');
      toast('已保留追问草稿，登录后可手动发送（不会自动发起付费请求）');
      return;
    }
    if (!q) return;
    closeDrawer();
    switchView('qa');
    $('qa-input').value = q;
    await submitLiveQa(q);
  }));
  root.querySelectorAll('[data-nav-inline]').forEach((btn) => btn.addEventListener('click', () => {
    closeDrawer();
    switchView('audit');
  }));
  root.querySelectorAll('[data-set-cursor-report]').forEach((btn) => btn.addEventListener('click', async () => {
    if (!state.user) return;
    const rid = btn.dataset.setCursorReport;
    const sname = btn.dataset.setCursorSource || '';
    try {
      const res = await api('/api/companion/read', {
        method: 'POST',
        body: { event_id: detail.id, up_to_report_id: rid, up_to_source_name: sname },
        requireUser: true,
      });
      state.undoAvailable[detail.id] = Boolean(res.undo_available);
      state.cursorByEvent = state.cursorByEvent || {};
      if (res.cursor) state.cursorByEvent[detail.id] = res.cursor;
      else state.cursorByEvent[detail.id] = { up_to_report_id: rid, source_name: sname, read_at: new Date().toISOString() };
      await refreshActiveAccountData();
      rerenderDossierContainer(root, detail, isDrawer);
      toast(`已设为读到「${sname || rid}」（支持撤销）`);
    } catch (err) { toast(`更新游标失败：${err.message}`, true); }
  }));
  root.querySelectorAll('[data-ev-latest]').forEach((btn) => btn.addEventListener('click', async () => {
    if (!state.user) return;
    try {
      const res = await api('/api/companion/read', {
        method: 'POST',
        body: { event_id: detail.id },
        requireUser: true,
      });
      state.undoAvailable[detail.id] = Boolean(res.undo_available);
      state.cursorByEvent = state.cursorByEvent || {};
      if (res.cursor) state.cursorByEvent[detail.id] = res.cursor;
      else delete state.cursorByEvent[detail.id];
      await refreshActiveAccountData();
      rerenderDossierContainer(root, detail, isDrawer);
      toast('已确认读到最新（可点击撤销恢复）');
    } catch (err) { toast(`操作失败：${err.message}`, true); }
  }));
  root.querySelectorAll('[data-ev-undo]').forEach((btn) => btn.addEventListener('click', async () => {
    if (!state.user) return;
    try {
      const undone = await api('/api/companion/read/undo', {
        method: 'POST',
        body: { event_id: detail.id },
        requireUser: true,
      });
      state.undoAvailable[detail.id] = false;
      state.cursorByEvent = state.cursorByEvent || {};
      if (undone && undone.cursor) state.cursorByEvent[detail.id] = undone.cursor;
      else delete state.cursorByEvent[detail.id];
      await refreshActiveAccountData();
      rerenderDossierContainer(root, detail, isDrawer);
      toast('已撤销并恢复前次报道游标');
    } catch (err) { toast(`撤销失败：${err.message}`, true); }
  }));
  root.querySelectorAll('[data-ent-search]').forEach((btn) => btn.addEventListener('click', () => {
    closeDrawer();
    state.feedQuery = btn.dataset.entSearch;
    if ($('feed-search-input')) $('feed-search-input').value = state.feedQuery;
    switchView('feed');
    renderFeed();
  }));
  root.querySelectorAll('[data-page-ev]').forEach((btn) => btn.addEventListener('click', () => {
    closeDrawer();
    openEventPage(btn.dataset.pageEv);
  }));
}

function rerenderDossierContainer(root, detail, isDrawer) {
  if (!root) return;
  closeCitationPopover();
  root.innerHTML = renderEventDossierHtml(detail, {
    annotate: state.user && detail.id === state.selectedEventId ? state.annotate : null,
    cachedQa: state.cachedQa,
    isDrawer,
  });
  bindDossierEvents(root, detail, { isDrawer });
}

async function openEventPage(eventId, { switchToView = true } = {}) {
  state.selectedEventId = eventId;
  state.eventReqGen = (state.eventReqGen || 0) + 1;
  const reqGen = state.eventReqGen;
  const authGen = state.authGen || 0;
  state.roleFilter = 'all';
  state.takeawayMode = 'all';
  state.cachedQaSelectedIdx = 0;
  state.annotate = null;
  state.cachedQa = null;
  if ($('event-select')) $('event-select').value = eventId;
  if (switchToView) switchView('reader', { push: true });
  const root = $('reader-root');
  if (root) root.innerHTML = `<p style="padding:24px 0;color:var(--muted);">正在加载完整事件档案…</p>`;
  try {
    // P0-2: Opening event page is STRICTLY READ-ONLY — never writes /api/companion/read
    const [detail, cqa] = await Promise.all([
      api(`/api/companion/events/${encodeURIComponent(eventId)}`),
      api(`/api/companion/events/${encodeURIComponent(eventId)}/cached-qa`).catch(() => null),
    ]);
    if (reqGen !== state.eventReqGen || authGen !== (state.authGen || 0)) return;
    state.eventDetail = detail;
    state.cachedQa = cqa && cqa.event_id === detail.id ? cqa : null;
    if (state.user && !detail.review_state) {
      const ann = await api(`/api/companion/annotate/${encodeURIComponent(eventId)}`, { requireUser: true }).catch(() => null);
      if (reqGen !== state.eventReqGen || authGen !== (state.authGen || 0)) return;
      state.annotate = ann;
    } else {
      state.annotate = null;
    }
    if ($('reader-crumb-cat')) $('reader-crumb-cat').textContent = detail.review_state ? '复核提示' : (detail.category || '事件档案');
    rerenderDossierContainer(root, detail, false);
  } catch (err) {
    if (reqGen !== state.eventReqGen || authGen !== (state.authGen || 0)) return;
    if (root) root.innerHTML = `<p style="padding:24px 0;color:var(--oxblood);">加载失败：${esc(err.message)} <button type="button" class="btn btn-sm" id="btn-retry-ev">重试</button></p>`;
    $('btn-retry-ev')?.addEventListener('click', () => openEventPage(eventId, { switchToView: false }));
  }
}

async function openQuickDrawer(eventId) {
  state.drawerEventId = eventId;
  state.eventReqGen = (state.eventReqGen || 0) + 1;
  const reqGen = state.eventReqGen;
  const authGen = state.authGen || 0;
  $('drawer-backdrop').hidden = false;
  $('quick-drawer').hidden = false;
  const body = $('drawer-body');
  body.innerHTML = `<p style="color:var(--muted);">正在加载快速阅读…</p>`;
  try {
    // P0-2: Opening quick-read drawer NEVER mutates backend report cursor
    const [detail, cqa] = await Promise.all([
      api(`/api/companion/events/${encodeURIComponent(eventId)}`),
      api(`/api/companion/events/${encodeURIComponent(eventId)}/cached-qa`).catch(() => null),
    ]);
    if (reqGen !== state.eventReqGen || authGen !== (state.authGen || 0) || $('quick-drawer').hidden) return;
    let ann = null;
    if (state.user && !detail.review_state) {
      ann = await api(`/api/companion/annotate/${encodeURIComponent(eventId)}`, { requireUser: true }).catch(() => null);
      if (reqGen !== state.eventReqGen || authGen !== (state.authGen || 0) || $('quick-drawer').hidden) return;
    }
    state.selectedEventId = eventId;
    state.eventDetail = detail;
    state.annotate = ann;
    state.cachedQa = cqa && cqa.event_id === detail.id ? cqa : null;
    rerenderDossierContainer(body, detail, true);
  } catch (err) {
    body.innerHTML = `<p style="color:var(--oxblood);">加载失败：${esc(err.message)} <button type="button" class="btn btn-sm" id="btn-retry-drawer">重试</button></p>`;
    $('btn-retry-drawer')?.addEventListener('click', () => openQuickDrawer(eventId));
  }
}

function closeDrawer() {
  $('drawer-backdrop').hidden = true;
  $('quick-drawer').hidden = true;
  state.drawerEventId = null;
}

// ---------------------------------------------------------------------------
// G3 / A3: Daily Briefing (important-only, hard cap 40, independent issue progress)
// ---------------------------------------------------------------------------
function briefingHeadingFor(cadence) {
  if (cadence === 'flash') return `快报 · 第 ${BRIEFING_ISSUE_NO} 期`;
  if (cadence === 'weekly') return `每周简报 · 第 ${BRIEFING_ISSUE_NO} 期`;
  if (cadence === 'monthly') return `每月简报 · 第 ${BRIEFING_ISSUE_NO} 期`;
  return `每日简报 · 第 ${BRIEFING_ISSUE_NO} 期`;
}

function currentBriefingIssueKey() {
  return briefingIssueKey(state.briefingCadence, BRIEFING_ISSUE_NO);
}

function briefingIssueRecord(key = currentBriefingIssueKey()) {
  const issue = state.briefingProgress?.issues?.[key];
  return {
    read: Array.isArray(issue?.read) ? issue.read.map(String) : [],
    feedback: issue?.feedback || '',
  };
}

function updateBriefingIssue(patch) {
  const next = structuredClone(state.briefingProgress || { schema: BRIEFING_PROGRESS_KEY, issues: {} });
  if (!next.issues || typeof next.issues !== 'object') next.issues = {};
  const key = currentBriefingIssueKey();
  const cur = next.issues[key] || { read: [], feedback: '' };
  next.issues[key] = { ...cur, ...patch };
  saveBriefingProgress(next);
}

function truncateChars(text, max) {
  const chars = Array.from(String(text || ''));
  return chars.length > max ? `${chars.slice(0, max).join('')}…` : chars.join('');
}

function renderBriefingSourcePills(event, eventId) {
  const preview = briefingSourcePreview(event || {});
  const previews = preview.previews;
  if (!previews.length) return '';
  if (preview.singleSource) {
    return `<button type="button" class="cite-inline cite-inline-single" data-brief-pill="${esc(eventId)}">来源：${esc(shortPublisher(previews[0].source_name))}</button>`;
  }
  return previews.slice(0, 2).map((p, idx) => {
    const extra = idx === 0 ? Math.max(0, previews.length - 1) : 0;
    const label = `${shortPublisher(p.source_name)}${extra > 0 ? ` +${extra}` : ''}`;
    const ico = esc(Array.from(shortPublisher(p.source_name).replace(/^X·/, ''))[0] || 'S');
    return `<button type="button" class="cite-inline" data-brief-pill="${esc(eventId)}" aria-label="打开事件以查看来源信息"><span class="cite-ico" aria-hidden="true">${ico}</span><span>${esc(label)}</span></button>`;
  }).join('');
}

function briefingWhyText(item, event, entry) {
  const fromEntry = factText(entry?.top_new_facts?.[0]) || entry?.summary || '';
  const fromItem = item.summary || '';
  const fromEvent = event?.summary || '';
  const why = fromEntry || fromItem || fromEvent;
  if (why) return why;
  const primary = (entry?.primary_sources || [])[0]?.source_name
    || event?.source_previews?.[0]?.source_name || '';
  if (primary) return `该事件由 ${event?.publisher_count || event?.report_count || 1} 个发布方跟进，一手来源：${primary}。`;
  return '该事件已通过多源核验收录。';
}

function renderBriefing() {
  const isAuth = Boolean(state.user);
  const eventMap = new Map((state.events || []).map((e) => [e.id, e]));
  const entryMap = briefingEntryMap();
  let sourceItems;
  if (isAuth && (state.briefing?.entries || []).length) {
    sourceItems = state.briefing.entries.map((en) => {
      const ev = eventMap.get(en.event_id) || {};
      return {
        event_id: en.event_id,
        title: en.title,
        summary: en.summary || ev.summary || '',
        category: en.category || ev.category || '综合',
        status: en.status,
        report_count: ev.report_count || (en.primary_sources || []).length || 1,
        publisher_count: ev.publisher_count || (en.primary_sources || []).length || 1,
        editorial_importance: ev.editorial_importance ?? 0,
        source_previews: ev.source_previews || [],
        review_state: ev.review_state || null,
        _entry: en,
        _event: ev,
      };
    });
    if (state.briefingUnreadOnly) {
      sourceItems = sourceItems.filter((it) => it.status === 'new_event' || it.status === 'updated_since_read' || it.status === 'corrected_since_read');
    }
  } else {
    sourceItems = (state.events || []).map((ev) => ({
      event_id: ev.id,
      title: ev.title,
      summary: ev.summary || '',
      category: ev.category || '综合',
      status: 'public',
      report_count: ev.report_count || 1,
      publisher_count: ev.publisher_count || 1,
      editorial_importance: ev.editorial_importance ?? 0,
      source_previews: ev.source_previews || [],
      review_state: ev.review_state || null,
      _entry: entryMap.get(ev.id) || null,
      _event: ev,
    }));
  }

  // Hard cap 40 important-only selection
  const sel = selectBriefingImportant(sourceItems, { max: BRIEFING_MAX_CAP });
  const shown = sel.items;
  const issueKey = currentBriefingIssueKey();
  const issueRec = briefingIssueRecord(issueKey);
  const shownIds = new Set(shown.map((it) => it.event_id));
  const readIds = issueRec.read.filter((id) => shownIds.has(id));
  const prog = briefingProgress(readIds, shown.length);
  const readSet = new Set(readIds);
  const dateLabel = fmtShortDate(
    state.health?.data_as_of || state.events[0]?.latest_report_at || state.events[0]?.news_time || '',
  );
  const estMinutes = Math.max(1, Math.round(shown.length * 0.45));
  const remainingMinutes = Math.max(0, Math.round(estMinutes * (1 - prog.pct / 100)));

  const headingEl = $('briefing-heading');
  if (headingEl) headingEl.textContent = briefingHeadingFor(state.briefingCadence);
  const subEl = $('briefing-sub');
  if (subEl) {
    subEl.textContent = `${dateLabel} · 仅收重要事件 · 本期 ${shown.length} / 上限 ${sel.cap} 条 · 约 ${estMinutes} 分钟（低重要度常规动态已剥离）`;
  }
  syncTabActive('briefing-cadence-tabs', 'data-briefing-cadence', state.briefingCadence);
  syncTabActive('briefing-density-tabs', 'data-briefing-density', state.briefingDensity);
  if ($('briefing-issue-meta')) {
    $('briefing-issue-meta').textContent = `仅收重要事件 · 本期 ${shown.length} / 上限 ${sel.cap} 条${sel.overflowCount ? ` · 超上限 ${sel.overflowCount} 条` : ''}`;
  }
  if ($('briefing-progress-label')) $('briefing-progress-label').textContent = `已读 ${prog.readCount}/${prog.total}`;
  if ($('briefing-progress-fill')) $('briefing-progress-fill').style.width = `${prog.pct}%`;
  if ($('briefing-progress-track')) $('briefing-progress-track').setAttribute('aria-valuenow', String(prog.pct));
  if ($('briefing-progress-meta')) {
    $('briefing-progress-meta').textContent = `期号独立进度（不改动报告游标） · 剩余约 ${remainingMinutes} 分钟 · 宁缺毋滥，上限 ${sel.cap} 条`;
  }

  const corr = $('briefing-corr-strip');
  if (corr) {
    const corrected = isAuth
      ? (state.briefing?.entries || []).filter((e) => e.status === 'corrected_since_read' && shownIds.has(e.event_id))
      : [];
    corr.hidden = !corrected.length;
    if (corrected.length) corr.innerHTML = `<strong>本期更正</strong>${esc(corrected[0].title)} 已补充更正说明。`;
  }

  const listEl = $('briefing-list');
  if (!listEl) return;
  if (!shown.length) {
    listEl.innerHTML = `<div class="brief-stripped-note"><span>今日无必读（重要事件 0 条）${sel.routineCount ? `；另有 ${sel.routineCount} 条常规/低重要度动态未纳入简报，防止信息过载。` : '。'}</span><button type="button" data-brief-full-feed>查看全量情报流 →</button></div>`;
    bindBriefingEvents(listEl, new Set());
    return;
  }

  const top = shown.slice(0, 4);
  const remaining = shown.slice(4);
  const compact = state.briefingDensity !== 'expanded';
  const minutesFor = (it) => (Number(it.report_count || 0) >= 12 || Number(it.publisher_count || 0) >= 6 ? 2 : 1);
  const sourcesText = (it) => `${it.publisher_count || it.report_count || 1} 个信息来源`;

  const hero = top[0];
  const heroWhy = compact ? truncateChars(briefingWhyText(hero, hero._event, hero._entry), 88) : briefingWhyText(hero, hero._event, hero._entry);
  const heroRead = readSet.has(hero.event_id);
  const heroSaved = Boolean(state.localReading.saved?.[hero.event_id]);
  const heroHtml = `<article class="brief-hero">
    <div>
      <div class="brief-hero-num">01</div>
      <div class="brief-hero-label">● 今日头条</div>
    </div>
    <div>
      <h3 class="brief-hero-title"><button type="button" data-page-ev="${esc(hero.event_id)}">${esc(hero.title)}</button></h3>
      <div class="brief-why"><b>为什么重要：</b>${esc(heroWhy)}</div>
      <div class="brief-meta-row">
        <div class="brief-meta-left">${renderBriefingSourcePills(hero._event, hero.event_id)}<span>${minutesFor(hero)} 分钟</span><span>${esc(sourcesText(hero))}</span></div>
        <div class="brief-meta-acts">
          <button type="button" data-page-ev="${esc(hero.event_id)}">阅读全文 →</button>
          <button type="button" data-brief-save="${esc(hero.event_id)}">${heroSaved ? '★ 已收藏' : '收藏'}</button>
          <button type="button" data-brief-mark="${esc(hero.event_id)}" class="${heroRead ? 'is-read' : ''}">${heroRead ? '✓ 已读' : '标已读'}</button>
        </div>
      </div>
    </div>
  </article>`;

  let focusHtml = '';
  if (top.length > 1) {
    const focusItems = top.slice(1).map((it, idx) => {
      const why = compact ? truncateChars(briefingWhyText(it, it._event, it._entry), 66) : briefingWhyText(it, it._event, it._entry);
      const isRead = readSet.has(it.event_id);
      const saved = Boolean(state.localReading.saved?.[it.event_id]);
      return `<article class="brief-focus-item">
        <div class="brief-focus-num">${String(idx + 2).padStart(2, '0')}</div>
        <div>
          <h3 class="brief-focus-title"><button type="button" data-page-ev="${esc(it.event_id)}">${esc(it.title)}</button></h3>
          <div class="brief-why"><b>为什么重要：</b>${esc(why)}</div>
          <div class="brief-meta-left" style="margin-top:6px;">${renderBriefingSourcePills(it._event, it.event_id)}<span class="date-meta">${minutesFor(it)} 分钟 · ${esc(sourcesText(it))}</span></div>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;align-items:flex-end;">
          <button type="button" class="brief-mark-btn${isRead ? ' is-read' : ''}" data-brief-mark="${esc(it.event_id)}">${isRead ? '✓ 已读' : '标已读'}</button>
          <button type="button" class="btn-plain" data-brief-save="${esc(it.event_id)}" style="font-size:11.5px;">${saved ? '★ 已收藏' : '收藏'}</button>
        </div>
      </article>`;
    }).join('');
    focusHtml = `<div class="brief-section-head"><h3>焦点必读（02–${String(top.length).padStart(2, '0')}）</h3><span>编辑置顶 · 每条附「为什么重要」</span></div>${focusItems}`;
  }

  let groupsHtml = '';
  if (remaining.length) {
    const groups = new Map();
    for (const it of remaining) {
      const cat = it.category || '综合';
      if (!groups.has(cat)) groups.set(cat, []);
      groups.get(cat).push(it);
    }
    const groupHtml = Array.from(groups.entries()).map(([cat, items]) => `<section class="brief-group">
      <h4>${esc(cat)}（${items.length} 条）</h4>
      ${items.map((it) => `<div class="brief-group-item">
        <div>
          <button type="button" data-page-ev="${esc(it.event_id)}">${esc(it.title)}</button>
          ${!compact ? `<div class="date-meta" style="margin-top:2px;">${esc(truncateChars(briefingWhyText(it, it._event, it._entry), 72))}</div>` : ''}
        </div>
        <span>${esc(it.publisher_count || it.report_count || 1)} 源</span>
      </div>`).join('')}
    </section>`).join('');
    groupsHtml = `<div class="brief-section-head"><h3>其余重要事件（按主题分组 · 05–${String(shown.length).padStart(2, '0')} / 上限 ${sel.cap} 条）</h3><span>仅收过关重要事件 · 常规更新不入简报</span></div><div class="brief-group-grid">${groupHtml}</div>`;
  }

  const strippedNote = `<div class="brief-stripped-note">
    <span>本期共收录 ${shown.length} 条重要事件（硬上限 ${sel.cap} 条）；另有 ${sel.routineCount} 条常规/低重要度动态未纳入简报${sel.overflowCount ? `，以及 ${sel.overflowCount} 条超上限重要事件` : ''}，防止信息过载。</span>
    <button type="button" data-brief-full-feed>查看全量情报流 →</button>
  </div>`;

  const fb = issueRec.feedback;
  const feedbackHtml = `<div class="brief-feedback">
    <div class="brief-feedback-left"><strong>这期简报值得读吗？</strong><span>你的反馈仅用于优化选稿阈值（仅存本机）</span></div>
    <div class="brief-feedback-acts">
      <button type="button" data-brief-feedback="useful" class="${fb === 'useful' ? 'on' : ''}" aria-pressed="${fb === 'useful'}">有用</button>
      <button type="button" data-brief-feedback="ok" class="${fb === 'ok' ? 'on' : ''}" aria-pressed="${fb === 'ok'}">一般</button>
      <button type="button" data-brief-feedback="shallow" class="${fb === 'shallow' ? 'on' : ''}" aria-pressed="${fb === 'shallow'}">太浅</button>
    </div>
  </div>`;

  listEl.innerHTML = `${heroHtml}${focusHtml}${groupsHtml}${strippedNote}${feedbackHtml}`;
  bindBriefingEvents(listEl, shownIds);
}

function bindBriefingEvents(listEl, shownIds) {
  listEl.querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
  listEl.querySelectorAll('[data-brief-pill]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.briefPill)));
  listEl.querySelectorAll('[data-brief-mark]').forEach((b) => b.addEventListener('click', () => {
    // Per-issue progress ONLY (separate localStorage key); NEVER touches /api/companion/read
    // and NEVER mutates {READING_KEY} event read cursor state.
    const id = b.dataset.briefMark;
    const cur = briefingIssueRecord();
    const nextRead = new Set(cur.read.filter((x) => shownIds.has(x)));
    if (nextRead.has(id)) nextRead.delete(id);
    else nextRead.add(id);
    updateBriefingIssue({ read: Array.from(nextRead) });
    renderBriefing();
    toast(nextRead.has(id) ? '本期简报进度已更新（不改动事件阅读游标）' : '已取消本期已读（不改动事件阅读游标）');
  }));
  listEl.querySelectorAll('[data-brief-save]').forEach((b) => b.addEventListener('click', () => {
    const id = b.dataset.briefSave;
    const event = (state.events || []).find((e) => e.id === id);
    const next = structuredClone(state.localReading);
    if (next.saved[id]) delete next.saved[id];
    else next.saved[id] = { title: event?.title || id, at: Date.now() };
    saveLocalReading(next);
    updateAuthChrome();
    renderBriefing();
    toast(next.saved[id] ? '已收藏（本机/同步收藏）' : '已取消收藏');
  }));
  listEl.querySelectorAll('[data-brief-feedback]').forEach((b) => b.addEventListener('click', () => {
    updateBriefingIssue({ feedback: b.dataset.briefFeedback });
    renderBriefing();
    toast('已记录本期简报反馈（仅存本机）');
  }));
  listEl.querySelectorAll('[data-brief-full-feed]').forEach((b) => b.addEventListener('click', () => switchView('feed')));
}

// ---------------------------------------------------------------------------
// Panorama / Topics / Timeline / Insights
// ---------------------------------------------------------------------------
function renderPanorama() {
  const byCat = {};
  state.events.forEach((e) => {
    const k = e.category || '综合';
    byCat[k] = byCat[k] || [];
    byCat[k].push(e);
  });
  $('pano-meta').textContent = `${Object.keys(byCat).length} 个主题类别 · ${state.events.length} 件事件`;
  $('panorama-content').innerHTML = `<div class="dir-grid">${Object.entries(byCat).map(([cat, list]) => `<article class="dir-item">
    <div class="dir-head"><span class="dir-name">${esc(cat)}</span><span class="dir-cat">${list.length} 事件</span></div>
    <p class="dir-desc">${list.slice(0, 3).map((e) => esc(e.title)).join(' · ')}</p>
    <div class="dir-foot"><span>专题 RSS · 时间线 · 洞察</span><button type="button" class="btn-plain" style="color:var(--cobalt);" data-cat-filter="${esc(cat)}">筛选查看 →</button></div>
  </article>`).join('')}</div>`;
  $('panorama-content').querySelectorAll('[data-cat-filter]').forEach((b) => b.addEventListener('click', () => {
    state.feedQuery = b.dataset.catFilter;
    if ($('feed-search-input')) $('feed-search-input').value = state.feedQuery;
    switchView('feed');
    renderFeed();
  }));
}

// ---------------------------------------------------------------------------
// v9: 30px Official Status Ribbon (Models + Opportunities views)
// ---------------------------------------------------------------------------
function renderStatusRibbon(hostId) {
  const host = $(hostId);
  if (!host) return;
  const total = DEMO_SERVICES.length;
  const okCount = DEMO_SERVICES.filter((s) => s.status === '正常').length;
  const allOk = okCount === total;
  const verified = DEMO_SERVICES[0]?.verified || '14:00';
  const expanded = Boolean(state.statusRibbonOpen);
  host.innerHTML = `<div class="status-ribbon">
    <button type="button" class="status-ribbon-bar" data-toggle-ribbon aria-expanded="${expanded}">
      <span class="status-ribbon-main"><i class="status-ribbon-dot" aria-hidden="true"></i><b>官方 API 状态</b> · ${allOk ? `全部正常 ${okCount}/${total}` : `${okCount}/${total} 正常`} · 核验于 ${esc(verified)} <span class="status-ribbon-sub">（含 OpenAI / Anthropic / DeepSeek / Google / Mistral / xAI / Cohere / Groq）</span></span>
      <span class="status-ribbon-action">${expanded ? '收起 8 家明细 ⌃' : '展开 8 家明细 ⌄'}</span>
    </button>
    <div class="status-ribbon-body" ${expanded ? '' : 'hidden'}>
      <div class="status-ribbon-grid">${DEMO_SERVICES.map((s) => `<div class="status-ribbon-row">
        <span><b>${esc(s.name)}</b></span>
        <span class="st-ok">${esc(s.status)}</span>
        <span class="ribbon-comps">${esc((s.comps || []).map(([n]) => n).join(' / '))}</span>
        <a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer">官方页 ↗</a>
      </div>`).join('')}</div>
      <div class="status-ribbon-meta">核验于 ${esc(verified)}（预置样例快照，非实时拨测） · ${esc(DEMO_SERVICES[1]?.note || '近期无未恢复事故')} · 共 ${total} 家官方 API 状态</div>
    </div>
  </div>`;
  host.querySelector('[data-toggle-ribbon]')?.addEventListener('click', () => {
    state.statusRibbonOpen = !state.statusRibbonOpen;
    renderStatusRibbon('models-status-ribbon');
    renderStatusRibbon('apps-status-ribbon');
  });
}

// ---------------------------------------------------------------------------
// G4 / A4: Models Table + 720px Interactive Model Detail Drawer
// ---------------------------------------------------------------------------
function modelById(id) {
  return DEMO_MODELS.find((m) => m.id === id) || null;
}

function renderModels() {
  const isAuth = Boolean(state.user);
  renderStatusRibbon('models-status-ribbon');
  const folCount = DEMO_MODELS.filter((m) => m.followed).length;
  const fBtn = $('btn-models-follow-filter');
  if (fBtn) {
    fBtn.textContent = `仅看已关注 (${folCount}) · ${state.modelsFollowOnly ? '已开启' : '未开启'}`;
  }
  const rows = DEMO_MODELS.filter((m) => {
    if (state.modelsTab === 'eval' && m.score === '—') return false;
    if (state.modelsTab === 'recent' && m.tab !== 'recent') return false;
    if (isAuth && state.modelsFollowOnly && !m.followed) return false;
    return true;
  });
  const wrap = $('models-table-wrap');
  if (!wrap) return;
  wrap.innerHTML = `<table class="mono-table">
    <thead><tr>
      <th>模型与厂商</th><th>上下文与模态</th><th class="num">综合分</th>
      <th>厂商参考价（示意 / 百万）</th><th>近期变动</th>${isAuth ? '<th>关注</th>' : ''}<th>详情</th>
    </tr></thead>
    <tbody>${rows.map((m) => `<tr class="model-row${state.modelDrawerId === m.id ? ' selected' : ''}" data-open-model="${esc(m.id)}" tabindex="0">
      <td class="m-name">${esc(m.name)}<span>${esc(m.org)}</span></td>
      <td>${esc(m.ctx)}</td>
      <td class="num">${esc(m.score)}</td>
      <td>${esc(m.price)}</td>
      <td class="${m.alert && isAuth ? 'alert' : ''}">${m.alert && isAuth ? '<i class="ox-dot" aria-hidden="true"></i> ' : ''}${esc(m.change)}</td>
      ${isAuth ? `<td><button type="button" class="fol-btn${m.followed ? ' on' : ''}" data-fol-model="${esc(m.id)}">${m.followed ? '已关注' : '关注'}</button></td>` : ''}
      <td><span class="date-meta">打开抽屉 →</span></td>
    </tr>`).join('')}</tbody>
  </table>`;
  wrap.querySelectorAll('[data-fol-model]').forEach((b) => b.addEventListener('click', (e) => {
    e.stopPropagation();
    const target = DEMO_MODELS.find((x) => x.id === b.dataset.folModel);
    if (target) { target.followed = !target.followed; renderModels(); }
  }));
  wrap.querySelectorAll('[data-open-model]').forEach((row) => {
    row.addEventListener('click', (e) => {
      if (e.target.closest('[data-fol-model]')) return;
      openModelDrawer(row.dataset.openModel);
    });
    row.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        openModelDrawer(row.dataset.openModel);
      }
    });
  });
}

function ensureCompareIncludes(id) {
  if (!(state.modelCompareIds instanceof Set)) state.modelCompareIds = new Set();
  const set = state.modelCompareIds;
  if (!set.size) {
    const preferred = id === 'claude-4' ? 'deepseek-v4' : 'claude-4';
    const second = DEMO_MODELS.some((m) => m.id === preferred) ? preferred : (DEMO_MODELS.find((m) => m.id !== id)?.id || '');
    set.add(id);
    if (second) set.add(second);
  } else if (!set.has(id)) {
    while (set.size >= 3) set.delete(set.values().next().value);
    set.add(id);
  }
  while (set.size > 3) {
    const first = set.values().next().value;
    if (first === id) {
      const other = Array.from(set).find((x) => x !== id);
      if (other) set.delete(other);
    } else {
      set.delete(first);
    }
  }
}

function openModelDrawer(id) {
  const model = modelById(id);
  if (!model) return;
  state.modelDrawerId = id;
  state.modelDrawerTab = 'eval';
  state.modelEvalDim = 'all';
  state.modelReviewSentiment = 'all';
  state.modelReviewTag = 'all';
  state.modelCompareOpen = false;
  ensureCompareIncludes(id);
  const backdrop = $('model-drawer-backdrop');
  const drawer = $('model-drawer');
  if (backdrop) backdrop.hidden = false;
  if (drawer) drawer.hidden = false;
  renderModelDrawer();
  if (state.activeView === 'models') renderModels();
}

function closeModelDrawer() {
  const backdrop = $('model-drawer-backdrop');
  const drawer = $('model-drawer');
  if (backdrop) backdrop.hidden = true;
  if (drawer) drawer.hidden = true;
  const had = state.modelDrawerId;
  state.modelDrawerId = null;
  if (had && state.activeView === 'models') renderModels();
}

function renderCompareViewHtml(compareModels) {
  if (!state.modelCompareOpen || compareModels.length < 2) return '';
  const rows = [
    ['厂商', (m) => esc(m.org)],
    ['上下文与模态', (m) => esc(m.ctx)],
    ['综合分', (m) => esc(m.score)],
    ['参考价 / M', (m) => esc(m.price)],
    ['输入 / 输出标价（原币种）', (m) => (m.inputPrice == null ? '— 未公布' : `${esc(m.currency)}${Number(m.inputPrice).toFixed(2)} / ${esc(m.currency)}${Number(m.outputPrice).toFixed(2)}`)],
    ['开源权重', (m) => (m.open ? '开源权重' : '闭源 API')],
    ['发布', (m) => esc(m.releaseDate || '— 未公布')],
  ];
  return `<div class="compare-view" aria-label="模型并排对比"><table>
    <thead><tr><th>维度</th>${compareModels.map((m) => `<th>${esc(m.name)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(([label, fn]) => `<tr><th>${label}</th>${compareModels.map((m) => `<td>${fn(m)}</td>`).join('')}</tr>`).join('')}</tbody>
  </table></div>`;
}

function renderCostTableHtml(model) {
  const rows = compareProviderCosts(model.providers || [], state.costCalc);
  const priceCell = (r, key) => (r[key] == null || !Number.isFinite(Number(r[key]))
    ? '价格待核'
    : esc(`${r.currency}${Number(r[key]).toFixed(2)}`));
  return `<div class="calc-table-wrap"><table class="calc-table">
    <thead><tr><th>服务商 / 部署</th><th>输入 / 1M</th><th>输出 / 1M</th><th>预计月成本（30天）</th></tr></thead>
    <tbody>${rows.map((r) => `<tr>
      <td>${esc(r.name)}${r.note ? ` <span class="date-meta">（${esc(r.note)}）</span>` : ''}</td>
      <td>${priceCell(r, 'inputPrice')}</td>
      <td>${priceCell(r, 'outputPrice')}</td>
      <td class="${r.ok ? 'calc-month' : 'calc-pending'}">${r.ok ? esc(r.monthlyLabel) : '价格待核 <span class="date-meta">不参与排序</span>'}</td>
    </tr>`).join('')}</tbody>
  </table></div>`;
}

function renderModelDrawer() {
  const model = modelById(state.modelDrawerId);
  const body = $('model-drawer-body');
  if (!model || !body) return;
  const compareModels = Array.from(state.modelCompareIds || []).map(modelById).filter(Boolean);
  const availableToAdd = DEMO_MODELS.filter((m) => !(state.modelCompareIds || new Set()).has(m.id));
  const addLabel = compareModels.length === 2 ? '+ 添加第 3 个' : (compareModels.length === 1 ? '+ 添加第 2 个' : '已达 3 个上限');
  const compareBar = `<div class="compare-bar">
    <div class="compare-bar-main">
      <b>并排对比 (${compareModels.length}/3):</b>
      ${compareModels.map((m) => `<span class="compare-chip">${esc(m.name)}<button type="button" data-compare-remove="${esc(m.id)}" aria-label="移除 ${esc(m.name)}">×</button></span>`).join('')}
      ${availableToAdd.length && compareModels.length < 3 ? `<select class="compare-select" id="model-compare-add" aria-label="添加对比模型"><option value="">${addLabel}</option>${availableToAdd.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join('')}</select>` : '<span class="date-meta">已达 3 个上限</span>'}
    </div>
    <button type="button" class="compare-bar-link" id="btn-compare-view">${state.modelCompareOpen ? '收起对比视图 ↑' : '打开对比视图 ↗'}</button>
  </div>`;
  const compareView = renderCompareViewHtml(compareModels);
  const tabs = `<div class="model-tabs" role="tablist" aria-label="模型详情标签">
    <button type="button" role="tab" class="model-tab${state.modelDrawerTab === 'overview' ? ' active' : ''}" data-model-tab="overview" aria-pressed="${state.modelDrawerTab === 'overview'}">概览</button>
    <button type="button" role="tab" class="model-tab${state.modelDrawerTab === 'eval' ? ' active' : ''}" data-model-tab="eval" aria-pressed="${state.modelDrawerTab === 'eval'}">评测与实测</button>
    <button type="button" role="tab" class="model-tab${state.modelDrawerTab === 'pricing' ? ' active' : ''}" data-model-tab="pricing" aria-pressed="${state.modelDrawerTab === 'pricing'}">价格与接入</button>
  </div>`;

  let panelHtml = '';
  if (state.modelDrawerTab === 'overview') {
    panelHtml = `<div class="model-panel">
      <div class="model-overview-grid">
        <div class="model-fact"><span>厂商 / 机构</span><strong>${esc(model.org)}</strong></div>
        <div class="model-fact"><span>上下文与模态</span><strong>${esc(model.ctx)}</strong></div>
        <div class="model-fact"><span>参考价（原币种）</span><strong>${esc(model.price)}</strong></div>
        <div class="model-fact"><span>发布 / 官方状态</span><strong>${esc(model.releaseDate)} · 正常</strong></div>
        <div class="model-fact"><span>开源权重</span><strong>${model.open ? '开源权重' : '闭源 API'}</strong></div>
        <div class="model-fact"><span>独立页</span><strong>${esc(model.independentUrl)}</strong></div>
      </div>
      <p class="model-desc">${esc(model.description)} 综合分 ${esc(model.score)}，近期变动：${esc(model.change)}。社区实测样本 n=${esc(model.community?.n || 0)}（社区观点，未经核实）。</p>
      <div class="copy-row"><button type="button" data-goto-model-tab="eval">查看评测与实测 →</button><button type="button" data-goto-model-tab="pricing">查看价格与接入 →</button></div>
    </div>`;
  } else if (state.modelDrawerTab === 'eval') {
    const dims = ['all', ...Array.from(new Set((model.benchmarks || []).map((b) => b.category)))];
    const activeDim = dims.includes(state.modelEvalDim) ? state.modelEvalDim : 'all';
    const benchRows = (model.benchmarks || []).filter((b) => activeDim === 'all' || b.category === activeDim);
    const benchHtml = benchRows.map((b) => {
      const badge = benchmarkBadge(b);
      return `<tr>
        <td>${esc(b.name)}</td>
        <td class="bench-score">${esc(b.score)}</td>
        <td><span class="pct-badge${badge.showPercentile ? '' : ' muted'}">${esc(badge.text)}</span></td>
        <td>${esc(b.source)} · ${esc(b.date)}</td>
      </tr>`;
    }).join('') || '<tr><td colspan="4" class="date-meta">当前维度暂无评测记录。</td></tr>';
    const community = model.community || { n: 0, positive: 0, mixed: 0, negative: 0, tags: [], reviews: [] };
    const sentiments = [
      { id: 'all', label: '全部', count: community.n },
      { id: '正面', label: '正面', count: community.positive },
      { id: '混合', label: '混合', count: community.mixed },
      { id: '负面', label: '负面', count: community.negative },
    ];
    const tags = ['all', ...(community.tags || [])];
    const activeSent = state.modelReviewSentiment || 'all';
    const activeTag = tags.includes(state.modelReviewTag) ? state.modelReviewTag : 'all';
    const reviews = (community.reviews || []).filter((r) => {
      if (activeSent !== 'all' && r.sentiment !== activeSent) return false;
      if (activeTag !== 'all' && r.tag !== activeTag && !String(r.tagText || '').includes(activeTag)) return false;
      return true;
    });
    const reviewsHtml = reviews.map((r) => `<article class="review-card">
      <div class="review-card-head">
        <span><b>${esc(r.author)}</b> · ${esc(r.tagText || r.tag || '综合')} <span class="review-sentiment ${r.sentiment === '正面' ? 'positive' : (r.sentiment === '负面' ? 'negative' : 'mixed')}">${esc(r.sentiment)}</span></span>
        <span>${esc(r.date)}</span>
      </div>
      <p>“${esc(r.text)}” <a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">— 查看原帖 ↗</a></p>
    </article>`).join('') || '<p class="date-meta">当前筛选下暂无社区实测记录。</p>';
    panelHtml = `<div class="model-panel">
      <section class="model-section">
        <div class="model-section-head"><h3>评测成绩明细（同基准 cohort 百分位）</h3><span>n &lt; 5 不显示百分位</span></div>
        <div class="dim-filter-row" role="group" aria-label="评测维度筛选">
          ${dims.map((d) => `<button type="button" class="dim-chip${activeDim === d ? ' on' : ''}" data-eval-dim="${esc(d)}" aria-pressed="${activeDim === d}">${d === 'all' ? '全部维度' : esc(d)}</button>`).join('')}
        </div>
        <div style="overflow-x:auto;"><table class="bench-table">
          <thead><tr><th>基准与版本</th><th>原始分</th><th>同基准百分位</th><th>来源 / 日期</th></tr></thead>
          <tbody>${benchHtml}</tbody>
        </table></div>
      </section>
      <section class="model-section">
        <div class="model-section-head"><h3>社区实测反馈</h3><span>社区观点，未经核实 · 样本 n=${esc(community.n)}</span></div>
        <div class="review-filter-row">
          ${sentiments.map((s) => `<button type="button" class="dim-chip${activeSent === s.id ? ' on' : ''}" data-review-sentiment="${esc(s.id)}" aria-pressed="${activeSent === s.id}">${esc(s.label)} ${esc(s.count)}</button>`).join('')}
        </div>
        <div class="review-filter-row">
          <span class="rf-label">标签</span>
          ${tags.map((t) => `<button type="button" class="dim-chip${activeTag === t ? ' on' : ''}" data-review-tag="${esc(t)}" aria-pressed="${activeTag === t}">${t === 'all' ? '全部' : esc(t)}</button>`).join('')}
          <span class="date-meta">显示 ${reviews.length} 条</span>
        </div>
        ${reviewsHtml}
      </section>
    </div>`;
  } else {
    const envTpl = buildEnvTemplate({ baseUrl: model.baseUrl, modelId: model.modelId });
    panelHtml = `<div class="model-panel">
      <section class="model-section">
        <div class="calc-box">
          <div class="model-section-head"><h3>实时 Token / 月成本计算器（示意 · 原币种不换算）</h3><span>纯前端计算 · 0 LLM</span></div>
          <div class="calc-grid">
            <div class="calc-field"><label for="calc-input-tokens">输入 tokens / 次</label><input id="calc-input-tokens" type="number" min="0" step="100" value="${esc(state.costCalc.inputTokens)}" data-calc-field="inputTokens"></div>
            <div class="calc-field"><label for="calc-output-tokens">输出 tokens / 次</label><input id="calc-output-tokens" type="number" min="0" step="100" value="${esc(state.costCalc.outputTokens)}" data-calc-field="outputTokens"></div>
            <div class="calc-field"><label for="calc-daily-calls">日调用次数</label><input id="calc-daily-calls" type="number" min="0" step="1" value="${esc(state.costCalc.dailyCalls)}" data-calc-field="dailyCalls"></div>
          </div>
          <div id="model-cost-table">${renderCostTableHtml(model)}</div>
          <p class="calc-note">按官方标价估算，不含缓存命中、阶梯折扣与税费；原币种（${esc(model.currency || '¥')}）直接计算，不做任何汇率换算。</p>
        </div>
      </section>
      <section class="model-section">
        <div class="model-section-head"><h3>一键复制接入配置（BYOK · 绝不接收/回传密钥）</h3><span>仅含占位符</span></div>
        <pre class="byok-code" id="model-byok-env">${esc(envTpl)}</pre>
        <div class="copy-row">
          <button type="button" data-copy-byok="base">复制 Base URL</button>
          <button type="button" data-copy-byok="model">复制模型 ID</button>
          <button type="button" data-copy-byok="env">复制 .env 模板</button>
        </div>
        <p class="calc-note">占位符 &lt;YOUR_API_KEY&gt; 需由你在本地 .env 中替换为自有密钥；本站不接收、不传输、不保存任何真实密钥。</p>
      </section>
    </div>`;
  }

  body.innerHTML = `<div class="model-head">
      <div>
        <div class="model-status-line"><i class="status-ribbon-dot" aria-hidden="true"></i> 官方接口正常 · 发布 ${esc(model.releaseDate)} · 独立页 ${esc(model.independentUrl)}</div>
        <h2>${esc(model.name)}</h2>
        <p class="model-sub">${esc(model.description)}</p>
      </div>
      <div class="model-head-right">
        <div class="model-score-box"><span>综合分</span><strong>${esc(model.score)}</strong></div>
        <button type="button" class="btn btn-sm" data-model-follow="${esc(model.id)}">${model.followed ? '已关注' : '关注变化'}</button>
        <button type="button" class="model-btn-close" id="btn-model-close-inline">× 关闭</button>
      </div>
    </div>
    ${compareBar}
    ${compareView}
    ${tabs}
    ${panelHtml}`;
  bindModelDrawerEvents(model);
}

function copyPlainText(text) {
  const value = String(text || '');
  if (navigator.clipboard?.writeText) {
    return navigator.clipboard.writeText(value).then(() => true).catch(() => false);
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = value;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    ta.remove();
    return Promise.resolve(ok);
  } catch { return Promise.resolve(false); }
}

function bindModelDrawerEvents(model) {
  const body = $('model-drawer-body');
  if (!body || !model) return;
  $('btn-model-close-inline')?.addEventListener('click', closeModelDrawer);
  body.querySelectorAll('[data-model-tab]').forEach((btn) => btn.addEventListener('click', () => {
    state.modelDrawerTab = btn.dataset.modelTab;
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-goto-model-tab]').forEach((btn) => btn.addEventListener('click', () => {
    state.modelDrawerTab = btn.dataset.gotoModelTab;
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-model-follow]').forEach((btn) => btn.addEventListener('click', () => {
    model.followed = !model.followed;
    renderModels();
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-compare-remove]').forEach((btn) => btn.addEventListener('click', () => {
    if (state.modelCompareIds.size <= 1) { toast('至少保留 1 个对比模型'); return; }
    state.modelCompareIds.delete(btn.dataset.compareRemove);
    renderModelDrawer();
  }));
  $('model-compare-add')?.addEventListener('change', (e) => {
    const id = e.target.value;
    if (!id) return;
    if (state.modelCompareIds.size >= 3) { toast('最多同时对比 3 个模型', true); return; }
    state.modelCompareIds.add(id);
    renderModelDrawer();
  });
  $('btn-compare-view')?.addEventListener('click', () => {
    state.modelCompareOpen = !state.modelCompareOpen;
    renderModelDrawer();
  });
  body.querySelectorAll('[data-eval-dim]').forEach((btn) => btn.addEventListener('click', () => {
    state.modelEvalDim = btn.dataset.evalDim;
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-review-sentiment]').forEach((btn) => btn.addEventListener('click', () => {
    state.modelReviewSentiment = btn.dataset.reviewSentiment;
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-review-tag]').forEach((btn) => btn.addEventListener('click', () => {
    state.modelReviewTag = btn.dataset.reviewTag;
    renderModelDrawer();
  }));
  body.querySelectorAll('[data-calc-field]').forEach((inp) => inp.addEventListener('input', () => {
    const next = { ...state.costCalc };
    body.querySelectorAll('[data-calc-field]').forEach((el) => {
      const raw = Number(el.value);
      next[el.dataset.calcField] = Number.isFinite(raw) && raw >= 0 ? raw : 0;
    });
    state.costCalc = next;
    const table = $('model-cost-table');
    if (table) table.innerHTML = renderCostTableHtml(model);
  }));
  body.querySelectorAll('[data-copy-byok]').forEach((btn) => btn.addEventListener('click', async () => {
    const kind = btn.dataset.copyByok;
    let text = '';
    if (kind === 'base') text = model.baseUrl;
    else if (kind === 'model') text = model.modelId;
    else text = buildEnvTemplate({ baseUrl: model.baseUrl, modelId: model.modelId });
    const ok = await copyPlainText(text);
    toast(ok ? (kind === 'env' ? '已复制 .env 模板（仅含占位符）' : '已复制配置片段') : '复制失败，请手动选择文本');
  }));
}

// ---------------------------------------------------------------------------
// v9: AI Opportunities & CFP Hub (replaces the heavy /apps 8-card status page)
// ---------------------------------------------------------------------------
function downloadTextFile(filename, content, mime = 'text/calendar;charset=utf-8') {
  const blob = new Blob([content], { type: mime });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function downloadOpportunitiesIcs(events, filename) {
  if (!events || !events.length) { toast('当前筛选下暂无可导出的机会', true); return; }
  const enriched = events.map((o) => ({ ...o, catLabel: o.catLabel || OPP_CAT_LABELS[o.cat] || '机会' }));
  downloadTextFile(filename, buildIcs(enriched), 'text/calendar;charset=utf-8');
  toast(`已导出 ${events.length} 条到 ${filename}（RFC 5545 .ics）`);
}

function currentFilteredOpportunities(nowMs = Date.now()) {
  return filterOpportunities(DEMO_OPPORTUNITIES, {
    cat: state.oppsCategory,
    mode: state.oppsMode,
    deadline: state.oppsDeadline,
  }, nowMs);
}

function oppCardHtml(o, nowMs) {
  const cd = countdownInfo(o, nowMs);
  const catLabel = o.catLabel || OPP_CAT_LABELS[o.cat] || '机会';
  const saved = state.oppsSaved.has(o.id);
  const deadlineText = o.rolling || !o.deadline ? (o.deadlineLabel || '长期开放') : `截止 ${o.deadlineLabel}`;
  return `<article class="opp-card is-${cd.state}" data-opp-id="${esc(o.id)}">
    <div class="opp-top">
      <div class="opp-tags">
        <span class="opp-cat-badge${o.cat === 'cfp' ? ' cfp' : ''}">${esc(catLabel)}</span>
        <span class="opp-mode-tag">${esc(o.format || (o.mode === 'online' ? '线上' : '线下'))}</span>
      </div>
      <span class="opp-countdown ${cd.state === 'urgent' ? 'urgent' : (cd.state === 'closed' ? 'closed' : '')}">${cd.state === 'urgent' ? '● ' : ''}${esc(cd.text)}</span>
    </div>
    <h3 class="opp-title">${esc(o.title)}</h3>
    <p class="opp-org">主办方：${esc(o.organizer)}</p>
    <div class="opp-deadline-row">
      <span class="opp-deadline">${esc(deadlineText)}</span>
      <strong class="opp-reward">${esc(o.reward)}</strong>
    </div>
    <div class="opp-tags-row">${(o.tags || []).map((t) => `<span class="opp-tag">${esc(t)}</span>`).join('')}</div>
    <p class="opp-req">要求：${esc(o.requirement)}</p>
    <div class="opp-foot">
      <span class="opp-provenance">${esc(o.tierLabel || `Tier ${o.tier || 2} 公开来源 · 核验于 12-20`)}</span>
      <div class="opp-acts">
        <button type="button" class="${saved ? 'saved' : ''}" data-opp-save="${esc(o.id)}" aria-pressed="${saved}">${saved ? '★ 已收藏' : '收藏'}</button>
        <button type="button" data-opp-ics="${esc(o.id)}">.ics</button>
        <a class="opp-go" href="${esc(safeUrl(o.url))}" target="_blank" rel="noopener noreferrer">直达入口 ↗</a>
      </div>
    </div>
  </article>`;
}

function renderOppSubmitPanel() {
  const panel = $('opp-submit-panel');
  if (!panel) return;
  panel.hidden = !state.oppsSubmitOpen;
  if (!state.oppsSubmitOpen) { panel.innerHTML = ''; return; }
  panel.innerHTML = `<h3>提交机会（编辑 48h 核验）</h3>
    <p class="honest-note">演示环境：提交仅写入本机浏览器演示队列，不会联网发布；编辑 48h 人工核验官方链接与截止时间后才会考虑上线，未核验不发布。</p>
    <form id="opp-submit-form">
      <div class="opp-submit-grid">
        <label class="opp-submit-field">标题<input name="title" type="text" required maxlength="120" placeholder="例如：某 AI 黑客松（示意）"></label>
        <label class="opp-submit-field">主办方<input name="organizer" type="text" required maxlength="120" placeholder="主办机构名称"></label>
        <label class="opp-submit-field">类别<select name="cat">${OPP_CATEGORIES.filter((c) => c.id !== 'all').map((c) => `<option value="${esc(c.id)}">${esc(c.label)}</option>`).join('')}</select></label>
        <label class="opp-submit-field">截止日期（北京时间，可留空表示长期）<input name="deadline" type="date"></label>
        <label class="opp-submit-field full">官方入口 URL<input name="url" type="url" required maxlength="300" placeholder="https://"></label>
        <label class="opp-submit-field full">要求摘要<textarea name="requirement" rows="2" maxlength="300" placeholder="资格、形式、提交材料等"></textarea></label>
      </div>
      <div class="opp-submit-acts">
        <button type="submit" class="btn btn-cobalt btn-sm">加入本地核验队列</button>
        <button type="button" class="btn btn-sm" id="btn-opp-submit-cancel">取消</button>
        <span class="date-meta">诚实验证：本机演示队列不代表已上线</span>
      </div>
    </form>`;
  $('btn-opp-submit-cancel')?.addEventListener('click', () => {
    state.oppsSubmitOpen = false;
    renderOppSubmitPanel();
  });
  $('opp-submit-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const title = String(fd.get('title') || '').trim();
    const organizer = String(fd.get('organizer') || '').trim();
    const url = String(fd.get('url') || '').trim();
    if (!title || !organizer || !/^https?:\/\//i.test(url)) {
      toast('请填写标题、主办方与合法官方入口 URL', true);
      return;
    }
    const cat = String(fd.get('cat') || 'contest');
    const dateVal = String(fd.get('deadline') || '');
    const hasDeadline = /^\d{4}-\d{2}-\d{2}$/.test(dateVal);
    const entry = {
      id: `local-${Date.now().toString(36)}`,
      cat,
      catLabel: OPP_CAT_LABELS[cat] || '机会',
      title,
      organizer,
      mode: 'online',
      format: '待核验',
      deadline: hasDeadline ? `${dateVal}T23:59:00+08:00` : null,
      deadlineLabel: hasDeadline ? `${dateVal} 23:59（北京时间）` : '待核验',
      rolling: !hasDeadline,
      rollingLabel: '待核验',
      statusVerb: '待核验',
      reward: '待核验',
      tags: [],
      requirement: String(fd.get('requirement') || '').trim() || '待编辑核验补充',
      tier: 3,
      tierLabel: 'Tier 3 社区提交 · 待 48h 人工核验（未上线）',
      url,
      submittedAt: new Date().toISOString(),
      status: 'pending_verification',
    };
    saveOppSubmissions([entry, ...state.oppsSubmissions]);
    state.oppsSubmitOpen = false;
    renderApps();
    toast('已加入本地演示队列（待编辑 48h 人工核验，未上线）');
  });
}

function renderOppQueue() {
  const host = $('opp-submission-queue');
  if (!host) return;
  const list = state.oppsSubmissions || [];
  host.hidden = !list.length;
  if (!list.length) { host.innerHTML = ''; return; }
  host.innerHTML = `<h3>待核验提交（本机演示队列 · 未上线）</h3>
    <p>编辑 48h 人工核验后才会考虑上线；以下条目仅保存在当前浏览器，不代表已发布。</p>
    ${list.map((it) => `<div class="opp-submission-card">
      <span><b>${esc(it.title)}</b> · ${esc(it.organizer)} · ${esc(it.catLabel || '机会')} · ${esc(it.deadlineLabel || '长期')}</span>
      <span><span class="role-badge">待 48h 人工核验 · 未上线</span> <button type="button" class="btn-plain" data-opp-sub-remove="${esc(it.id)}">移除</button></span>
    </div>`).join('')}`;
  host.querySelectorAll('[data-opp-sub-remove]').forEach((btn) => btn.addEventListener('click', () => {
    saveOppSubmissions((state.oppsSubmissions || []).filter((x) => x.id !== btn.dataset.oppSubRemove));
    renderOppQueue();
    toast('已从本机演示队列移除');
  }));
}

function renderApps() {
  renderStatusRibbon('apps-status-ribbon');
  const tabsEl = $('opp-category-tabs');
  if (tabsEl) {
    const counts = opportunityCategoryCounts(DEMO_OPPORTUNITIES);
    tabsEl.innerHTML = OPP_CATEGORIES.map((c) => `<button type="button" class="sub-tab${state.oppsCategory === c.id ? ' active' : ''}" data-opp-cat="${esc(c.id)}" aria-pressed="${state.oppsCategory === c.id}">${esc(c.label)} ${esc(counts[c.id] ?? 0)}</button>`).join('');
    tabsEl.querySelectorAll('[data-opp-cat]').forEach((b) => b.addEventListener('click', () => {
      state.oppsCategory = b.dataset.oppCat;
      renderApps();
    }));
  }
  if ($('opp-mode-filter')) $('opp-mode-filter').value = state.oppsMode;
  if ($('opp-deadline-filter')) $('opp-deadline-filter').value = state.oppsDeadline;
  const nowMs = Date.now();
  const rows = currentFilteredOpportunities(nowMs);
  const listEl = $('opp-list');
  if (listEl) {
    listEl.innerHTML = rows.length
      ? rows.map((o) => oppCardHtml(o, nowMs)).join('')
      : `<p class="opp-empty">当前筛选下暂无机会。可放宽截止时间窗口或切换「全部」类别。</p>`;
    listEl.querySelectorAll('[data-opp-save]').forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.oppSave;
      const next = new Set(state.oppsSaved);
      if (next.has(id)) next.delete(id); else next.add(id);
      saveOppSaved(next);
      renderApps();
      toast(next.has(id) ? '已收藏机会（仅存本机）' : '已取消收藏机会');
    }));
    listEl.querySelectorAll('[data-opp-ics]').forEach((b) => b.addEventListener('click', () => {
      const o = DEMO_OPPORTUNITIES.find((x) => x.id === b.dataset.oppIcs);
      if (o) downloadOpportunitiesIcs([o], `auratracer-opportunity-${o.id}.ics`);
    }));
  }
  renderOppSubmitPanel();
  renderOppQueue();
}

// ---------------------------------------------------------------------------
// Standalone Q&A View
// ---------------------------------------------------------------------------
function renderQaView() {
  const ev = state.events.find((e) => e.id === state.selectedEventId);
  if (!state.user) state.qaMode = 'cached';
  else if (state.qaMode !== 'cached') state.qaMode = 'live';
  $('qa-view-event-label').textContent = ev ? `当前事件：${ev.title}` : '未选择事件';
  $('qa-mode-badge').textContent = state.qaMode === 'cached'
    ? '缓存问答模式 · 不实时调用模型'
    : '实时模型问答模式 · 逐句核验引证';
  const liveRadio = document.querySelector('input[name="qa-mode"][value="live"]');
  const cachedRadio = document.querySelector('input[name="qa-mode"][value="cached"]');
  if (liveRadio) {
    liveRadio.checked = state.qaMode === 'live';
    liveRadio.disabled = !state.user;
  }
  if (cachedRadio) cachedRadio.checked = state.qaMode === 'cached';
  const qaItems = state.cachedQa?.items || [];
  $('qa-cached-area').innerHTML = qaItems.length ? `<div class="qa-chips">${qaItems.map((it) => `<button type="button" class="qa-chip" data-pick-q="${esc(it.question)}">${esc(it.question)}</button>`).join('')}</div>` : '';
  $('qa-cached-area').querySelectorAll('[data-pick-q]').forEach((b) => b.addEventListener('click', () => {
    $('qa-input').value = b.dataset.pickQ;
    state.qaDraft = b.dataset.pickQ;
  }));
  $('qa-thread').innerHTML = state.qaThread.map((t) => {
    const badge = t.badge || (t.cached ? '预置缓存 · 未实时调用模型' : '模型问答');
    const links = (t.cites || []).map((c) => {
      if (c && typeof c === 'object') {
        const url = safeUrl(c.url);
        const label = c.label || c.source_name || '来源';
        return url !== '#' ? `<a class="cite-pill" href="${esc(url)}" target="_blank" rel="noopener noreferrer" title="${esc(url)}">${esc(label)} ↗</a>` : `<span class="cite-pill">${esc(label)}</span>`;
      }
      return `<span class="cite-pill">${esc(String(c))}</span>`;
    }).join(' ');
    return `<div class="qa-turn q">问：${esc(t.q)}</div><div class="qa-turn"><div style="font-size:12px;color:var(--muted);margin-bottom:4px;">${esc(badge)}</div>${esc(t.a)} ${links}</div>`;
  }).join('');
  updateAuthChrome();
}

async function submitLiveQa(question) {
  if (!question) return;
  state.qaDraft = question;
  const useCache = !state.user || state.qaMode === 'cached';
  if (useCache) {
    try {
      const evId = state.selectedEventId;
      const cachedRes = (state.cachedQa && state.cachedQa.event_id === evId)
        ? state.cachedQa
        : await api(`/api/companion/events/${encodeURIComponent(evId)}/cached-qa`);
      const items = cachedRes.items || [];
      if (!items.length) {
        toast('该事件当前无预置缓存问答（如处于复核状态已自动停用）', true);
        return;
      }
      const exact = items.find((it) => it && it.question && it.question.trim() === question.trim());
      const picked = exact || items[0];
      const links = (picked.citation_links || []).map((l) => ({ label: l.source_name || l.title || l.url, url: l.url }));
      const origin = picked.answer_origin === 'prewarmed_live_model_verified'
        ? '预热缓存 · 真模型预生成（本次 0 模型调用）'
        : '预置缓存 · 规则模板生成（本次 0 模型调用）';
      const note = exact ? '' : `\n（未完全匹配预置问题，以下为该事件最相近的预置缓存问答：${picked.question}）`;
      state.qaThread.push({ q: question, a: (picked.answer || '') + note, cites: links, cached: true, badge: origin });
      state.qaDraft = '';
      if ($('qa-input')) $('qa-input').value = '';
      if ($('qa-audit-trace')) {
        $('qa-audit-trace').textContent = JSON.stringify({
          request_mode: state.user ? 'user_selected_cache' : 'guest_preset_cache',
          cached: true, llm_invoked: false, response_origin: cachedRes.response_origin || 'preset_cache',
          matched_question: picked.question, answer_origin: picked.answer_origin || 'rule_template',
        }, null, 2);
      }
      renderQaView();
      toast(exact ? '已返回预置缓存问答（0 模型调用，已明确标注）' : '已返回相近预置缓存问答（非实时生成，已明确标注）');
    } catch (err) {
      toast(`获取缓存问答失败：${err.message}`, true);
    }
    return;
  }
  if (!state.user) {
    const box = $('qa-inline-login');
    box.hidden = false;
    box.innerHTML = `<p style="font-size:13px;margin-bottom:8px;">已保留你的追问草稿。登录演示账号后可手动发送（<strong>不会自动发起付费请求</strong>）。</p>
      <button type="button" class="btn btn-dark btn-sm" id="btn-inline-go-login">前往无密码登录 →</button>`;
    $('btn-inline-go-login')?.addEventListener('click', () => switchView('audit'));
    return;
  }
  if (state.eventDetail?.review_state) {
    toast('该条目正在复核或已退出收录，暂不支持问答', true);
    return;
  }
  try {
    const res = await api('/api/companion/qa', {
      method: 'POST',
      body: { question, event_id: state.selectedEventId, conversation_id: state.qaConversationId },
      requireUser: true,
    });
    const cites = (res.citations || []).map((c) => ({
      label: [c.source_name || domainOf(c.source_url) || c.domain, c.title].filter(Boolean).join(' · ').slice(0, 48) || '原文',
      url: c.source_url || c.url || '',
    })).filter((c) => c.url.startsWith('http')).slice(0, 5);
    const modeLabel = res.response_origin === 'live_model' ? '实时模型问答' : '非实时/脚本模型输出';
    const badge = res.abstained
      ? `${modeLabel} · 核验未通过已拒答（未写入记忆）`
      : `${modeLabel} · 已核验引证 · 本次真实调用模型`;
    state.qaThread.push({ q: question, a: res.answer || '', cites, cached: false, badge });
    state.qaDraft = '';
    $('qa-input').value = '';
    $('qa-audit-trace').textContent = JSON.stringify({
      response_origin: res.response_origin, is_cached: false, execution_mode: res.execution_mode,
      abstained: res.abstained, memory_persisted: res.memory_persisted,
      rail_trace: res.rail_trace, team_audit: res.team_audit,
    }, null, 2);
    renderQaView();
    if (res.abstained) toast('证据核验未通过，已 fail-closed 拒答（未写入记忆）');
  } catch (err) {
    $('qa-audit-trace').textContent = `HTTP ${err.status || ''} · ${err.message}`;
    toast(err.status === 503 ? '实时追问不可用（503）。请管理员配置 MAAS_API_KEY 以启用 antdigital/ling-3.2-air。' : `追问失败：${err.message}`, true);
  }
}

// ---------------------------------------------------------------------------
// G6 / A6: Audit / Reading / OPML / BYOK
// ---------------------------------------------------------------------------
function renderAuditView() {
  updateAuthChrome();
  // Guest saved list
  const savedIds = Object.keys(state.localReading.saved || {});
  $('guest-saved-count').textContent = `${savedIds.length} 条`;
  $('guest-saved-list').innerHTML = savedIds.length
    ? savedIds.map((id) => {
        const s = state.localReading.saved[id];
        return `<div class="saved-row"><button type="button" class="saved-title" data-page-ev="${esc(id)}">${esc(s.title)}</button><span class="date-meta">${esc(fmtShortDate(new Date(s.at || Date.now()).toISOString()))}</span></div>`;
      }).join('')
    : `<p style="padding:14px 0;color:var(--muted);font-size:13px;">本机暂无收藏（空态不显示虚构样本）。</p>`;
  $('guest-saved-list').querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));

  // Auth diff tab
  if (state.user) {
    const entries = (state.briefing?.entries || []).filter((e) => e.status === 'updated_since_read' || e.status === 'corrected_since_read');
    $('auth-diff-list').innerHTML = entries.length
      ? entries.map((e) => `<div class="saved-row"><button type="button" class="saved-title" data-page-ev="${esc(e.event_id)}">${esc(e.title)}</button><span class="date-meta">${esc(e.status === 'corrected_since_read' ? '读后更正' : '读后新增')}</span></div>`).join('')
      : `<p style="color:var(--muted);font-size:13px;">当前账号暂无待核读的读后差分。</p>`;
    $('auth-diff-list').querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
  }
}

async function runOpmlAudit(opmlXml, targetListId) {
  const el = $(targetListId);
  if (!el) return;
  el.innerHTML = `<li style="grid-template-columns:1fr;color:var(--muted);">正在执行真实 OPML 体检…</li>`;
  const res = await api('/api/companion/opml-audit', {
    method: 'POST',
    body: { opml_xml: opmlXml, window_days: 30, min_sample: 3 },
  });
  const metrics = res.metrics || [];
  el.innerHTML = metrics.slice(0, 8).map((m) => {
    const label = m.rating || m.tier_label || m.tier || '待评';
    const lagText = (m.median_lag_minutes !== null && m.median_lag_minutes !== undefined)
      ? ` · 中位延迟 ${esc(m.median_lag_minutes)} 分钟`
      : (m.median_lag_hours !== null && m.median_lag_hours !== undefined ? ` · 中位延迟 ${esc(m.median_lag_hours)} 小时` : ' · 样本不足不评分');
    return `<li><strong>${esc(label)}</strong><span>${esc(m.domain)} · 命中 ${esc(m.match_count || 0)} 条${lagText}</span></li>`;
  }).join('') || '<li><strong>空结果</strong><span>未识别到有效订阅源</span></li>';
  toast(`OPML 体检完成：共 ${res.feed_count || metrics.length} 个订阅源`);
}

async function loadAndRenderEval() {
  try {
    const data = await api('/api/companion/eval-summary');
    state.evalSummary = data;
    const m = data.splits?.test?.tuned?.metrics || {};
    $('auth-eval-summary').innerHTML = `<div class="eval-grid">
      <div class="eval-kpi"><strong>${esc(data.dataset?.case_count ?? '—')}</strong><span>真实事件评测用例</span></div>
      <div class="eval-kpi"><strong>${m.match_accuracy ? `${Math.round(m.match_accuracy.value * 100)}%` : '—'}</strong><span>匹配准确率</span></div>
      <div class="eval-kpi"><strong>${m.correction_miss_rate ? `${Math.round(m.correction_miss_rate.value * 100)}%` : '—'}</strong><span>更正漏报率</span></div>
      <div class="eval-kpi"><strong>${m.repeat_open_reduction ? `${Math.round(m.repeat_open_reduction.value * 100)}%` : '—'}</strong><span>重复点开压降</span></div>
    </div>`;
  } catch (err) {
    $('auth-eval-summary').innerHTML = `<p style="color:var(--muted);font-size:13px;">评测汇总暂不可用：${esc(err.message)}</p>`;
  }
}

// ---------------------------------------------------------------------------
// Judge Quick-Tour (5 steps preserved)
// ---------------------------------------------------------------------------
async function tourMarkITHome() {
  if (!state.user) await loginAs($('user-input')?.value || 'demo-xiaolin');
  const detail = await api(`/api/companion/events/${DEFAULT_EVENT_ID}`);
  const itHome = (detail.event_versions || []).find((v) => String(v.up_to_source_name || '').includes('IT之家'));
  if (!itHome) throw new Error('未找到 IT之家 版本快照');
  await api('/api/companion/read', {
    method: 'POST',
    body: { event_id: DEFAULT_EVENT_ID, up_to_report_id: itHome.up_to_report_id, seen_revision: itHome.revision_id, read_at: IT_HOME_READ_AT },
    requireUser: true,
  });
  await refreshActiveAccountData();
  setTourStatus('已模拟小林 11-06 读完 IT之家（游标已保存）。', 'ok');
  return detail;
}

function syncTabActive(containerId, attr, val) {
  document.querySelectorAll(`#${containerId} [${attr}]`).forEach((b) => {
    const on = b.getAttribute(attr) === val;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', String(on));
  });
}

function renderAllCurrent() {
  renderFeed();
  if (state.activeView === 'briefing') renderBriefing();
  if (state.activeView === 'models') renderModels();
  if (state.activeView === 'apps') renderApps();
  if (state.activeView === 'audit') renderAuditView();
  if (state.activeView === 'reader' && state.eventDetail) {
    rerenderDossierContainer($('reader-root'), state.eventDetail, false);
  }
}

function setTourOpen(open) {
  $('tour-bar').hidden = !open;
  $('btn-toggle-tour').setAttribute('aria-expanded', String(open));
  if (open) $('user-input').focus();
  else $('btn-toggle-tour').focus();
}

function bindEvents() {
  document.querySelectorAll('[data-nav]').forEach((el) => el.addEventListener('click', (e) => {
    e.preventDefault();
    switchView(el.dataset.nav);
    if (el.dataset.auditTab) {
      state.auditTab = el.dataset.auditTab;
      syncAuditTabs();
    }
  }));
  $('btn-auth-action')?.addEventListener('click', () => switchView('audit'));
  $('btn-mast-search')?.addEventListener('click', () => { switchView('feed'); $('feed-search-input')?.focus(); });
  $('btn-mobile-menu')?.addEventListener('click', () => {
    const nav = $('mast-nav');
    const open = nav.classList.toggle('open');
    $('btn-mobile-menu').setAttribute('aria-expanded', String(open));
  });
  $('btn-theme-toggle')?.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', cur);
    try { localStorage.setItem('tl-theme', cur); } catch { /* ignore */ }
    $('btn-theme-toggle').textContent = cur === 'dark' ? '浅色模式' : '深色模式';
  });
  $('btn-toggle-tour')?.addEventListener('click', () => setTourOpen($('tour-bar').hidden));
  $('btn-close-tour')?.addEventListener('click', () => setTourOpen(false));
  $('btn-footer-about')?.addEventListener('click', () => toast('智迹闻 AuraTracer v9「群青纪要」· 仅实时模型调用按量或 BYOK，其余全部免费'));
  $('btn-footer-mcp')?.addEventListener('click', () => toast('开放只读 JSON / MCP 接口：/api/companion/events、/health'));
  $('btn-footer-opml')?.addEventListener('click', () => { switchView('audit'); });
  $('btn-lang-note')?.addEventListener('click', () => toast('英文视图由主站 guanlan /en/ 提供'));

  // Feed
  $('feed-search-form')?.addEventListener('submit', (e) => { e.preventDefault(); state.feedQuery = $('feed-search-input').value; renderFeed(); });
  $('feed-search-input')?.addEventListener('input', () => { state.feedQuery = $('feed-search-input').value; renderFeed(); });
  document.querySelectorAll('[data-feed-filter]').forEach((b) => b.addEventListener('click', () => {
    state.feedFilter = b.dataset.feedFilter;
    syncTabActive('feed-filter-tabs', 'data-feed-filter', state.feedFilter);
    renderFeed();
  }));
  $('btn-feed-unread')?.addEventListener('click', () => {
    state.feedUnreadOnly = !state.feedUnreadOnly;
    $('btn-feed-unread').setAttribute('aria-pressed', String(state.feedUnreadOnly));
    renderFeed();
  });

  // Briefing (v9 segmented cadence + density toggles; all local, zero LLM)
  document.querySelectorAll('[data-briefing-cadence]').forEach((b) => b.addEventListener('click', () => {
    state.briefingCadence = b.dataset.briefingCadence;
    renderBriefing();
  }));
  document.querySelectorAll('[data-briefing-density]').forEach((b) => b.addEventListener('click', () => {
    state.briefingDensity = b.dataset.briefingDensity;
    renderBriefing();
  }));
  $('btn-briefing-unread-only')?.addEventListener('click', () => {
    state.briefingUnreadOnly = !state.briefingUnreadOnly;
    $('btn-briefing-unread-only').setAttribute('aria-pressed', String(state.briefingUnreadOnly));
    renderBriefing();
  });

  // Reader select
  $('event-select')?.addEventListener('change', (e) => openEventPage(e.target.value, { switchToView: false }));

  // Models (v9: rows open 720px interactive detail drawer)
  document.querySelectorAll('[data-models-tab]').forEach((b) => b.addEventListener('click', () => {
    state.modelsTab = b.dataset.modelsTab;
    syncTabActive('models-tabs', 'data-models-tab', state.modelsTab);
    renderModels();
  }));
  $('btn-models-follow-filter')?.addEventListener('click', () => { state.modelsFollowOnly = !state.modelsFollowOnly; renderModels(); });

  // Opportunities & CFP hub (v9 replaces the heavy /apps status page)
  $('btn-opp-submit-toggle')?.addEventListener('click', () => {
    state.oppsSubmitOpen = !state.oppsSubmitOpen;
    renderOppSubmitPanel();
    if (state.oppsSubmitOpen) $('opp-submit-panel')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });
  $('opp-mode-filter')?.addEventListener('change', (e) => {
    state.oppsMode = e.target.value;
    renderApps();
  });
  $('opp-deadline-filter')?.addEventListener('change', (e) => {
    state.oppsDeadline = e.target.value;
    renderApps();
  });
  $('btn-opp-batch-ics')?.addEventListener('click', () => {
    const rows = currentFilteredOpportunities();
    downloadOpportunitiesIcs(rows, `auratracer-opportunities-${new Date().toISOString().slice(0, 10)}.ics`);
  });

  // QA view
  $('qa-input')?.addEventListener('input', () => { state.qaDraft = $('qa-input').value; });
  $('qa-form')?.addEventListener('submit', (e) => { e.preventDefault(); submitLiveQa(($('qa-input').value || '').trim()); });
  document.querySelectorAll('input[name="qa-mode"]').forEach((r) => r.addEventListener('change', () => {
    if (r.value === 'live' && !state.user) {
      toast('实时模型问答需先无密码登录；当前继续使用预置缓存问答');
      r.checked = false;
      state.qaMode = 'cached';
      renderQaView();
      return;
    }
    state.qaMode = r.value === 'cached' ? 'cached' : 'live';
    renderQaView();
  }));

  // Guest / Auth reading & channels
  $('guest-login-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    await loginAs($('login-account-input').value, { mergeLocal: Boolean($('merge-local-checkbox')?.checked) });
    if ($('merge-local-checkbox')) $('merge-local-checkbox').checked = false;
    renderAuditView();
  });
  $('btn-logout')?.addEventListener('click', logout);
  $('btn-guest-sample-opml')?.addEventListener('click', async () => {
    const xml = await api('/api/companion/sample-opml');
    await runOpmlAudit(xml, 'guest-opml-result');
  });
  $('guest-opml-file')?.addEventListener('change', async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    await runOpmlAudit(await f.text(), 'guest-opml-result');
    e.target.value = '';
  });
  $('btn-guest-export')?.addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(state.localReading, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `auratracer-reading-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  $('btn-guest-import')?.addEventListener('change', async (e) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text());
      if (parsed?.schema !== READING_KEY) throw new Error('格式须为 auratracer-reading-v1');
      saveLocalReading(parsed);
      renderAuditView();
      toast('已导入本机阅读记录');
    } catch (err) { toast(`导入失败：${err.message}`, true); }
    e.target.value = '';
  });
  $('btn-guest-clear-read')?.addEventListener('click', () => {
    if (!window.confirm('清除本机全部已读记录？收藏会保留。')) return;
    const next = structuredClone(state.localReading);
    next.read = {};
    saveLocalReading(next);
    toast('已清除本机已读');
  });
  $('btn-guest-clear-all')?.addEventListener('click', () => {
    if (!window.confirm('清除本机全部收藏与已读记录？建议先导出。')) return;
    saveLocalReading(emptyLocal());
    renderAuditView();
    toast('已清除全部本机数据');
  });

  // Auth desk tabs & BYOK (logout/login wipe BYOK session inside resetChannelUiToDefault)
  document.querySelectorAll('[data-audit-tab]').forEach((b) => b.addEventListener('click', () => {
    state.auditTab = b.dataset.auditTab;
    syncAuditTabs();
  }));
  const selectChannel = (mode) => {
    // Preview-only selection: BYOK credentials stay local and are never active
    // for backend requests, so the active radio/badges must stay honest.
    state.byokPreviewOpen = mode === 'byok';
    state.channelMode = 'default';
    $('radio-ch-default').checked = true;
    $('radio-ch-byok').checked = false;
    $('panel-ch-default').classList.toggle('selected', mode === 'default');
    $('panel-ch-byok').classList.toggle('selected', mode === 'byok');
    $('badge-ch-default').textContent = '当前使用 · 网站默认模型';
    $('badge-ch-byok').textContent = mode === 'byok' ? '正在预览 · 未接入后端' : '本地配置预览 · 未接入后端';
    updateAuthChrome();
  };
  $('radio-ch-default')?.addEventListener('change', () => selectChannel('default'));
  $('radio-ch-byok')?.addEventListener('click', (e) => { e.preventDefault(); selectChannel('byok'); toast('BYOK 面板仅作本地配置预览，后端问答始终走网站默认模型'); });
  $('btn-byok-select')?.addEventListener('click', () => {
    state.byokSession = {
      baseUrl: $('byok-base-url').value.trim(),
      model: $('byok-model').value.trim(),
      apiKey: $('byok-key').value.trim(),
    };
    selectChannel('default');
    $('panel-ch-byok').classList.add('selected');
    toast('已保存预览草稿（仅存本机浏览器内存，不发送后端）；问答仍走网站默认模型');
  });
  $('btn-byok-remove')?.addEventListener('click', () => {
    state.byokSession = { baseUrl: '', model: '', apiKey: '' };
    $('byok-base-url').value = '';
    $('byok-model').value = '';
    $('byok-key').value = '';
    selectChannel('default');
    toast('已移除自有渠道密钥并切回默认模型');
  });
  $('btn-byok-test')?.addEventListener('click', () => {
    toast('演示站仅展示 BYOK 配置，不发送密钥或发起连通性测试。');
  });
  $('btn-auth-sample-opml')?.addEventListener('click', async () => {
    const xml = await api('/api/companion/sample-opml');
    await runOpmlAudit(xml, 'auth-opml-result');
  });
  $('btn-load-eval')?.addEventListener('click', loadAndRenderEval);
  $('btn-auth-export')?.addEventListener('click', async () => {
    const data = await api('/api/companion/memory/export', { requireUser: true });
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `auratracer-cloud-${state.user}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
  $('btn-auth-clear-local')?.addEventListener('click', () => {
    if (!window.confirm('清除本机缓存？云端同步数据将保留。')) return;
    saveLocalReading(emptyLocal());
    toast('已清除本机缓存，云端数据保留');
  });
  $('btn-auth-clear-cloud')?.addEventListener('click', async () => {
    if (!window.confirm(`二次确认：将永久删除账号「${state.user}」的全部云端同步游标与记忆（不可恢复，建议先导出）。确定继续？`)) return;
    await api('/api/companion/memory', { method: 'DELETE', requireUser: true });
    state.briefing = null;
    state.annotate = null;
    state.cursorByEvent = {};
    state.undoAvailable = {};
    await refreshActiveAccountData();
    renderAllCurrent();
    toast('已清除全部云端同步数据');
  });

  // Quick drawer
  $('btn-drawer-close')?.addEventListener('click', closeDrawer);
  $('drawer-backdrop')?.addEventListener('click', closeDrawer);
  $('btn-drawer-standalone')?.addEventListener('click', () => {
    const id = state.drawerEventId || state.selectedEventId;
    closeDrawer();
    if (id) openEventPage(id);
  });
  $('btn-drawer-copy')?.addEventListener('click', () => {
    const url = `${location.origin}${location.pathname}#reader`;
    navigator.clipboard?.writeText(url).then(() => toast('已复制链接')).catch(() => toast(url));
  });

  // v9 model drawer + citation sheet backdrop / outside click / keyboard
  $('model-drawer-backdrop')?.addEventListener('click', closeModelDrawer);
  $('btn-model-drawer-close')?.addEventListener('click', closeModelDrawer);
  $('cite-sheet-backdrop')?.addEventListener('click', () => closeCiteSheet());
  $('cite-popover')?.addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', (e) => {
    const pop = $('cite-popover');
    if (pop && !pop.hidden) {
      if (e.composedPath?.().includes(pop) || pop.contains(e.target) || (e.target instanceof Element && e.target.closest('[data-cite-pill]'))) return;
      closeCitationPopover();
    }
  });
  window.addEventListener('resize', () => {
    if ($('cite-popover') && !$('cite-popover').hidden) closeCitationPopover();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    if ($('cite-popover') && !$('cite-popover').hidden) { closeCitationPopover(); return; }
    if ($('cite-sheet') && !$('cite-sheet').hidden) { closeCiteSheet(); return; }
    if ($('model-drawer') && !$('model-drawer').hidden) { closeModelDrawer(); return; }
    if ($('quick-drawer') && !$('quick-drawer').hidden) closeDrawer();
  });

  // Judge Quick-Tour buttons
  $('apply-user')?.addEventListener('click', () => loginAs($('user-input').value));
  $('tour-full')?.addEventListener('click', async () => {
    try {
      setTourStatus('正在保存已读游标并加载标注…');
      await tourMarkITHome();
      await openEventPage(DEFAULT_EVENT_ID);
      setTourStatus('已展示 IT之家 11-06 之后的增量差分与语义标注。点击④追问出处、⑤体验 OPML 体检。', 'ok');
    } catch (err) { setTourStatus(`失败：${err.message}`, 'err'); }
  });
  $('tour-read')?.addEventListener('click', () => tourMarkITHome().then(() => renderAllCurrent()).catch((e) => setTourStatus(e.message, 'err')));
  $('tour-reset')?.addEventListener('click', async () => {
    const targetUser = state.user || normalizeUser($('user-input').value || 'demo-xiaolin');
    if (!window.confirm(`确认重置演示账号「${targetUser}」的云端已读记忆？`)) return;
    if (!state.user) await loginAs(targetUser);
    await api('/api/companion/memory', { method: 'DELETE', requireUser: true });
    state.cursorByEvent = {};
    state.annotate = null;
    state.undoAvailable = {};
    await refreshActiveAccountData();
    renderAllCurrent();
    setTourStatus(`已重置账号 ${targetUser} 云端已读记忆。`, 'ok');
  });
  $('tour-ask')?.addEventListener('click', () => switchView('qa'));
  $('tour-opml')?.addEventListener('click', async () => {
    switchView('audit');
    if (state.user) { state.auditTab = 'opml'; syncAuditTabs(); }
    const xml = await api('/api/companion/sample-opml');
    await runOpmlAudit(xml, state.user ? 'auth-opml-result' : 'guest-opml-result');
    setTourStatus('已完成示例 OPML 体检。', 'ok');
  });
}

function syncAuditTabs() {
  syncTabActive('auth-desk-tabs', 'data-audit-tab', state.auditTab);
  $('auth-tab-channels').hidden = state.auditTab !== 'channels';
  $('auth-tab-diff').hidden = state.auditTab !== 'diff';
  $('auth-tab-opml').hidden = state.auditTab !== 'opml';
  if (state.auditTab === 'opml' && !state.evalSummary) loadAndRenderEval();
}

async function init() {
  const curTheme = document.documentElement.getAttribute('data-theme') || 'light';
  if ($('btn-theme-toggle')) $('btn-theme-toggle').textContent = curTheme === 'dark' ? '浅色模式' : '深色模式';
  if (new URLSearchParams(location.search).get('tour') === '1') setTourOpen(true);

  bindEvents();
  updateAuthChrome();
  await Promise.all([loadHealth().catch(() => null), loadEvents().catch(() => null)]);
  const hash = location.hash.replace('#', '');
  switchView(VIEWS.includes(hash) ? hash : (hash === 'opportunities' ? 'apps' : 'feed'), { push: false });
  renderFeed();

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }
}

init();
