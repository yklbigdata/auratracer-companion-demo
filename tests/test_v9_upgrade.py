"""v9 UI & interaction upgrade verification (Track 1)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from auratracer_companion.server import create_app
from conftest import assert_no_content_text

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "src" / "auratracer_companion" / "web"
V9_LOGIC = WEB_DIR / "v9_logic.js"
def _resolve_node() -> str | None:
    """Prefer a real node.exe over a .cmd shim (shims break multiline -e args)."""
    cand = shutil.which("node.exe") or shutil.which("node")
    if not cand:
        return None
    if cand.lower().endswith((".cmd", ".bat")):
        try:
            text = Path(cand).read_text(encoding="utf-8", errors="ignore")
            match = re.search(r'"([^"]*node\.exe)"', text, re.I)
            if match and Path(match.group(1)).exists():
                return match.group(1)
        except OSError:
            pass
        alt = shutil.which("node.exe")
        if alt and not alt.lower().endswith((".cmd", ".bat")):
            return alt
    return cand


NODE = _resolve_node()

UNIFIED_BILLING_LINE = (
    "阅读与预置公共缓存问答免费。仅实时追问调用模型："
    "网站默认模型按量计费，自有渠道 BYOK 平台 0 功能费（供应商可能另收费）。"
)


def _assets() -> tuple[str, str, str, str, str]:
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "app.css").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    logic = V9_LOGIC.read_text(encoding="utf-8")
    sw = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    return html, css, js, logic, sw


def _node_json(script: str):
    assert NODE, "node runtime is required for v9_logic execution tests"
    proc = subprocess.run(
        [NODE, "--input-type=module", "-e", script],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    return json.loads(lines[-1])


def _logic_eval(body: str):
    """Run an ESM snippet with `L` bound to the v9_logic module."""
    script = f"import * as L from {json.dumps(V9_LOGIC.as_uri())};\n{body}"
    return _node_json(script)


# ---------------------------------------------------------------------------
# 1. Event detail: Scheme A citations, 信息来源 Sources, mobile sheet, P0-2
# ---------------------------------------------------------------------------
def test_v9_event_detail_scheme_a_sources_filters_and_popover():
    html, css, js, logic, _ = _assets()
    for blob in (html, js, logic):
        assert "参考文献" not in blob
        assert "sup-ref" not in blob
    assert "sup-ref" not in css
    assert "renderCites(" not in js  # legacy [1][2] superscript renderer removed

    # Renamed section + four filter chips with accurate counts
    assert "信息来源 Sources" in js
    for label in ("全部", "官方一手", "媒体报道", "社区实测"):
        assert label in logic
    assert "sourceCategoryCounts" in js
    assert "data-role-filter" in js
    assert "${def.label} ${counts[def.id]}" in js

    # Scheme A baseline-aligned inline publisher pill (22px, no superscript)
    assert "cite-inline" in css and "height: 22px" in css
    assert "vertical-align: baseline" in css
    assert "buildCitePillLabel" in js
    assert "data-cite-pill" in js
    assert "data-cite-reports" in js
    assert "renderFallbackPill" in js
    assert "cite-fallback" in css
    # Single-source degradation text and suppression branches
    assert "仅 1 个来源，暂无独立佐证" in js
    assert "single-source-note" in css
    assert "singleSource ? 'all' : state.roleFilter" in js
    assert "entries.length > 1" in js  # pager hidden for 1/1 single source

    # Desktop anchored popover controls
    for needle in (
        "${idx + 1}/${entries.length}",
        "第 ${idx + 1}/${entries.length} 条",
        "定位来源 ↓",
        "打开原文 ↗",
        "独立摘录字段",
        "非原文正文",
    ):
        assert needle in js
    assert "cite-popover" in html and "cite-popover" in css
    assert "positionCitePopover" in js
    assert "reportExcerpt" in js
    # Never fabricate body text: excerpt helper only touches cited_excerpts / summary
    excerpt_fn = logic.split("export function reportExcerpt", 1)[1].split("// ---", 1)[0]
    assert "cited_excerpts" in excerpt_fn
    assert "content_text" not in excerpt_fn

    # Source locate highlight: 2px cobalt, 1.5s, never moves read cursor
    assert "2px solid var(--cobalt)" in css or "2px var(--cobalt)" in css or "0 0 0 2px var(--cobalt)" in css
    assert "1.5s" in css
    assert "1500" in js
    assert "source-locate" in js and "source-locate" in css

    # Mobile bottom sheet <= 640px with >= 44px touch targets and scroll restore
    assert "matchMedia('(max-width: 640px)')" in js
    assert "本句依据" in js and "全部来源" in js
    assert "cite-sheet" in html and "cite-sheet" in css
    assert "min-height: 44px" in css
    assert "citeSheetScrollY" in js and "window.scrollTo" in js

    # P0-2: citation UI block must not call the read-cursor API or any API at all
    cite_block = js.split("function renderCitePopoverHtml()", 1)[1].split("function bindDossierEvents(", 1)[0]
    cite_code = "\n".join(
        re.sub(r"//.*$", "", ln) for ln in cite_block.splitlines()
    )
    assert "/api/companion/read" not in cite_code
    assert "api(" not in cite_code
    assert "data-set-cursor-report" in js  # explicit cursor button remains


@pytest.mark.skipif(NODE is None, reason="node runtime not installed")
def test_v9_logic_scheme_a_pills_and_single_source_degradation():
    out = _logic_eval(
        """
        const reports = [
          {id:'r1', source_name:'Axios Technology', source_role:'unconfirmed', cited_excerpts:[{text:'Axios excerpt'}]},
          {id:'r2', source_name:'The Verge', source_role:'unconfirmed'},
          {id:'r3', source_name:'X · @AnthropicAI', source_role:'primary'},
          {id:'r4', source_name:'虎嗅', source_role:'commentary'},
          {id:'r5', source_name:'X · @DarioAmodei', source_role:'unconfirmed'},
        ];
        const entries = L.resolveCiteEntries([{num:1, report_id:'r1'}, {num:2, report_id:'r2'}], reports);
        console.log(JSON.stringify({
          multi: L.buildCitePillLabel(entries),
          xAnthropic: L.buildCitePillLabel([{source_name:'X · @AnthropicAI'}, {source_name:'Axios Technology'}]),
          single: L.buildCitePillLabel([{source_name:'Axios Technology'}], {singleSource:true}),
          one: L.buildCitePillLabel([{source_name:'Axios Technology'}]),
          short: L.shortPublisher('Axios Technology'),
          shortX: L.shortPublisher('X · @AnthropicAI'),
          counts: L.sourceCategoryCounts(reports),
          catPrimary: L.sourceCategory(reports[2]),
          catCommunity: L.sourceCategory(reports[3]),
          catXCommunity: L.sourceCategory(reports[4]),
          excerpt: L.reportExcerpt(reports[0]),
          excerptMissing: L.reportExcerpt(reports[1]),
          legacyBracket: /\\[\\d+\\]/.test(L.buildCitePillLabel(entries)),
        }));
        """
    )
    assert out["multi"] == "Axios +1"
    assert out["xAnthropic"] == "X·Anthropic +1"
    assert out["single"] == "来源：Axios"
    assert "+" not in out["single"]
    assert out["one"] == "Axios"
    assert out["short"] == "Axios"
    assert out["shortX"] == "X·Anthropic"
    assert out["counts"] == {"all": 5, "primary": 1, "media": 2, "community": 2}
    assert out["catPrimary"] == "primary"
    assert out["catCommunity"] == "community"
    assert out["catXCommunity"] == "community"
    assert out["excerpt"] == "Axios excerpt"
    assert out["excerptMissing"] == ""
    assert out["legacyBracket"] is False


# ---------------------------------------------------------------------------
# 2. Daily Briefing: important-only 40-cap, toggles, isolated issue progress
# ---------------------------------------------------------------------------
def test_v9_briefing_40_cap_controls_and_isolated_progress():
    html, css, js, logic, _ = _assets()
    assert "BRIEFING_MAX_IMPORTANT = 40" in logic
    assert "BRIEFING_MAX_CAP = BRIEFING_MAX_IMPORTANT" in js
    # Segmented toggles
    for label in ("快报", "日报", "周报", "月报", "精简", "展开"):
        assert label in html or label in logic
        assert label in logic
    assert "data-briefing-cadence" in html and "data-briefing-density" in html
    for needle in (
        "/ 上限 ${sel.cap} 条",
        "硬上限 ${sel.cap} 条",
        "为什么重要",
        "今日头条",
        "焦点必读",
        "其余重要事件",
        "查看全量情报流",
        "常规/低重要度动态未纳入简报",
        "有用",
        "一般",
        "太浅",
        "已读 ${prog.readCount}/${prog.total}",
    ):
        assert needle in js
    assert "selectBriefingImportant" in js
    assert "briefingProgress" in js

    # Independent localStorage key (not the event reading key)
    assert "auratracer-briefing-progress-v1" in js
    assert "BRIEFING_PROGRESS_KEY = 'auratracer-briefing-progress-v1'" in js
    assert "BRIEFING_PROGRESS_KEY" in js
    assert "localStorage" in js
    progress_block = js.split("function loadBriefingProgress()", 1)[1].split("function loadOppSubmissions()", 1)[0]
    assert "READING_KEY" not in progress_block

    # Briefing handlers never move the backend read cursor and never mutate event read state
    brief_block = js.split("function briefingHeadingFor(", 1)[1].split("// Panorama / Topics", 1)[0]
    brief_code = "\n".join(re.sub(r"//.*$", "", ln) for ln in brief_block.splitlines())
    assert "/api/companion/read" not in brief_code
    assert "api(" not in brief_code
    assert "data-set-cursor-report" not in brief_code
    assert "localReading.read" not in brief_code
    assert "本期简报进度已更新" in brief_code


@pytest.mark.skipif(NODE is None, reason="node runtime not installed")
def test_v9_logic_briefing_selection_caps_at_40_and_isolates_progress():
    out = _logic_eval(
        """
        const mk = (i, imp, review) => ({ id: 'e'+i, title: 'T'+i, editorial_importance: imp, review_state: review || null });
        const events = [];
        for (let i = 0; i < 55; i++) events.push(mk(i, 4));
        for (let i = 0; i < 5; i++) events.push(mk('r'+i, 3));
        events.push(mk('gated', 5, 'reviewed_out_of_scope'));
        const sel = L.selectBriefingImportant(events, { max: L.BRIEFING_MAX_IMPORTANT });
        const realLike = [mk(1,4), mk(2,4), mk(3,3), mk(4,0)];
        const realSel = L.selectBriefingImportant(realLike);
        console.log(JSON.stringify({
          shown: sel.items.length,
          totalImportant: sel.totalImportant,
          routineCount: sel.routineCount,
          overflowCount: sel.overflowCount,
          cap: sel.cap,
          routineShown: realSel.items.length,
          routineCount2: realSel.routineCount,
          issueKey: L.briefingIssueKey('daily', '042'),
          prog: L.briefingProgress(['a','b','a','x'], 4),
          progZero: L.briefingProgress([], 0),
        }));
        """
    )
    assert out["shown"] == 40
    assert out["totalImportant"] == 55
    assert out["routineCount"] == 5
    assert out["overflowCount"] == 15
    assert out["cap"] == 40
    assert out["routineShown"] == 2
    assert out["routineCount2"] == 2
    assert out["issueKey"] == "daily-042"
    # ['a','b','a','x'] dedupes to 3 unique read ids out of 4 shown
    assert out["prog"] == {"readCount": 3, "total": 4, "pct": 75}
    assert out["progZero"] == {"readCount": 0, "total": 0, "pct": 0}


# ---------------------------------------------------------------------------
# 3. Models: 30px ribbon, 720px drawer, cost calc, n<5, BYOK placeholders
# ---------------------------------------------------------------------------
def test_v9_models_ribbon_drawer_and_backend_fields(corpus, tmp_path):
    html, css, js, logic, _ = _assets()
    assert "models-status-ribbon" in html and "apps-status-ribbon" in html
    assert ".status-ribbon-bar" in css
    ribbon_block = css.split(".status-ribbon-bar", 1)[1].split("}", 1)[0]
    assert "height: 30px" in ribbon_block
    assert "全部正常 ${okCount}/${total}" in js
    assert "核验于 ${esc(verified)}" in js
    assert "展开 8 家明细" in js and "收起 8 家明细" in js
    assert "DEMO_SERVICES" in js and "Cohere API" in js and "Groq Cloud" in js
    assert "statusRibbonOpen" in js

    # 720px drawer + 3 tabs + compare bar
    assert ".model-drawer" in css
    assert "min(720px, 100vw)" in css
    assert "max-width: 640px" in css
    assert "model-drawer" in html
    for label in ("概览", "评测与实测", "价格与接入"):
        assert label in js
    assert "并排对比 (${compareModels.length}/3)" in js
    assert "data-compare-remove" in js and "model-compare-add" in js
    assert "打开对比视图 ↗" in js

    # Calculator: native currency, no FX, accurate provider sorting
    assert "实时 Token / 月成本计算器（示意 · 原币种不换算）" in js
    assert "不做任何汇率换算" in js
    assert "compareProviderCosts" in js
    assert "data-calc-field" in js and "calc-input-tokens" in js
    assert "价格待核" in js and "不参与排序" in js

    # Benchmark percentile + n<5 suppression + community filters
    assert "同基准 cohort 百分位" in js
    assert "n &lt; 5 不显示百分位" in js
    assert "benchmarkBadge" in js
    assert "样本不足 · n=" in logic
    assert "社区实测反馈" in js
    assert "社区观点，未经核实" in js
    assert "data-review-sentiment" in js and "data-review-tag" in js
    assert "data-eval-dim" in js

    # BYOK placeholder-only copy buttons
    for needle in ("OPENAI_BASE_URL", "OPENAI_MODEL", "OPENAI_API_KEY=<YOUR_API_KEY>", "占位符"):
        assert needle in logic or needle in js
    for needle in ("&lt;YOUR_API_KEY&gt;", "复制 Base URL", "复制模型 ID", "复制 .env 模板", "绝不接收/回传密钥"):
        assert needle in js

    # Backend listing exposes editorial importance + lightweight source previews safely
    app = create_app(corpus=corpus, memory_db_path=tmp_path / "v9_models.db")
    with TestClient(app) as client:
        events = client.get("/api/companion/events?limit=100").json()
        assert_no_content_text(events)
        rows = events["events"]
        assert len(rows) == 21
        assert sum(1 for e in rows if (e.get("editorial_importance") or 0) >= 4) == 18
        assert all("editorial_importance" in e for e in rows)
        rich = next(e for e in rows if e["id"] == "ce-2fd7c44a922f")
        assert rich["source_previews"]
        assert len(rich["source_previews"]) <= 3
        for prev in rich["source_previews"]:
            assert prev["report_id"] and prev["source_name"] and prev["source_role"]
            assert "content_text" not in prev
        detail = client.get("/api/companion/events/ce-2fd7c44a922f").json()
        assert_no_content_text(detail)
        assert detail["reports"] and detail["claims"]


@pytest.mark.skipif(NODE is None, reason="node runtime not installed")
def test_v9_logic_cost_calculator_benchmark_badge_and_byok_template():
    out = _logic_eval(
        """
        const official = L.calcMonthlyCost({inputPrice:2, outputPrice:8, inputTokens:2000, outputTokens:500, dailyCalls:50});
        const hosted = L.calcMonthlyCost({inputPrice:2.4, outputPrice:9.6, inputTokens:2000, outputTokens:500, dailyCalls:50});
        const pending = L.calcMonthlyCost({inputPrice:null, outputPrice:null, inputTokens:2000, outputTokens:500, dailyCalls:50});
        const rows = L.compareProviderCosts([
          {name:'某云企业版', inputPrice:null, outputPrice:null, currency:'¥'},
          {name:'第三方托管 B', inputPrice:2.4, outputPrice:9.6, currency:'¥'},
          {name:'DeepSeek 官方 API', inputPrice:2, outputPrice:8, currency:'¥'},
        ], {inputTokens:2000, outputTokens:500, dailyCalls:50});
        const env = L.buildEnvTemplate({baseUrl:'https://api.deepseek.com/v1', modelId:'deepseek-chat'});
        console.log(JSON.stringify({
          official, hosted, pending,
          rows: rows.map(r => ({name:r.name, ok:r.ok, amount:r.amount, label:r.monthlyLabel})),
          fmt: L.formatNativeMoney(12, '¥'),
          fmtUsd: L.formatNativeMoney(1234.5, '$'),
          b84: L.benchmarkBadge({n:14, percentile:84}),
          b79: L.benchmarkBadge({n:12, percentile:79}),
          b3: L.benchmarkBadge({n:3, percentile:99}),
          b4: L.benchmarkBadge({n:4, percentile:95}),
          b5: L.benchmarkBadge({n:5, percentile:60}),
          env,
          envHasPlaceholder: env.includes('OPENAI_API_KEY=<YOUR_API_KEY>'),
          envHasNoRealSecret: !/sk-[A-Za-z0-9]{8,}/.test(env),
        }));
        """
    )
    assert out["official"]["ok"] is True
    assert out["official"]["rounded"] == 12.0
    assert out["hosted"]["rounded"] == 14.4
    assert out["pending"]["ok"] is False and out["pending"]["label"] == "价格待核"
    assert [r["name"] for r in out["rows"]] == ["DeepSeek 官方 API", "第三方托管 B", "某云企业版"]
    assert out["rows"][0]["label"] == "¥12.00 / 月"
    assert out["rows"][1]["label"] == "¥14.40 / 月"
    assert out["rows"][2]["ok"] is False and out["rows"][2]["amount"] is None
    assert out["fmt"] == "¥12.00 / 月"
    assert out["fmtUsd"] == "$1,234.50 / 月"
    assert out["b84"] == {"showPercentile": True, "text": "第 84 百分位 · n=14", "percentile": 84}
    assert out["b79"]["text"] == "第 79 百分位 · n=12"
    assert out["b3"] == {"showPercentile": False, "text": "样本不足 · n=3", "percentile": None}
    assert out["b4"]["showPercentile"] is False and out["b4"]["text"] == "样本不足 · n=4"
    assert out["b5"]["showPercentile"] is True
    assert out["env"] == (
        "OPENAI_BASE_URL=https://api.deepseek.com/v1\n"
        "OPENAI_MODEL=deepseek-chat\n"
        "OPENAI_API_KEY=<YOUR_API_KEY>"
    )
    assert out["envHasPlaceholder"] is True and out["envHasNoRealSecret"] is True


# ---------------------------------------------------------------------------
# 4. Opportunities & CFP hub: categories, filters, .ics, submit queue, tiers
# ---------------------------------------------------------------------------
def test_v9_opportunities_cfp_hub_sources_and_filters():
    html, css, js, logic, _ = _assets()
    combined = html + "\n" + css + "\n" + js + "\n" + logic
    assert "AI 机会与活动中心" in html
    assert 'id="view-apps"' in html  # backward-compatible view id/hash kept
    assert 'data-nav="apps"' in html
    assert ">机会</button>" in html
    assert "opportunities" in js  # alias maps to apps
    for label in ("全部", "竞赛", "黑客松", "CFP 征稿", "会议与活动", "算力与资助"):
        assert label in logic
    for bad in ("CPA",):
        assert bad not in html and bad not in js and bad not in logic
    for needle in (
        "openJiuwen 智能体创新大赛",
        "ACL 2027",
        "Anthropic Claude Conjectures",
        "天池 / 魔搭",
        "ModelScope",
        "线上 / 线下",
        "7 天内截止",
        "30 天内截止",
        "批量导出 .ics",
        "直达入口 ↗",
        "+ 提交机会（编辑 48h 核验）",
        "编辑 48h 人工核验",
        "示意数据",
        "Tier 1 · 官方直连",
        "Tier 2 · 公开聚合平台",
        "Tier 3 · 社区提交",
        "待 48h 人工核验 · 未上线",
    ):
        assert needle in combined, f"missing {needle}"
    assert "DEMO_OPPORTUNITIES" in js
    assert "auratracer-opportunity-submissions-v1" in js
    assert "auratracer-opportunity-saved-v1" in js
    assert "filterOpportunities" in js
    assert "countdownInfo" in js
    assert "downloadOpportunitiesIcs" in js
    assert "opp-submit-panel" in html and "opp-submit-panel" in css
    assert "opp-tier-footer" in html and "opp-tier-footer" in css


@pytest.mark.skipif(NODE is None, reason="node runtime not installed")
def test_v9_logic_opportunities_counts_filters_and_ics_rfc5545():
    out = _logic_eval(
        """
        const now = Date.parse('2026-12-21T00:00:00Z');
        const opps = [
          {id:'openjiuwen', cat:'hackathon', catLabel:'黑客松', title:'openJiuwen 智能体创新大赛（复赛）', organizer:'openJiuwen 社区 / 华为技术有限公司', mode:'online', format:'线上 · 个人/团队', deadline:'2026-12-27T16:00:00Z', deadlineLabel:'2026-12-27 24:00（北京时间）', statusVerb:'复赛提交', reward:'总奖金 ¥38.5 万', requirement:'提交可复现部署的开源 DEMO；含逗号,分号;换行\\n测试', url:'https://developer.huaweicloud.com/competition/information/1300000328/html5'},
          {id:'acl', cat:'cfp', catLabel:'CFP 征稿', title:'ACL 2027 · NLP 与多智能体评测 Track', organizer:'ACL', mode:'hybrid', format:'学术会议 · 混合', deadline:'2027-01-14T07:59:00Z', deadlineLabel:'2027-01-14 15:59（北京时间）', statusVerb:'可投稿', reward:'顶会主会录用', requirement:'双盲审稿', url:'https://2027.aclweb.org/'},
          {id:'grant', cat:'compute', catLabel:'算力与资助', title:'Anthropic Claude Conjectures', organizer:'Anthropic', mode:'online', format:'开放申请', rolling:true, deadline:null, rollingLabel:'长期开放', reward:'$120K', requirement:'学术机构', url:'https://www.anthropic.com/'},
          {id:'tianchi', cat:'contest', catLabel:'竞赛', title:'天池 / 魔搭', organizer:'阿里云天池', mode:'online', format:'线上', deadline:'2027-01-08T10:00:00Z', deadlineLabel:'2027-01-08 18:00（北京时间）', statusVerb:'可报名', reward:'奖金池', requirement:'规则', url:'https://tianchi.aliyun.com/'},
        ];
        const counts = L.opportunityCategoryCounts(opps);
        const byDeadline = L.filterOpportunities(opps, {cat:'all', mode:'all', deadline:'all'}, now).map(o => o.id);
        const cfp = L.filterOpportunities(opps, {cat:'cfp', mode:'all', deadline:'all'}, now).map(o => o.id);
        const offline = L.filterOpportunities(opps, {cat:'all', mode:'offline', deadline:'all'}, now).map(o => o.id);
        const within7 = L.filterOpportunities(opps, {cat:'all', mode:'all', deadline:'7'}, now).map(o => o.id);
        const longOnly = L.filterOpportunities(opps, {cat:'all', mode:'all', deadline:'long'}, now).map(o => o.id);
        const ics = L.buildIcs(opps.slice(0, 3), { now: new Date('2026-12-21T00:00:00Z') });
        const lines = ics.split('\\r\\n').filter(Boolean);
        const maxBytes = Math.max(...lines.map(ln => new TextEncoder().encode(ln).length));
        const folded = lines.some(ln => ln.startsWith(' '));
        const bareLf = /(^|[^\\r])\\n/.test(ics);
        console.log(JSON.stringify({
          counts,
          byDeadline, cfp, offline, within7, longOnly,
          cdOpen: L.countdownInfo(opps[0], now),
          cdAcl: L.countdownInfo(opps[1], now),
          cdGrant: L.countdownInfo(opps[2], now),
          cdTianchi: L.countdownInfo(opps[3], now),
          icsStart: ics.slice(0, 80),
          icsEnds: ics.endsWith('END:VCALENDAR\\r\\n'),
          vevents: (ics.match(/BEGIN:VEVENT/g) || []).length,
          vend: (ics.match(/END:VEVENT/g) || []).length,
          hasUid: ics.includes('UID:openjiuwen@auratracer.demo'),
          hasStamp: ics.includes('DTSTAMP:20261221T000000Z'),
          hasStart: ics.includes('DTSTART:20261227T160000Z'),
          hasEnd: ics.includes('DTEND:20261227T170000Z'),
          hasSummary: ics.includes('SUMMARY:[黑客松] openJiuwen'),
          escaped: ics.includes('\\\\,') && ics.includes('\\\\;') && ics.includes('\\\\n'),
          hasLocation: ics.includes('LOCATION:线上 · 个人/团队'),
          hasUrl: ics.replace(/\\r\\n /g, '').includes('URL:https://developer.huaweicloud.com/competition/information/1300000328/html5'),
          hasProdId: ics.includes('PRODID:'),
          hasVersion: ics.includes('VERSION:2.0'),
          hasCalscale: ics.includes('CALSCALE:GREGORIAN'),
          bareLf, maxBytes, folded,
          noContentText: !ics.includes('content_text'),
        }));
        """
    )
    assert out["counts"]["all"] == 4
    assert out["counts"]["contest"] == 1
    assert out["counts"]["hackathon"] == 1
    assert out["counts"]["cfp"] == 1
    assert out["counts"]["compute"] == 1
    assert out["counts"]["event"] == 0
    assert out["byDeadline"] == ["openjiuwen", "tianchi", "acl", "grant"]  # soonest first, rolling last
    assert out["cfp"] == ["acl"]
    assert out["offline"] == ["acl"]  # hybrid counts as offline/physical
    assert out["within7"] == ["openjiuwen"]
    assert out["longOnly"] == ["grant"]
    assert out["cdOpen"]["text"] == "即将截止 · 剩 6 天"
    assert out["cdAcl"]["text"] == "可投稿 · 剩 24 天"
    assert out["cdGrant"]["text"] == "长期开放"
    assert out["cdTianchi"]["text"] == "可报名 · 剩 18 天"
    assert out["icsStart"].startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:")
    assert out["icsEnds"] is True
    assert out["vevents"] == 3 and out["vend"] == 3
    assert out["hasUid"] and out["hasStamp"] and out["hasStart"] and out["hasEnd"]
    assert out["hasSummary"] and out["escaped"] and out["hasLocation"] and out["hasUrl"]
    assert out["hasProdId"] and out["hasVersion"] and out["hasCalscale"]
    assert out["bareLf"] is False
    assert out["maxBytes"] <= 75
    assert out["folded"] is True
    assert out["noContentText"] is True


# ---------------------------------------------------------------------------
# 5. Topbar alignment, cache busting, zero CDN, preserved v8 invariants
# ---------------------------------------------------------------------------
def test_v9_topbar_alignment_cache_bust_and_v8_invariants(corpus, tmp_path):
    html, css, js, logic, sw = _assets()
    # Cache bust v9-2 -> v9-4 (P0 truthfulness UI)
    assert "?v=v9-4" in html and "?v=v9-4" in sw
    assert "companion-shell-v9-4" in sw
    assert "v8-3" not in html and "v8-3" not in sw
    assert "/static/v9_logic.js?v=v9-4" in sw
    assert "./v9_logic.js?v=v9-4" in js

    # Topbar: stretch nav siblings, flush underline on bottom border
    mat_head = css.split(".masthead {", 1)[1].split("}", 1)[0]
    assert "box-shadow: inset 0 -1px 0 var(--rule)" in mat_head
    assert "border-bottom: none" in mat_head
    assert "align-items: stretch" in css.split(".masthead-in {", 1)[1].split("}", 1)[0]
    nav_block = css.split(".nav-link {", 1)[1].split("}", 1)[0]
    assert "align-self: stretch" in nav_block
    assert "border-bottom: 2px solid transparent" in nav_block
    mast_right = css.split(".mast-right {", 1)[1].split("}", 1)[0]
    assert "align-self: stretch" in mast_right
    mast_link = css.split(".mast-link {", 1)[1].split("}", 1)[0]
    assert "align-self: stretch" in mast_link

    # Zero external CDN across all served assets
    for blob in (html, css, js, logic):
        for forbidden in ("cdn.jsdelivr", "unpkg.com", "cdnjs.cloudflare", "fonts.googleapis", "http://cdn", "https://cdn"):
            assert forbidden not in blob

    # Unified billing sentence verbatim (>=4 across HTML + JS)
    combined_plain = (html + "\n" + js).replace("<br>", "")
    assert combined_plain.count(UNIFIED_BILLING_LINE) >= 4

    # Preserved v8 invariants
    assert "auratracer_migrated_v1" in js
    assert "data-set-cursor-report" in js
    assert "/api/companion/read/undo" in js
    assert "/cached-qa" in js
    assert "reviewed_out_of_scope" in js
    assert "resetChannelUiToDefault" in js
    assert "仅看已关注" in html and "仅看已关注" in js
    assert "reading_cursor_id" not in html and "reading_cursor_id" not in js
    # Native 11-block hooks remain present
    for needle in (
        "function fmtInlineText(",
        "detail.article_takeaways",
        "detail.structured?.key_figures",
        "detail.article_sections",
        "detail.article_tables",
        "detail.disagreements",
        "detail.corrections",
        "ev-article-bullets",
        "ev-article-quote",
        "ev-data-table",
    ):
        assert needle in js, f"missing native hook: {needle}"

    # Service worker still network-only for private API
    private_branch = sw.split("if (isPrivateOrDynamic(url))", 1)[1].split("return;", 1)[0]
    assert "cache.put" not in private_branch.lower()
    assert "caches.open" not in private_branch.lower()
    assert "caches.match" not in private_branch.lower()

    # Static serving works for the new module and v9 shell
    app = create_app(corpus=corpus, memory_db_path=tmp_path / "v9_static.db")
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert "var v9" not in client.get("/").text
        logic_res = client.get("/static/v9_logic.js")
        assert logic_res.status_code == 200
        assert "Export" not in logic_res.text[:50]
        assert "export function buildIcs" in logic_res.text
        assert "export function calcMonthlyCost" in logic_res.text
        sw_res = client.get("/sw.js")
        assert sw_res.status_code == 200
        assert "companion-shell-v9-4" in sw_res.text
