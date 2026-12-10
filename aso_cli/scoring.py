"""ASO/SEO scoring, WeChat/Douyin/TapTap naming linter, and collision risk verdicts."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .collision import CandidateCollisionReport, StoreMatch
from .suggest import CandidateSuggestProfile, RootSuggestProfile

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ASCII_WORD_RE = re.compile(r"[A-Za-z0-9]+")
DISALLOWED_WECHAT_PUNCT_RE = re.compile(r"[^A-Za-z0-9\u4e00-\u9fff]")

# Roots/words that carry strong visual/short-video hook on Douyin & TapTap for high-altitude stunts
HIGH_VISUAL_SELLING_WORDS = (
    "反重力",
    "失重",
    "摩天",
    "凌空",
    "天际",
    "云端",
    "飞跃",
    "绝壁",
    "高空",
    "都市",
    "开放世界",
    "超跑",
    "极速",
    "特技",
    "摩天大楼",
)
STRONG_ACTION_GENRE_WORDS = ("飞车", "狂飙", "飙车", "赛车", "竞速")


@dataclass
class CandidateSpec:
    """Candidate specification generated from matrix or extra manual list."""

    name: str
    selling_root: str = ""
    genre_root: str = ""
    is_matrix: bool = False
    is_manual: bool = False


@dataclass
class CandidateEvaluation:
    """Complete evaluation result for one candidate name."""

    spec: CandidateSpec
    demand_score: float
    uniqueness_score: float
    platform_fit_score: float
    total_score: float
    verdict: str  # CLEAR | CAUTION | RISKY | TAKEN
    risk_reasons: list[str] = field(default_factory=list)
    lint_notes: list[str] = field(default_factory=list)
    selling_demand: float = 0.0
    genre_demand: float = 0.0
    demand_source: str = "下拉估算"
    taptap_top_hit: str = "-"
    taptap_exact_count: int = 0
    taptap_near_count: int = 0
    appstore_hit: str = "-"
    steam_hit: str = "-"
    web_exact_hits: int = 0
    web_game_hits: int = 0
    web_noise_hits: int = 0
    bing_effective_count: int = 0
    suggest_total: int = 0
    suggest_game_hits: int = 0
    suggest_noise_hits: int = 0
    suggest_occupied_hits: int = 0
    suggest_samples: list[str] = field(default_factory=list)
    web_samples: list[str] = field(default_factory=list)
    suggest_profile: CandidateSuggestProfile | None = None
    collision_report: CandidateCollisionReport | None = None


def _store_pressure_penalty(match: StoreMatch) -> float:
    scale = math.log10(max(10, match.fans_count + match.hits_total + match.reserve_count + 10))
    if match.match_type == "exact":
        return min(80.0, 52.0 + scale * 4.5)
    if match.match_type == "containment":
        return min(40.0, 12.0 + scale * 4.2)
    if match.match_type == "near":
        return min(28.0, 8.0 + scale * 3.0)
    if match.match_type == "root_match":
        return min(14.0, 3.0 + scale * 1.6)
    return 0.0


def _format_store_hit(match: StoreMatch) -> str:
    metrics: list[str] = [match.match_type]
    if match.fans_count > 0:
        metrics.append(f"关注{match.fans_count:,}")
    if match.hits_total > 0:
        metrics.append(f"热度{match.hits_total:,}")
    return f"{match.title} ({', '.join(metrics)})"


def _lint_platform_fit(spec: CandidateSpec) -> tuple[float, list[str]]:
    name = spec.name.strip()
    cjk_count = len(CJK_RE.findall(name))
    ascii_words = ASCII_WORD_RE.findall(name)
    has_cjk = cjk_count > 0
    has_ascii = len(ascii_words) > 0
    notes: list[str] = []
    score = 78.0

    if has_cjk:
        if 4 <= cjk_count <= 6:
            score += 12.0
            notes.append(f"中文{cjk_count}字黄金长度（小游戏Icon/搜一搜展示完整）")
        elif 2 <= cjk_count <= 8:
            score += 6.0
            notes.append(f"中文{cjk_count}字（长度合规）")
        elif cjk_count > 8:
            score -= 8.0
            notes.append(f"中文偏长({cjk_count}字)，小游戏图标下方易被截断")
    else:
        # Pure English name in CN TapTap/WeChat/Douyin ecosystem
        score -= 22.0
        notes.append("纯英文名：微信/抖音搜一搜中文搜索门坎较高，建议作副标题（如「中文名：Zero-G Rush」）")

    # WeChat Mini Game naming punctuation check
    special_chars = DISALLOWED_WECHAT_PUNCT_RE.findall(name)
    if special_chars:
        unique_special = "".join(dict.fromkeys(special_chars))
        score -= 6.0
        notes.append(f"含特殊字符「{unique_special}」，微信小游戏注册通常需纯中英文/数字")

    # Visual / genre hook check
    lower_name = name.lower()
    has_visual = any(w in name for w in HIGH_VISUAL_SELLING_WORDS) or "zero-g" in lower_name
    has_genre = any(w in name for w in STRONG_ACTION_GENRE_WORDS) or "rush" in lower_name
    if has_visual and has_genre:
        score += 10.0
        notes.append("卖点+品类一眼看懂，适合抖音短视频吸睛与TapTap分类检索")
    elif has_genre:
        score += 3.0
        notes.append("品类词明确，高空/反重力视觉卖点可由副标题补充")

    # Category word repetition check (e.g. "飞跃飞车" slight phonetic repetition)
    if spec.selling_root and spec.genre_root:
        overlap_chars = set(spec.selling_root) & set(spec.genre_root)
        if overlap_chars:
            score -= 5.0
            notes.append(f"词根存在重复字「{''.join(sorted(overlap_chars))}」，读音略拗口")

    return round(max(0.0, min(100.0, score)), 1), notes


def evaluate_candidate(
    spec: CandidateSpec,
    root_profiles: dict[str, RootSuggestProfile],
    cand_suggest: CandidateSuggestProfile,
    collision: CandidateCollisionReport,
) -> CandidateEvaluation:
    """Compute demand, uniqueness, platform fit, verdict, and diagnostic reasons."""
    # 1. Demand Score
    sell_prof = root_profiles.get(spec.selling_root)
    genre_prof = root_profiles.get(spec.genre_root)
    sell_dem = sell_prof.demand_score if sell_prof else 0.0
    genre_dem = genre_prof.demand_score if genre_prof else 0.0

    present_profs = [p for p in (sell_prof, genre_prof) if p is not None]
    if present_profs and all(p.demand_source == "real_index" for p in present_profs):
        demand_source = "实测指数"
    elif any(p.demand_source == "real_index" for p in present_profs):
        demand_source = "混合(部分实测)"
    else:
        demand_source = "下拉估算"

    if sell_prof and genre_prof:
        demand_score = 0.52 * genre_dem + 0.48 * sell_dem
    elif genre_prof:
        demand_score = 0.65 * genre_dem + 15.0
    elif sell_prof:
        demand_score = 0.65 * sell_dem + 15.0
    else:
        # Manual non-matrix candidate (e.g., Zero-G Rush): score from direct suggest footprint
        demand_score = min(
            75.0,
            cand_suggest.source_hit_count * 12.0 + len(cand_suggest.unique_suggestions) * 1.4,
        )

    # Small boost if candidate query itself draws clean game-related autocomplete without existing product hijack
    if demand_source != "实测指数" and cand_suggest.game_suggestions and not cand_suggest.occupied_product_suggestions:
        demand_score += min(6.0, len(cand_suggest.game_suggestions) * 1.5)
    demand_score = round(max(0.0, min(100.0, demand_score)), 1)

    # 2. Uniqueness & Collision Analysis
    uniqueness = 100.0
    risk_reasons: list[str] = []

    tap_exact = [m for m in collision.taptap_matches if m.match_type == "exact"]
    tap_contain = [m for m in collision.taptap_matches if m.match_type == "containment"]
    tap_near = [m for m in collision.taptap_matches if m.match_type == "near"]
    tap_selling = [m for m in collision.taptap_matches if m.match_type == "selling_overlap"]
    tap_root = [m for m in collision.taptap_matches if m.match_type == "root_match"]

    for m in tap_exact[:2]:
        uniqueness -= _store_pressure_penalty(m)
        risk_reasons.append(f"TapTap精准同名: {_format_store_hit(m)}")

    if tap_contain:
        pen = min(42.0, sum(_store_pressure_penalty(m) for m in tap_contain[:2]))
        uniqueness -= pen
        risk_reasons.append(f"TapTap强包含撞名: {_format_store_hit(tap_contain[0])}")

    if tap_near:
        pen = min(38.0, sum(_store_pressure_penalty(m) for m in tap_near[:3]))
        uniqueness -= pen
        risk_reasons.append(f"TapTap高相似竞品({len(tap_near)}款): {_format_store_hit(tap_near[0])}")

    if tap_selling and not tap_near:
        pen = min(10.0, sum(2.0 + math.log10(max(10, m.fans_count + 10)) * 0.8 for m in tap_selling[:2]))
        uniqueness -= pen
        top_sell = max(tap_selling, key=lambda x: x.fans_count + x.hits_total)
        risk_reasons.append(f"TapTap跨品类同前缀({len(tap_selling)}款): {_format_store_hit(top_sell)}")

    if tap_root and not tap_exact and not tap_contain:
        top_root = max(tap_root, key=lambda x: x.fans_count + x.hits_total)
        uniqueness -= min(12.0, _store_pressure_penalty(top_root))
        risk_reasons.append(f"TapTap含同词根大作: {_format_store_hit(top_root)}")

    # App Store CN
    ios_exact = [m for m in collision.appstore_matches if m.match_type == "exact"]
    ios_near = [m for m in collision.appstore_matches if m.match_type in ("containment", "near")]
    if ios_exact:
        m = ios_exact[0]
        uniqueness -= 48.0 if m.is_game else 32.0
        kind_label = "游戏" if m.is_game else "应用"
        risk_reasons.append(f"AppStore精准同名{kind_label}: {m.title}")
    elif ios_near:
        m = ios_near[0]
        uniqueness -= 16.0 if m.match_type == "containment" else 10.0
        risk_reasons.append(f"AppStore相近应用: {m.title}")

    # Steam CN
    stm_exact = [m for m in collision.steam_matches if m.match_type == "exact"]
    stm_near = [m for m in collision.steam_matches if m.match_type in ("containment", "near")]
    if stm_exact:
        uniqueness -= 28.0
        risk_reasons.append(f"Steam精准同名: {stm_exact[0].title}")
    elif stm_near:
        uniqueness -= 10.0
        risk_reasons.append(f"Steam相近游戏: {stm_near[0].title}")

    # Suggest occupied-product penalty
    if cand_suggest.occupied_product_suggestions:
        uniqueness -= min(24.0, 8.0 + len(cand_suggest.occupied_product_suggestions) * 5.0)
        sample_occ = " / ".join(cand_suggest.occupied_product_suggestions[:2])
        risk_reasons.append(f"下拉框已出现「下载/官网」产品词: {sample_occ}")

    # Web SERP exact collision & non-game IP noise
    so360 = collision.web_summaries.get("so360")
    bing = collision.web_summaries.get("bing")
    web_exact_hits = (so360.exact_hits if so360 and so360.ok else 0) + (
        bing.exact_hits if bing and bing.ok else 0
    )
    web_game_hits = (so360.game_site_hits if so360 and so360.ok else 0) + (
        bing.game_site_hits if bing and bing.ok else 0
    )
    web_game_title_hits = (so360.game_title_hits if so360 and so360.ok else 0) + (
        bing.game_title_hits if bing and bing.ok else 0
    )
    web_noise_hits = (so360.nongame_ip_hits if so360 and so360.ok else 0) + (
        bing.nongame_ip_hits if bing and bing.ok else 0
    )
    bing_eff = bing.effective_count if bing and bing.ok else 0

    if web_game_title_hits > 0 or web_game_hits > 0:
        game_pen = min(42.0, web_game_title_hits * 14.0 + max(0, web_game_hits - web_game_title_hits) * 5.0)
        uniqueness -= game_pen
        if web_game_title_hits > 0:
            risk_reasons.append(f"全网游戏站标题精确命中{web_game_title_hits}条（已有同名/强占坑游戏）")
        else:
            risk_reasons.append(f"全网游戏站正文提及{web_game_hits}条")

    non_game_exact = max(0, web_exact_hits - web_game_hits)
    if non_game_exact > 0 or web_noise_hits > 0:
        noise_pen = min(26.0, non_game_exact * 2.4 + (7.0 if bing_eff >= 100_000 else 0.0))
        uniqueness -= noise_pen
        if web_noise_hits >= 3 or bing_eff >= 100_000:
            risk_reasons.append(f"强非游戏IP/泛词遮蔽（全网精确命中{web_exact_hits}条）")
        elif non_game_exact >= 2:
            risk_reasons.append(f"全网已有少量非游戏重名网页({non_game_exact}条)")

    uniqueness_score = round(max(0.0, min(100.0, uniqueness)), 1)

    # 3. Platform Fit Linter
    platform_fit_score, lint_notes = _lint_platform_fit(spec)

    # 4. Verdict classification
    has_taken_signal = bool(
        tap_exact
        or any(m.is_game for m in ios_exact)
        or stm_exact
        or web_game_title_hits >= 2
        or len(cand_suggest.occupied_product_suggestions) >= 2
    )
    has_high_risk_signal = bool(
        uniqueness_score < 55.0
        or any(m.fans_count >= 10_000 for m in tap_contain + tap_near)
        or (web_exact_hits >= 8 and bing_eff >= 100_000)
        or web_game_title_hits >= 1
    )
    if has_taken_signal:
        verdict = "TAKEN"
    elif has_high_risk_signal:
        verdict = "RISKY"
    elif uniqueness_score < 82.0 or any("纯英文名" in n for n in lint_notes):
        verdict = "CAUTION"
    else:
        verdict = "CLEAR"

    # 5. Composite Score with guardrails so TAKEN/RISKY names do not outrank clean winners
    raw_total = 0.45 * uniqueness_score + 0.35 * demand_score + 0.20 * platform_fit_score
    if verdict == "TAKEN":
        raw_total = min(raw_total, 49.9)
    elif verdict == "RISKY":
        raw_total = min(raw_total, 69.9)
    total_score = round(raw_total, 1)

    # Helpful sample summaries for reporting
    tap_top = (
        _format_store_hit(collision.taptap_matches[0])
        if collision.taptap_matches
        else ("无直接碰撞" if collision.taptap_ok else f"检查失败({collision.taptap_error})")
    )
    ios_top = (
        f"{collision.appstore_matches[0].title} ({collision.appstore_matches[0].match_type})"
        if collision.appstore_matches
        else ("无碰撞" if collision.appstore_ok else "检查失败")
    )
    stm_top = (
        f"{collision.steam_matches[0].title} ({collision.steam_matches[0].match_type})"
        if collision.steam_matches
        else ("无碰撞" if collision.steam_ok else "检查失败")
    )
    web_samples: list[str] = []
    for eng in ("so360", "bing"):
        ws = collision.web_summaries.get(eng)
        if ws and ws.ok:
            for hit in ws.top_exact_hits[:2]:
                label = f"[{eng}] {hit.title}"
                if label not in web_samples:
                    web_samples.append(label)

    return CandidateEvaluation(
        spec=spec,
        demand_score=demand_score,
        uniqueness_score=uniqueness_score,
        platform_fit_score=platform_fit_score,
        total_score=total_score,
        verdict=verdict,
        risk_reasons=risk_reasons or ["TapTap/应用商店/全网精确检索均未见明显撞名"],
        lint_notes=lint_notes,
        selling_demand=sell_dem,
        genre_demand=genre_dem,
        demand_source=demand_source,
        taptap_top_hit=tap_top,
        taptap_exact_count=len(tap_exact),
        taptap_near_count=len(tap_contain) + len(tap_near),
        appstore_hit=ios_top,
        steam_hit=stm_top,
        web_exact_hits=web_exact_hits,
        web_game_hits=web_game_hits,
        web_noise_hits=web_noise_hits,
        bing_effective_count=bing_eff,
        suggest_total=len(cand_suggest.unique_suggestions),
        suggest_game_hits=len(cand_suggest.game_suggestions),
        suggest_noise_hits=len(cand_suggest.noise_suggestions),
        suggest_occupied_hits=len(cand_suggest.occupied_product_suggestions),
        suggest_samples=cand_suggest.unique_suggestions[:6],
        web_samples=web_samples[:4],
        suggest_profile=cand_suggest,
        collision_report=collision,
    )
