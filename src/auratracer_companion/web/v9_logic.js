/* 智迹闻 · AuraTracer v9 纯前端交互逻辑（零构建、零 CDN、零 LLM）
 * Kept framework-free so it can be unit-tested directly with Node ESM.
 * Safety: never reads/produces private article bodies (content_text) or API keys.
 */

export const BRIEFING_MAX_IMPORTANT = 40;
export const BRIEFING_MIN_IMPORTANCE = 4;
export const PERCENTILE_MIN_N = 5;

export const SOURCE_FILTER_DEFS = [
  { id: 'all', label: '全部' },
  { id: 'primary', label: '官方一手' },
  { id: 'media', label: '媒体报道' },
  { id: 'community', label: '社区实测' },
];

export const BRIEFING_CADENCES = [
  { id: 'flash', label: '快报' },
  { id: 'daily', label: '日报' },
  { id: 'weekly', label: '周报' },
  { id: 'monthly', label: '月报' },
];

export const BRIEFING_DENSITIES = [
  { id: 'compact', label: '精简' },
  { id: 'expanded', label: '展开' },
];

export const OPP_CATEGORIES = [
  { id: 'all', label: '全部' },
  { id: 'contest', label: '竞赛' },
  { id: 'hackathon', label: '黑客松' },
  { id: 'cfp', label: 'CFP 征稿' },
  { id: 'event', label: '会议与活动' },
  { id: 'compute', label: '算力与资助' },
];

// ---------------------------------------------------------------------------
// Source classification & Scheme A citation pills
// ---------------------------------------------------------------------------
export function sourceCategory(report) {
  const role = String(report?.source_role || report?.role || '').toLowerCase();
  const name = String(report?.source_name || '');
  if (role === 'primary') return 'primary';
  if (role === 'commentary') return 'community';
  if (/^X\s*·/i.test(name) || name.trim().startsWith('@')) return 'community';
  return 'media';
}

export function sourceCategoryCounts(reports) {
  const counts = { all: 0, primary: 0, media: 0, community: 0 };
  for (const rep of reports || []) {
    counts.all += 1;
    counts[sourceCategory(rep)] += 1;
  }
  return counts;
}

export function sourceRoleBadge(report) {
  const cat = sourceCategory(report);
  if (cat === 'primary') return '官方一手';
  if (cat === 'community') return '社区实测';
  return '媒体报道';
}

export function shortPublisher(name) {
  let s = String(name || '').trim();
  if (!s) return '来源';
  s = s.replace(/\s*·\s*/g, '·').replace(/\s+/g, ' ');
  if (/^X·@/.test(s)) {
    const rest = s.slice(3);
    return `X·${Array.from(rest).slice(0, 9).join('')}`;
  }
  if (/^[A-Za-z0-9]/.test(s)) {
    s = s.replace(/\s+(Technology|Tech|News|AI|Blog|Research & Benchmarks)$/i, '');
    return s.length > 12 ? s.slice(0, 12) : s;
  }
  s = s.replace(/·(科技|快讯|资讯|早报|要闻滚动)$/u, '');
  return Array.from(s).slice(0, 4).join('');
}

export function resolveCiteReportIds(cites, reports, evidenceIds = []) {
  const ids = [];
  const reportList = Array.isArray(reports) ? reports : [];
  const byId = new Map(reportList.map((r) => [String(r.id), r]));
  for (const cite of cites || []) {
    if (!cite) continue;
    const rid = typeof cite === 'string'
      ? cite
      : String(cite.report_id || cite.reportId || '');
    if (rid && byId.has(rid) && !ids.includes(rid)) ids.push(rid);
  }
  if (!ids.length && Array.isArray(evidenceIds)) {
    for (const raw of evidenceIds) {
      const prefix = String(raw || '').split(':', 1)[0];
      if (!prefix) continue;
      const hit = reportList.find((r) => (
        String(r.id) === prefix
        || (Array.isArray(r.item_ids) && r.item_ids.includes(prefix))
        || (Array.isArray(r.links) && r.links.some((lk) => lk && String(lk.item_id) === prefix))
      ));
      if (hit && !ids.includes(String(hit.id))) ids.push(String(hit.id));
    }
  }
  return ids;
}

export function resolveCiteEntries(cites, reports, evidenceIds = []) {
  const ids = resolveCiteReportIds(cites, reports, evidenceIds);
  const byId = new Map((reports || []).map((r) => [String(r.id), r]));
  return ids.map((id) => byId.get(id)).filter(Boolean);
}

export function buildCitePillLabel(entries, { singleSource = false } = {}) {
  if (!Array.isArray(entries) || !entries.length) return '';
  const first = shortPublisher(entries[0].source_name);
  if (singleSource) return `来源：${first}`;
  const extra = entries.length - 1;
  return extra > 0 ? `${first} +${extra}` : first;
}

export function reportExcerpt(report) {
  const list = Array.isArray(report?.cited_excerpts) ? report.cited_excerpts : [];
  for (const ex of list) {
    if (typeof ex === 'string' && ex.trim()) return ex.trim();
    if (ex && typeof ex === 'object' && String(ex.text || '').trim()) return String(ex.text).trim();
  }
  if (report && typeof report.summary === 'string' && report.summary.trim()) return report.summary.trim();
  return '';
}

// ---------------------------------------------------------------------------
// Briefing 40-cap & progress helpers (independent from event read cursor)
// ---------------------------------------------------------------------------
export function isImportantEvent(ev) {
  if (!ev || ev.review_state) return false;
  return Number(ev.editorial_importance || 0) >= BRIEFING_MIN_IMPORTANCE;
}

export function selectBriefingImportant(events, { max = BRIEFING_MAX_IMPORTANT } = {}) {
  const all = Array.isArray(events) ? events.filter((e) => e && !e.review_state) : [];
  const important = all.filter(isImportantEvent);
  const cap = Math.max(1, Number(max) || BRIEFING_MAX_IMPORTANT);
  const items = important.slice(0, cap);
  return {
    items,
    cap,
    totalImportant: important.length,
    routineCount: all.length - important.length,
    overflowCount: Math.max(0, important.length - items.length),
    strippedCount: all.length - items.length,
  };
}

export function briefingIssueKey(cadence, issueNo) {
  return `${cadence || 'daily'}-${issueNo || '042'}`;
}

export function briefingProgress(readIds, total) {
  const totalSafe = Math.max(0, Number(total) || 0);
  const readSet = new Set((readIds || []).map(String));
  const readCount = Math.min(totalSafe, readSet.size);
  const pct = totalSafe > 0 ? Math.round((readCount / totalSafe) * 100) : 0;
  return { readCount, total: totalSafe, pct };
}

export function briefingSourcePreview(event) {
  const previews = Array.isArray(event?.source_previews) ? event.source_previews : [];
  const totalPublishers = Math.max(Number(event?.publisher_count || 0), previews.length);
  return { previews, totalPublishers, singleSource: totalPublishers <= 1 };
}

// ---------------------------------------------------------------------------
// Models: benchmark percentile, native-currency cost calculator, BYOK template
// ---------------------------------------------------------------------------
export function benchmarkBadge(row) {
  const n = Number(row?.n);
  if (!Number.isFinite(n) || n < PERCENTILE_MIN_N) {
    return {
      showPercentile: false,
      text: `样本不足 · n=${Number.isFinite(n) ? n : 0}`,
      percentile: null,
    };
  }
  const pct = row?.percentile;
  if (pct == null || !Number.isFinite(Number(pct))) {
    return { showPercentile: false, text: `暂无百分位 · n=${n}`, percentile: null };
  }
  return {
    showPercentile: true,
    text: `第 ${Number(pct)} 百分位 · n=${n}`,
    percentile: Number(pct),
  };
}

function nonNegativeNumber(value, fallback = 0) {
  const num = Number(value);
  if (!Number.isFinite(num) || num < 0) return fallback;
  return num;
}

export function calcMonthlyCost({
  inputPrice,
  outputPrice,
  inputTokens = 0,
  outputTokens = 0,
  dailyCalls = 0,
  days = 30,
} = {}) {
  const inPrice = Number(inputPrice);
  const outPrice = Number(outputPrice);
  if (
    inputPrice == null || outputPrice == null
    || !Number.isFinite(inPrice) || !Number.isFinite(outPrice)
  ) {
    return { ok: false, amount: null, rounded: null, label: '价格待核' };
  }
  const inTok = nonNegativeNumber(inputTokens, 0);
  const outTok = nonNegativeNumber(outputTokens, 0);
  const calls = nonNegativeNumber(dailyCalls, 0);
  const dayCount = nonNegativeNumber(days, 30);
  const rawAmount = ((inTok / 1_000_000) * inPrice + (outTok / 1_000_000) * outPrice) * calls * dayCount;
  const rounded = Math.round(rawAmount * 100) / 100;
  return { ok: true, amount: rounded, rounded, rawAmount, label: null };
}

export function formatNativeMoney(amount, currency = '¥') {
  if (amount == null || !Number.isFinite(Number(amount))) return '价格待核';
  const fixed = Number(amount).toFixed(2);
  const [whole, frac] = fixed.split('.');
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return `${currency}${grouped}.${frac} / 月`;
}

export function compareProviderCosts(providers, calcInputs) {
  const rows = (providers || []).map((p) => {
    const result = calcMonthlyCost({
      inputPrice: p.inputPrice,
      outputPrice: p.outputPrice,
      inputTokens: calcInputs?.inputTokens,
      outputTokens: calcInputs?.outputTokens,
      dailyCalls: calcInputs?.dailyCalls,
      days: calcInputs?.days ?? 30,
    });
    return {
      ...p,
      currency: p.currency || '¥',
      ok: result.ok,
      amount: result.rounded,
      monthlyLabel: result.ok ? formatNativeMoney(result.rounded, p.currency || '¥') : '价格待核',
    };
  });
  rows.sort((a, b) => {
    if (a.ok !== b.ok) return a.ok ? -1 : 1;
    if (a.ok && b.ok && a.amount !== b.amount) return a.amount - b.amount;
    return String(a.name || '').localeCompare(String(b.name || ''));
  });
  return rows;
}

export function buildEnvTemplate({ baseUrl, modelId } = {}) {
  const base = String(baseUrl || 'https://your-provider.example/v1').trim();
  const model = String(modelId || '<YOUR_MODEL_ID>').trim();
  return [
    `OPENAI_BASE_URL=${base}`,
    `OPENAI_MODEL=${model}`,
    'OPENAI_API_KEY=<YOUR_API_KEY>',
  ].join('\n');
}

// ---------------------------------------------------------------------------
// Opportunities hub: countdown, filtering, RFC 5545 .ics export
// ---------------------------------------------------------------------------
export function daysUntilDeadline(deadlineIso, nowMs = Date.now()) {
  if (!deadlineIso) return null;
  const end = new Date(deadlineIso).getTime();
  if (!Number.isFinite(end)) return null;
  // Calendar-day countdown aligned to Beijing display dates: deadline labels are
  // stored as Beijing wall-clock dates whose UTC date part matches the label
  // (e.g. 2026-12-27 24:00 CST == 2026-12-27T16:00:00Z -> label date 12-27).
  const endDate = new Date(end);
  const endDay = Date.UTC(endDate.getUTCFullYear(), endDate.getUTCMonth(), endDate.getUTCDate());
  const bjNow = new Date(nowMs + 8 * 3_600_000);
  const nowDay = Date.UTC(bjNow.getUTCFullYear(), bjNow.getUTCMonth(), bjNow.getUTCDate());
  return Math.round((endDay - nowDay) / 86_400_000);
}

export function countdownInfo(opp, nowMs = Date.now()) {
  if (!opp) return { state: 'unknown', text: '截止待核', days: null };
  if (opp.rolling || !opp.deadline) {
    return { state: 'open', text: opp.rollingLabel || '长期开放', days: null };
  }
  const days = daysUntilDeadline(opp.deadline, nowMs);
  if (days == null) return { state: 'unknown', text: '截止待核', days: null };
  if (days < 0) return { state: 'closed', text: '已截止', days };
  if (days <= 7) return { state: 'urgent', text: `即将截止 · 剩 ${days} 天`, days };
  return { state: 'open', text: `${opp.statusVerb || '可报名'} · 剩 ${days} 天`, days };
}

export function filterOpportunities(opps, { cat = 'all', mode = 'all', deadline = 'all', q = '' } = {}, nowMs = Date.now()) {
  const query = String(q || '').trim().toLowerCase();
  const rows = (opps || []).filter((o) => {
    if (cat !== 'all' && o.cat !== cat) return false;
    if (mode === 'online' && !(o.mode === 'online' || o.mode === 'hybrid')) return false;
    if (mode === 'offline' && !(o.mode === 'offline' || o.mode === 'hybrid')) return false;
    if (deadline === 'long') {
      if (!(o.rolling || !o.deadline)) return false;
    } else if (deadline === '7' || deadline === '30') {
      const days = daysUntilDeadline(o.deadline, nowMs);
      if (days == null || days < 0 || days > Number(deadline)) return false;
    }
    if (query) {
      const hay = `${o.title || ''} ${o.organizer || ''} ${(o.tags || []).join(' ')}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });
  const ts = (o) => (o.rolling || !o.deadline ? Number.POSITIVE_INFINITY : new Date(o.deadline).getTime());
  rows.sort((a, b) => {
    const ta = ts(a);
    const tb = ts(b);
    if (ta !== tb) return ta - tb;
    return String(a.id || '').localeCompare(String(b.id || ''));
  });
  return rows;
}

export function opportunityCategoryCounts(opps) {
  const counts = { all: 0 };
  for (const def of OPP_CATEGORIES) {
    if (def.id !== 'all') counts[def.id] = 0;
  }
  for (const o of opps || []) {
    counts.all += 1;
    if (o && o.cat in counts) counts[o.cat] += 1;
  }
  return counts;
}

function pad2(n) {
  return String(n).padStart(2, '0');
}

export function formatIcsUtc(value) {
  const date = value instanceof Date ? value : new Date(value);
  if (!Number.isFinite(date.getTime())) return '';
  return (
    `${date.getUTCFullYear()}${pad2(date.getUTCMonth() + 1)}${pad2(date.getUTCDate())}`
    + `T${pad2(date.getUTCHours())}${pad2(date.getUTCMinutes())}${pad2(date.getUTCSeconds())}Z`
  );
}

export function escapeIcsText(text) {
  return String(text ?? '')
    .replace(/\\/g, '\\\\')
    .replace(/\r\n|\r|\n/g, '\\n')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,');
}

export function foldIcsLine(line, maxOctets = 75) {
  const enc = new TextEncoder();
  const out = [];
  let current = '';
  let currentBytes = 0;
  let first = true;
  for (const ch of String(line)) {
    const bytes = enc.encode(ch).length;
    const limit = first ? maxOctets : maxOctets - 1; // continuation lines start with a space
    if (current && currentBytes + bytes > limit) {
      out.push(first ? current : ` ${current}`);
      current = '';
      currentBytes = 0;
      first = false;
    }
    current += ch;
    currentBytes += bytes;
  }
  if (current || !out.length) out.push(first ? current : ` ${current}`);
  return out;
}

export function buildIcs(events, { now = new Date(), prodId = '-//AuraTracer Companion//AI Opportunities v9//ZH' } = {}) {
  const stamp = formatIcsUtc(now);
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    `PRODID:${prodId}`,
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
  ];
  for (const ev of events || []) {
    if (!ev) continue;
    const hasDeadline = Boolean(ev.deadline) && Number.isFinite(new Date(ev.deadline).getTime());
    const start = hasDeadline ? new Date(ev.deadline) : new Date(now);
    const end = new Date(start.getTime() + (hasDeadline ? 3_600_000 : 1_800_000));
    const deadlineText = hasDeadline ? (ev.deadlineLabel || ev.deadline) : (ev.rollingLabel || '长期开放');
    const descParts = [
      `主办方：${ev.organizer || '待核'}`,
      `类别：${ev.catLabel || ev.cat || '机会'}`,
      `截止：${deadlineText}`,
      ev.reward ? `奖励：${ev.reward}` : '',
      ev.requirement ? `要求：${ev.requirement}` : '',
      ev.url ? `入口：${ev.url}` : '',
      '（AuraTracer 演示数据 · 请以主办方页面为准）',
    ].filter(Boolean);
    lines.push('BEGIN:VEVENT');
    lines.push(`UID:${escapeIcsText(ev.id || `${stamp}-event`)}@auratracer.demo`);
    lines.push(`DTSTAMP:${stamp}`);
    lines.push(`DTSTART:${formatIcsUtc(start)}`);
    lines.push(`DTEND:${formatIcsUtc(end)}`);
    lines.push(`SUMMARY:${escapeIcsText(`[${ev.catLabel || '机会'}] ${ev.title || ''}`)}`);
    lines.push(`DESCRIPTION:${escapeIcsText(descParts.join('\n'))}`);
    lines.push(`LOCATION:${escapeIcsText(ev.format || ev.modeLabel || ev.mode || '线上')}`);
    if (ev.url && /^https?:\/\//i.test(ev.url)) lines.push(`URL:${ev.url}`);
    lines.push('END:VEVENT');
  }
  lines.push('END:VCALENDAR');
  return lines.map((line) => foldIcsLine(line).join('\r\n')).join('\r\n') + '\r\n';
}
