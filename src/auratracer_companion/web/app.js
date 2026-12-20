/* 智迹闻 · AuraTracer v8「群青纪要 · Editorial Monograph」双态前端
 * Vanilla ES module, ZERO build step, ZERO external CDN.
 * Talks strictly to local FastAPI /api/companion/* & /health endpoints.
 */

const READING_KEY = 'auratracer-reading-v1';
const MIGRATED_KEY = 'auratracer_migrated_v1';
const DEFAULT_EVENT_ID = 'ce-b529285c262b';
const IT_HOME_READ_AT = '2026-11-06T12:00:00+00:00';
const VALID_USER_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;

const DEMO_MODELS = [
  { id: 'o3-pro', name: 'OpenAI o3-pro', org: 'OpenAI', ctx: '200K · 文/图', score: '86.4', price: '输入 ¥145 / 输出 ¥580', change: '批处理缓存延至 24h', alert: true, open: false, tab: 'composite', followed: true },
  { id: 'seed-2-2', name: 'Seed 2.2 Turbo', org: '字节跳动', ctx: '256K · 文/图', score: '84.2', price: '输入 ¥6.0 / 输出 ¥18.0', change: '较上周 +2.1', alert: false, open: false, tab: 'composite', followed: true },
  { id: 'mistral-5', name: 'Mistral 5 Flash', org: 'Mistral AI', ctx: '1M · 文/图', score: '81.7', price: '输入 ¥3.5 / 输出 ¥10.5', change: '接入首批云平台', alert: false, open: false, tab: 'eval', followed: false },
  { id: 'deepseek-v4', name: 'DeepSeek-V4', org: 'DeepSeek', ctx: '128K · 文/代码', score: '80.9', price: '开源权重 · ¥2.0 起', change: '补充复现误差表', alert: false, open: true, tab: 'eval', followed: true },
  { id: 'claude-4', name: 'Claude 4 Sonnet', org: 'Anthropic', ctx: '200K · 文/图', score: '80.3', price: '输入 ¥21.5 / 输出 ¥108', change: '无近期变动', alert: false, open: false, tab: 'composite', followed: false },
  { id: 'jev-1-16', name: 'Jev 1.16', org: '开源社区', ctx: '64K · 文本', score: '—', price: '开源权重', change: '12-16 刚发布 · 待测', alert: false, open: true, tab: 'recent', followed: false },
];

const DEMO_APPS = [
  { id: 'claude-code', name: 'Claude Code', org: 'Anthropic', cat: '编程', date: '12-18', desc: '终端原生代码代理，支持跨文件重构与测试闭环。', url: 'https://www.anthropic.com' },
  { id: 'cursor', name: 'Cursor', org: 'Anysphere', cat: '编程', date: '12-16', desc: '基于代码库索引的桌面 AI 编辑器与多文件补全。', url: 'https://www.cursor.com' },
  { id: 'perplexity', name: 'Perplexity', org: 'Perplexity AI', cat: '检索', date: '12-15', desc: '实时联网问答引擎，每条结论附来源域名与引证。', url: 'https://www.perplexity.ai' },
  { id: 'notebooklm', name: 'NotebookLM', org: 'Google', cat: '研究', date: '12-14', desc: '锁定上传文档来源的笔记助手，支持原文回跳核对。', url: 'https://notebooklm.google' },
  { id: 'readwise', name: 'Readwise Reader', org: 'Readwise', cat: '阅读', date: '12-12', desc: '稍后阅读与 RSS 工作台，支持高亮同步与批注导出。', url: 'https://readwise.io/read' },
  { id: 'folo', name: 'Folo', org: 'RSS3 / DIYgod', cat: '订阅', date: '12-11', desc: '开源跨平台信息阅读器，聚合 RSS 与多形态信源。', url: 'https://follow.is' },
];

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

const ROLE_LABELS = {
  primary: '一手',
  reported_evidence: '一线',
  commentary: '观点',
  syndicated: '转载',
  generated_rewrite: '改写',
  unconfirmed: '待核',
};

const state = {
  user: null, // null = Guest; string = Authenticated account ID
  activeView: 'feed',
  feedFilter: 'all',
  feedQuery: '',
  feedUnreadOnly: false,
  briefingUnreadOnly: false,
  modelsTab: 'composite',
  modelsFollowOnly: false,
  appsTab: 'dir',
  appsFollowOnly: false,
  appsCompareIds: new Set(),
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
  channelMode: 'default', // 'default' | 'byok'
  byokSession: { baseUrl: '', model: '', apiKey: '' }, // strictly in-memory, NEVER persisted
  evalSummary: null,
  drawerEventId: null,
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
  const appsFol = $('btn-apps-follow-filter');
  if (tabUpdated) tabUpdated.hidden = !isAuth;
  if (btnUnread) btnUnread.hidden = !isAuth;
  if (briefUnread) briefUnread.hidden = !isAuth;
  if (modelsFol) modelsFol.hidden = !isAuth;
  if (appsFol) appsFol.hidden = !isAuth;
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
    else if (state.channelMode === 'byok') qaCh.textContent = `当前通道：自有渠道 BYOK（平台 0 功能费 · ${state.byokSession.model || '未填模型'}）`;
    else qaCh.textContent = '当前通道：网站默认模型（金额示意 · 可用余额 ¥12.40）';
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
          : `<span class="chip chip-warn">未配 SUBQ_API_KEY（fail-closed 503）</span>`,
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
// G2 / A2: Shared Event Dossier Renderer (P0-1, P0-2, P1-1, P2-2)
// ---------------------------------------------------------------------------
function fmtInlineText(raw) {
  const escaped = esc(raw || '');
  return escaped.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
}

function renderCites(cites, singleSource) {
  if (singleSource || !Array.isArray(cites) || !cites.length) return '';
  return cites.map((ref) => {
    const num = ref && ref.num != null ? ref.num : '';
    const rid = ref && ref.report_id ? String(ref.report_id) : '';
    if (!num) return '';
    return rid
      ? `<a class="sup-ref" href="#report-${esc(rid)}">[${esc(num)}]</a>`
      : `<span class="sup-ref">[${esc(num)}]</span>`;
  }).join('');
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

  // Block 2: Takeaways (native detail.article_takeaways first; Auth overlays delta without hiding original rows)
  const nativeTakeaways = Array.isArray(detail.article_takeaways) ? detail.article_takeaways : [];
  const takeawayItems = [];
  if (isAuth && hasDiffUpdates) {
    newFacts.forEach((f, idx) => takeawayItems.push(`<li><span class="tag-new">${idx < 2 ? '● 新增' : '新增'}</span><ins class="companion-ann companion-ann-new_fact">${fmtInlineText(factText(f))}</ins></li>`));
    if (state.takeawayMode === 'all') {
      if (nativeTakeaways.length) {
        nativeTakeaways.forEach((tw) => {
          takeawayItems.push(`<li>${tw.lead ? `<strong class="tw-lead">${esc(tw.lead)}</strong> ` : ''}${fmtInlineText(tw.text)}${renderCites(tw.cites, singleSource)}</li>`);
        });
      } else {
        oldFacts.slice(0, 2).forEach((f) => takeawayItems.push(`<li><span class="tag-read">已读</span><small class="companion-ann companion-ann-already_read">${fmtInlineText(factText(f))}</small></li>`));
      }
    }
  } else if (nativeTakeaways.length) {
    nativeTakeaways.forEach((tw) => {
      takeawayItems.push(`<li>${tw.lead ? `<strong class="tw-lead">${esc(tw.lead)}</strong> ` : ''}${fmtInlineText(tw.text)}${renderCites(tw.cites, singleSource)}</li>`);
    });
  } else {
    claims.slice(0, 3).forEach((c, i) => takeawayItems.push(`<li>${fmtInlineText(c.text)}${singleSource ? '' : `<span class="sup-ref">[${i + 1}]</span>`}</li>`));
  }
  if (!takeawayItems.length && detail.summary) {
    takeawayItems.push(`<li>${fmtInlineText(detail.summary)}</li>`);
  }

  // Block 3: KPI strip (native structured.key_figures when present, fallback to corpus stats)
  const nativeFigures = Array.isArray(detail.structured?.key_figures) ? detail.structured.key_figures : [];
  const primaryCount = reports.filter((r) => r.source_role === 'primary').length;
  const kpiHtml = nativeFigures.length
    ? `<section class="kpi-strip" aria-label="关键数据">${nativeFigures.slice(0, 6).map((f) => {
        const diffNote = Array.isArray(f.reported_values) && f.reported_values.length > 1
          ? `不同口径：${f.reported_values.slice(0, 2).map((rv) => `${rv.source_name || ''} ${rv.value || ''}`).join('；')}`
          : '';
        return `<div class="kpi"><span class="kpi-label">${esc(f.label || '关键指标')}</span><strong class="kpi-val">${esc(f.value || '—')}${renderCites(f.cites, singleSource)}</strong>${diffNote ? `<span class="kpi-sub">${esc(diffNote)}</span>` : ''}</div>`;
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
          return `${heading}<ul class="ev-article-bullets">${items.map((it) => `<li>${it.lead ? `<strong>${esc(it.lead)}</strong> ` : ''}${fmtInlineText(it.text)}${renderCites(it.cites, singleSource)}</li>`).join('')}</ul>`;
        }
        if (sec.kind === 'quote') {
          return `${heading}<blockquote class="ev-article-quote"><p>${fmtInlineText(sec.text)}${renderCites(sec.cites, singleSource)}</p>${sec.attribution ? `<footer>—— ${esc(sec.attribution)}</footer>` : ''}</blockquote>`;
        }
        const sents = Array.isArray(sec.sentences) ? sec.sentences : [];
        const body = sents.length
          ? sents.map((sn) => `${fmtInlineText(sn.text)}${renderCites(sn.cites, singleSource)}`).join('')
          : fmtInlineText(sec.text || '');
        return `${heading}<p class="ev-article-p">${body}</p>`;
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
          return `<tr>${cells.map((cell) => `<td>${esc(cell)}</td>`).join('')}${singleSource ? '' : `<td>${renderCites(row.cites, false)}</td>`}</tr>`;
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

  // Block 6: Disagreement / caveats / corrections block (native detail.disagreements & detail.corrections + diff)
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
    return `<div class="dis-box"><div class="dis-issue">${esc(d.issue || '表述分歧')}</div>${dClaims.map((cl) => `<p class="corr-line">${fmtInlineText(cl.text || '')}${renderCites(cl.cites, singleSource)}${cl.excerpt ? `<span class="dis-excerpt">「${esc(cl.excerpt)}」</span>` : ''}</p>`).join('')}</div>`;
  }).join('');
  const corrItemsHtml = nativeCorrections.map((co) => `<p class="corr-line">更正：${fmtInlineText(co.text || factText(co))}${renderCites(co.cites, singleSource)}</p>`).join('');
  const disHtml = (nativeDisagreements.length || nativeCorrections.length || mergedIssues.length)
    ? `<section class="ev-block"><div class="block-head"><h3>分歧、口径提示与更正</h3><span>${singleSource ? '单源提示' : '多源核验'}</span></div>${disItemsHtml}${(nativeCorrections.length || mergedIssues.length) ? `<div class="dis-box">${nativeDisagreements.length ? '' : '<div class="dis-issue">需注意的自报、更正或适用范围前提</div>'}${corrItemsHtml}${mergedIssues.map((cv) => `<p class="corr-line">${esc(factText(cv) || cv.caveat || '')}</p>`).join('')}</div>` : ''}</section>`
    : '';

  // Inline Q&A panel (free cached-qa for Guest; live qa + channel hint for Auth)
  const qaItems = Array.isArray(cachedQa?.items) ? cachedQa.items : [];
  const activeQa = qaItems[state.cachedQaSelectedIdx] || qaItems[0];
  const qaPanel = `<section class="qa-panel" aria-label="就这件事提问">
    <div class="qa-head"><b>就这件事提问</b><span>${isAuth ? '逐句核验引证' : '预置公共缓存 · 免费体验'}</span></div>
    ${qaItems.length ? `<div class="qa-chips">${qaItems.map((it, idx) => `<button type="button" class="qa-chip${idx === state.cachedQaSelectedIdx ? ' on' : ''}" data-qa-chip="${idx}" aria-pressed="${idx === state.cachedQaSelectedIdx}">${esc(it.question)}</button>`).join('')}</div>
      <p class="qa-ans">${esc(activeQa.answer)}${(activeQa.citations || []).map((d) => `<span class="cite-pill">${esc(d)}</span>`).join('')}</p>` : ''}
    <form class="qa-input-row" data-inline-qa-form="${esc(detail.id)}">
      <input type="text" value="${esc(state.qaDraft)}" data-inline-qa-input aria-label="继续追问" placeholder="${isAuth ? '针对这条情报继续追问…' : '输入问题，回车行内无密码登录（不自动发起付费请求）…'}">
      <button type="submit" class="qa-send" aria-label="发送">↑</button>
    </form>
    <div class="qa-ch-bar">
      <span>${isAuth ? (state.channelMode === 'byok' ? `当前通道：自有渠道 BYOK（平台 0 功能费）` : '当前通道：网站默认模型（金额示意 · 可用余额 ¥12.40）') : '预置公共缓存免费命中，无需登录即可体验。'}</span>
      <button type="button" class="btn-plain" style="color:var(--cobalt);" data-nav-inline="${isAuth ? 'audit' : 'login'}">${isAuth ? '切换自有渠道 BYOK →' : '无密码登录 →'}</button>
    </div>
    <p class="qa-note">阅读与预置公共缓存问答免费。<br>仅实时追问调用模型：网站默认模型按量计费，自有渠道 BYOK 平台 0 功能费（供应商可能另收费）。</p>
  </section>`;

  // Bibliography (P1-1 native <details>, single-source suppression, P0-2 explicit button ONLY)
  const filteredReports = reports.filter((r) => {
    if (singleSource || state.roleFilter === 'all') return true;
    if (state.roleFilter === 'primary') return r.source_role === 'primary';
    if (state.roleFilter === 'reported') return r.source_role === 'reported_evidence';
    if (state.roleFilter === 'analysis') return r.source_role === 'commentary';
    return true;
  });

  const refsHtml = `<section class="ev-block" id="ev-sources">
    <div class="block-head"><h3>${singleSource ? '原文来源' : '参考文献'}</h3><span>${singleSource ? '单源收录' : `${reports.length} 篇${isAuth ? ' · 仅点「设为读到这篇」移动游标' : ''}`}</span></div>
    ${!singleSource ? `<div class="role-tabs" role="group" aria-label="来源角色筛选">
      <button type="button" class="${state.roleFilter === 'all' ? 'on' : ''}" data-role-filter="all" aria-pressed="${state.roleFilter === 'all'}">全部 ${reports.length}</button>
      <button type="button" class="${state.roleFilter === 'primary' ? 'on' : ''}" data-role-filter="primary" aria-pressed="${state.roleFilter === 'primary'}">一手官方</button>
      <button type="button" class="${state.roleFilter === 'reported' ? 'on' : ''}" data-role-filter="reported" aria-pressed="${state.roleFilter === 'reported'}">一线报道</button>
      <button type="button" class="${state.roleFilter === 'analysis' ? 'on' : ''}" data-role-filter="analysis" aria-pressed="${state.roleFilter === 'analysis'}">解读与评测</button>
    </div>` : ''}
    <ol class="ref-list">
      ${filteredReports.map((r, i) => {
        const isCursor = isAuth && cursor && (cursor.up_to_report_id === r.id || (!cursor.up_to_report_id && cursorSourceName === r.source_name));
        const excerptList = Array.isArray(r.cited_excerpts) && r.cited_excerpts.length
          ? r.cited_excerpts.map((ex) => (typeof ex === 'string' ? ex : String(ex.text || ''))).filter(Boolean)
          : ((r.excerpt || r.snippet) ? [String(r.excerpt || r.snippet)] : []);
        const roleTxt = ROLE_LABELS[r.source_role] || '报道';
        const refNum = r.cite_num || (i + 1);
        return `<li class="ref-row${isCursor ? ' cursor' : ''}" id="report-${esc(r.id)}">
          ${singleSource ? '<span></span>' : `<span class="ref-num">[${esc(refNum)}]</span>`}
          <div>
            <div class="ref-meta">
              <div class="ref-meta-l"><span>${esc(r.source_name || '未知来源')}</span><span>${esc(fmtShortDate(r.published_at || r.published))}</span><span class="role-tag${r.source_role === 'primary' ? ' p' : ''}">${esc(roleTxt)}</span></div>
              ${isAuth && !singleSource ? `<button type="button" class="ref-cur-btn${isCursor ? ' on' : ''}" data-set-cursor-report="${esc(r.id)}" data-set-cursor-source="${esc(r.source_name || '')}">${isCursor ? '● 当前阅读游标' : '设为读到这篇'}</button>` : ''}
            </div>
            <div class="ref-title"><a href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">${esc(r.title || r.url)} ↗</a></div>
            ${excerptList.length ? `<details class="ref-excerpt"><summary>${singleSource ? '原文摘录' : `引用摘录（${excerptList.length}）`}</summary>${excerptList.map((txt) => `<p style="margin-top:4px;">${esc(txt)}</p>`).join('')}</details>` : ''}
          </div>
        </li>`;
      }).join('')}
    </ol>
    ${!singleSource && reports.length > 2 ? `<details class="same-src"><summary>同稿与版本关系（共 ${versions.length || reports.length} 个快照节点）</summary><p style="margin-top:6px;">按时间顺序保留全部报道，无隐藏或删除。</p></details>` : ''}
  </section>`;

  // Right aside (hidden inside narrow drawer to stay clean)
  const asideHtml = isDrawer ? '' : `<aside class="ev-aside" aria-label="进展与关联">
    ${isAuth ? `<section><h3>阅读游标</h3><div class="cursor-card"><strong>${cursor ? `你读到：${esc(cursorSourceName || '已标记版本')} · ${esc(fmtShortDate(cursor.read_at))}` : '尚未设定报道游标'}</strong>${cursor ? '打开详情或抽屉不会覆盖此基线；仅在参考文献中选择「设为读到这篇」才显式更新。' : '在左侧参考文献中选择「设为读到这篇」即可开启版本差分。'}</div></section>` : ''}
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
        ${nativeProseHtml || `<p>${fmtInlineText(detail.summary || detail.title)}</p>`}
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
    rerenderDossierContainer(root, detail, isDrawer);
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
// G3 / A3: Daily Briefing
// ---------------------------------------------------------------------------
function renderBriefing() {
  const isAuth = Boolean(state.user);
  const allEvents = state.events || [];
  const entries = isAuth ? (state.briefing?.entries || []) : [];
  const readCount = entries.filter((e) => e.status === 'unchanged_since_read').length;
  const unreadOrNew = entries.filter((e) => e.status === 'new_event' || e.status === 'updated_since_read' || e.status === 'corrected_since_read');
  const reviewCount = allEvents.filter((e) => e.review_state).length;

  $('briefing-heading').textContent = isAuth ? '你的今日简报' : '每日简报';
  $('briefing-sub').textContent = isAuth
    ? `共 ${allEvents.length} 条（已读归档 ${readCount} · 未读/新增 ${unreadOrNew.length} · 待复核 ${reviewCount} · 基于真实游标）`
    : `共 ${allEvents.length} 条事件（公共免费阅读 · 含快报/周报/月报/深度阅读/画报说明）`;

  const corr = $('briefing-corr-strip');
  const corrected = entries.filter((e) => e.status === 'corrected_since_read');
  corr.hidden = !corrected.length;
  if (corrected.length) corr.innerHTML = `<strong>本期更正</strong>${esc(corrected[0].title)} 已补充更正说明。`;

  const listEl = $('briefing-list');
  const showItems = isAuth
    ? (state.briefingUnreadOnly ? unreadOrNew : entries)
    : allEvents.map((e) => ({ event_id: e.id, title: e.title, summary: e.summary, status: 'public', report_count: e.report_count, primary_sources: [] }));

  let oxUsed = 0;
  listEl.innerHTML = showItems.slice(0, 8).map((item, idx) => {
    const isUpd = item.status === 'updated_since_read' || item.status === 'corrected_since_read';
    const dot = isUpd && oxUsed < 1 ? (oxUsed++, '<i class="ox-dot" aria-hidden="true"></i>') : '';
    const tagTxt = isUpd ? '读后新增' : item.status === 'new_event' ? '未读' : item.status === 'unchanged_since_read' ? '已读' : '公共核验';
    const desc = (item.top_new_facts && factText(item.top_new_facts[0])) || (item.review_state ? '该条目正在复核或已退出收录。' : (item.summary || item.title));
    return `<article class="brief-item">
      <div class="brief-num">${String(idx + 1).padStart(2, '0')}</div>
      <div>
        <div class="brief-head">
          <h3 class="brief-title"><button type="button" data-page-ev="${esc(item.event_id)}">${esc(item.title)}</button></h3>
          <span class="brief-tag${isUpd ? ' new' : ''}">${dot}${tagTxt}</span>
        </div>
        <p class="entry-desc">${esc(desc)}</p>
        <div class="entry-foot"><span>${esc(item.report_count || 0)} 篇报道</span><div class="entry-acts"><button type="button" data-page-ev="${esc(item.event_id)}">${isUpd ? '增量核读 →' : '阅读档案 →'}</button></div></div>
      </div>
    </article>`;
  }).join('') || `<p style="padding:24px 0;color:var(--muted);">当前筛选下暂无未读增量，点击上方按钮可切回全部。</p>`;

  listEl.querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
  $('briefing-index-summary').textContent = isAuth
    ? `▸ 完整索引（共 ${allEvents.length} 条：已读归档 ${readCount} · 未读/新增 ${unreadOrNew.length} · 待复核 ${reviewCount}） · 画报 SVG 与文字稿`
    : `▸ 本期完整索引（${allEvents.length} 条 · 公共免费阅读） · 画报 SVG 与文字稿`;
  $('briefing-index-body').innerHTML = allEvents.map((e) => `<div style="padding:6px 0;border-bottom:1px solid var(--rule);font-size:13px;"><button type="button" class="btn-plain" data-page-ev="${esc(e.id)}">${esc(e.title)}</button></div>`).join('');
  $('briefing-index-body').querySelectorAll('[data-page-ev]').forEach((b) => b.addEventListener('click', () => openEventPage(b.dataset.pageEv)));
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
// G4 / A4: Models Table (unified public fields + follow filter state)
// ---------------------------------------------------------------------------
function renderModels() {
  const isAuth = Boolean(state.user);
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
  $('models-table-wrap').innerHTML = `<table class="mono-table">
    <thead><tr>
      <th>模型与厂商</th><th>上下文与模态</th><th class="num">综合分</th>
      <th>厂商参考价（示意 / 百万）</th><th>近期变动</th>${isAuth ? '<th>关注</th>' : ''}
    </tr></thead>
    <tbody>${rows.map((m) => `<tr>
      <td class="m-name">${esc(m.name)}<span>${esc(m.org)}</span></td>
      <td>${esc(m.ctx)}</td>
      <td class="num">${esc(m.score)}</td>
      <td>${esc(m.price)}</td>
      <td class="${m.alert && isAuth ? 'alert' : ''}">${m.alert && isAuth ? '<i class="ox-dot" aria-hidden="true"></i> ' : ''}${esc(m.change)}</td>
      ${isAuth ? `<td><button type="button" class="fol-btn${m.followed ? ' on' : ''}" data-fol-model="${esc(m.id)}">${m.followed ? '已关注' : '关注'}</button></td>` : ''}
    </tr>`).join('')}</tbody>
  </table>`;
  $('models-table-wrap').querySelectorAll('[data-fol-model]').forEach((b) => b.addEventListener('click', () => {
    const target = DEMO_MODELS.find((x) => x.id === b.dataset.folModel);
    if (target) { target.followed = !target.followed; renderModels(); }
  }));
}

// ---------------------------------------------------------------------------
// G5 / A5: Apps & 8/8 Official Status
// ---------------------------------------------------------------------------
function renderApps() {
  const isAuth = Boolean(state.user);
  const folCount = DEMO_SERVICES.filter((s) => s.followed).length;
  const fBtn = $('btn-apps-follow-filter');
  if (fBtn) fBtn.textContent = `仅看已关注 (${folCount}) · ${state.appsFollowOnly ? '已开启' : '未开启'}`;
  $('btn-apps-compare').textContent = `比较已选（${state.appsCompareIds.size}/4）→`;

  const wrap = $('apps-content');
  if (state.appsTab === 'dir') {
    wrap.innerHTML = `<div class="status-strip">
      <div>${DEMO_SERVICES.slice(0, 4).map((s) => `<span style="margin-right:16px;">${esc(s.name.replace(' API', '').replace(' Studio', ''))}<b>${esc(s.status)}</b></span>`).join('')}</div>
      <button type="button" class="btn-plain" style="color:var(--cobalt);" id="btn-jump-all-8">查看全部 8 项 →</button>
    </div>
    <div class="dir-grid">${DEMO_APPS.map((a) => {
      const picked = state.appsCompareIds.has(a.id);
      return `<article class="dir-item">
        <div class="dir-head"><button type="button" class="dir-name" data-app-detail="${esc(a.id)}">${esc(a.name)}</button><span class="dir-cat">${esc(a.cat)} · ${esc(a.date)}</span></div>
        <p class="dir-desc">${esc(a.desc)}</p>
        <div class="dir-foot"><span>${esc(a.org)}</span><div class="entry-acts">
          <button type="button" data-cmp-app="${esc(a.id)}">${picked ? '已加入对比' : '加入对比'}</button>
          <a href="${esc(safeUrl(a.url))}" target="_blank" rel="noopener noreferrer">官网 ↗</a>
        </div></div>
      </article>`;
    }).join('')}</div>`;
    $('btn-jump-all-8')?.addEventListener('click', () => {
      state.appsTab = 'status';
      syncTabActive('apps-tabs', 'data-apps-tab', 'status');
      renderApps();
    });
    wrap.querySelectorAll('[data-cmp-app]').forEach((b) => b.addEventListener('click', () => {
      const id = b.dataset.cmpApp;
      if (state.appsCompareIds.has(id)) state.appsCompareIds.delete(id);
      else if (state.appsCompareIds.size >= 4) toast('最多同时比较 4 项应用', true);
      else state.appsCompareIds.add(id);
      renderApps();
    }));
    wrap.querySelectorAll('[data-app-detail]').forEach((b) => b.addEventListener('click', () => {
      const a = DEMO_APPS.find((x) => x.id === b.dataset.appDetail);
      if (a) toast(`${a.name}（${a.org}）：${a.desc}`);
    }));
  } else {
    const services = DEMO_SERVICES.filter((s) => !(isAuth && state.appsFollowOnly && !s.followed));
    wrap.innerHTML = `<div class="st-grid">${services.map((s) => `<article class="st-panel">
      <div class="st-head"><span class="st-name">${esc(s.name)}</span><span class="st-ok">${esc(s.status)}</span></div>
      <div class="st-time">核验于 ${esc(s.verified)}（演示数据） · ${esc(s.note)}</div>
      <div class="st-comps">${s.comps.map(([n, st]) => `<div class="st-comp"><span>${esc(n)}</span><span>${esc(st)}</span></div>`).join('')}</div>
      <div class="st-foot">
        <a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener noreferrer" style="color:var(--secondary);">官方状态页 ↗</a>
        ${isAuth ? `<button type="button" class="fol-btn${s.followed ? ' on' : ''}" data-fol-svc="${esc(s.id)}">${s.followed ? '已关注事故' : '关注事故'}</button>` : '<span class="date-meta">登录后可免费关注</span>'}
      </div>
    </article>`).join('')}</div>
    <p style="margin-top:14px;font-size:12.5px;color:var(--muted);">显示 ${services.length}/8 家官方服务（支持核验过期与未知状态标注 · 演示数据）。</p>`;
    wrap.querySelectorAll('[data-fol-svc]').forEach((b) => b.addEventListener('click', () => {
      const s = DEMO_SERVICES.find((x) => x.id === b.dataset.folSvc);
      if (s) { s.followed = !s.followed; renderApps(); }
    }));
  }
}

// ---------------------------------------------------------------------------
// Standalone Q&A View
// ---------------------------------------------------------------------------
function renderQaView() {
  const ev = state.events.find((e) => e.id === state.selectedEventId);
  $('qa-view-event-label').textContent = ev ? `当前事件：${ev.title}` : '未选择事件';
  $('qa-mode-badge').textContent = state.user ? '逐句核验引证（需已授权实时模型）' : '预置公共缓存 · 免费体验';
  const qaItems = state.cachedQa?.items || [];
  $('qa-cached-area').innerHTML = qaItems.length ? `<div class="qa-chips">${qaItems.map((it) => `<button type="button" class="qa-chip" data-pick-q="${esc(it.question)}">${esc(it.question)}</button>`).join('')}</div>` : '';
  $('qa-cached-area').querySelectorAll('[data-pick-q]').forEach((b) => b.addEventListener('click', () => {
    $('qa-input').value = b.dataset.pickQ;
    state.qaDraft = b.dataset.pickQ;
  }));
  $('qa-thread').innerHTML = state.qaThread.map((t) => `<div class="qa-turn q">问：${esc(t.q)}</div><div class="qa-turn">${esc(t.a)}${(t.cites || []).map((c) => `<span class="cite-pill">${esc(c)}</span>`).join('')}</div>`).join('');
  updateAuthChrome();
}

async function submitLiveQa(question) {
  state.qaDraft = question;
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
  const matchedCache = (state.cachedQa?.event_id === state.selectedEventId ? state.cachedQa?.items : [])
    .find((it) => it && it.question && it.question.trim() === question.trim());
  if (matchedCache) {
    state.qaThread.push({ q: question, a: matchedCache.answer || '', cites: matchedCache.citations || [] });
    state.qaDraft = '';
    if ($('qa-input')) $('qa-input').value = '';
    renderQaView();
    toast('已命中预置公共缓存问答（0 LLM 调用 · 免费）');
    return;
  }
  if (state.channelMode === 'byok') {
    toast('BYOK 密钥仅存前端内存；演示后端不代持密钥，切回默认模型即可联调');
    return;
  }
  try {
    const res = await api('/api/companion/qa', {
      method: 'POST',
      body: { question, event_id: state.selectedEventId, conversation_id: state.qaConversationId },
      requireUser: true,
    });
    const cites = (res.citations || []).map((c) => c.domain || domainOf(c.url) || c.source_name).filter(Boolean).slice(0, 3);
    state.qaThread.push({ q: question, a: res.answer || '', cites });
    state.qaDraft = '';
    $('qa-input').value = '';
    $('qa-audit-trace').textContent = JSON.stringify({ execution_mode: res.execution_mode, rail_trace: res.rail_trace, team_audit: res.team_audit }, null, 2);
    renderQaView();
  } catch (err) {
    $('qa-audit-trace').textContent = `HTTP ${err.status || ''} · ${err.message}`;
    toast(err.status === 503 ? '未配置 SUBQ_API_KEY（fail-closed 503，拒绝伪造模型输出）' : `追问失败：${err.message}`, true);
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
  $('btn-toggle-tour')?.addEventListener('click', () => { $('tour-bar').hidden = !$('tour-bar').hidden; });
  $('btn-close-tour')?.addEventListener('click', () => { $('tour-bar').hidden = true; });
  $('btn-footer-about')?.addEventListener('click', () => toast('智迹闻 AuraTracer v8「群青纪要」· 仅实时模型调用按量或 BYOK，其余全部免费'));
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

  // Briefing
  $('btn-briefing-unread-only')?.addEventListener('click', () => {
    state.briefingUnreadOnly = !state.briefingUnreadOnly;
    $('btn-briefing-unread-only').setAttribute('aria-pressed', String(state.briefingUnreadOnly));
    renderBriefing();
  });

  // Reader select
  $('event-select')?.addEventListener('change', (e) => openEventPage(e.target.value, { switchToView: false }));

  // Models & Apps
  document.querySelectorAll('[data-models-tab]').forEach((b) => b.addEventListener('click', () => {
    state.modelsTab = b.dataset.modelsTab;
    syncTabActive('models-tabs', 'data-models-tab', state.modelsTab);
    renderModels();
  }));
  $('btn-models-follow-filter')?.addEventListener('click', () => { state.modelsFollowOnly = !state.modelsFollowOnly; renderModels(); });

  document.querySelectorAll('[data-apps-tab]').forEach((b) => b.addEventListener('click', () => {
    state.appsTab = b.dataset.appsTab;
    syncTabActive('apps-tabs', 'data-apps-tab', state.appsTab);
    renderApps();
  }));
  $('btn-apps-follow-filter')?.addEventListener('click', () => { state.appsFollowOnly = !state.appsFollowOnly; renderApps(); });
  $('btn-apps-compare')?.addEventListener('click', () => {
    if (!state.appsCompareIds.size) { toast('请先点击任意应用的「加入对比」'); return; }
    const names = Array.from(state.appsCompareIds).map((id) => DEMO_APPS.find((a) => a.id === id)?.name || id);
    toast(`已选对比（${names.length}/4）：${names.join(' / ')}`);
  });

  // QA view
  $('qa-input')?.addEventListener('input', () => { state.qaDraft = $('qa-input').value; });
  $('qa-form')?.addEventListener('submit', (e) => { e.preventDefault(); submitLiveQa(($('qa-input').value || '').trim()); });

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

  // Auth desk tabs & BYOK
  document.querySelectorAll('[data-audit-tab]').forEach((b) => b.addEventListener('click', () => {
    state.auditTab = b.dataset.auditTab;
    syncAuditTabs();
  }));
  const selectChannel = (mode) => {
    state.channelMode = mode;
    $('radio-ch-default').checked = mode === 'default';
    $('radio-ch-byok').checked = mode === 'byok';
    $('panel-ch-default').classList.toggle('selected', mode === 'default');
    $('panel-ch-byok').classList.toggle('selected', mode === 'byok');
    $('badge-ch-default').textContent = mode === 'default' ? '当前使用 · 按量计费' : '按量计费';
    $('badge-ch-byok').textContent = mode === 'byok' ? '当前使用 · 平台 0 功能费' : '平台 0 功能费';
    updateAuthChrome();
  };
  $('radio-ch-default')?.addEventListener('change', () => selectChannel('default'));
  $('radio-ch-byok')?.addEventListener('change', () => selectChannel('byok'));
  $('btn-byok-select')?.addEventListener('click', () => {
    state.byokSession = {
      baseUrl: $('byok-base-url').value.trim(),
      model: $('byok-model').value.trim(),
      apiKey: $('byok-key').value.trim(),
    };
    selectChannel('byok');
    toast('已切换至自有渠道 BYOK（密钥仅存当前浏览器内存）');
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
    toast('提示：测试连通如触发调用可能产生供应商费用（演示端不代发外部密钥请求）');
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

  // Drawer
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
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('quick-drawer').hidden) closeDrawer(); });

  // Judge Quick-Tour buttons
  $('apply-user')?.addEventListener('click', () => loginAs($('user-input').value));
  $('tour-full')?.addEventListener('click', async () => {
    try {
      setTourStatus('正在执行 5 步演示闭环…');
      await tourMarkITHome();
      await openEventPage(DEFAULT_EVENT_ID);
      setTourStatus('闭环已就绪：已登录 demo-xiaolin 并展示 IT之家 11-06 之后的真实增量差分与语义标注。', 'ok');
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
  if (new URLSearchParams(location.search).get('tour') === '1') $('tour-bar').hidden = false;

  bindEvents();
  updateAuthChrome();
  await Promise.all([loadHealth().catch(() => null), loadEvents().catch(() => null)]);
  const hash = location.hash.replace('#', '');
  switchView(VIEWS.includes(hash) ? hash : 'feed', { push: false });
  renderFeed();

  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  }
}

init();
