/* 智迹闻·伴读 AuraTracer Companion — vanilla ES module frontend
 * No build step, no external CDN. Talks directly to the real FastAPI endpoints.
 */

const state = {
  user: 'demo-xiaolin',
  health: null,
  events: [],
  selectedEventId: 'ce-b529285c262b',
  eventDetail: null,
  annotate: null,
  activeView: 'briefing',
  qaThread: [],
  qaConversationId: `web-${Date.now().toString(36)}`,
  evalSummary: null,
  memoryData: null,
  tourBusy: false,
  lastQaErrorStatus: null,
};

const DEFAULT_EVENT_ID = 'ce-b529285c262b';
const IT_HOME_READ_AT = '2026-11-06T12:00:00+00:00';

const ROLE_LABELS = {
  primary: '一手来源',
  reported_evidence: '报道证据',
  commentary: '评论',
  syndicated: '转述',
  generated_rewrite: '转述',
  unconfirmed: '待核实',
};

const ROLE_BADGE = {
  primary: 'badge-primary',
  reported_evidence: 'badge-teal',
  commentary: 'badge-purple',
  syndicated: 'badge-amber',
  generated_rewrite: 'badge-amber',
  unconfirmed: 'badge-grey',
};

const STATUS_META = {
  new_event: { label: '未读新事件', cls: 'badge-teal' },
  updated_since_read: { label: '已读后新增', cls: 'badge-primary' },
  corrected_since_read: { label: '读后更正', cls: 'badge-amber' },
  unchanged_since_read: { label: '无新进展', cls: 'badge-grey' },
};

const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function safeUrl(url) {
  const s = String(url || '').trim();
  return /^https?:\/\//i.test(s) ? s : '#';
}

function fmtTime(value) {
  const s = String(value || '').trim();
  if (!s) return '—';
  const m = s.match(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})/);
  if (m) return `${m[1]} ${m[2]}`;
  return s.slice(0, 24);
}

function toast(message, isError = false) {
  const el = $('toast');
  if (!el) return;
  el.textContent = message;
  el.classList.toggle('is-err', Boolean(isError));
  el.hidden = false;
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { el.hidden = true; }, 3600);
}

function setStatus(el, message, kind = '') {
  if (typeof el === 'string') el = $(el);
  if (!el) return;
  el.textContent = message;
  el.classList.remove('is-busy', 'is-ok', 'is-err');
  if (kind) el.classList.add(`is-${kind}`);
}

function setTourStatus(message, kind = '') {
  const el = $('tour-status');
  if (!el) return;
  el.textContent = message;
  el.classList.remove('is-busy', 'is-ok', 'is-err');
  if (kind) el.classList.add(`is-${kind}`);
}

function setBusy(btn, busy) {
  if (!btn) return;
  btn.setAttribute('aria-busy', busy ? 'true' : 'false');
  btn.disabled = Boolean(busy);
}

async function api(path, { method = 'GET', body, formData } = {}) {
  const headers = {};
  if (path.startsWith('/api/companion/')) {
    headers['X-Companion-User'] = state.user;
  }
  const opts = { method, headers };
  if (formData) {
    opts.body = formData;
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(path, opts);
  const ct = res.headers.get('content-type') || '';
  let data;
  if (ct.includes('application/json')) {
    data = await res.json();
  } else {
    data = await res.text();
  }
  if (!res.ok) {
    let detail = data;
    if (data && typeof data === 'object' && data.detail) {
      detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    }
    const err = new Error(String(detail || `HTTP ${res.status}`));
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

function pretty(value) {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function roleLabel(role, fallbackLabel) {
  return ROLE_LABELS[role] || fallbackLabel || role || '待核实';
}

function roleBadge(role, fallbackLabel) {
  const cls = ROLE_BADGE[role] || 'badge-grey';
  return `<span class="badge ${cls}">${esc(roleLabel(role, fallbackLabel))}</span>`;
}

/** Read a version list from the loaded event detail. */
function versionsOf(detail) {
  return Array.isArray(detail?.event_versions) ? detail.event_versions : [];
}

function findITHomeVersion(detail) {
  return versionsOf(detail).find((v) => String(v.up_to_source_name || '').includes('IT之家')) || null;
}

function findVersionByRevision(detail, revision) {
  if (!revision) return null;
  return versionsOf(detail).find((v) => v.revision_id === revision || v.version_id === revision) || null;
}

// ---------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------
function switchView(view, { focus = false } = {}) {
  const views = ['briefing', 'reader', 'qa', 'audit'];
  if (!views.includes(view)) view = 'briefing';
  state.activeView = view;
  for (const name of views) {
    const section = $(`view-${name}`);
    if (section) section.hidden = name !== view;
    const tab = $(`tab-${name}`);
    if (tab) {
      const selected = name === view;
      tab.setAttribute('aria-selected', selected ? 'true' : 'false');
      tab.tabIndex = selected ? 0 : -1;
      if (selected && focus) tab.focus();
    }
  }
  try {
    history.replaceState(null, '', `#${view}`);
  } catch { /* ignore */ }
  if (view === 'qa') {
    updateQaEventLabel();
    renderQaBanner();
  }
  if (view === 'audit' && !state.evalSummary) {
    loadEvalSummary().catch(() => {});
  }
}

function initTabs() {
  const tabs = Array.from(document.querySelectorAll('.tab-btn'));
  tabs.forEach((tab, idx) => {
    tab.addEventListener('click', () => switchView(tab.dataset.view));
    tab.addEventListener('keydown', (ev) => {
      if (ev.key !== 'ArrowRight' && ev.key !== 'ArrowLeft') return;
      ev.preventDefault();
      const nextIdx = ev.key === 'ArrowRight' ? (idx + 1) % tabs.length : (idx - 1 + tabs.length) % tabs.length;
      const next = tabs[nextIdx];
      switchView(next.dataset.view, { focus: true });
    });
  });
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------
async function loadHealth() {
  const container = $('health-chips');
  try {
    const health = await api('/health');
    state.health = health;
    const chips = [];
    chips.push(`<span class="chip">openJiuwen ${esc(health.openjiuwen_version || 'unknown')}</span>`);
    chips.push(`<span class="chip">语料 ${esc(health.event_count)} 事件 · 截至 ${esc(fmtTime(health.data_as_of))}</span>`);
    chips.push(`<span class="chip">记忆 ${esc(String(health.memory_backend || '').replace('sqlite+openjiuwen.', 'SQLite+openJiuwen.'))}</span>`);
    chips.push('<span class="chip">不存正文 content_text</span>');
    if (health.llm_configured) {
      if (health.llm_execution_mode === 'openjiuwen_live_llm') {
        chips.push(`<span class="chip chip-live">live LLM · ${esc(health.llm?.model || 'subq')}</span>`);
      } else if (health.llm_execution_mode === 'openjiuwen_test_model') {
        chips.push('<span class="chip chip-warn">openjiuwen_test_model（确定性测试模型）</span>');
      } else {
        chips.push(`<span class="chip chip-ok">LLM ${esc(health.llm_execution_mode)}</span>`);
      }
    } else {
      chips.push('<span class="chip chip-warn">Q&amp;A 未配置 SUBQ_API_KEY（fail-closed 503）</span>');
    }
    container.innerHTML = chips.join('');
  } catch (err) {
    container.innerHTML = `<span class="chip chip-warn">健康检查失败：${esc(err.message)}</span>`;
  }
  renderQaBanner();
}

// ---------------------------------------------------------------------------
// Events + Reader
// ---------------------------------------------------------------------------
async function loadEvents() {
  const data = await api('/api/companion/events?limit=100');
  state.events = data.events || [];
  const select = $('event-select');
  const prev = state.selectedEventId;
  const preferred = state.events.find((e) => e.id === DEFAULT_EVENT_ID)
    ? DEFAULT_EVENT_ID
    : (state.events[0]?.id || '');
  if (!state.events.some((e) => e.id === prev)) state.selectedEventId = preferred;
  select.innerHTML = state.events.map((ev) => (
    `<option value="${esc(ev.id)}"${ev.id === state.selectedEventId ? ' selected' : ''}>` +
    `${esc(ev.title)}（${esc(ev.report_count)} 篇 · ${esc(ev.category || '综合')}）</option>`
  )).join('');
}

async function loadEventDetail(eventId) {
  const detail = await api(`/api/companion/events/${encodeURIComponent(eventId)}`);
  state.eventDetail = detail;
  renderVersionSelect(detail);
  updateQaEventLabel();
  return detail;
}

function renderVersionSelect(detail) {
  const select = $('version-select');
  const versions = versionsOf(detail);
  if (!versions.length) {
    select.innerHTML = '<option value="">暂无版本快照</option>';
    return;
  }
  const lastReadRev = state.annotate?.diff?.last_read_revision || '';
  let selected = versions.find((v) => v.revision_id === lastReadRev);
  if (!selected) {
    if (detail.id === DEFAULT_EVENT_ID) {
      selected = findITHomeVersion(detail) || versions[versions.length - 1];
    } else {
      selected = versions[Math.min(versions.length - 1, Math.max(0, Math.floor(versions.length * 0.4)))];
    }
  }
  select.innerHTML = versions.map((v) => (
    `<option value="${esc(v.up_to_report_id)}" data-rev="${esc(v.revision_id)}"${v.up_to_report_id === selected.up_to_report_id ? ' selected' : ''}>` +
    `读到第 ${esc(v.rev_index)}/${esc(versions.length)} 篇 · ${esc(v.up_to_source_name)} · ${esc(fmtTime(v.timestamp))}（共 ${esc(v.report_count)} 篇）</option>`
  )).join('');
}

function selectedVersion() {
  const select = $('version-select');
  if (!select || !state.eventDetail) return null;
  const rid = select.value;
  return versionsOf(state.eventDetail).find((v) => v.up_to_report_id === rid) || null;
}

async function loadAnnotation(eventId = state.selectedEventId) {
  const res = await api(`/api/companion/annotate/${encodeURIComponent(eventId)}?max_annotations=3`);
  state.annotate = res;
  renderReader();
  return res;
}

function renderReader() {
  const detail = state.eventDetail;
  const ann = state.annotate;
  const articleEl = $('reader-article');
  if (!detail || !ann) return;

  // 1) Real backend-rendered semantic HTML (<small>/<ins>/<sup> + preserved reports)
  articleEl.innerHTML = ann.html || '<p class="muted">暂无标注 HTML</p>';
  const rawEl = $('reader-raw');
  if (rawEl) rawEl.textContent = pretty(ann);

  // 2) Diff summary
  const diff = ann.diff || {};
  const statusMeta = STATUS_META[diff.status] || { label: diff.status || '未知', cls: 'badge-grey' };
  const diffRows = [
    ['差分状态', `<span class="badge ${statusMeta.cls}">${esc(statusMeta.label)}</span>`],
    ['上次读到', diff.last_read_source ? esc(diff.last_read_source) : '<span class="muted">未读（尚无游标）</span>'],
    ['上次阅读时间', diff.last_read_at ? esc(fmtTime(diff.last_read_at)) : '—'],
    ['已读版本边界', diff.read_up_to_report_id ? `<code>${esc(diff.read_up_to_report_id)}</code>` : '—'],
    ['已读报道数', esc((diff.read_report_ids || []).length)],
    ['已读后新增报道', esc((diff.new_report_ids || []).length)],
    ['新增事实', esc((diff.new_facts || []).length)],
    ['更正', esc((diff.corrections || []).length)],
    ['口径提示', esc((diff.caveats || []).length)],
    ['未计入旧事实', esc((diff.excluded_already_read || []).length)],
  ];
  if (diff.unchanged_summary) {
    diffRows.push(['说明', esc(diff.unchanged_summary)]);
  }
  $('reader-diff-summary').innerHTML = diffRows.map(([k, v]) => (
    `<div class="kv-row"><span class="kv-key">${esc(k)}</span><span class="kv-val">${v}</span></div>`
  )).join('');

  // 3) Annotation cards
  const anns = ann.annotations || [];
  const kindLabel = { already_read: '已读旧事实 · &lt;small&gt;', new_fact: '新增事实 · &lt;ins&gt;', caveat: '口径提示 · &lt;sup&gt;' };
  const cardsEl = $('reader-annotations-cards');
  if (!anns.length) {
    cardsEl.innerHTML = '<p class="muted">本次未生成标注（可能尚无可核验的新增/已读差异）。全部报道仍完整保留。</p>';
  } else {
    cardsEl.innerHTML = anns.map((a) => {
      const url = safeUrl(a.source_url);
      const link = url !== '#' ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(a.source_name || '来源')}</a>` : esc(a.source_name || '来源');
      return `<div class="ann-card kind-${esc(a.kind)}">
        <div class="ann-card-head">
          <span class="badge ${a.kind === 'already_read' ? 'badge-grey' : a.kind === 'new_fact' ? 'badge-amber' : 'badge-red'}">${kindLabel[a.kind] || esc(a.kind)}</span>
          ${a.note ? `<span class="muted">${esc(a.note)}</span>` : ''}
        </div>
        <div class="ann-card-body">${esc(a.text)}</div>
        <div class="fact-meta">evidence_id: <code>${esc(a.evidence_id)}</code> · ${link}</div>
      </div>`;
    }).join('');
  }

  // 4) Harness rail R1-R4 badge with real counters
  const rail = ann.rail_trace || {};
  const reports = detail.reports || [];
  const preserved = ann.report_ids_preserved || [];
  const r1ok = Boolean(ann.all_reports_preserved) && preserved.length === reports.length &&
    reports.every((r) => preserved.includes(r.id));
  const blockedAnn = Number(rail.blocked_annotations || 0);
  const truncated = Number(rail.truncated_annotations || 0);
  const violations = Array.isArray(rail.violations) ? rail.violations : [];
  const r2ok = blockedAnn === 0 && anns.every((a) => a.evidence_id && /^https?:\/\//i.test(a.source_url || ''));
  const r3ok = Number(ann.annotation_count || anns.length) <= Number(ann.max_annotations || 3) && anns.length <= 3;
  const noPrivateLeak = !JSON.stringify(ann).toLowerCase().includes('content_text') && violations.filter((v) => String(v).startsWith('R4')).length === 0;
  const hookTotal = ['before_invoke_count', 'after_invoke_count', 'before_model_call_count', 'after_model_call_count', 'before_tool_call_count', 'after_tool_call_count']
    .reduce((sum, key) => sum + Number(rail[key] || 0), 0);
  $('reader-rail-badge').innerHTML = `
    <div class="rail-rule ${r1ok ? '' : 'is-violated'}"><strong>R1</strong><span>${r1ok ? `全部 ${reports.length} 篇报道完整保留（不隐藏、不删除）` : '报道保留校验失败'}</span></div>
    <div class="rail-rule ${r2ok ? '' : 'is-violated'}"><strong>R2</strong><span>每条标注均含有效 evidence_id + http(s) 来源；被拦截未引证标注 ${blockedAnn} 条</span></div>
    <div class="rail-rule ${r3ok ? '' : 'is-violated'}"><strong>R3</strong><span>标注上限 ≤ 3：当前 ${ann.annotation_count ?? anns.length}/${ann.max_annotations ?? 3} 条，截断 ${truncated} 条</span></div>
    <div class="rail-rule ${noPrivateLeak ? '' : 'is-violated'}"><strong>R4</strong><span>${noPrivateLeak ? '未泄露私有 content_text' : '检测到 R4 违规，请检查 rail_trace'}</span></div>
    <div class="rail-counters">
      <div class="rail-counter"><b>${esc(rail.rail_class || 'CompanionHarnessRail')}</b>rail_class</div>
      <div class="rail-counter"><b>${esc(rail.rail_registered_on || '确定性标注路径')}</b>注册对象</div>
      <div class="rail-counter"><b>${esc(hookTotal)}</b>ReAct 生命周期 hooks</div>
      <div class="rail-counter"><b>${esc(violations.length)}</b>violations</div>
    </div>
    <p class="muted" style="margin:0;font-size:.75rem">${hookTotal === 0
      ? '本接口为确定性 annotate 路径，仅调用 Rail.enforce_annotations；ReActAgent 生命周期钩子计数在「事件追问」实证面板中真实展示。'
      : '已捕获本请求的真实 AgentRail 生命周期钩子计数。'}</p>
  `;

  // 5) Enriched chronological report list (all reports preserved)
  const readSet = new Set(diff.read_report_ids || []);
  const sortedReports = [...reports].sort((a, b) => {
    const pa = a.published || '9999';
    const pb = b.published || '9999';
    if (pa !== pb) return pa < pb ? -1 : 1;
    return String(a.id).localeCompare(String(b.id));
  });
  $('reader-reports').innerHTML = sortedReports.map((rep) => {
    const role = rep.source_role || 'unconfirmed';
    const url = safeUrl(rep.url);
    const isRead = readSet.has(rep.id);
    return `<div class="report-item ${isRead ? 'is-read' : 'is-new'}" data-report-id="${esc(rep.id)}">
      <div class="report-item-title"><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(rep.title || rep.id)}</a></div>
      <div class="report-item-meta">
        ${roleBadge(role, rep.role_label)}
        <span class="badge ${isRead ? 'badge-grey' : 'badge-amber'}">${isRead ? '已读版本内' : '已读后报道'}</span>
        <span>${esc(rep.source_name || '未知来源')}</span>
        <span>${esc(fmtTime(rep.published))}</span>
        ${rep.cite_num ? `<span>cite #${esc(rep.cite_num)}</span>` : ''}
      </div>
      <div class="report-item-link"><a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(rep.url)}</a></div>
    </div>`;
  }).join('');

  // 6) Memory trace
  const memEl = $('reader-memory-trace');
  if (memEl) {
    memEl.textContent = (ann.memory_trace && ann.memory_trace.length)
      ? pretty(ann.memory_trace)
      : '本次调用未返回额外 memory_trace（可能记忆引擎已就绪、无读取动作）。';
  }
}

async function markRead(eventId, version, readAtOverride) {
  if (!version) throw new Error('请选择要标记已读的版本');
  const readAt = readAtOverride || (eventId === DEFAULT_EVENT_ID && String(version.up_to_source_name).includes('IT之家')
    ? IT_HOME_READ_AT
    : (version.timestamp || new Date().toISOString()));
  const result = await api('/api/companion/read', {
    method: 'POST',
    body: {
      event_id: eventId,
      up_to_report_id: version.up_to_report_id,
      seen_revision: version.revision_id,
      up_to_source_name: version.up_to_source_name,
      source_name: version.up_to_source_name,
      read_at: readAt,
    },
  });
  return result;
}

function describeMarkRead(res, version) {
  const diff = res.diff || {};
  const newCount = (diff.new_facts || []).length;
  const corr = (diff.corrections || []).length;
  const excl = (diff.excluded_already_read || []).length;
  return `已标记读到「${version?.up_to_source_name || ''}」${fmtTime(version?.timestamp)}（${version?.report_count ?? '?'} 篇）` +
    ` · 游标写入 openJiuwen LongTermMemory · 读后新增事实 ${newCount} / 更正 ${corr} / 未计入旧事实 ${excl}`;
}

async function onMarkReadClick() {
  const btn = $('btn-mark-read');
  const version = selectedVersion();
  if (!version) { setStatus('reader-status', '请先选择事件与版本', 'err'); return; }
  setBusy(btn, true);
  setStatus('reader-status', '正在写入已读游标…', 'busy');
  try {
    const res = await markRead(state.selectedEventId, version);
    setStatus('reader-status', describeMarkRead(res, version), 'ok');
    await loadAnnotation(state.selectedEventId);
    await loadBriefing();
    toast('已写入已读游标并刷新增量简报');
  } catch (err) {
    setStatus('reader-status', `标记失败：${err.message}`, 'err');
  } finally {
    setBusy(btn, false);
  }
}

async function onEventSelectChange() {
  const select = $('event-select');
  state.selectedEventId = select.value;
  state.annotate = null;
  setStatus('reader-status', '正在加载事件投影与标注…', 'busy');
  try {
    await loadEventDetail(state.selectedEventId);
    await loadAnnotation(state.selectedEventId);
    setStatus('reader-status', `已加载：${state.eventDetail.title}（${state.eventDetail.reports.length} 篇报道）`, 'ok');
  } catch (err) {
    setStatus('reader-status', `加载失败：${err.message}`, 'err');
  }
}

// ---------------------------------------------------------------------------
// Briefing
// ---------------------------------------------------------------------------
function factsListHtml(facts, emptyText = '') {
  if (!facts || !facts.length) return emptyText ? `<p class="muted">${esc(emptyText)}</p>` : '';
  return `<ul class="fact-list">${facts.map((f) => factRowHtml(f)).join('')}</ul>`;
}

function factRowHtml(f) {
  const badges = [];
  if (f.is_correction) badges.push('<span class="badge badge-red">更正</span>');
  if (f.is_self_reported) badges.push('<span class="badge badge-amber">自报口径</span>');
  if (f.is_caveat) badges.push('<span class="badge badge-amber">口径提示</span>');
  const url = safeUrl(f.source_url);
  const src = url !== '#'
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(f.source_name || '来源')}</a>`
    : esc(f.source_name || '来源');
  return `<li class="${f.is_correction ? 'correction' : ''} ${f.is_caveat ? 'caveat' : ''}">` +
    `${esc(f.text)} ${badges.join(' ')}` +
    `<span class="fact-meta"> — ${src}${f.published_at ? ` · ${esc(fmtTime(f.published_at))}` : ''}</span></li>`;
}

function primarySourcesHtml(sources) {
  if (!sources || !sources.length) return '<span class="muted">暂无公开主来源投影</span>';
  return sources.map((s) => {
    const url = safeUrl(s.url);
    const label = s.is_primary ? '一手来源' : '最早报道（未确认一手）';
    return `<a class="badge ${s.is_primary ? 'badge-primary' : 'badge-grey'}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)} · ${esc(s.source_name || '来源')}</a>`;
  }).join(' ');
}

function excludedFoldHtml(entry) {
  const count = Number(entry.excluded_already_read_count || 0);
  const items = entry.top_excluded_already_read || [];
  if (count <= 0 && !items.length) return '';
  const rows = items.map((f) => {
    const url = safeUrl(f.source_url);
    const src = url !== '#' ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(f.source_name || '来源')}</a>` : esc(f.source_name || '来源');
    return `<div class="excluded-item">${esc(f.text)} <span class="reason">未计入原因：${esc(f.exclusion_reason === 'in_read_report' ? '位于已读报道内' : (f.reason || f.exclusion_reason || '已读旧事实'))} · ${src} · ${esc(fmtTime(f.published_at))}</span></div>`;
  }).join('');
  return `<details class="fold">
    <summary>未计入：你已读过的旧事实（${esc(count)} 条）</summary>
    <div class="excluded-list">${rows || '<div class="excluded-item">已读报道内的事实均已折叠，不计入增量。</div>'}</div>
  </details>`;
}

function renderBriefing(data) {
  const statsEl = $('briefing-stats');
  statsEl.innerHTML = [
    ['事件总数（R1 全保留）', data.total_events, ''],
    ['已读后新增事实', data.new_fact_count, 'is-accent'],
    ['读后更正', data.correction_count, 'is-gold'],
    ['口径提示', data.caveat_count, 'is-teal'],
    ['未计入已读旧事实', data.excluded_already_read_count, ''],
  ].map(([label, value, cls]) => (
    `<div class="stat ${cls}"><span class="stat-label">${esc(label)}</span><span class="stat-value">${esc(value ?? 0)}</span></div>`
  )).join('');

  const entries = data.entries || [];
  const updated = entries.filter((e) => e.status === 'updated_since_read' || e.status === 'corrected_since_read');
  const fresh = entries.filter((e) => e.status === 'new_event');
  const unchanged = entries.filter((e) => e.status === 'unchanged_since_read');
  $('briefing-user-label').textContent = `用户：${data.user_id}`;
  $('count-updated').textContent = String(updated.length);
  $('count-new').textContent = String(fresh.length);
  $('count-unchanged').textContent = String(unchanged.length);

  const updatedEl = $('briefing-updated');
  if (!updated.length) {
    updatedEl.innerHTML = '<div class="brief-card status-unchanged"><p class="brief-summary">当前用户尚无「已读后新增/更正」事件。点击上方「模拟小林 11-06 读完 IT之家」体验增量简报，或切换到未读新事件。</p></div>';
  } else {
    updatedEl.innerHTML = updated.map((entry) => {
      const meta = STATUS_META[entry.status] || { label: entry.status, cls: 'badge-grey' };
      return `<article class="brief-card status-${entry.status === 'corrected_since_read' ? 'corrected' : 'updated'}" data-event-id="${esc(entry.event_id)}">
        <h4 class="brief-title"><a href="#reader" class="brief-open" data-event-id="${esc(entry.event_id)}">${esc(entry.title)}</a></h4>
        <div class="brief-meta">
          <span class="badge ${meta.cls}">${esc(meta.label)}</span>
          <span class="badge badge-grey">${esc(entry.category || '综合')}</span>
          <span>上次读到：${esc(entry.last_read_source || '—')} · ${esc(fmtTime(entry.last_read_at))}</span>
          ${entry.cursor_invalidated ? '<span class="badge badge-red">游标已失效并复核</span>' : ''}
        </div>
        <div class="brief-meta">新增 ${esc(entry.new_fact_count)} · 更正 ${esc(entry.correction_count)} · 口径 ${esc(entry.caveat_count)} · 未计入旧事实 ${esc(entry.excluded_already_read_count)}</div>
        ${factsListHtml(entry.top_new_facts, entry.top_corrections && entry.top_corrections.length ? '' : '没有新的实质事实。')}
        ${entry.top_corrections && entry.top_corrections.length ? `<div class="fact-meta">读后更正：</div>${factsListHtml(entry.top_corrections)}` : ''}
        ${entry.top_caveats && entry.top_caveats.length ? `<div class="fact-meta">口径/更正提示：</div>${factsListHtml(entry.top_caveats)}` : ''}
        <div class="brief-meta"><span class="kv-key">公开主来源：</span>${primarySourcesHtml(entry.primary_sources)}</div>
        ${excludedFoldHtml(entry)}
        <div class="brief-actions">
          <button class="btn btn-secondary btn-sm brief-open" type="button" data-event-id="${esc(entry.event_id)}">查看原文标注</button>
          <button class="btn btn-ghost btn-sm brief-ask" type="button" data-event-id="${esc(entry.event_id)}">追问出处</button>
        </div>
      </article>`;
    }).join('');
  }

  const newEl = $('briefing-new');
  if (!fresh.length) {
    newEl.innerHTML = '<div class="brief-card status-unchanged"><p class="brief-summary">没有未读新事件。</p></div>';
  } else {
    newEl.innerHTML = fresh.map((entry) => {
      const meta = STATUS_META[entry.status] || { label: entry.status, cls: 'badge-grey' };
      return `<article class="brief-card status-new" data-event-id="${esc(entry.event_id)}">
        <h4 class="brief-title"><a href="#reader" class="brief-open" data-event-id="${esc(entry.event_id)}">${esc(entry.title)}</a></h4>
        <div class="brief-meta">
          <span class="badge ${meta.cls}">${esc(meta.label)}</span>
          <span class="badge badge-grey">${esc(entry.category || '综合')}</span>
          <span>${esc(fmtTime(entry.latest_report_at || entry.news_time))}</span>
        </div>
        <p class="brief-summary">${esc(entry.summary || '')}</p>
        ${factsListHtml((entry.top_new_facts || []).slice(0, 3))}
        ${entry.top_corrections && entry.top_corrections.length ? `<div class="fact-meta">读后更正：</div>${factsListHtml(entry.top_corrections.slice(0, 2))}` : ''}
        ${entry.top_caveats && entry.top_caveats.length ? `<div class="fact-meta">口径提示：</div>${factsListHtml(entry.top_caveats.slice(0, 2))}` : ''}
        <div class="brief-meta"><span class="kv-key">公开主来源：</span>${primarySourcesHtml(entry.primary_sources)}</div>
        ${excludedFoldHtml(entry)}
        <div class="brief-actions">
          <button class="btn btn-secondary btn-sm brief-open" type="button" data-event-id="${esc(entry.event_id)}">阅读与标注</button>
          <button class="btn btn-ghost btn-sm brief-ask" type="button" data-event-id="${esc(entry.event_id)}">追问出处</button>
        </div>
      </article>`;
    }).join('');
  }

  const unchangedEl = $('briefing-unchanged');
  if (!unchanged.length) {
    unchangedEl.innerHTML = '<div class="brief-card status-unchanged"><p class="brief-summary">所有事件均有新进展或未读。</p></div>';
  } else {
    unchangedEl.innerHTML = unchanged.map((entry) => (
      `<article class="brief-card status-unchanged" data-event-id="${esc(entry.event_id)}">
        <h4 class="brief-title"><a href="#reader" class="brief-open" data-event-id="${esc(entry.event_id)}">${esc(entry.title)}</a></h4>
        <div class="brief-meta">
          <span class="badge badge-grey">无新进展</span>
          <span>上次读到：${esc(entry.last_read_source || '—')} · ${esc(fmtTime(entry.last_read_at))}</span>
        </div>
        <p class="brief-summary">${esc(entry.summary || '相比已读版本暂无新增实质事实，原文仍保留在信息流。')}</p>
        <div class="brief-meta">未计入旧事实 ${esc(entry.excluded_already_read_count)} 条 · ${primarySourcesHtml(entry.primary_sources)}</div>
        <div class="brief-actions">
          <button class="btn btn-ghost btn-sm brief-open" type="button" data-event-id="${esc(entry.event_id)}">仍查看原文</button>
        </div>
      </article>`
    )).join('');
  }

  const alertEl = $('briefing-alert');
  alertEl.hidden = true;

  const memEl = $('briefing-memory-trace');
  if (memEl) {
    memEl.textContent = (data.memory_trace && data.memory_trace.length)
      ? pretty(data.memory_trace.slice(0, 30)) + (data.memory_trace.length > 30 ? `\n… 共 ${data.memory_trace.length} 条 trace` : '')
      : '本次 briefing 没有返回 memory_trace（可能所有游标均未命中读取日志）。';
  }

  // Bind open/ask buttons
  document.querySelectorAll('#view-briefing .brief-open').forEach((btn) => {
    btn.addEventListener('click', async (ev) => {
      ev.preventDefault();
      const eid = btn.dataset.eventId;
      await openEventInReader(eid);
    });
  });
  document.querySelectorAll('#view-briefing .brief-ask').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const eid = btn.dataset.eventId;
      await ensureEventSelected(eid);
      switchView('qa');
      $('qa-input')?.focus();
    });
  });
}

async function loadBriefing() {
  const alertEl = $('briefing-alert');
  try {
    const data = await api('/api/companion/briefing?limit=100');
    renderBriefing(data);
    return data;
  } catch (err) {
    alertEl.hidden = false;
    alertEl.className = 'callout callout-err';
    alertEl.textContent = `加载简报失败：${err.message}`;
    return null;
  }
}

async function ensureEventSelected(eventId) {
  if (!eventId) return;
  if (state.selectedEventId === eventId && state.eventDetail?.id === eventId) return;
  state.selectedEventId = eventId;
  const select = $('event-select');
  if (select && Array.from(select.options).some((o) => o.value === eventId)) select.value = eventId;
  await loadEventDetail(eventId);
  await loadAnnotation(eventId);
}

async function openEventInReader(eventId) {
  switchView('reader');
  setStatus('reader-status', '正在加载事件与语义标注…', 'busy');
  try {
    await ensureEventSelected(eventId);
    setStatus('reader-status', `当前事件：${state.eventDetail.title} · ${state.eventDetail.reports.length} 篇报道全部保留`, 'ok');
  } catch (err) {
    setStatus('reader-status', `加载失败：${err.message}`, 'err');
  }
}

// ---------------------------------------------------------------------------
// Q&A
// ---------------------------------------------------------------------------
function updateQaEventLabel() {
  const el = $('qa-event-label');
  if (!el) return;
  const title = state.eventDetail?.title || state.selectedEventId || '未选择事件';
  el.textContent = `当前事件：${title}`;
}

function renderQaBanner() {
  const el = $('qa-llm-banner');
  if (!el) return;
  const health = state.health;
  if (!health) { el.hidden = true; return; }
  el.hidden = false;
  if (health.llm_configured) {
    if (health.llm_execution_mode === 'openjiuwen_live_llm') {
      el.className = 'callout callout-ok';
      el.innerHTML = `<strong>Q&amp;A 运行模式：<code>openjiuwen_live_llm</code></strong> — 已配置 <code>SUBQ_API_KEY</code>，通过真实 openJiuwen <code>Model</code> 调用 <code>${esc(health.llm?.model || 'subq/subq-savant-1.4')}</code>（使用记录写入隔离 ledger）。`;
    } else if (health.llm_execution_mode === 'openjiuwen_test_model') {
      el.className = 'callout callout-warn';
      el.innerHTML = '<strong>Q&amp;A 运行模式：<code>openjiuwen_test_model</code></strong> — 当前服务端注入的是确定性 openJiuwen 测试模型（用于离线自动化测试/演示），<strong>不是真实 LLM</strong>；下方实证面板会如实标注。';
    } else {
      el.className = 'callout callout-info';
      el.textContent = `当前 Q&A 运行模式：${health.llm_execution_mode}`;
    }
  } else {
    el.className = 'callout callout-warn';
    el.innerHTML = `<strong>Q&amp;A 当前不可用（fail-closed 503）</strong>：服务端未设置 <code>SUBQ_API_KEY</code>，且未注入测试模型，因此系统拒绝伪造 LLM 输出。请设置环境变量 <code>SUBQ_API_KEY</code> 后重启服务即可启用真实 <code>subq/subq-savant-1.4</code> 追问；<strong>今日简报、阅读标注、OPML 体检、记忆导出/清除均无需密钥，可正常使用</strong>。`;
  }
}

function citationBadge(qa, sentence) {
  const cites = qa.citations || [];
  let idx = cites.findIndex((c) => c.evidence_id === sentence.evidence_id && c.source_url === sentence.source_url);
  if (idx < 0) idx = cites.findIndex((c) => c.evidence_id === sentence.evidence_id);
  if (idx < 0) return { idx: -1, html: '' };
  const c = cites[idx];
  const url = safeUrl(c.source_url);
  return {
    idx,
    html: `<a class="qa-cite" href="${esc(url)}" target="_blank" rel="noopener noreferrer" title="${esc(c.source_name || '来源')} · ${esc(c.title || '')}">[${idx + 1}]</a>`,
  };
}

function renderAssistantMessage(qa) {
  const mode = qa.execution_mode || 'unknown';
  const modeBadge = mode === 'openjiuwen_live_llm'
    ? '<span class="badge badge-primary">openjiuwen_live_llm · 实时 LLM</span>'
    : '<span class="badge badge-amber">openjiuwen_test_model · 确定性测试模型</span>';
  const sentences = qa.sentences || [];
  const cites = qa.citations || [];
  const audit = qa.team_audit || {};
  const consensus = audit.consensus || {};
  let body = '';
  if (sentences.length) {
    body = sentences.map((s) => {
      const cite = citationBadge(qa, s);
      const role = roleBadge(s.source_role, s.source_role_label);
      return `<p class="qa-sentence">${esc(s.text)} ${cite.html} <span class="fact-meta">${role} ${esc(s.source_name || '')} · ${esc(fmtTime(s.published_at))}</span></p>`;
    }).join('');
  } else {
    body = `<p class="qa-sentence">${esc(qa.answer || '基于当前可核验证据，无法确认该问题，已按 fail-closed 规则拒答。')}</p>`;
  }
  const citationsHtml = cites.length ? `<div class="qa-citations"><strong>证据引用：</strong>${cites.map((c, i) => {
    const url = safeUrl(c.source_url);
    return `<div>[${i + 1}] ${roleBadge(c.source_role, c.source_role_label)} <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(c.title || c.source_name || url)}</a> <span class="muted">(${esc(c.source_name || '')} · ${esc(fmtTime(c.published_at))} · <code>${esc(c.evidence_id)}</code>)</span></div>`;
  }).join('')}</div>` : '';
  const abstentions = qa.abstentions || [];
  const absHtml = abstentions.length ? `<details class="fold"><summary>被共识门丢弃的候选句（${abstentions.length} 条）</summary>${abstentions.map((a) => (
    `<div class="excluded-item">${esc(a.text)}<span class="reason">原因：${esc((a.reasons || []).join('；'))}</span></div>`
  )).join('')}</details>` : '';
  return `<div class="qa-msg-head">
      ${modeBadge}
      <span class="badge badge-teal">workflow ${esc(audit.workflow_state || '—')}</span>
      <span class="badge badge-grey">保留 ${esc(consensus.kept_count ?? sentences.length)} / 丢弃 ${esc(consensus.dropped_count ?? abstentions.length)}</span>
      <span class="muted">event: <code>${esc(qa.event_id || '—')}</code></span>
    </div>
    ${body}
    ${citationsHtml}
    ${absHtml}
    <div class="brief-actions">
      <button class="btn btn-ghost btn-sm qa-show-audit" type="button">查看本次 openJiuwen 实证</button>
    </div>`;
}

function renderQaThread() {
  const threadEl = $('qa-thread');
  if (!threadEl) return;
  if (!state.qaThread.length) {
    threadEl.innerHTML = '<div class="qa-msg system">点击上方预设问题或输入自定义问题开始追问。每个保留句都会附带可点击的来源证据；没有证据的句子会被 Verifier/Critic 二元共识门丢弃。</div>';
    return;
  }
  threadEl.innerHTML = state.qaThread.map((msg, idx) => {
    if (msg.role === 'user') {
      return `<div class="qa-msg user"><div class="qa-msg-head"><span>你</span></div><div>${esc(msg.text)}</div></div>`;
    }
    if (msg.role === 'system') {
      return `<div class="qa-msg system">${esc(msg.text)}</div>`;
    }
    return `<div class="qa-msg assistant" data-msg-index="${idx}">${renderAssistantMessage(msg.qa)}</div>`;
  }).join('');
  threadEl.querySelectorAll('.qa-show-audit').forEach((btn) => {
    btn.addEventListener('click', () => {
      const holder = btn.closest('[data-msg-index]');
      const idx = Number(holder?.dataset.msgIndex);
      const msg = state.qaThread[idx];
      if (msg?.qa) renderAuditPanel(msg.qa);
      $('qa-audit-panel')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    });
  });
}

function renderAuditPanel(qa) {
  const panel = $('qa-audit-panel');
  if (!panel) return;
  const audit = qa.team_audit || {};
  const mode = qa.execution_mode || audit.execution_mode || 'unknown';
  const modeBadge = mode === 'openjiuwen_live_llm'
    ? '<span class="badge badge-primary">openjiuwen_live_llm · SUBQ 实时 LLM</span>'
    : '<span class="badge badge-amber">openjiuwen_test_model · 确定性测试模型（非真实 LLM）</span>';
  const steps = audit.steps || [];
  const toolCalls = audit.tool_calls || [];
  const candidates = audit.candidate_sentences || [];
  const rails = audit.rails || {};
  const consensus = audit.consensus || {};
  const agentCards = audit.agent_cards || [];

  const stepsHtml = steps.map((s) => (
    `<div class="step-item"><b>${esc(s.stage)}</b> · ${esc(s.actor)} · ${esc(s.framework)} · ${esc(s.summary || '')} <span class="muted">${s.duration_ms != null ? `(${esc(s.duration_ms)} ms)` : ''}</span></div>`
  )).join('') || '<div class="muted">无 steps</div>';

  const toolsHtml = toolCalls.length ? toolCalls.map((t) => (
    `<div class="step-item"><span class="badge badge-blue">${esc(t.agent)}</span> → <code>${esc(t.tool)}</code> <span class="muted">${esc(t.observed_by || '')}</span></div>`
  )).join('') : '<div class="muted">未观察到工具调用</div>';

  const candRows = candidates.map((c) => {
    const ver = c.verifier || {};
    const cri = c.critic || {};
    return `<tr>
      <td class="num">${esc(c.index)}</td>
      <td>${esc(String(c.text || '').slice(0, 120))}${String(c.text || '').length > 120 ? '…' : ''}<br><span class="muted"><code>${esc(c.evidence_id || '')}</code></span></td>
      <td>${esc(ver.verdict || '—')}<br><span class="muted">${esc(ver.reason || '')}</span></td>
      <td>${esc(cri.verdict || '—')}<br><span class="muted">${esc(cri.reason || '')}</span></td>
      <td><span class="badge ${c.kept ? 'badge-green' : 'badge-red'}">${c.kept ? '保留 kept' : '丢弃 dropped'}</span></td>
    </tr>`;
  }).join('') || '<tr><td colspan="5" class="muted">没有候选句</td></tr>';

  const railRows = Object.entries(rails).map(([agent, r]) => (
    `<tr>
      <td><strong>${esc(agent)}</strong><br><span class="muted">${esc(r.rail_registered_on || '')}</span></td>
      <td class="num">${esc(r.before_invoke_count)}/${esc(r.after_invoke_count)}</td>
      <td class="num">${esc(r.before_model_call_count)}/${esc(r.after_model_call_count)}</td>
      <td class="num">${esc(r.before_tool_call_count)}/${esc(r.after_tool_call_count)}</td>
      <td>${esc((r.tool_calls_observed || []).join(', ') || '—')}</td>
      <td>${esc((r.violations || []).length)}</td>
    </tr>`
  )).join('') || '<tr><td colspan="6" class="muted">无 rails 数据</td></tr>';

  const cardsRows = agentCards.map((a) => (
    `<div class="step-item"><strong>${esc(a.name || a.id)}</strong> <span class="muted">(${esc(a.id)})</span><br>工具：${esc((a.registered_tools || []).join(', ') || '—')} · rail: <code>${esc(a.rail_class || '—')}</code> → ${esc(a.rail_registered_on || '—')}</div>`
  )).join('');

  panel.innerHTML = `
    <div class="audit-section">
      ${modeBadge}
      <p class="muted" style="margin:4px 0 0">${mode === 'openjiuwen_live_llm'
        ? '真实 openJiuwen 运行时调用 SUBQ 模型；以下均为服务端真实返回数据。'
        : '由确定性 openJiuwen 测试模型驱动真实 ReActAgent / Workflow / Rail 运行时；不是真实 LLM 输出，如实标注。'}</p>
    </div>
    <div class="audit-section">
      <h4>Workflow 编排</h4>
      <div class="kv-list">
        <div class="kv-row"><span class="kv-key">workflow</span><span class="kv-val"><code>${esc(audit.workflow_id || '—')}</code> · ${esc(audit.workflow_state || '—')}</span></div>
        <div class="kv-row"><span class="kv-key">共识门</span><span class="kv-val">${esc(consensus.gate || '—')} · kept ${esc(consensus.kept_count ?? '—')} / dropped ${esc(consensus.dropped_count ?? '—')}</span></div>
      </div>
      <div class="step-list">${stepsHtml}</div>
    </div>
    <div class="audit-section">
      <h4>Agents 与注册工具</h4>
      <div class="step-list">${cardsRows || '<div class="muted">无 agent_cards</div>'}</div>
    </div>
    <div class="audit-section">
      <h4>工具调用（真实 LocalFunction tools）</h4>
      <div class="step-list">${toolsHtml}</div>
    </div>
    <div class="audit-section">
      <h4>Verifier / Critic 逐句裁决</h4>
      <div class="table-wrap"><table class="audit-table">
        <thead><tr><th>#</th><th>候选句</th><th>Verifier</th><th>Critic</th><th>共识</th></tr></thead>
        <tbody>${candRows}</tbody>
      </table></div>
    </div>
    <div class="audit-section">
      <h4>CompanionHarnessRail 生命周期钩子计数</h4>
      <div class="table-wrap"><table class="audit-table">
        <thead><tr><th>Agent / Rail</th><th>invoke 前/后</th><th>model 前/后</th><th>tool 前/后</th><th>观察到的工具</th><th>违规</th></tr></thead>
        <tbody>${railRows}</tbody>
      </table></div>
    </div>
    <div class="audit-section">
      <h4>LongTermMemory / 会话记忆 trace</h4>
      <div class="trace-box">${esc(pretty(qa.memory_trace || []))}</div>
    </div>
    <details class="fold">
      <summary>原始 Q&amp;A 响应 JSON</summary>
      <pre class="code-box">${esc(pretty(qa))}</pre>
    </details>
  `;
}

async function askQuestion(question) {
  const q = String(question || '').trim();
  if (!q) return;
  state.qaThread.push({ role: 'user', text: q });
  renderQaThread();
  const sendBtn = $('qa-send');
  setBusy(sendBtn, true);
  try {
    const qa = await api('/api/companion/qa', {
      method: 'POST',
      body: {
        question: q,
        event_id: state.selectedEventId,
        conversation_id: state.qaConversationId,
      },
    });
    state.lastQaErrorStatus = null;
    state.qaThread.push({ role: 'assistant', qa });
    renderQaThread();
    renderAuditPanel(qa);
    return qa;
  } catch (err) {
    state.lastQaErrorStatus = err.status || 0;
    let msg = `追问失败（HTTP ${err.status || '?'}）：${err.message}`;
    if (err.status === 503) {
      msg = `Q&A 未配置 SUBQ_API_KEY（HTTP 503 fail-closed）：${err.message}。系统拒绝伪造答案；请设置 SUBQ_API_KEY 后重试，或继续使用简报/标注/OPML 体检。`;
    } else {
      msg += '。服务端已配置模型但调用失败，系统未伪造任何答案；请检查 SUBQ_API_KEY / SUBQ_MODEL / 网络后重试。';
    }
    state.qaThread.push({ role: 'system', text: msg });
    renderQaThread();
    toast(err.status === 503 ? 'Q&A 未配置密钥，已 fail-closed 503' : `追问失败（HTTP ${err.status || '?'}）`, true);
    return null;
  } finally {
    setBusy(sendBtn, false);
  }
}

function initQa() {
  const form = $('qa-form');
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const input = $('qa-input');
    const q = input.value;
    if (!q.trim()) return;
    input.value = '';
    await askQuestion(q);
  });
  document.querySelectorAll('.qa-preset').forEach((btn) => {
    btn.addEventListener('click', () => askQuestion(btn.dataset.q));
  });
}

// ---------------------------------------------------------------------------
// OPML Audit
// ---------------------------------------------------------------------------
async function loadSampleOpml({ autoRun = false } = {}) {
  const statusEl = $('opml-status');
  try {
    setStatus(statusEl, '正在加载内置示例 OPML…', 'busy');
    const res = await fetch('/api/companion/sample-opml');
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const xml = await res.text();
    $('opml-text').value = xml;
    $('opml-file').value = '';
    setStatus(statusEl, `已加载内置示例 OPML（${xml.length} 字符，data/sample_feeds.opml）`, 'ok');
    if (autoRun) await runOpmlAudit();
    return xml;
  } catch (err) {
    setStatus(statusEl, `加载示例 OPML 失败：${err.message}`, 'err');
    return null;
  }
}

function ratingCell(metric) {
  if (metric.rating === 'rated') {
    return `<span class="badge badge-green">已评价</span><br><span class="muted">${esc(metric.note || '')}</span>`;
  }
  if (metric.rating === 'insufficient_sample') {
    return `<span class="badge badge-amber">低样本：只列出、不评价</span><br><span class="muted">${esc(metric.note || '')}</span>`;
  }
  return `<span class="badge badge-grey">窗口内未匹配</span><br><span class="muted">${esc(metric.note || '')}</span>`;
}

function renderOpmlResult(data) {
  $('opml-summary').innerHTML = [
    ['订阅源数量', data.feed_count, 'is-teal'],
    ['去重重复源', data.duplicates_removed, ''],
    [`近 ${data.window_days ?? 30} 天匹配数合计`, data.total_match_count, 'is-accent'],
    ['样本量合计', data.total_sample_size, ''],
    [`低样本阈值 min_sample`, data.min_sample, ''],
  ].map(([label, value, cls]) => (
    `<div class="stat ${cls}"><span class="stat-label">${esc(label)}</span><span class="stat-value">${esc(value ?? 0)}</span></div>`
  )).join('');

  const metrics = data.metrics || [];
  if (!metrics.length) {
    $('opml-results').innerHTML = '<p class="muted">没有可体检的订阅源（请检查 OPML 是否包含 http(s) xmlUrl）。</p>';
  } else {
    $('opml-results').innerHTML = `<table class="data-table">
      <thead><tr>
        <th>订阅源</th><th>域名</th><th class="num">近 ${esc(data.window_days ?? 30)} 天匹配数<br><span class="muted">match_count</span></th>
        <th class="num">样本量<br><span class="muted">sample_size</span></th><th class="num">首发滞后中位数（分钟）</th><th>状态与说明</th>
      </tr></thead>
      <tbody>${metrics.map((m) => {
        const examples = (m.examples || []).length ? `<details class="fold"><summary>示例（${m.examples.length}）</summary>${m.examples.map((ex) => (
          `<div class="excluded-item"><a href="${esc(safeUrl(ex.url))}" target="_blank" rel="noopener noreferrer">${esc(ex.event_title || ex.event_id)}</a><span class="reason">${esc(ex.source_name || '')} · ${esc(fmtTime(ex.published))} · 滞后 ${esc(ex.lag_minutes)} 分钟</span></div>`
        )).join('')}</details>` : '';
        const lag = m.median_lag_minutes == null ? '—' : `${esc(m.median_lag_minutes)} 分钟`;
        return `<tr>
          <td><strong>${esc(m.feed_title)}</strong><br><span class="muted report-item-link">${esc(m.feed_url)}</span></td>
          <td><code>${esc(m.domain)}</code></td>
          <td class="num">${esc(m.match_count)}</td>
          <td class="num">${esc(m.sample_size)}</td>
          <td class="num">${lag}</td>
          <td>${ratingCell(m)}${examples}</td>
        </tr>`;
      }).join('')}</tbody>
    </table>`;
  }

  const warnings = data.warnings || [];
  const fold = $('opml-warnings-fold');
  fold.hidden = warnings.length === 0;
  $('opml-warnings').textContent = warnings.length ? warnings.join('\n') : '（无警告）';
}

async function runOpmlAudit() {
  const statusEl = $('opml-status');
  const btn = $('btn-run-opml');
  const fileInput = $('opml-file');
  const xmlText = $('opml-text').value;
  const windowDays = Number($('opml-window').value || 30);
  const minSample = Number($('opml-minsample').value || 3);
  if ((!fileInput.files || !fileInput.files.length) && !xmlText.trim()) {
    setStatus(statusEl, '请先上传 OPML 文件、粘贴 XML，或点击「加载内置示例 OPML」', 'err');
    return null;
  }
  setBusy(btn, true);
  setStatus(statusEl, '正在对照公开语料体检 OPML 订阅源…', 'busy');
  try {
    let data;
    if (fileInput.files && fileInput.files.length) {
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      fd.append('window_days', String(windowDays));
      fd.append('min_sample', String(minSample));
      data = await api('/api/companion/opml-audit', { method: 'POST', formData: fd });
    } else {
      data = await api('/api/companion/opml-audit', {
        method: 'POST',
        body: { opml_xml: xmlText, window_days: windowDays, min_sample: minSample },
      });
    }
    renderOpmlResult(data);
    setStatus(statusEl, `体检完成：${data.feed_count} 个订阅源，匹配合计 ${data.total_match_count} 篇 / 样本量 ${data.total_sample_size}，去重 ${data.duplicates_removed} 个重复源。`, 'ok');
    return data;
  } catch (err) {
    setStatus(statusEl, `体检失败：${err.message}`, 'err');
    return null;
  } finally {
    setBusy(btn, false);
  }
}

// ---------------------------------------------------------------------------
// Memory privacy + sync
// ---------------------------------------------------------------------------
async function loadMemory() {
  const statusEl = $('memory-status');
  try {
    setStatus(statusEl, '正在读取 openJiuwen LongTermMemory…', 'busy');
    const data = await api('/api/companion/memory/export');
    state.memoryData = data;
    renderMemory(data);
    setStatus(statusEl, `已读取：游标 ${(data.cursors || []).length} 条 · 笔记 ${(data.notes || []).length} 条 · 消息 ${(data.history_messages || []).length} 条`, 'ok');
    return data;
  } catch (err) {
    setStatus(statusEl, `读取记忆失败：${err.message}`, 'err');
    return null;
  }
}

function renderMemory(data) {
  $('memory-overview').innerHTML = [
    ['用户', data.user_id],
    ['记忆后端', data.backend?.name || '—'],
    ['SQLite 路径', data.backend?.db_path || '—'],
    ['导出时间', fmtTime(data.exported_at)],
    ['游标数量', (data.cursors || []).length],
    ['变量条目', Object.keys(data.variables || {}).length],
    ['Episodic 笔记', (data.notes || []).length],
    ['历史消息', (data.history_messages || []).length],
  ].map(([k, v]) => `<div class="kv-row"><span class="kv-key">${esc(k)}</span><span class="kv-val">${esc(v)}</span></div>`).join('');

  const cursors = data.cursors || [];
  $('memory-cursors').innerHTML = cursors.length
    ? `<table class="data-table"><thead><tr><th>event_id</th><th>来源</th><th>读到报道</th><th class="num">已读报道数</th><th class="num">已见事实数</th><th>revision</th><th>read_at</th></tr></thead><tbody>${cursors.map((c) => (
      `<tr><td><code>${esc(c.event_id)}</code></td><td>${esc(c.source_name || '—')}</td><td><code>${esc(c.up_to_report_id || '—')}</code></td><td class="num">${esc((c.seen_report_ids || []).length)}</td><td class="num">${esc((c.seen_facts || []).length)}</td><td><code>${esc(String(c.seen_revision || '').slice(0, 26))}</code></td><td>${esc(fmtTime(c.read_at))}</td></tr>`
    )).join('')}</tbody></table>`
    : '<p class="muted">当前用户没有任何已读游标。</p>';

  const notes = data.notes || [];
  $('memory-notes').innerHTML = notes.length ? notes.map((n) => (
    `<div class="note-item"><div class="note-meta">${esc(n.mem_id)} · ${esc(n.type)} · ${esc(fmtTime(n.timestamp))}</div><div>${esc(n.content)}</div></div>`
  )).join('') : '<p class="muted">暂无 episodic 问答笔记。</p>';

  const messages = data.history_messages || [];
  $('memory-messages').innerHTML = messages.length ? messages.map((m) => (
    `<div class="note-item"><div class="note-meta">${esc(m.role)} · session ${esc(m.session_id || '—')} · ${esc(fmtTime(m.timestamp))}</div><div>${esc(String(m.content || '').slice(0, 300))}</div></div>`
  )).join('') : '<p class="muted">暂无问答历史消息。</p>';

  $('memory-trace').textContent = pretty(data.memory_trace || []);
}

async function exportMemoryDownload() {
  try {
    const data = await api('/api/companion/memory/export');
    state.memoryData = data;
    renderMemory(data);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `companion-memory-${data.user_id}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus('memory-status', '已导出 JSON 文件（浏览器下载）', 'ok');
    toast('已导出个人记忆 JSON');
  } catch (err) {
    setStatus('memory-status', `导出失败：${err.message}`, 'err');
  }
}

async function clearAllMemory() {
  const statusEl = $('memory-status');
  try {
    setStatus(statusEl, '正在清除当前用户全部 openJiuwen 记忆…', 'busy');
    const data = await api('/api/companion/memory', { method: 'DELETE' });
    setStatus(statusEl, `已清除：变量 ${data.deleted_variables} · 消息 ${data.deleted_messages} · 笔记 ${data.deleted_notes}`, 'ok');
    toast('已清除当前用户全部记忆');
    await loadMemory();
    await loadBriefing();
    if (state.eventDetail) await loadAnnotation(state.selectedEventId);
  } catch (err) {
    setStatus(statusEl, `清除失败：${err.message}`, 'err');
  }
}

async function prepareSyncPayload() {
  try {
    let detail = state.eventDetail;
    if (!detail || detail.id !== DEFAULT_EVENT_ID) {
      detail = await api(`/api/companion/events/${DEFAULT_EVENT_ID}`);
    }
    const version = findITHomeVersion(detail) || versionsOf(detail).slice(-1)[0];
    if (!version) throw new Error('该事件没有版本快照');
    const payload = {
      version: 'auratracer-reading-v1',
      cursors: [{
        event_id: detail.id,
        seen_revision: version.revision_id,
        seen_report_ids: version.report_ids,
        up_to_report_id: version.up_to_report_id,
        up_to_source_name: version.up_to_source_name,
        source_name: version.up_to_source_name,
        read_at: IT_HOME_READ_AT,
      }],
    };
    $('sync-payload').value = JSON.stringify(payload, null, 2);
    setStatus('sync-status', '已生成示例同步载荷（GPT-6 Cyber · IT之家 11-06）；勾选同意后点击同步。', 'ok');
  } catch (err) {
    setStatus('sync-status', `生成载荷失败：${err.message}`, 'err');
  }
}

async function runSync() {
  const statusEl = $('sync-status');
  const consent = $('sync-consent').checked;
  let payload;
  try {
    payload = JSON.parse($('sync-payload').value || '{}');
  } catch (err) {
    setStatus(statusEl, `同步载荷不是合法 JSON：${err.message}`, 'err');
    return;
  }
  try {
    setStatus(statusEl, consent ? '正在同步主站已读记录…' : '未勾选同意，正在验证服务端 fail-closed 校验…', 'busy');
    const res = await api('/api/companion/read/sync', {
      method: 'POST',
      body: { consent, payload },
    });
    setStatus(statusEl, `同步成功：导入 ${res.imported_count} 条，跳过 ${res.skipped.length} 条（需显式 consent=true）。`, 'ok');
    toast(`已同步 ${res.imported_count} 条主站已读`);
    await loadMemory();
    await loadBriefing();
    if (state.eventDetail) await loadAnnotation(state.selectedEventId);
  } catch (err) {
    setStatus(statusEl, `同步被拒绝/失败：${err.message}`, 'err');
  }
}

// ---------------------------------------------------------------------------
// Evaluation summary
// ---------------------------------------------------------------------------
function renderEvalSummary(report) {
  const el = $('eval-summary-card');
  if (!el) return;
  const ds = report.dataset || {};
  const th = report.thresholds || {};
  const test = report.splits?.test || {};
  const train = report.splits?.train || {};
  const tb = test.baseline?.metrics || {};
  const tt = test.tuned?.metrics || {};
  const names = ['match_accuracy', 'substantive_false_dup_rate', 'correction_miss_rate', 'repeat_open_reduction'];
  const labels = {
    match_accuracy: 'URL/标题事件匹配准确率',
    substantive_false_dup_rate: '实质进展误判为重复率',
    correction_miss_rate: '更正漏报率',
    repeat_open_reduction: '重复打开次数降低率',
  };
  const rows = names.map((name) => {
    const b = tb[name] || {};
    const t = tt[name] || {};
    const dir = b.higher_is_better === false ? '↓ 越低越好' : '↑ 越高越好';
    const delta = (Number(t.value || 0) - Number(b.value || 0));
    return `<tr>
      <td><strong>${esc(labels[name] || name)}</strong><br><code>${esc(name)}</code></td>
      <td>${esc(dir)}</td>
      <td class="num">${esc(b.value ?? '—')}</td>
      <td class="num">${esc(t.value ?? '—')}</td>
      <td class="num">${delta >= 0 ? '+' : ''}${esc(delta.toFixed(4))}</td>
    </tr>`;
  }).join('');
  const counts = tt.match_accuracy ? `
    <ul class="fact-list">
      <li>匹配正确：${esc(tt.match_accuracy.correct)}/${esc(tt.match_accuracy.total)}（baseline ${esc(tb.match_accuracy?.correct)}/${esc(tb.match_accuracy?.total)}）</li>
      <li>实质进展误判为重复/弃答：${esc(tt.substantive_false_dup_rate.errors)}/${esc(tt.substantive_false_dup_rate.substantive_cases)}（baseline ${esc(tb.substantive_false_dup_rate?.errors)}/${esc(tb.substantive_false_dup_rate?.substantive_cases)}）</li>
      <li>更正漏报：${esc(tt.correction_miss_rate.misses)}/${esc(tt.correction_miss_rate.correction_cases)}（baseline ${esc(tb.correction_miss_rate?.misses)}/${esc(tb.correction_miss_rate?.correction_cases)}）</li>
      <li>重复打开降低率由真实 diff/cursor 抑制输出计算：suppressed_total ${esc(tt.repeat_open_reduction?.suppressed_total)} / surfaced_total ${esc(tt.repeat_open_reduction?.surfaced_total)}（baseline ${esc(tb.repeat_open_reduction?.suppressed_total)}/${esc(tb.repeat_open_reduction?.surfaced_total)}）</li>
    </ul>` : '';

  el.innerHTML = `
    <div class="eval-grid">
      <div class="eval-stat"><span class="label">评测数据集</span><span class="value">${esc(ds.case_count ?? '—')} 条</span><span class="muted">train ${esc(ds.train_cases)} / test ${esc(ds.test_cases)}</span></div>
      <div class="eval-stat"><span class="label">按 event_id 零泄漏划分</span><span class="value">${ds.event_id_overlap && ds.event_id_overlap.length === 0 ? '0 重叠' : '检查'}</span><span class="muted">train ${esc(ds.train_event_count)} 事件 / test ${esc(ds.test_event_count)} 事件</span></div>
      <div class="eval-stat"><span class="label">Test 综合表现（baseline → tuned）</span><span class="value">${esc(test.baseline?.composite_goodness ?? '—')} → ${esc(test.tuned?.composite_goodness ?? '—')}</span><span class="muted">Δ ${esc(report.test_summary?.improvement ?? '—')}</span></div>
      <div class="eval-stat"><span class="label">评测器</span><span class="value" style="font-size:.78rem;word-break:break-word">metric_evaluator</span><span class="muted">${esc(report.evaluator?.class || '')}</span></div>
    </div>
    <div class="eval-table-wrap">
      <table class="data-table">
        <thead><tr><th>指标</th><th>方向</th><th class="num">Test Baseline</th><th class="num">Test Tuned</th><th class="num">Δ</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
    ${counts}
    <details class="fold" open>
      <summary>阈值（仅 train 网格搜索，test 未参与选择）</summary>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th>阈值</th><th class="num">Baseline</th><th class="num">Tuned</th></tr></thead>
        <tbody>${Object.keys(th.baseline || {}).map((k) => (
          `<tr><td><code>${esc(k)}</code></td><td class="num">${esc(th.baseline[k])}</td><td class="num">${esc(th.tuned?.[k])}</td></tr>`
        )).join('')}</tbody>
      </table></div>
      <p class="eval-note">网格候选数 ${esc(report.tuning?.candidates_evaluated)} · 选择依据 <code>${esc(report.tuning?.selection_basis)}</code> · <code>test_used_for_tuning=${esc(report.tuning?.test_used_for_tuning)}</code></p>
    </details>
    <details class="fold">
      <summary>标注协议、train 指标与上游说明</summary>
      <p class="eval-note"><strong>数据集来源：</strong>${esc(ds.annotation_protocol?.grounding || '')}</p>
      <p class="eval-note"><strong>划分策略：</strong>${esc(ds.annotation_protocol?.split_policy || '')}</p>
      <ul class="fact-list">${(report.upstream_notes || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
      <p class="eval-note">Train composite: baseline ${esc(train.baseline?.composite_goodness)} → tuned ${esc(train.tuned?.composite_goodness)}；Test failure count: ${esc(test.tuned?.failure_count ?? 0)}。</p>
    </details>
  `;
}

async function loadEvalSummary() {
  const el = $('eval-summary-card');
  try {
    const report = await api('/api/companion/eval-summary');
    state.evalSummary = report;
    renderEvalSummary(report);
    return report;
  } catch (err) {
    if (el) {
      el.innerHTML = `<div class="callout callout-err">无法加载评测摘要：${esc(err.message)}<br>请先运行 <code>.venv/Scripts/python.exe scripts/run_eval_rsi.py</code> 生成 <code>data/eval_report.json</code>。</div>`;
    }
    return null;
  }
}

// ---------------------------------------------------------------------------
// Judge Quick-Tour actions
// ---------------------------------------------------------------------------
async function resetUserMemory() {
  const res = await api('/api/companion/memory', { method: 'DELETE' });
  return res;
}

async function actionSimulateRead() {
  await ensureEventSelected(DEFAULT_EVENT_ID);
  const version = findITHomeVersion(state.eventDetail);
  if (!version) throw new Error('未找到 IT之家 版本快照');
  const res = await markRead(DEFAULT_EVENT_ID, version, IT_HOME_READ_AT);
  await loadAnnotation(DEFAULT_EVENT_ID);
  await loadBriefing();
  return { res, version };
}

async function actionResetMemory() {
  const res = await resetUserMemory();
  await loadBriefing();
  await loadMemory().catch(() => {});
  if (state.eventDetail?.id === DEFAULT_EVENT_ID) await loadAnnotation(DEFAULT_EVENT_ID).catch(() => {});
  return res;
}

async function actionAskSource() {
  await ensureEventSelected(DEFAULT_EVENT_ID);
  switchView('qa');
  const q = '51% 的提升靠谱吗？';
  const qa = await askQuestion(q);
  return qa;
}

async function actionSampleOpml() {
  switchView('audit');
  const xml = await loadSampleOpml();
  if (!xml) return null;
  return runOpmlAudit();
}

async function actionFullTour() {
  if (state.tourBusy) return;
  state.tourBusy = true;
  const btn = $('tour-full');
  setBusy(btn, true);
  const log = [];
  const pushLog = (text) => { log.push(text); setTourStatus(log.join(' → '), 'busy'); };
  try {
    // 0) Reset current demo user's memory so judges see the "unread -> read" loop.
    pushLog('⓪ 重置当前体验用户已读记忆');
    await resetUserMemory();
    await loadBriefing();
    switchView('briefing');
    await delay(450);
    pushLog('① 查看未读简报（21 事件全部保留）');

    // 1) Open GPT-6 Cyber in reader and mark read up to IT之家 11-06.
    await openEventInReader(DEFAULT_EVENT_ID);
    const version = findITHomeVersion(state.eventDetail) || versionsOf(state.eventDetail).slice(-1)[0];
    const readRes = await markRead(DEFAULT_EVENT_ID, version, IT_HOME_READ_AT);
    pushLog(`② 标记已读 IT之家 11-06（${version?.rev_index ?? '?'}/${versionsOf(state.eventDetail).length} 篇，新增 ${(readRes.diff?.new_facts || []).length} 条事实）`);
    await delay(450);

    // 2) Show incremental briefing + reader annotations.
    await loadBriefing();
    switchView('briefing');
    await delay(900);
    await openEventInReader(DEFAULT_EVENT_ID);
    await loadAnnotation(DEFAULT_EVENT_ID);
    pushLog('③ 查看增量简报与 <small>/<ins>/<sup> 标注（≤3 处）');
    await delay(900);

    // 3) Ask a grounded question.
    switchView('qa');
    await delay(300);
    pushLog('④ 追问出处：51% 的提升靠谱吗？');
    const qa = await askQuestion('51% 的提升靠谱吗？');
    if (!qa) {
      if (state.lastQaErrorStatus === 503) {
        pushLog('④ Q&A 未配置 SUBQ_API_KEY，已按 fail-closed 返回 503（未伪造答案）');
      } else {
        pushLog(`④ Q&A 模型调用失败（HTTP ${state.lastQaErrorStatus || '?'}），未伪造答案`);
      }
    } else {
      pushLog(`④ 已返回逐句引证答案（保留 ${qa.sentences?.length || 0} 句，execution_mode=${qa.execution_mode}）`);
    }
    await delay(700);

    // 4) OPML audit using the built-in sample.
    switchView('audit');
    await delay(250);
    pushLog('⑤ 上传/加载示例 OPML 并体检');
    const opml = await actionSampleOpml();
    if (opml) {
      const ithome = (opml.metrics || []).find((m) => m.domain === 'ithome.com');
      pushLog(`⑤ 完成：${opml.feed_count} 源，匹配合计 ${opml.total_match_count}，ithome.com ${ithome ? `${ithome.match_count} 匹配 / 样本 ${ithome.sample_size}` : ''}`);
    }
    setTourStatus(`完整闭环完成：${log.join(' → ')}`, 'ok');
    toast('完整闭环演示完成');
  } catch (err) {
    setTourStatus(`完整闭环中断：${err.message}（已完成：${log.join(' → ') || '无'}）`, 'err');
    toast(`演示中断：${err.message}`, true);
  } finally {
    state.tourBusy = false;
    setBusy(btn, false);
  }
}

function bindButtons() {
  $('apply-user').addEventListener('click', async () => {
    const raw = $('user-input').value.trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(raw)) {
      toast('用户 ID 仅允许 1-64 位字母/数字/_.-', true);
      return;
    }
    state.user = raw;
    toast(`已切换体验用户：${raw}`);
    state.qaThread = [];
    renderQaThread();
    await loadBriefing();
    await loadAnnotation(state.selectedEventId).catch(() => {});
    await loadMemory().catch(() => {});
  });

  $('btn-refresh-briefing').addEventListener('click', async () => {
    setBusy($('btn-refresh-briefing'), true);
    try {
      await loadBriefing();
      toast('简报已刷新');
    } finally {
      setBusy($('btn-refresh-briefing'), false);
    }
  });

  $('event-select').addEventListener('change', onEventSelectChange);
  $('btn-refresh-annotate').addEventListener('click', async () => {
    setBusy($('btn-refresh-annotate'), true);
    try {
      await loadAnnotation(state.selectedEventId);
      setStatus('reader-status', '已刷新语义标注', 'ok');
    } catch (err) {
      setStatus('reader-status', `刷新失败：${err.message}`, 'err');
    } finally {
      setBusy($('btn-refresh-annotate'), false);
    }
  });
  $('btn-mark-read').addEventListener('click', onMarkReadClick);

  $('btn-load-sample-opml').addEventListener('click', () => loadSampleOpml());
  $('btn-run-opml').addEventListener('click', () => runOpmlAudit());

  $('btn-memory-refresh').addEventListener('click', () => loadMemory());
  $('btn-memory-export').addEventListener('click', exportMemoryDownload);
  $('btn-memory-clear').addEventListener('click', clearAllMemory);
  $('btn-sync-prepare').addEventListener('click', prepareSyncPayload);
  $('btn-sync-run').addEventListener('click', runSync);

  $('tour-full').addEventListener('click', actionFullTour);
  $('tour-read').addEventListener('click', async () => {
    const btn = $('tour-read');
    setBusy(btn, true);
    setTourStatus('正在模拟小林 11-06 读完 IT之家…', 'busy');
    try {
      const { res, version } = await actionSimulateRead();
      setTourStatus(describeMarkRead(res, version), 'ok');
      toast('已模拟读到 IT之家 11-06，并刷新增量简报');
    } catch (err) {
      setTourStatus(`模拟已读失败：${err.message}`, 'err');
    } finally {
      setBusy(btn, false);
    }
  });
  $('tour-reset').addEventListener('click', async () => {
    const btn = $('tour-reset');
    setBusy(btn, true);
    setTourStatus('正在重置当前用户已读记忆…', 'busy');
    try {
      const res = await actionResetMemory();
      setTourStatus(`已重置：清除变量 ${res.deleted_variables} · 消息 ${res.deleted_messages} · 笔记 ${res.deleted_notes}`, 'ok');
      toast('已重置已读记忆');
    } catch (err) {
      setTourStatus(`重置失败：${err.message}`, 'err');
    } finally {
      setBusy(btn, false);
    }
  });
  $('tour-ask').addEventListener('click', async () => {
    const btn = $('tour-ask');
    setBusy(btn, true);
    setTourStatus('正在打开事件追问并提问出处…', 'busy');
    try {
      const qa = await actionAskSource();
      if (qa) {
        setTourStatus('追问完成：已展示逐句引证与 openJiuwen 实证面板', 'ok');
      } else if (state.lastQaErrorStatus === 503) {
        setTourStatus('追问返回 503（未配置 SUBQ_API_KEY，fail-closed，未伪造答案）', 'err');
      } else {
        setTourStatus(`追问失败（HTTP ${state.lastQaErrorStatus || '?'}）：模型调用不可用，详见问答区提示`, 'err');
      }
    } catch (err) {
      setTourStatus(`追问失败：${err.message}`, 'err');
    } finally {
      setBusy(btn, false);
    }
  });
  $('tour-opml').addEventListener('click', async () => {
    const btn = $('tour-opml');
    setBusy(btn, true);
    setTourStatus('正在加载内置示例 OPML 并体检…', 'busy');
    try {
      const opml = await actionSampleOpml();
      setTourStatus(opml ? `OPML 体检完成：${opml.feed_count} 源 / 匹配 ${opml.total_match_count} / 样本 ${opml.total_sample_size}` : 'OPML 体检失败', opml ? 'ok' : 'err');
    } catch (err) {
      setTourStatus(`OPML 体检失败：${err.message}`, 'err');
    } finally {
      setBusy(btn, false);
    }
  });
}

function registerServiceWorker() {
  if (!('serviceWorker' in navigator)) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      /* PWA offline shell is an enhancement; app works normally without it. */
    });
  });
}

// ---------------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------------
async function init() {
  initTabs();
  initQa();
  bindButtons();
  registerServiceWorker();
  renderQaThread();

  const hashView = String(location.hash || '').replace('#', '');
  if (['briefing', 'reader', 'qa', 'audit'].includes(hashView)) {
    switchView(hashView);
  }

  await loadHealth().catch(() => {});
  try {
    await loadEvents();
  } catch (err) {
    toast(`加载事件列表失败：${err.message}`, true);
  }

  // Default to GPT-6 Cyber if present.
  const select = $('event-select');
  if (state.events.some((e) => e.id === DEFAULT_EVENT_ID)) {
    state.selectedEventId = DEFAULT_EVENT_ID;
    if (select) select.value = DEFAULT_EVENT_ID;
  } else if (state.events.length) {
    state.selectedEventId = state.events[0].id;
  }

  // Sequential memory-backed loads (openJiuwen LongTermMemory is a singleton).
  try {
    await loadEventDetail(state.selectedEventId);
    await loadAnnotation(state.selectedEventId);
  } catch (err) {
    setStatus('reader-status', `加载默认事件失败：${err.message}`, 'err');
  }
  await loadBriefing();
  await loadMemory().catch(() => {});
  await loadEvalSummary().catch(() => {});
}

document.addEventListener('DOMContentLoaded', () => {
  init().catch((err) => {
    console.error(err);
    toast(`页面初始化失败：${err.message}`, true);
  });
});
