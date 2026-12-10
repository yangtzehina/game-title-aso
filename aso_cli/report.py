"""Terminal, Markdown, CSV, and JSON report generators."""

from __future__ import annotations

import csv
import datetime as dt
import json
import unicodedata
from dataclasses import asdict
from pathlib import Path

from .index_weights import format_compact_index
from .scoring import CandidateEvaluation
from .subtitle import SubtitleEvaluation
from .suggest import RootSuggestProfile


def _display_width(text: str) -> int:
    width = 0
    for ch in text:
        width += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return width


def _pad_display(text: str, target_width: int) -> str:
    cur = _display_width(text)
    if cur >= target_width:
        return text
    return text + " " * (target_width - cur)


def _source_label(ev: CandidateEvaluation) -> str:
    if ev.spec.is_matrix and ev.spec.is_manual:
        return "矩阵+手动"
    if ev.spec.is_manual:
        return "手动备选"
    return "矩阵组合"


def _escape_md_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def format_terminal_summary(
    evaluations: list[CandidateEvaluation],
    selling_roots: list[str],
    genre_roots: list[str],
    root_profiles: dict[str, RootSuggestProfile],
    top_n: int = 15,
    index_override_count: int = 0,
    subtitle_evaluations: list[SubtitleEvaluation] | None = None,
) -> str:
    """Render a compact, readable terminal summary."""
    lines: list[str] = []
    lines.append("")
    lines.append(f"=== 游戏起名 ASO/SEO 初筛结果 (共评估 {len(evaluations)} 个候选名，展示 Top {min(top_n, len(evaluations))}) ===")
    header = (
        f"{'排名':<4} {_pad_display('候选名', 16)} {'来源':<8} "
        f"{'综合':>5} {'需求':>5} {'避撞':>5} {'规范':>5}  {'风险':<7}  主要碰撞/诊断"
    )
    lines.append(header)
    lines.append("-" * 104)

    for idx, ev in enumerate(evaluations[:top_n], start=1):
        src = _source_label(ev)
        reason = ev.risk_reasons[0] if ev.risk_reasons else "-"
        if len(reason) > 42:
            reason = reason[:41] + "…"
        lines.append(
            f"{idx:<4} {_pad_display(ev.spec.name, 16)} {_pad_display(src, 8)} "
            f"{ev.total_score:>5.1f} {ev.demand_score:>5.1f} {ev.uniqueness_score:>5.1f} "
            f"{ev.platform_fit_score:>5.1f}  {ev.verdict:<7}  {reason}"
        )

    manual_evs = [(i + 1, ev) for i, ev in enumerate(evaluations) if ev.spec.is_manual]
    if manual_evs:
        lines.append("")
        lines.append("--- 手动备选名专项体检 ---")
        for rank, ev in manual_evs:
            lines.append(
                f"  #{rank} {ev.spec.name}: 综合 {ev.total_score:.1f} "
                f"(需求 {ev.demand_score:.1f} / 避撞 {ev.uniqueness_score:.1f} / 规范 {ev.platform_fit_score:.1f}) "
                f"[{ev.verdict}] -> {'；'.join(ev.risk_reasons)}"
            )

    sell_ranked = sorted(
        [root_profiles[r] for r in selling_roots if r in root_profiles],
        key=lambda x: x.demand_score,
        reverse=True,
    )
    genre_ranked = sorted(
        [root_profiles[r] for r in genre_roots if r in root_profiles],
        key=lambda x: x.demand_score,
        reverse=True,
    )
    lines.append("")
    lines.append(
        "卖点词根需求排序: "
        + " > ".join(f"{p.root}({p.demand_score:.0f})" for p in sell_ranked)
    )
    lines.append(
        "品类词根需求排序: "
        + " > ".join(f"{p.root}({p.demand_score:.0f})" for p in genre_ranked)
    )
    if index_override_count > 0:
        lines.append(
            f"实测指数权重: 已导入 {index_override_count}/{len(root_profiles)} 个词根的微信指数/巨量算数实测数据覆盖下拉估算。"
        )
    if subtitle_evaluations:
        lines.append("")
        lines.append(f"=== 「主名 + 副标题」量化推荐 Top {min(10, len(subtitle_evaluations))} (共评估 {len(subtitle_evaluations)} 组) ===")
        lines.append(
            f"{'排名':<4} {_pad_display('完整游戏名', 32)} {'风格':<8} "
            f"{'综合':>5} {'底座':>5} {'增量':>5} {'奇观':>5} {'长':>4} {'净':>4}  增量覆盖热词"
        )
        lines.append("-" * 108)
        for idx, sub in enumerate(subtitle_evaluations[:10], start=1):
            kws = "/".join(sub.added_keywords[:4]) or "-"
            lines.append(
                f"{idx:<4} {_pad_display(sub.full_title, 32)} {_pad_display(sub.style, 8)} "
                f"{sub.total_score:>5.1f} {sub.main_base_score:>5.1f} {sub.seo_incremental_score:>5.1f} "
                f"{sub.ctr_hook_score:>5.1f} {sub.length_fit_score:>4.0f} {sub.clean_score:>4.0f}  {kws}"
            )
    return "\n".join(lines)


def write_csv_report(evaluations: list[CandidateEvaluation], path: Path) -> None:
    """Export all evaluated candidates to UTF-8-SIG CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "排名",
        "候选名",
        "卖点词",
        "品类词",
        "来源",
        "综合分",
        "需求分",
        "需求分来源",
        "避撞分",
        "平台规范分",
        "风险等级",
        "TapTap最相近竞品",
        "TapTap强碰撞数",
        "AppStoreCN碰撞",
        "SteamCN碰撞",
        "全网精确命中数",
        "全网游戏站命中",
        "全网非游戏遮蔽",
        "Bing精确估计数",
        "全名下拉联想数",
        "下拉游戏词数",
        "下拉占坑词数",
        "主要风险与诊断",
        "平台合规与优化建议",
        "代表性下拉词",
        "代表性全网命中",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for idx, ev in enumerate(evaluations, start=1):
            writer.writerow(
                {
                    "排名": idx,
                    "候选名": ev.spec.name,
                    "卖点词": ev.spec.selling_root,
                    "品类词": ev.spec.genre_root,
                    "来源": _source_label(ev),
                    "综合分": ev.total_score,
                    "需求分": ev.demand_score,
                    "需求分来源": ev.demand_source,
                    "避撞分": ev.uniqueness_score,
                    "平台规范分": ev.platform_fit_score,
                    "风险等级": ev.verdict,
                    "TapTap最相近竞品": ev.taptap_top_hit,
                    "TapTap强碰撞数": ev.taptap_exact_count + ev.taptap_near_count,
                    "AppStoreCN碰撞": ev.appstore_hit,
                    "SteamCN碰撞": ev.steam_hit,
                    "全网精确命中数": ev.web_exact_hits,
                    "全网游戏站命中": ev.web_game_hits,
                    "全网非游戏遮蔽": ev.web_noise_hits,
                    "Bing精确估计数": ev.bing_effective_count,
                    "全名下拉联想数": ev.suggest_total,
                    "下拉游戏词数": ev.suggest_game_hits,
                    "下拉占坑词数": ev.suggest_occupied_hits,
                    "主要风险与诊断": " | ".join(ev.risk_reasons),
                    "平台合规与优化建议": " | ".join(ev.lint_notes),
                    "代表性下拉词": " / ".join(ev.suggest_samples),
                    "代表性全网命中": " | ".join(ev.web_samples),
                }
            )


def write_subtitle_csv_report(subtitle_evals: list[SubtitleEvaluation], path: Path) -> None:
    """Export all evaluated Main + Subtitle pairs to UTF-8-SIG CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "排名",
        "完整游戏名",
        "主名",
        "副标题",
        "风格",
        "综合分",
        "主名底座(35%)",
        "增量SEO(25%)",
        "奇观CTR(20%)",
        "展示长度(10%)",
        "合规洁净(10%)",
        "新增覆盖热词",
        "重复浪费词",
        "推荐渠道",
        "诊断与建议",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for idx, sub in enumerate(subtitle_evals, start=1):
            writer.writerow(
                {
                    "排名": idx,
                    "完整游戏名": sub.full_title,
                    "主名": sub.main_name,
                    "副标题": sub.subtitle,
                    "风格": sub.style,
                    "综合分": sub.total_score,
                    "主名底座(35%)": sub.main_base_score,
                    "增量SEO(25%)": sub.seo_incremental_score,
                    "奇观CTR(20%)": sub.ctr_hook_score,
                    "展示长度(10%)": sub.length_fit_score,
                    "合规洁净(10%)": sub.clean_score,
                    "新增覆盖热词": " / ".join(sub.added_keywords),
                    "重复浪费词": " / ".join(sub.repeated_terms),
                    "推荐渠道": sub.channel_fit,
                    "诊断与建议": " | ".join(sub.notes),
                }
            )


def write_markdown_report(
    evaluations: list[CandidateEvaluation],
    selling_roots: list[str],
    genre_roots: list[str],
    root_profiles: dict[str, RootSuggestProfile],
    path: Path,
    top_n: int = 15,
    project_desc: str = "",
    include_web: bool = True,
    index_override_count: int = 0,
    index_file: Path | None = None,
    template_path: Path | None = None,
    preset_path: Path | None = None,
    subtitle_evaluations: list[SubtitleEvaluation] | None = None,
) -> None:
    """Export structured Markdown ASO/SEO screening report with WeChat/OceanEngine checklists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    top_items = evaluations[:top_n]
    manual_items = [(i + 1, ev) for i, ev in enumerate(evaluations) if ev.spec.is_manual]
    risky_items = [(i + 1, ev) for i, ev in enumerate(evaluations) if ev.verdict in ("TAKEN", "RISKY")]

    lines: list[str] = []
    lines.append("# 游戏起名 SEO / ASO 初筛报告")
    lines.append("")
    if project_desc:
        lines.append(f"- **目标产品**：{project_desc}")
    lines.append(f"- **生成时间**：{now_str}")
    lines.append(f"- **候选总数**：{len(evaluations)} 个（卖点词 {len(selling_roots)} 个 × 品类词 {len(genre_roots)} 个 + 手动备选）")
    web_note = "360搜索 + Bing CN 精确短语" if include_web else "已跳过网页搜索（仅商店与联想词）"
    lines.append(
        "- **公开数据源**：百度 / Bing / 360 / B站下拉联想 + TapTap 游戏库搜索 + App Store CN + Steam CN + "
        + web_note
    )
    if index_override_count > 0:
        idx_src = str(index_file) if index_file else "外部指数文件"
        lines.append(
            f"- **实测指数覆盖**：已导入 `{idx_src}`，使用微信指数/巨量算数实测数据覆盖 **{index_override_count}/{len(root_profiles)}** 个词根的需求分"
        )
    else:
        lines.append("- **需求分模式**：当前为公开下拉联想估算（可通过 `--index-file` 导入微信指数/巨量算数实测重算）")
    lines.append(
        "- **评分公式**：`综合分 = 0.45 × 避撞洁净分 + 0.35 × 词根需求分 + 0.20 × 平台规范分`"
        "（`TAKEN` 封顶 49.9，`RISKY` 封顶 69.9）"
    )
    lines.append("")

    # Section 1: Manual Candidates Checkup
    if manual_items:
        lines.append("## 一、当前备选名专项体检")
        lines.append("")
        for rank, ev in manual_items:
            lines.append(f"### #{rank} `{ev.spec.name}`（风险等级：**{ev.verdict}**，综合分：**{ev.total_score}**）")
            lines.append(
                f"- **分项得分**：词根需求 `{ev.demand_score}` ｜ 避撞洁净 `{ev.uniqueness_score}` ｜ 平台规范 `{ev.platform_fit_score}`"
            )
            lines.append(f"- **TapTap 碰撞**：{ev.taptap_top_hit}")
            lines.append(f"- **App Store CN / Steam CN**：{ev.appstore_hit} ｜ {ev.steam_hit}")
            lines.append(
                f"- **全网精确信号**：精确命中 `{ev.web_exact_hits}` 条"
                f"（游戏站 `{ev.web_game_hits}` 条，非游戏遮蔽 `{ev.web_noise_hits}` 条）"
            )
            if ev.suggest_samples:
                lines.append(f"- **公开下拉联想示例**：{' / '.join(ev.suggest_samples)}")
            lines.append(f"- **风险与诊断**：{'；'.join(ev.risk_reasons)}")
            lines.append(f"- **平台合规建议**：{'；'.join(ev.lint_notes)}")
            lines.append("")

    # Section 2: Top N Ranking
    lines.append(f"## 二、Top {len(top_items)} 候选名推荐榜")
    lines.append("")
    lines.append(
        "| 排名 | 候选名 | 来源 | 综合分 | 需求分 | 避撞分 | 规范分 | 风险 | TapTap / 商店主要碰撞 | 核心诊断 |"
    )
    lines.append("|---:|---|---|---:|---:|---:|---:|---|---|---|")
    for idx, ev in enumerate(top_items, start=1):
        store_summary = ev.taptap_top_hit
        if ev.appstore_hit not in ("无碰撞", "检查失败"):
            store_summary += f" / iOS:{ev.appstore_hit}"
        diag = "；".join(ev.risk_reasons[:2])
        lines.append(
            f"| {idx} | **{_escape_md_cell(ev.spec.name)}** | {_source_label(ev)} | "
            f"{ev.total_score:.1f} | {ev.demand_score:.1f} | {ev.uniqueness_score:.1f} | "
            f"{ev.platform_fit_score:.1f} | `{ev.verdict}` | "
            f"{_escape_md_cell(store_summary)} | {_escape_md_cell(diag)} |"
        )
    lines.append("")

    # Highlight Top 5 actionable insights
    lines.append("### 头部候选名落地建议（Top 5）")
    lines.append("")
    for idx, ev in enumerate(top_items[:5], start=1):
        tips = "；".join(ev.lint_notes[:2])
        lines.append(
            f"{idx}. **{ev.spec.name}**（`{ev.verdict}`，综合 `{ev.total_score}`）："
            f"{'；'.join(ev.risk_reasons[:1])}。{tips}。"
        )
    lines.append("")

    # Section 3: Root Demand Heatmap
    lines.append("## 三、词根搜索需求热力表（下拉联想与实测指数拆解）")
    lines.append("")
    lines.append("| 类型 | 词根 | 需求分 | 数据来源 | 实测指数(微信/巨量/涨幅) | 覆盖引擎数(4) | 直接联想数 | 直接含游戏词 | 游戏后缀拓展词示例 |")
    lines.append("|---|---|---:|---|---|---:|---:|---:|---|")
    all_roots = [root_profiles[r] for r in selling_roots + genre_roots if r in root_profiles]
    all_roots.sort(key=lambda x: (x.role != "selling", -x.demand_score))
    for prof in all_roots:
        role_zh = "卖点词" if prof.role == "selling" else "品类词"
        src_zh = "实测指数" if prof.demand_source == "real_index" else "下拉估算"
        if prof.demand_source == "real_index":
            wx_s = format_compact_index(prof.wechat_index)
            oc_s = format_compact_index(prof.ocean_index)
            tr_s = f"{prof.trend_pct:+.1f}%" if prof.trend_pct is not None else "-"
            idx_cell = f"{wx_s} / {oc_s} / {tr_s}"
        else:
            idx_cell = "-"
        samples = " / ".join(prof.game_modifier_suggestions[:5]) or " / ".join(prof.unique_suggestions[:4]) or "-"
        lines.append(
            f"| {role_zh} | **{prof.root}** | {prof.demand_score:.1f} | {src_zh} | {idx_cell} | {prof.source_hit_count}/4 | "
            f"{len(prof.unique_suggestions)} | {len(prof.game_suggestions)} | {_escape_md_cell(samples)} |"
        )
    lines.append("")

    # Section 4: Crowded / High-Risk Exclusion List
    lines.append("## 四、高危撞名与红海避坑清单（TAKEN / RISKY）")
    lines.append("")
    if risky_items:
        lines.append("| 原排名 | 候选名 | 风险等级 | 避撞分 | 碰撞与遮蔽证据 |")
        lines.append("|---:|---|---|---:|---|")
        for rank, ev in risky_items:
            evidence = "；".join(ev.risk_reasons)
            if ev.web_samples:
                evidence += f"（网页：{'; '.join(ev.web_samples[:2])}）"
            lines.append(
                f"| {rank} | {_escape_md_cell(ev.spec.name)} | `{ev.verdict}` | {ev.uniqueness_score:.1f} | {_escape_md_cell(evidence)} |"
            )
    else:
        lines.append("本次筛选未发现 `TAKEN` 或 `RISKY` 级高危撞名候选。")
    lines.append("")

    # Section 5: Copy-Paste Checklist for WeChat Index & OceanEngine
    lines.append("## 五、可直接粘贴去「微信指数」「巨量算数」复核的词根清单")
    lines.append("")
    lines.append(
        "> 说明：微信指数与巨量算数有登录/验证码保护，本工具遵循规范不硬爬。建议直接复制下方分组词条，"
        "粘贴到微信小程序「微信指数」与网页端「巨量算数（trend.oceanengine.com）」对比最近 30 天搜索/内容指数。"
    )
    lines.append("")

    sell_sorted = sorted(
        [root_profiles[r] for r in selling_roots if r in root_profiles],
        key=lambda x: x.demand_score,
        reverse=True,
    )
    genre_sorted = sorted(
        [root_profiles[r] for r in genre_roots if r in root_profiles],
        key=lambda x: x.demand_score,
        reverse=True,
    )
    top10_names = [ev.spec.name for ev in evaluations[:10] if ev.verdict != "TAKEN"]
    if len(top10_names) < 10:
        for ev in evaluations:
            if ev.spec.name not in top10_names:
                top10_names.append(ev.spec.name)
            if len(top10_names) >= 10:
                break

    lines.append("### 1）核心卖点词根对比组（测高空/反重力题材自然热度）")
    lines.append("```text")
    lines.extend([p.root for p in sell_sorted])
    lines.append("```")
    lines.append("")

    lines.append("### 2）核心品类词根对比组（定最终尾词流量上限）")
    lines.append("```text")
    lines.extend([p.root for p in genre_sorted])
    lines.append("```")
    lines.append("")

    lines.append("### 3）高潜候选名 Top 10 复核组（测全名认知基线与异议热词）")
    lines.append("```text")
    lines.extend(top10_names)
    lines.append("```")
    lines.append("")

    lines.append("### 4）长尾场景组合词（验证抖音短视频话题与微信搜一搜长尾）")
    lines.append("```text")
    lines.extend(
        [
            "高空飞车",
            "摩天大楼飞车",
            "反重力赛车",
            "3D飞车小游戏",
            "开放世界赛车",
            "空中特技飞车",
        ]
    )
    lines.append("```")
    lines.append("")

    lines.append("### 5）3 分钟人工终审与实测权重回灌 SOP（避开强登录/防抢注）")
    lines.append("1. **微信搜一搜 → 小游戏 Tab**：逐个输入 Top 5 候选名，确认「小游戏」分类下无精准重名（微信小游戏名称全网唯一、先占先得）。")
    lines.append("2. **抖音搜索框下拉 + 小游戏 Tab**：输入前 5 个候选名，观察是否弹出无关影视/热梗抢流，同时看同类视频话题播放量。")
    lines.append("3. **微信指数 / 巨量算数回灌重算**：打开已导出的填报模板 `" + (str(template_path) if template_path else "aso-cli/output/latest_index_template.csv") + "`，填入查到的真实「微信指数 / 巨量算数 / 近30天涨幅%」（支持 `1200万`、`85万`、`+35%` 格式），然后执行下方命令秒级重算最终排名（自动复用本地缓存，无需重新抓取网页）：")
    lines.append("   ```bash")
    preset_flag = f" --preset {preset_path}" if preset_path else ""
    tpl_arg = str(template_path) if template_path else "aso-cli/output/latest_index_template.csv"
    lines.append(f"   python3 aso-cli/aso_screen.py{preset_flag} --index-file {tpl_arg}")
    lines.append("   ```")
    lines.append("4. **双语命名建议**：如中文最终选定类似 `反重力狂飙` / `失重狂飙`，可在 TapTap/Steam/视频标题副标搭配 `Zero-G Rush`（例如：`反重力狂飙：Zero-G Rush`），兼顾中文搜一搜与海外/硬核辨识度。")
    lines.append("")

    if subtitle_evaluations:
        sub_top = subtitle_evaluations[: min(top_n, len(subtitle_evaluations))]
        lines.append(f"## 六、「主名 + 副标题」量化打分推荐榜（Top {len(sub_top)}）")
        lines.append("")
        lines.append(
            "- **评分公式**：`综合分 = 0.35 × 主名底座 + 0.25 × 增量SEO覆盖(扣重复词) + 0.20 × 奇观CTR钩子 + 0.10 × 展示长度 + 0.10 × 合规洁净`"
        )
        lines.append(
            "- **核心思路**：主名负责**零撞名 + 好记住**，副标题负责**用动作奇观把 0.5 秒差异点打透，并错位补齐主名没覆盖到的高搜词根（如 `开放世界 / 超跑 / 摩天大楼 / 高空 / 大回环`）**。"
        )
        lines.append("")
        lines.append(
            "| 排名 | 完整游戏名 | 风格 | 综合分 | 主名底座 | 增量SEO | 奇观CTR | 长度 | 合规 | 新增覆盖热词 | 推荐适用渠道 |"
        )
        lines.append("|---:|---|---|---:|---:|---:|---:|---:|---:|---|---|")
        for idx, sub in enumerate(sub_top, start=1):
            kws = " / ".join(sub.added_keywords[:4]) or "-"
            rep = f"（重复:{'/'.join(sub.repeated_terms)}）" if sub.repeated_terms else ""
            lines.append(
                f"| {idx} | **{_escape_md_cell(sub.full_title)}** | {sub.style} | "
                f"{sub.total_score:.1f} | {sub.main_base_score:.1f} | {sub.seo_incremental_score:.1f} | "
                f"{sub.ctr_hook_score:.1f} | {sub.length_fit_score:.0f} | {sub.clean_score:.0f} | "
                f"{_escape_md_cell(kws + rep)} | {_escape_md_cell(sub.channel_fit)} |"
            )
        lines.append("")

        # Style comparison summary
        by_style: dict[str, SubtitleEvaluation] = {}
        for sub in subtitle_evaluations:
            if sub.style not in by_style:
                by_style[sub.style] = sub
        if by_style:
            lines.append("### 各副标题流派最高分代表对比")
            lines.append("")
            for st, rep_sub in by_style.items():
                note_txt = "；".join(rep_sub.notes[:2]) if rep_sub.notes else "-"
                lines.append(
                    f"- **{st}**：`{rep_sub.full_title}`（综合 `{rep_sub.total_score}`｜增量SEO `{rep_sub.seo_incremental_score}`｜奇观CTR `{rep_sub.ctr_hook_score}`）— {note_txt}"
                )
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def write_json_report(
    evaluations: list[CandidateEvaluation],
    root_profiles: dict[str, RootSuggestProfile],
    path: Path,
    subtitle_evaluations: list[SubtitleEvaluation] | None = None,
) -> None:
    """Export raw structured evaluation data as JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now().isoformat(),
        "roots": {k: asdict(v) for k, v in root_profiles.items()},
        "candidates": [asdict(ev) for ev in evaluations],
        "subtitles": [asdict(sub) for sub in (subtitle_evaluations or [])],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
