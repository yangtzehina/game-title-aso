"""Quantitative scoring and recommendation engine for Main Title + Subtitle pairs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .scoring import CandidateEvaluation
from .suggest import RootSuggestProfile

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

DOMAIN_BONUS_KEYWORDS: dict[str, float] = {
    "大回环": 76.0,
    "摩天大楼": 78.5,
    "摩天楼": 78.0,
    "楼顶": 72.0,
    "自由驾驶": 82.0,
    "自由飙车": 82.0,
    "3D": 80.0,
    "起飞": 75.0,
    "腾空": 70.0,
    "上天": 74.0,
    "漂移": 88.0,
    "反重力": 78.5,
}

PILLARS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("高空建筑", ("摩天大楼", "摩天楼", "楼顶", "高空", "云端", "天际", "摩天")),
    ("超跑载具", ("超跑", "飞车", "赛车", "飙车")),
    ("奇观物理", ("大回环", "起飞", "冲上", "冲出", "穿越", "飞跃", "上天", "反重力", "失重", "zero-g")),
    ("开放自由", ("开放世界", "自由驾驶", "自由飙车", "都市")),
)

ACTIVE_MOTION_VERBS = ("起飞", "冲上", "冲出", "穿越", "飞跃", "上天", "飙车", "驾驶", "狂飙")

HOOK_STYLE_MARKERS = ("我靠", "逆袭", "首富", "暴富", "负债", "开局", "别在")
TONE_MISMATCH_WORDS = ("首富", "暴富", "逆袭", "破产", "负债")

IP_BLACKLIST = (
    "gta",
    "侠盗",
    "地平线",
    "qq飞车",
    "极品飞车",
    "狂野飙车",
    "巅峰极速",
    "王牌竞速",
    "速度与激情",
)

AUDIT_SENSITIVE_WORDS = ("最强", "第一", "绝对", "破解", "无限钻石", "免费领", "暴富", "首富")


@dataclass
class SubtitleSpec:
    """Subtitle candidate with optional explicit style label."""

    text: str
    style: str = ""


@dataclass
class SubtitleEvaluation:
    """Complete quantitative evaluation for a Main + Subtitle combination."""

    main_name: str
    subtitle: str
    full_title: str
    style: str
    total_score: float
    main_base_score: float
    seo_incremental_score: float
    ctr_hook_score: float
    length_fit_score: float
    clean_score: float
    added_keywords: list[str] = field(default_factory=list)
    repeated_terms: list[str] = field(default_factory=list)
    channel_fit: str = ""
    notes: list[str] = field(default_factory=list)


def infer_subtitle_style(text: str) -> str:
    """Infer subtitle positioning style when not explicitly provided."""
    cleaned = text.strip()
    if any(m in cleaned for m in HOOK_STYLE_MARKERS):
        return "网文口播"
    if not CJK_RE.search(cleaned):
        return "双语品质"
    if any(v in cleaned for v in ("起飞", "冲上", "冲出", "穿越", "上天", "大回环", "楼顶")):
        return "动作奇观"
    if any(k in cleaned for k in ("开放世界", "超跑", "特技", "自由驾驶", "都市", "3D", "3d")):
        return "SEO长尾"
    return "通用"


def _display_units(text: str) -> float:
    cjk = len(CJK_RE.findall(text))
    other = len(text) - cjk
    return cjk + other * 0.5


def _cjk_bigrams(text: str) -> set[str]:
    seq = "".join(CJK_RE.findall(text))
    return {seq[i : i + 2] for i in range(len(seq) - 1)} if len(seq) >= 2 else set()


def _find_repeated_terms(
    main_name: str,
    subtitle: str,
    kw_pool: dict[str, float],
) -> list[str]:
    main_lower = main_name.lower()
    sub_lower = subtitle.lower()
    repeated: list[str] = []

    for kw in sorted(kw_pool.keys(), key=len, reverse=True):
        if len(kw) < 2:
            continue
        kl = kw.lower()
        if kl in main_lower and kl in sub_lower:
            if not any(kl in prev.lower() for prev in repeated):
                repeated.append(kw)

    for bg in sorted(_cjk_bigrams(main_name) & _cjk_bigrams(subtitle)):
        if not any(bg in prev for prev in repeated):
            repeated.append(bg)

    return repeated


def _score_seo_incremental(
    main_name: str,
    subtitle: str,
    root_profiles: dict[str, RootSuggestProfile],
) -> tuple[float, list[str], list[str], list[str]]:
    kw_pool: dict[str, float] = dict(DOMAIN_BONUS_KEYWORDS)
    for root, prof in root_profiles.items():
        kw_pool[root] = max(kw_pool.get(root, 0.0), prof.demand_score)

    main_lower = main_name.lower()
    sub_lower = subtitle.lower()
    repeated = _find_repeated_terms(main_name, subtitle, kw_pool)

    if not CJK_RE.search(subtitle):
        return 32.0, [], repeated, ["纯英文副标题中文增量检索较弱，主供海外/硬核英文辨识"]

    raw_hits: list[tuple[str, float]] = []
    for kw, score in kw_pool.items():
        kl = kw.lower()
        if kl in sub_lower and kl not in main_lower:
            raw_hits.append((kw, score))

    # Deduplicate overlapping keywords by preferring longer spans first, then higher score
    raw_hits.sort(key=lambda x: (-len(x[0]), -x[1]))
    added: list[str] = []
    added_scores: list[float] = []
    for kw, score in raw_hits:
        kl = kw.lower()
        if any(kl in prev.lower() for prev in added):
            continue
        added.append(kw)
        added_scores.append(score)

    top_scores = sorted(added_scores, reverse=True)[:3]
    weights = (0.45, 0.35, 0.25)
    base = sum(s * w for s, w in zip(top_scores, weights))
    base = min(100.0, base)

    notes: list[str] = []
    if added:
        notes.append(f"增量覆盖热词: {' / '.join(added[:4])}")
    else:
        notes.append("未新增高热搜索词根")

    rep_penalty = min(35.0, len(repeated) * 15.0)
    if repeated:
        notes.append(f"主副标题重复词「{'/'.join(repeated)}」扣{int(rep_penalty)}分（建议错位互补）")

    score = round(max(0.0, min(100.0, base - rep_penalty)), 1)
    return score, added, repeated, notes


def _covered_pillars(text: str) -> set[str]:
    lower = text.lower()
    covered: set[str] = set()
    for pname, markers in PILLARS:
        if any(m in lower for m in markers):
            covered.add(pname)
    return covered


def _score_ctr_hook(main_name: str, subtitle: str, style: str) -> tuple[float, list[str]]:
    full_text = f"{main_name} {subtitle}"
    main_pillars = _covered_pillars(main_name)
    full_pillars = _covered_pillars(full_text)
    new_pillars = full_pillars - main_pillars

    score = 52.0 + min(36.0, len(full_pillars) * 10.0)
    notes: list[str] = []

    sub_lower = subtitle.lower()
    if any(v in sub_lower for v in ACTIVE_MOTION_VERBS):
        score += 10.0
    if new_pillars:
        score += 6.0
        notes.append(f"副标题补齐卖点维度: {'/'.join(sorted(new_pillars))}")

    if style == "网文口播":
        score += 4.0
        if any(w in subtitle for w in TONE_MISMATCH_WORDS):
            score -= 10.0
            notes.append("抖音买量CTR高，但TapTap易显土味/换皮感")
    elif style == "双语品质":
        score -= 4.0
        notes.append("海外/硬核调性佳，但中文玩家0.5秒玩法理解度略弱")

    return round(max(0.0, min(100.0, score)), 1), notes


def _score_length_fit(
    main_name: str,
    subtitle: str,
    kw_pool_keys: set[str],
) -> tuple[float, list[str]]:
    sub_units = _display_units(subtitle)
    full_title = f"{main_name}：{subtitle}"
    full_units = _display_units(full_title)
    notes: list[str] = []

    if 5.0 <= sub_units <= 9.0 and 9.0 <= full_units <= 15.0:
        score = 100.0
    elif sub_units < 5.0:
        score = 88.0
    elif full_units <= 18.0:
        score = 82.0
        notes.append("完整标题略长，TapTap移动端列表末尾可能省略")
    else:
        score = 64.0
        notes.append("完整标题过长，信息流卡片易被截断")

    # Detect pure noun-stacking without verb/connector
    matched_nouns = [k for k in kw_pool_keys if len(k) >= 2 and k.lower() in subtitle.lower()]
    has_verb = any(v in subtitle for v in ACTIVE_MOTION_VERBS) or any(c in subtitle for c in ("的", "从", "去", "到"))
    if len(matched_nouns) >= 4 and not has_verb:
        score = max(0.0, score - 15.0)
        notes.append("疑似纯名词堆砌关键词，平台审核与可读性风险上升")

    return round(score, 1), notes


def _score_clean(subtitle: str) -> tuple[float, list[str]]:
    lower = subtitle.lower()
    notes: list[str] = []
    if any(ip in lower for ip in IP_BLACKLIST):
        notes.append("命中高危IP/竞品商标黑名单，极易被平台审核驳回或下架")
        return 20.0, notes

    hits = [w for w in AUDIT_SENSITIVE_WORDS if w in subtitle]
    if hits:
        pen = min(60.0, len(hits) * 12.0)
        notes.append(f"含平台审核敏感词「{'/'.join(hits)}」")
        return round(100.0 - pen, 1), notes
    return 100.0, notes


def _recommend_channel(style: str, clean_score: float, length_fit_score: float) -> str:
    if clean_score < 60.0:
        return "审核高危（不建议直接使用）"
    if style == "网文口播":
        return "抖音买量/口播测CTR（TapTap主榜慎用）"
    if style == "双语品质":
        return "TapTap硬核区 / Steam / 海外双语"
    if style == "SEO长尾":
        return "TapTap + AppStore SEO搜量承接"
    if length_fit_score >= 90.0:
        return "TapTap主推 / 抖音宣发（微信作简介文案）"
    return "TapTap详情页 / 抖音短视频宣发"


def score_subtitle_pair(
    main_eval: CandidateEvaluation,
    subtitle_spec: SubtitleSpec,
    root_profiles: dict[str, RootSuggestProfile],
) -> SubtitleEvaluation:
    """Evaluate one (main title, subtitle) pair using the 5-dimension formula."""
    sub_text = subtitle_spec.text.strip()
    style = subtitle_spec.style.strip() or infer_subtitle_style(sub_text)
    main_name = main_eval.spec.name
    full_title = f"{main_name}：{sub_text}"

    main_base = round(main_eval.total_score, 1)
    seo_inc, added_kws, repeated, seo_notes = _score_seo_incremental(main_name, sub_text, root_profiles)
    ctr_hook, ctr_notes = _score_ctr_hook(main_name, sub_text, style)
    kw_keys = set(DOMAIN_BONUS_KEYWORDS.keys()) | set(root_profiles.keys())
    len_fit, len_notes = _score_length_fit(main_name, sub_text, kw_keys)
    clean_s, clean_notes = _score_clean(sub_text)

    total = round(
        0.35 * main_base
        + 0.25 * seo_inc
        + 0.20 * ctr_hook
        + 0.10 * len_fit
        + 0.10 * clean_s,
        1,
    )

    notes = seo_notes + ctr_notes + len_notes + clean_notes
    channel_fit = _recommend_channel(style, clean_s, len_fit)

    return SubtitleEvaluation(
        main_name=main_name,
        subtitle=sub_text,
        full_title=full_title,
        style=style,
        total_score=total,
        main_base_score=main_base,
        seo_incremental_score=seo_inc,
        ctr_hook_score=ctr_hook,
        length_fit_score=len_fit,
        clean_score=clean_s,
        added_keywords=added_kws,
        repeated_terms=repeated,
        channel_fit=channel_fit,
        notes=notes,
    )


def evaluate_subtitles(
    evaluations: list[CandidateEvaluation],
    subtitles: list[str],
    root_profiles: dict[str, RootSuggestProfile],
    top_mains: int = 6,
) -> list[SubtitleEvaluation]:
    """Generate and rank (main title, subtitle) combinations across top safe mains + manual CN benchmark."""
    clean_subtitles: list[str] = []
    seen_sub: set[str] = set()
    for s in subtitles:
        cleaned = s.strip()
        if cleaned and cleaned.lower() not in seen_sub:
            seen_sub.add(cleaned.lower())
            clean_subtitles.append(cleaned)

    if not clean_subtitles or not evaluations:
        return []

    non_taken = [ev for ev in evaluations if ev.verdict != "TAKEN"]
    pool = non_taken if non_taken else list(evaluations)
    selected_mains: list[CandidateEvaluation] = pool[: max(1, top_mains)]
    selected_names = {ev.spec.name for ev in selected_mains}

    # Always include Chinese manual benchmark names (e.g. 反重力狂飙) for direct comparison
    for ev in evaluations:
        if ev.spec.is_manual and CJK_RE.search(ev.spec.name) and ev.spec.name not in selected_names:
            selected_mains.append(ev)
            selected_names.add(ev.spec.name)

    results: list[SubtitleEvaluation] = []
    for main_ev in selected_mains:
        for sub in clean_subtitles:
            results.append(score_subtitle_pair(main_ev, SubtitleSpec(text=sub), root_profiles))

    results.sort(
        key=lambda x: (x.total_score, x.seo_incremental_score, x.ctr_hook_score),
        reverse=True,
    )
    return results
