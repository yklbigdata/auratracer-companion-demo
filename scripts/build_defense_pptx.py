"""Build 18-slide defense.pptx for openJiuwen DEMO submission (16:9 Editorial Monograph).

Usage:
    python scripts/build_defense_pptx.py --out presentation/defense.pptx
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

# Editorial Monograph Palette
BG_PAPER = RGBColor(0xF7, 0xF5, 0xF0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
INK = RGBColor(0x18, 0x1A, 0x1F)
MUTED = RGBColor(0x4B, 0x55, 0x63)
LIGHT_MUTED = RGBColor(0x6B, 0x72, 0x80)
COBALT = RGBColor(0x29, 0x52, 0xC8)
COBALT_BG = RGBColor(0xF0, 0xF4, 0xFF)
SAGE = RGBColor(0x2C, 0x6E, 0x58)
SAGE_BG = RGBColor(0xF0, 0xF9, 0xF5)
AMBER = RGBColor(0xB4, 0x53, 0x09)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xF2)
BORDER = RGBColor(0xD6, 0xD3, 0xCD)

FONT = "Microsoft YaHei"

REPO_ROOT = Path(__file__).resolve().parents[1]
ASSETS = REPO_ROOT / "docs" / "pptx_assets"
META_PATH = ASSETS / "deck_meta.json"
DEFAULT_OUT_PPTX = REPO_ROOT / "presentation" / "defense.pptx"


def current_commit_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=5, check=True,
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "e8c256f"


def load_meta() -> dict:
    default = {
        "repo_url": "https://github.com/yklbigdata/auratracer-companion-demo",
        "live_url": "http://139.9.140.104",
        "test_count": "69",
        "llm_name": "antdigital/ling-3.2-air",
        "soak_summary": "30m 浸泡 34,244 次请求 / NRestarts=0 / 客户端成功率 99.991%（服务端 nginx 窗口内 0 次 5xx；客户端 3 次 502 已如实披露）",
        "commit_sha": current_commit_sha(),
        "issues": [
            ("#4366", "openjiuwen.rsi 缺 opentelemetry.exporter", "https://github.com/openJiuwen-ai/agent-core/issues/4366"),
            ("#4367", "SimpleMemoryIndex 24 字符 ID 静默丢弃", "https://github.com/openJiuwen-ai/agent-core/issues/4367"),
            ("#4368", "AgentRail.after_tool_call 未同步 tool_msg.content", "https://github.com/openJiuwen-ai/agent-core/issues/4368"),
        ],
    }
    if META_PATH.is_file():
        loaded = json.loads(META_PATH.read_text(encoding="utf-8"))
        default.update(loaded)
    default["commit_sha"] = current_commit_sha()
    default["soak_summary"] = "30m 浸泡 34,244 次请求 / NRestarts=0 / 客户端 2xx 率 99.991%（nginx 窗口内 0 次 5xx；客户端 3 次 502 已如实披露）"
    return default


def set_bg(slide, color=BG_PAPER):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, x, y, w, h, fill_color=WHITE, border_color=BORDER, radius=0.04, border_pt=1.0):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    if fill_color is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_color
    if border_color is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = border_color
        shp.line.width = Pt(border_pt)
    return shp


def add_text(slide, x, y, w, h, text, *, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, line_spacing=1.22):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.03)
    tf.margin_right = Inches(0.03)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.color.rgb = color
        r.font.bold = bold
    return tb


def add_chrome(slide, section: str, title: str, page_num: int, total: int = 18):
    set_bg(slide, BG_PAPER)
    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = COBALT
    bar.line.fill.background()
    add_text(slide, 0.65, 0.28, 8.5, 0.3, section.upper(), size=11, color=COBALT, bold=True)
    add_text(slide, 0.65, 0.55, 11.8, 0.6, title, size=25, color=INK, bold=True)
    ln = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.18), Inches(12.03), Inches(0.02))
    ln.fill.solid()
    ln.fill.fore_color.rgb = INK
    ln.line.fill.background()
    # Footer
    add_text(slide, 0.65, 7.05, 8.0, 0.3, "智迹闻「伴读」 · AuraTracer Companion  |  首届 openJiuwen 智能体创新大赛复赛", size=10, color=LIGHT_MUTED)
    add_text(slide, 11.6, 7.05, 1.08, 0.3, f"{page_num:02d} / {total:02d}", size=10, color=LIGHT_MUTED, align=PP_ALIGN.RIGHT, bold=True)


def add_bullets(slide, x, y, w, h, items: list[tuple[str, str]], *, size=13.5, gap=0.14):
    import math as _math
    # Estimate wrapped lines using visual width units (CJK ~1.0em, ASCII ~0.55em).
    chars_per_line = max(8.0, ((w - 0.26) * 72.0) / float(size) * 0.92)
    eff_size = float(size)
    eff_gap = float(gap)
    for _ in range(12):
        cpl = max(8.0, ((w - 0.26) * 72.0) / eff_size * 0.92)
        heights = []
        for head, body in items:
            units = sum(1.0 if ord(ch) > 127 else 0.55 for ch in (head + "：" + body))
            lines = max(1, _math.ceil(units / cpl))
            heights.append(max(0.34, lines * (eff_size * 1.24 / 72.0) + 0.03))
        total_h = sum(heights) + eff_gap * max(0, len(items) - 1)
        if total_h <= h:
            break
        if eff_gap > 0.09:
            eff_gap = max(0.08, eff_gap - 0.03)
        else:
            eff_size = max(10.0, eff_size - 0.6)

    cur_y = y
    for (head, body), item_h in zip(items, heights):
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(cur_y + 0.09), Inches(0.11), Inches(0.11))
        dot.fill.solid()
        dot.fill.fore_color.rgb = COBALT
        dot.line.fill.background()
        tb = slide.shapes.add_textbox(Inches(x + 0.22), Inches(cur_y), Inches(w - 0.22), Inches(item_h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = tf.margin_right = tf.margin_bottom = Inches(0)
        p = tf.paragraphs[0]
        p.line_spacing = 1.18
        r1 = p.add_run()
        r1.text = head + "："
        r1.font.name = FONT
        r1.font.size = Pt(eff_size)
        r1.font.bold = True
        r1.font.color.rgb = INK
        r2 = p.add_run()
        r2.text = body
        r2.font.name = FONT
        r2.font.size = Pt(eff_size)
        r2.font.color.rgb = MUTED
        cur_y += item_h + eff_gap



def add_img_fit(slide, img_path: Path, x, y, max_w, max_h, *, caption: str | None = None, border=True):
    if not img_path.is_file():
        add_rect(slide, x, y, max_w, max_h, fill_color=WHITE, border_color=BORDER)
        add_text(slide, x, y + max_h / 2 - 0.2, max_w, 0.4, f"[图像待补充: {img_path.name}]", size=12, color=LIGHT_MUTED, align=PP_ALIGN.CENTER)
        return
    from PIL import Image
    iw, ih = Image.open(img_path).size
    ratio = min(max_w / iw, max_h / ih)
    fw, fh = iw * ratio, ih * ratio
    ox = x + (max_w - fw) / 2
    oy = y + (max_h - fh) / 2
    if border:
        add_rect(slide, ox - 0.04, oy - 0.04, fw + 0.08, fh + 0.08, fill_color=WHITE, border_color=BORDER, radius=0.015, border_pt=1.0)
    slide.shapes.add_picture(str(img_path), Inches(ox), Inches(oy), Inches(fw), Inches(fh))
    if caption:
        add_text(slide, ox, oy + fh + 0.08, fw, 0.3, caption, size=10.5, color=LIGHT_MUTED, align=PP_ALIGN.CENTER)


def add_table(slide, x, y, w, h, headers: list[str], rows: list[list[str]], col_widths: list[float], *, font_size=11.5):
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = tbl_shape.table
    for i, cw in enumerate(col_widths):
        tbl.columns[i].width = Inches(cw)
    for c, htxt in enumerate(headers):
        cell = tbl.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = INK
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c == 0 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = htxt
        r.font.name = FONT
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = WHITE
    for ri, row in enumerate(rows, start=1):
        bg = WHITE if ri % 2 == 1 else RGBColor(0xF1, 0xEF, 0xE9)
        for ci, val in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = val
            r.font.name = FONT
            r.font.size = Pt(font_size - 0.5)
            r.font.color.rgb = INK if ci == 0 else MUTED
            if "★" in val or "qualified" in val or "1.0" in val or "0.9248" in val or "PASS" in val:
                r.font.bold = True
                r.font.color.rgb = SAGE


def build(out_pptx: Path | None = None) -> None:
    meta = load_meta()
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ── Slide 1: Cover ──
    s = prs.slides.add_slide(blank)
    set_bg(s, INK)
    accent = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(7.5))
    accent.fill.solid()
    accent.fill.fore_color.rgb = COBALT
    accent.line.fill.background()
    add_text(s, 0.95, 1.35, 10.5, 0.4, "首届 openJiuwen 智能体创新大赛  ·  决赛 DEMO 评审答辩", size=14, color=RGBColor(0x93, 0xB4, 0xFF), bold=True)
    add_text(s, 0.95, 2.05, 11.4, 1.3, "智迹闻「伴读」\nAuraTracer Companion", size=48, color=WHITE, bold=True, line_spacing=1.12)
    add_text(s, 0.95, 3.75, 10.4, 0.9, "基于 openJiuwen 0.1.20.post1 的个人已读版本差分核读 AI 新闻智能体\n不重复读旧闻  ·  每句结论必有出处  ·  转载不冒充一手  ·  旧事实不包装成新进展", size=19, color=RGBColor(0xD1, 0xD5, 0xDB), line_spacing=1.45)
    add_text(s, 0.95, 4.92, 11.4, 0.35, "团队介绍：智迹闻（队长 hw020828289）  ·  开源独立开发者  ·  github.com/yklbigdata/auratracer-companion-demo", size=12.5, color=RGBColor(0x9C, 0xA3, 0xAF))
    # Bottom badges
    pills = [
        ("参赛队伍", "智迹闻"),
        ("开源协议", "Apache-2.0"),
        ("核心引擎", "openJiuwen 0.1.20.post1"),
        ("线上地址", meta["live_url"]),
    ]
    px = 0.95
    for k, v in pills:
        add_rect(s, px, 5.55, 2.7, 0.92, fill_color=RGBColor(0x25, 0x28, 0x31), border_color=RGBColor(0x3B, 0x41, 0x52), radius=0.08)
        add_text(s, px + 0.18, 5.69, 2.34, 0.25, k, size=10.5, color=RGBColor(0x9C, 0xA3, 0xAF), bold=True)
        add_text(s, px + 0.18, 5.98, 2.34, 0.35, v, size=13, color=WHITE, bold=True)
        px += 2.92

    # ── Slide 2: Executive Summary ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "01 · 项目概览", "一页看懂：让 AI 帮你读「变化」，而不是替你重读「全文」", 2)
    kpis = [
        ("21", "真实多源公开事件", "零 content_text 私有正文泄漏", COBALT),
        ("4 类", "核心 openJiuwen 链路", "ReActAgent / Rail / Workflow / Memory", SAGE),
        ("0.9248", "D6 留出测试综合分", "较基线 0.8519 提升 +0.0729", COBALT),
        ("3 + 3", "Hub 通用生态资产", "3 Skill 已上架 + 3 插件审核中", AMBER),
    ]
    kx = 0.65
    for num, lbl, sub, col in kpis:
        add_rect(s, kx, 1.55, 2.82, 1.55, fill_color=WHITE, border_color=BORDER, radius=0.06)
        stripe = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(kx), Inches(1.55), Inches(2.82), Inches(0.08))
        stripe.fill.solid()
        stripe.fill.fore_color.rgb = col
        stripe.line.fill.background()
        add_text(s, kx + 0.22, 1.76, 2.38, 0.55, num, size=32, color=col, bold=True)
        add_text(s, kx + 0.22, 2.36, 2.38, 0.3, lbl, size=13.5, color=INK, bold=True)
        add_text(s, kx + 0.22, 2.68, 2.38, 0.3, sub, size=10.5, color=MUTED)
        kx += 3.07
    add_rect(s, 0.65, 3.45, 12.03, 3.25, fill_color=WHITE, border_color=BORDER, radius=0.03)
    add_text(s, 0.95, 3.68, 11.4, 0.35, "评审四维对齐亮点（100 分制）", size=16, color=INK, bold=True)
    add_table(
        s, 0.95, 4.12, 11.43, 2.35,
        ["评审维度", "权重", "本作品核心实证交付", "可核验凭证"],
        [
            ["Agent 创新与应用价值", "30 分", "个人已读游标版本差分 + v9 群青纪要双态交互（Scheme A 引用胶囊 / 40条重要简报 / 模型抽屉 / CFP中心）", "在线 DEMO + 1080P 视频"],
            ["Agent 技术与系统设计", "30 分", "Reader/Verifier/Critic 双人共识、6 类来源角色、单文件 SQLite、fail-closed 与隐私双清、64 案例零泄漏评测", f"pytest {meta['test_count']} 全绿 + Docker 一键跑"],
            ["openJiuwen 生态使用", "20 分", "深度调用 ReActAgent / AgentRail / LocalFunction / Workflow / LongTermMemory / MetricEvaluator", "src/auratracer_companion/"],
            ["openJiuwen 生态贡献", "20 分", "6 个跨项目通用资产（3 Skill 已上架 Hub + 3 插件审核中）+ 3 Issue（ACCEPTED）+ 2 修复 PR + GitCode 实践帖", "3 Skill Hub 链接 + 公开源码仓 · PR #4369/4370"],
        ],
        [2.5, 0.9, 5.53, 2.5],
        font_size=11.5,
    )

    # ── Slide 3: Pain Points ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "02 · 场景与痛点", "为什么传统新闻聚合与简单 LLM 摘要不够用？", 3)
    cards = [
        ("痛点 1 · 重复阅读", "同一事件被 20+ 媒体反复转写\n普通早报每天把旧事实重新塞回你眼前，消耗注意力。", "解法：openJiuwen 持久化已读游标\n→ 只推送真正新增事实与更正，排除已读。", COBALT_BG, COBALT),
        ("痛点 2 · 幻觉与断章", "通用对话模型常输出无出处结论\n甚至把转载/自动改写包装成「一手官方消息」。", "解法：Verifier + Critic + Rail R2/R3\n→ 缺证据 fail-closed 拒答，6 类来源角色严格诚实。", SAGE_BG, SAGE),
        ("痛点 3 · 信源盲区", "用户订阅几十个 RSS 却不知道谁更快\n小样本信源常被随意打分，噪音长期堆积。", "解法：30 天 OPML 中位滞后审计\n→ 严格区分 match/sample，n<3 只列出不评价。", AMBER_BG, AMBER),
    ]
    cx = 0.65
    for title, desc, sol, bgc, col in cards:
        add_rect(s, cx, 1.65, 3.8, 4.9, fill_color=bgc, border_color=col, radius=0.05, border_pt=1.5)
        add_text(s, cx + 0.3, 2.0, 3.2, 0.45, title, size=19, color=col, bold=True)
        add_text(s, cx + 0.3, 2.65, 3.2, 1.55, desc, size=14.5, color=INK, line_spacing=1.5)
        sep = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(cx + 0.3), Inches(4.45), Inches(3.2), Inches(0.02))
        sep.fill.solid()
        sep.fill.fore_color.rgb = col
        sep.line.fill.background()
        add_text(s, cx + 0.3, 4.7, 3.2, 1.5, sol, size=13.5, color=col, bold=True, line_spacing=1.5)
        cx += 4.11

    # ── Slide 4: Product Positioning & Differentiation ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "02 · 产品差异化", "与传统聚合器及单轮问答的本质差异：以「人」的已读状态为核心", 4)
    add_table(
        s, 0.65, 1.65, 12.03, 3.85,
        ["能力维度", "传统新闻聚合器", "简单 LLM 摘要对话", "智迹闻「伴读」（本作品）"],
        [
            ["个人已读状态", "仅区分已点/未点文章", "无跨会话持久化记忆", "★ openJiuwen LongTermMemory 记录到事件/报道版本"],
            ["版本差分能力", "无，重复展示旧进展", "单次拼接全文容易遗漏更正", "★ new_facts / corrections / caveats / excluded_already_read"],
            ["引用与可验证性", "仅给整篇原文链接", "常无句级出处或虚构链接", "★ 句级 Scheme A 来源胶囊 + 1/N 证据气泡 + 缺据拒答"],
            ["来源角色诚实度", "转载与一手混排", "容易把二手转写称「官方」", "★ 6 类 SourceRole + Critic/Rail R3 强制降级拦截"],
            ["隐私与商业边界", "云端托管全文有版权风险", "常需把全文送给云端大模型", "★ 零 content_text 公开投影 + 仅模型按量付费/BYOK"],
            ["自演进与复现性", "黑盒规则不可审计", "无量化指标", "★ 64 案例零泄漏评测（openJiuwen MetricEvaluator）"],
        ],
        [2.4, 2.5, 2.6, 4.53],
        font_size=12,
    )
    add_rect(s, 0.65, 5.78, 12.03, 0.9, fill_color=COBALT_BG, border_color=COBALT, radius=0.04, border_pt=1.2)
    add_text(s, 0.95, 5.95, 11.4, 0.56, "商业化演进路线：阅读、差分、同步、OPML 体检、MCP/API 永久免费；唯一收费项为实时模型调用（默认平台路由或用户自带 BYOK），最终并入 https://auratracer.kyleforge.com。", size=13.5, color=COBALT, bold=True, valign=MSO_ANCHOR.MIDDLE)

    # ── Slide 5: System Architecture Diagram ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "03 · 系统架构", "端到端系统架构：openJiuwen 0.1.20.post1 深度融入核心业务链路", 5)
    add_img_fit(s, ASSETS / "architecture_diagram.png", 0.55, 1.38, 12.23, 5.45, border=True)

    # ── Slide 6: openJiuwen Core Usage ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "03 · openJiuwen 生态使用（20 分）", "全部为仓库内可核验的真实框架调用，绝非名词堆砌", 6)
    add_table(
        s, 0.65, 1.52, 12.03, 4.65,
        ["openJiuwen 真实组件", "代码接入位置", "在核心链路中的实际职责", "自动化测试证明"],
        [
            ["ReActAgent / AgentCard", "team.py :: _build_agent()", "Reader / Verifier / Critic 三个真实智能体协同核读", "test_team_qa_verifier_critic..."],
            ["AgentRail (R1–R4)", "rails.py :: CompanionHarnessRail", "运行时真实触发 6 类钩子：保流/引证/角色/双清隐私", "test_harness_rail_hooks..."],
            ["LocalFunction / ToolCard", "tools.py :: build_companion_tools()", "4 个真实工具：event_search / version_diff / evidence_lookup / source_stats", "test_all_four_tools_are_real..."],
            ["Workflow / WorkflowCard", "team.py :: ensure_agents() / qa()", "Start → reader → verifier → critic → End 真实编排", "workflow_id = companion-qa-workflow"],
            ["LongTermMemory + SQLite", "memory.py :: CompanionMemory", "BaseKV/Vector/MessageStore 三大抽象基类单文件持久化", "test_sqlite_stores_are_real..."],
            ["SimpleMemoryIndex + VarMgr", "memory.py :: save_read_cursor()", "24 字符槽位适配（Issue #4367）+ 游标变量持久化", "test_cursor_and_qa_turn_persist..."],
            ["core.foundation.llm.Model", "llm_config.py :: UsageLedgerModel", f"绑定默认 {meta['llm_name']} + 独立账本 demo-usage.jsonl", "test_qa_fails_closed..."],
            ["agent_evolving.MetricEvaluator", "evolving.py", "64 案例 batch_evaluate 评测 + 80 候选 train-only 调优", "test_evaluate_split_calls_real..."],
        ],
        [2.75, 2.85, 3.98, 2.45],
        font_size=11,
    )
    add_rect(s, 0.65, 6.32, 12.03, 0.56, fill_color=AMBER_BG, border_color=AMBER, radius=0.04)
    add_text(s, 0.9, 6.4, 11.5, 0.4, "诚实说明：openjiuwen.rsi 在 0.1.20.post1 默认安装下因未声明 opentelemetry.exporter 无法导入（已上报 Issue #4366），评测直接调用 agent_evolving 公共 API，未伪造轨迹。", size=11.5, color=AMBER, bold=True, valign=MSO_ANCHOR.MIDDLE)

    # ── Slide 7: Multi-Agent Consensus & Harness Rails ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "03 · 核心技术", "三智能体共识工作流 + R1–R4 确定性护栏：把幻觉拦在门外", 7)
    stages = [
        ("① Reader", "检索证据 & 计算差分", "调用 4 个 LocalFunction 工具读取事件投影与已读游标，生成带 evidence_id 的候选回答。", COBALT),
        ("② Verifier", "确定性证据核验", "校验 evidence_id/URL 与证据片段支撑（含数字锚定），检索无命中返回空，拒答不写记忆。", RGBColor(0x0F, 0x76, 0x6E)),
        ("③ Critic", "诚实度与新旧判别", "剥离「最新进展」措辞做覆盖检测，拦下旧闻伪装；按 6 类 SourceRole 严禁转载冒充一手。", AMBER),
        ("④ Rail R1–R4", "运行时双清与拒答", "after_tool_call 同步改写 tool_result 与 tool_msg.content（#4368），确保 0 私有正文进入 LLM。", SAGE),
    ]
    sx = 0.65
    for i, (st, sub, desc, col) in enumerate(stages):
        add_rect(s, sx, 1.85, 2.7, 3.3, fill_color=WHITE, border_color=col, radius=0.06, border_pt=2.0)
        hdr = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(sx), Inches(1.85), Inches(2.7), Inches(0.62))
        hdr.adjustments[0] = 0.06
        hdr.fill.solid()
        hdr.fill.fore_color.rgb = col
        hdr.line.fill.background()
        add_text(s, sx + 0.12, 1.94, 2.46, 0.42, st, size=17, color=WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, sx + 0.2, 2.65, 2.3, 0.35, sub, size=14, color=INK, bold=True, align=PP_ALIGN.CENTER)
        add_text(s, sx + 0.2, 3.12, 2.3, 1.8, desc, size=12.5, color=MUTED, line_spacing=1.42)
        if i < 3:
            add_text(s, sx + 2.72, 3.15, 0.38, 0.5, "→", size=24, color=COBALT, bold=True, align=PP_ALIGN.CENTER)
        sx += 3.11
    add_rect(s, 0.65, 5.5, 12.03, 1.2, fill_color=SAGE_BG, border_color=SAGE, radius=0.04, border_pt=1.2)
    add_text(s, 0.95, 5.66, 11.4, 0.32, "可验证拦截成绩（news-verifier-critic-team 10 案例自包含夹具）", size=14, color=SAGE, bold=True)
    add_text(s, 0.95, 6.02, 11.4, 0.5, "all_passed = true（10/10）  ·  2 条合法引用放行  ·  8 条问题陈述全部拦截（Verifier 拦截 3 条无据/坏链，Critic 拦截 5 条旧闻伪装/角色漂白）。", size=13, color=INK)

    # ── Slide 8: Lightweight Memory & Privacy ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "03 · 记忆与安全设计", "单文件 SQLite 实现 LongTermMemory 三大存储 + 严格零正文隐私边界", 8)
    add_rect(s, 0.65, 1.58, 5.8, 5.05, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 0.95, 1.84, 5.2, 0.4, "单文件 SQLite LongTermMemory", size=18, color=SAGE, bold=True)
    add_bullets(s, 0.95, 2.38, 5.15, 3.9, [
        ("零外部重依赖", "不依赖 Milvus / Chroma / Redis，2 vCPU / 2 GB ECS 即开即用（mem_limit: 1200m）。"),
        ("三大真实抽象基类", "SQLiteKVStore / SQLiteVectorStore / SQLiteMessageStore 全部注册进 openJiuwen LongTermMemory。"),
        ("严格用户隔离", "按 X-Companion-User 隔离已读游标、消息与情景笔记，支持一键 JSON 导出与彻底删除。"),
        ("24 字符 ID 适配", "规避 SimpleMemoryIndex 固定槽位静默丢弃缺陷（已上报 Issue #4367）。"),
        ("显式同步确认", "本地已读合并云端默认关闭，需 consent=true 显式授权，绝不静默覆盖。"),
    ], size=12.8, gap=0.16)
    add_rect(s, 6.85, 1.58, 5.83, 5.05, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 7.15, 1.84, 5.2, 0.4, "四重隐私与版权防线", size=18, color=COBALT, bold=True)
    add_bullets(s, 7.15, 2.38, 5.2, 3.9, [
        ("数据入口净化", "公开投影 seed_events.json 不包含任何 content_text 原文正文（Schema 级剔除）。"),
        ("出口递归剥离", "HTTP 响应、MCP 工具输出均递归清理 *_content_text / full_text 字段。"),
        ("Rail R4 双写保护", "after_tool_call 同步改写 tool_result 与 tool_msg.content（Issue #4368）。"),
        ("模型 fail-closed", "未配置 API Key 返回 503 不编造；检索无命中返回空结果，拒答不写记忆。"),
        ("Service Worker 策略", "私有 /api/companion/* 强制 network-only，不将个人已读数据写入浏览器离线缓存。"),
    ], size=12.8, gap=0.16)

    # ── Slide 9: Live Demo - Home & Event Detail / Citations ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "04 · 实机运行效果（v9）", "场景一：情报主页与事件详情 —— Scheme A 行内来源胶囊与证据回跳", 9)
    add_img_fit(s, ASSETS / "live_01_home.png", 0.65, 1.5, 5.85, 4.15, caption="情报流主页（1440×900 · 群青纪要风格 · 零外部 CDN）")
    add_img_fit(s, ASSETS / "live_03_citation_popover.png", 6.83, 1.5, 5.85, 4.15, caption="事件详情（信息来源 Sources · 无 [1][2] 上标 · 1/N 证据气泡）")
    add_rect(s, 0.65, 6.08, 12.03, 0.72, fill_color=COBALT_BG, border_color=COBALT, radius=0.04)
    add_text(s, 0.9, 6.18, 11.5, 0.52, "交互要点：将学术化「参考文献」重构为 AI 产品语境的「信息来源 Sources」；点击句末出版方胶囊弹出 1/N 证据气泡，点击「定位来源 ↓」平滑高亮对应卡片且不破坏阅读游标。", size=12.8, color=INK, valign=MSO_ANCHOR.MIDDLE)

    # ── Slide 10: Live Demo - Daily Briefing (40-cap) ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "04 · 实机运行效果（v9）", "场景二：每日简报（重要事件 ≤40 条硬上限）与期次隔离进度", 10)
    add_img_fit(s, ASSETS / "live_04_briefing.png", 0.65, 1.5, 8.15, 5.1, caption="http://139.9.140.104 实测截图 · 每日简报（18/40 条 · 为什么重要 · 精简/展开）")
    add_rect(s, 9.08, 1.5, 3.6, 5.1, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 9.35, 1.78, 3.05, 0.38, "核心交互升级", size=17, color=INK, bold=True)
    add_bullets(s, 9.35, 2.32, 3.05, 3.9, [
        ("仅呈现重要事件", "硬上限 40 条，杜绝长尾信息堆积。"),
        ("为什么重要", "每条附决策价值说明与影响维度。"),
        ("精简 / 展开双密度", "快速扫读或展开全文脉络一键切换。"),
        ("期次进度隔离", "日报 / 快报 / 周报 / 月报已读进度互不串台（实测 1/18 vs 0/18）。"),
        ("差分标注衔接", "与 <small>/<ins>/<sup> 语义标注直通。"),
    ], size=12.2, gap=0.14)

    # ── Slide 11: Live Demo - Models Drawer & Status Ribbon ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "04 · 实机运行效果（v9）", "场景三：模型榜、30px 官方状态折叠条与 720px 详情抽屉", 11)
    add_img_fit(s, ASSETS / "live_06_model_drawer.png", 0.65, 1.5, 8.15, 5.1, caption="http://139.9.140.104 实测截图 · 模型详情抽屉（三标签页 · n<5 抑制 · 原生币种测算）")
    add_rect(s, 9.08, 1.5, 3.6, 5.1, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 9.35, 1.78, 3.05, 0.38, "更克制也更实用", size=17, color=INK, bold=True)
    add_bullets(s, 9.35, 2.32, 3.05, 3.9, [
        ("30px 状态条", "8 家厂商官方 API 状态收拢为可折叠细条，不再霸占整页。"),
        ("720px 详情抽屉", "概览 / 评测与实测 / 价格与接入三标签页无跳页浏览。"),
        ("统计学诚实", "样本 n<5 自动抑制百分位，标示「样本不足 · n=3」。"),
        ("原生币种测算", "支持按 token 量实时计算 ¥ 月度成本估算。"),
        ("渠道与缓存透明", "BYOK 仅本地预览不切换通道；缓存/实时问答明确区分，无伪余额。"),
    ], size=12.2, gap=0.14)

    # ── Slide 12: Live Demo - Opportunities CFP & Mobile Bottom Sheet ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "04 · 实机运行效果（v9）", "场景四：AI 机会 / CFP 征稿中心 + 移动端 44px 底栏证据抽屉", 12)
    add_img_fit(s, ASSETS / "live_07_opportunities.png", 0.65, 1.5, 7.65, 5.0, caption="AI 机会与活动中心（12 条机会 · CFP 征稿筛选 · 客户端一键导出 .ics 日历）")
    add_img_fit(s, ASSETS / "live_08_mobile_sheet.png", 8.65, 1.5, 4.03, 5.0, caption="移动端 390×844（44px 触控区 · 0px 滚动漂移）")

    # ── Slide 13: D6 Evaluation Charts ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "05 · 离线评测与调优", "基于 openJiuwen MetricEvaluator 的 64 案例零泄漏评测（D6）", 13)
    add_img_fit(s, ASSETS / "d6_eval_test_metrics.png", 0.65, 1.48, 7.35, 3.85)
    add_img_fit(s, ASSETS / "d6_composite_lift.png", 8.22, 1.48, 4.46, 3.85)
    add_rect(s, 0.65, 5.58, 12.03, 1.15, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 0.92, 5.72, 11.5, 0.35, "关键实测指标（held-out test, n=24, 8 个独立事件，按 event_id 切分零泄漏，test_used_for_tuning=false）", size=13, color=INK, bold=True)
    add_text(s, 0.92, 6.08, 11.5, 0.5, "match_accuracy：0.7917 (19/24) → 1.0000 (24/24)  |  repeat_open_reduction：0.6160 → 0.6992  |  false_dup：0/11  |  correction_miss：0/3  |  综合得分：0.8519 → 0.9248 (+0.0729)。注：标签为基于真实公开报道的规则标注，详见 docs/eval_report.md。", size=12, color=MUTED)

    # ── Slide 14: Ecosystem Assets (Agentic Hub) ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "06 · openJiuwen 生态贡献（20 分）", "6 个零耦合通用资产：3 Skill 已上架 + 3 插件审核中", 14)
    rows_spec = [
        (1.30, 1.60, "独立公开仓 openjiuwen-agent-kit（Apache-2.0，49/49 测试通过） · 以下 3 个 Skill 已上架 Agentic Hub", [
            ("openjiuwen-citation-gate-team", "SwarmSkill 专家团 · 双 ReActAgent 共识门禁", [
                "逐句核对证据 ID、URL 与引用护栏",
                "检查旧事实翻新与来源层级夸大",
                "覆盖软件/学术/企业知识库 3 领域夹具",
            ], "已上架 APPROVED（Hub 公开可下载）", SAGE),
            ("openjiuwen-tool-output-guard", "Skill / 通用 AgentRail · 工具输出脱敏护栏", [
                "零 harness 依赖，直接挂载普通 ReActAgent",
                "同步改写 tool_result 与 tool_msg.content",
                "嵌套 JSON 敏感键剥离 + 不可信边界标签",
            ], "已上架 APPROVED（Hub 公开可下载）", SAGE),
            ("openjiuwen-compat-preflight", "Skill + 零依赖 CLI · 兼容性预检工具", [
                "一键探测 #4366/#4367/#4368 等上游缺陷",
                "检测变量补注册与 LogExportResult 差异",
                "输出结构化 JSON 与可执行修复建议",
            ], "已上架 APPROVED（Hub 公开可下载）", SAGE),
        ]),
        (4.22, 4.52, "已提交 Agentic Hub 审核（2026-12-30 提交，公开源码即时可验，详情页审核通过后公开）", [
            ("openjiuwen-memory-safe-plugin", "agent-plugin · 记忆写入与索引安全插件", [
                "确定性 24 字符槽位映射修复 #4367 静默丢 ID",
                "按 (user, scope) 加锁防并发覆盖（#4109）",
                "自动补注册缺失记忆变量（update_variables）",
            ], "审核中（已提交 Hub） · 源码公开可核验", COBALT),
            ("openjiuwen-eval-holdout-plugin", "agent-plugin · 防泄漏留出集评测插件", [
                "按事件/文档组隔离切分，杜绝样本跨集泄漏",
                "直接调用 MetricEvaluator（规避 #4366）",
                "内置客服工单与企业文档跨领域夹具",
            ], "审核中（已提交 Hub） · 源码公开可核验", COBALT),
            ("openjiuwen-snapshot-paginator-plugin", "agent-plugin · 快照一致安全分页插件", [
                "跨页 build_id/ETag 一致性校验与 409 重启",
                "429 Retry-After 退避、503 fail-closed",
                "SSRF 防护、跨域重定向拦截与响应上限",
            ], "审核中（已提交 Hub） · 源码公开可核验", COBALT),
        ]),
    ]
    for label_y, card_y, row_label, cards in rows_spec:
        add_text(s, 0.65, label_y, 12.0, 0.28, row_label, size=12, color=INK, bold=True)
        ex = 0.65
        for ename, esub, epts, estatus, col in cards:
            add_rect(s, ex, card_y, 3.82, 2.42, fill_color=WHITE, border_color=col, radius=0.05, border_pt=1.5)
            name_size = 11.4 if len(ename) >= 34 else (12.4 if len(ename) >= 30 else 13.2)
            add_text(s, ex + 0.18, card_y + 0.12, 3.46, 0.34, ename, size=name_size, color=INK, bold=True)
            add_text(s, ex + 0.18, card_y + 0.48, 3.46, 0.3, esub, size=10.8, color=col, bold=True)
            body = "\n".join("• " + p for p in epts)
            add_text(s, ex + 0.16, card_y + 0.84, 3.5, 1.04, body, size=11, color=MUTED, line_spacing=1.3)
            add_rect(s, ex + 0.18, card_y + 1.92, 3.46, 0.36, fill_color=BG_PAPER, border_color=BORDER, radius=0.06)
            add_text(s, ex + 0.2, card_y + 1.94, 3.42, 0.32, estatus, size=10, color=MUTED, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
            ex += 4.1

    # ── Slide 15: Upstream Issues + PRs + Community Share ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "06 · 上游社区贡献（20 分）", "3 条上游 Issue 均获 status/ACCEPTED · 2 条修复 PR 均 ci-successful", 15)
    gitcode_nums = {"#4366": "GitCode #2937", "#4367": "GitCode #2938", "#4368": "GitCode #2939"}
    iy = 1.34
    for num, ititle, iurl in meta["issues"]:
        add_rect(s, 0.65, iy, 12.03, 1.08, fill_color=WHITE, border_color=BORDER, radius=0.04, border_pt=1.2)
        add_rect(s, 0.86, iy + 0.32, 1.05, 0.44, fill_color=COBALT, border_color=None, radius=0.15)
        add_text(s, 0.86, iy + 0.32, 1.05, 0.44, num, size=15, color=WHITE, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
        add_text(s, 2.1, iy + 0.10, 7.6, 0.34, ititle, size=15.5, color=INK, bold=True)
        add_text(s, 9.65, iy + 0.12, 2.85, 0.32, "status/ACCEPTED · 双向同步", size=10.5, color=SAGE, bold=True, align=PP_ALIGN.RIGHT)
        add_text(s, 2.1, iy + 0.48, 10.4, 0.28, f"{iurl}   |   {gitcode_nums.get(num, '')}", size=10.5, color=COBALT)
        desc_map = {
            "#4366": "openjiuwen.rsi 导入缺依赖；仓内附 repro.py 与核查说明（develop 已下沉函数内导入）。",
            "#4367": "24 字符固定槽位导致变长 ID 写入成功却在列表静默消失；附复现与向上兼容修复。",
            "#4368": "只改 tool_result 不同步 tool_msg.content 致私有内容仍进 LLM；附复现与双写修复。",
        }
        add_text(s, 2.1, iy + 0.78, 10.4, 0.26, desc_map.get(num, ""), size=10.5, color=MUTED)
        iy += 1.17
    prs_info = [
        ("PR #4369 · 兼容变长记忆 ID（fix(memory)）", "ci-successful · CLA 已签 · 68 passed\ngithub.com/openJiuwen-ai/agent-core/pull/4369"),
        ("PR #4370 · rewrite_tool_result 同步（feat(rail)）", "ci-successful · CLA 已签 · 37 passed\ngithub.com/openJiuwen-ai/agent-core/pull/4370"),
    ]
    px = 0.65
    for ptitle, psub in prs_info:
        add_rect(s, px, 4.88, 5.88, 1.1, fill_color=SAGE_BG, border_color=SAGE, radius=0.04, border_pt=1.4)
        add_text(s, px + 0.2, 4.98, 5.5, 0.34, ptitle, size=12.8, color=INK, bold=True)
        add_text(s, px + 0.2, 5.34, 5.5, 0.56, psub, size=10.5, color=SAGE, bold=True, line_spacing=1.25)
        px += 6.15
    add_rect(s, 0.65, 6.10, 12.03, 0.80, fill_color=WHITE, border_color=COBALT, radius=0.04)
    add_text(s, 0.85, 6.17, 11.65, 0.3, "GitCode 赛事讨论区 #830 已发布技术实践分享帖《智迹闻伴读实践：怎样让智能体只讲读者还没读过的进展？》（2026-12-30）", size=11.5, color=INK, bold=True)
    add_text(s, 0.85, 6.50, 11.65, 0.3, "https://gitcode.com/org/openJiuwen/discussions/830#discussion-comment-b9657b1b525a4e5f9e8549578960bbc6", size=9.5, color=COBALT)

    # ── Slide 16: Engineering Quality, Deployment & Soak Test ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "07 · 工程质量与稳定性", "轻量部署、自动化验证与多评委并发稳定性（2 vCPU / 2 GB ECS）", 16)
    boxes = [
        ("一键部署套件", "Dockerfile (python:3.12-slim)\ndocker-compose.yml\n非 root 运行 · 单 worker\nmem_limit: 1200m", COBALT),
        ("自动化测试矩阵", f"pytest {meta['test_count']} passed（0 失败）\n覆盖差分 / 记忆 / 工具 / Rail\n评测 / 生态资产 / v9 交互\nnode --check 零语法错误", SAGE),
        ("线上健康与实测", f"{meta['live_url']}\n模型：{meta['llm_name']}\n30m 浸泡 NRestarts=0\n客户端 2xx 率 99.991%（3 次 502）\n服务端窗口内 0 次 5xx", AMBER),
    ]
    bx = 0.65
    for bt, bb, col in boxes:
        add_rect(s, bx, 1.65, 3.82, 2.95, fill_color=WHITE, border_color=col, radius=0.05, border_pt=1.5)
        add_text(s, bx + 0.28, 1.92, 3.26, 0.4, bt, size=17, color=col, bold=True)
        add_text(s, bx + 0.28, 2.48, 3.26, 1.85, bb, size=12, color=INK, line_spacing=1.45)
        bx += 4.1
    add_rect(s, 0.65, 4.92, 12.03, 1.7, fill_color=WHITE, border_color=BORDER, radius=0.04)
    add_text(s, 0.95, 5.14, 11.4, 0.35, "复现与压测命令（零外部 CDN · 离线可跑非 LLM 全部核心功能）", size=14, color=INK, bold=True)
    add_text(s, 0.95, 5.56, 11.4, 0.85, "cp .env.example .env && docker compose up -d --build\npython -m pytest -v && python ecosystem/assets/news-verifier-critic-team/verifier_critic_pack.py\npython scripts/soak_test.py --base-url http://139.9.140.104 --duration-seconds 1800 --concurrency 4", size=12, color=COBALT, line_spacing=1.45)

    # ── Slide 17: Honest Boundaries & Roadmap ──
    s = prs.slides.add_slide(blank)
    add_chrome(s, "08 · 边界限制与路线图", "诚实标注当前边界，清晰规划并入主站与商业化演进", 17)
    add_rect(s, 0.65, 1.65, 5.8, 4.95, fill_color=AMBER_BG, border_color=AMBER, radius=0.04, border_pt=1.2)
    add_text(s, 0.95, 1.92, 5.2, 0.4, "当前已知边界与限制", size=18, color=AMBER, bold=True)
    add_bullets(s, 0.95, 2.48, 5.15, 3.8, [
        ("HTTP 与 PWA SW", "公网演示为 HTTP 不注册 SW；HTTPS 或 localhost 支持离线壳层。"),
        ("D6 评测标注口径", "64 案例基于 21 个真实事件规则标注，后续引入人工复核。"),
        ("openjiuwen.rsi 阻塞", "受 #4366 影响，暂直接调用 agent_evolving 公共 API。"),
        ("Agentic Hub 进度", "3 个 Skill 已上架；3 个插件审核中，源码已公开。"),
    ], size=12.2, gap=0.14)
    add_rect(s, 6.85, 1.65, 5.83, 4.95, fill_color=SAGE_BG, border_color=SAGE, radius=0.04, border_pt=1.2)
    add_text(s, 7.15, 1.92, 5.2, 0.4, "赛后演进路线图", size=18, color=SAGE, bold=True)
    add_bullets(s, 7.15, 2.48, 5.2, 3.8, [
        ("并入主站与 HTTPS", "对齐 auratracer.kyleforge.com 主站 HTTPS 与全量事件库。"),
        ("生态审核与 PR 合入", "跟进 3 个 Hub 插件审核与 PR #4369 / #4370 合入上游。"),
        ("商业化模型计费", "阅读/差分永久免费；模型调用按量或 BYOK，不设会员墙。"),
        ("多语言与移动端", "英文科技信源体检与移动端 PWA 推送。"),
    ], size=12.2, gap=0.14)

    # ── Slide 18: Closing / Team & Links ──
    s = prs.slides.add_slide(blank)
    set_bg(s, INK)
    accent = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.22), Inches(7.5))
    accent.fill.solid()
    accent.fill.fore_color.rgb = SAGE
    accent.line.fill.background()
    add_text(s, 0.95, 1.5, 11.0, 0.4, "THANK YOU  ·  智迹闻", size=14, color=RGBColor(0x6E, 0xE7, 0xB7), bold=True)
    add_text(s, 0.95, 2.15, 11.4, 1.0, "感谢评委老师！欢迎实机体验「伴读」", size=40, color=WHITE, bold=True)
    add_text(s, 0.95, 3.2, 11.2, 0.6, "让 AI 帮你读「变化」，每句结论必有出处。", size=20, color=RGBColor(0xD1, 0xD5, 0xDB))
    links = [
        ("在线 DEMO 体验地址", meta["live_url"]),
        ("开源仓库（Apache-2.0）", "github.com/yklbigdata/auratracer-companion-demo  ·  套件 openjiuwen-agent-kit"),
        ("Hub 资产与上游贡献", "Hub 3 Skill 已上架 + 3 插件审核中  |  Issue #4366-4368  |  PR #4369 / #4370"),
        ("源码版本与社区实践", f"代码版本 {meta['commit_sha']}  ·  pytest {meta['test_count']} passed  ·  GitCode #830 实践帖已发"),
    ]
    ly = 4.25
    for k, v in links:
        add_rect(s, 0.95, ly, 11.3, 0.58, fill_color=RGBColor(0x25, 0x28, 0x31), border_color=RGBColor(0x3B, 0x41, 0x52), radius=0.08)
        add_text(s, 1.2, ly + 0.14, 2.9, 0.3, k, size=12.5, color=RGBColor(0x93, 0xB4, 0xFF), bold=True)
        add_text(s, 4.15, ly + 0.14, 7.9, 0.3, v, size=13, color=WHITE, bold=False)
        ly += 0.72

    target = Path(out_pptx) if out_pptx is not None else DEFAULT_OUT_PPTX
    target.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(target))
    print(f"PPTX_OK slides={len(prs.slides)} path={target} size={target.stat().st_size}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PPTX, help="Output defense.pptx path")
    args = parser.parse_args()
    build(args.out)
