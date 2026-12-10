"""Public autocomplete / search-suggest collectors and game-intent classifiers."""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass, field

from .http_client import HttpClient

GAME_INTENT_MARKERS = (
    "游戏",
    "小游戏",
    "手游",
    "端游",
    "网游",
    "单机",
    "联机",
    "攻略",
    "试玩",
    "官网",
    "taptap",
    "steam",
    "4399",
    "7k7k",
    "飞车",
    "赛车",
    "竞速",
    "飙车",
    "漂移",
    "跑酷",
    "模拟器",
    "车神",
    "狂野飙车",
    "极品飞车",
    "qq飞车",
    "天天飞车",
    "巅峰极速",
    "地平线",
    "game",
    "racing",
)

NON_GAME_NOISE_MARKERS = (
    "电影",
    "在线观看",
    "完整版",
    "高清",
    "豆瓣",
    "票房",
    "演员",
    "预告片",
    "小说",
    "漫画",
    "歌词",
    "mp3",
    "mv",
    "演唱",
    "照片",
    "图片",
    "壁纸",
    "玩具",
    "降房价",
    "字体",
    "夸克",
    "门票",
    "公园",
    "旅游",
    "有限公司",
    "公司",
    "股票",
    "浏览器",
    "f1",
    "摩托车",
    "特技表演",
    "跳伞",
    "滑索",
)

PRODUCT_OCCUPIED_SUFFIXES = (
    "下载",
    "官网",
    "小游戏",
    "手游",
    "游戏",
    "攻略",
    "破解版",
    "官方版",
    "安卓版",
    "电脑版",
    "礼包",
    "兑换码",
)


@dataclass
class SuggestSourceResult:
    """Suggestions returned by one search engine for a single query."""

    source: str
    query: str
    ok: bool
    suggestions: list[str] = field(default_factory=list)
    error: str = ""


@dataclass
class RootSuggestProfile:
    """Aggregated demand profile for a single root keyword."""

    root: str
    role: str  # "selling" or "genre"
    raw_by_source: dict[str, list[str]] = field(default_factory=dict)
    game_modifier_suggestions: list[str] = field(default_factory=list)
    unique_suggestions: list[str] = field(default_factory=list)
    game_suggestions: list[str] = field(default_factory=list)
    noise_suggestions: list[str] = field(default_factory=list)
    source_hit_count: int = 0
    demand_score: float = 0.0
    suggest_demand_score: float = 0.0
    demand_source: str = "suggest"  # "suggest" or "real_index"
    wechat_index: float | None = None
    ocean_index: float | None = None
    trend_pct: float | None = None
    index_note: str = ""
    errors: list[str] = field(default_factory=list)


@dataclass
class CandidateSuggestProfile:
    """Autocomplete signal for a candidate game title."""

    candidate: str
    raw_by_source: dict[str, list[str]] = field(default_factory=dict)
    unique_suggestions: list[str] = field(default_factory=list)
    game_suggestions: list[str] = field(default_factory=list)
    noise_suggestions: list[str] = field(default_factory=list)
    occupied_product_suggestions: list[str] = field(default_factory=list)
    source_hit_count: int = 0
    errors: list[str] = field(default_factory=list)


def classify_suggestion(text: str) -> str:
    """Classify a suggest phrase into 'noise', 'game', or 'neutral'."""
    lower = text.lower()
    if any(marker in lower for marker in NON_GAME_NOISE_MARKERS):
        return "noise"
    if any(marker in lower for marker in GAME_INTENT_MARKERS):
        return "game"
    return "neutral"


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = item.strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def fetch_baidu_suggest(client: HttpClient, query: str) -> SuggestSourceResult:
    url = f"https://www.baidu.com/sugrec?prod=pc&wd={urllib.parse.quote(query)}"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return SuggestSourceResult("baidu", query, False, error=res.error or "Invalid response")
    items = [
        str(entry.get("q", "")).strip()
        for entry in res.data.get("g", [])
        if isinstance(entry, dict) and entry.get("q")
    ]
    return SuggestSourceResult("baidu", query, True, suggestions=_dedupe_preserve_order(items))


def fetch_bing_suggest(client: HttpClient, query: str) -> SuggestSourceResult:
    url = f"https://api.bing.com/osjson.aspx?query={urllib.parse.quote(query)}&market=zh-CN"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, list) or len(res.data) < 2:
        return SuggestSourceResult("bing", query, False, error=res.error or "Invalid response")
    raw_list = res.data[1] if isinstance(res.data[1], list) else []
    items = [str(x).strip() for x in raw_list if str(x).strip()]
    return SuggestSourceResult("bing", query, True, suggestions=_dedupe_preserve_order(items))


def fetch_so360_suggest(client: HttpClient, query: str) -> SuggestSourceResult:
    url = (
        "https://sug.so.360.cn/suggest?"
        f"encodein=utf-8&encodeout=utf-8&format=json&word={urllib.parse.quote(query)}"
    )
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return SuggestSourceResult("so360", query, False, error=res.error or "Invalid response")
    raw_list = res.data.get("result", [])
    items = [
        str(entry.get("word", "")).strip()
        for entry in raw_list
        if isinstance(entry, dict) and entry.get("word")
    ]
    return SuggestSourceResult("so360", query, True, suggestions=_dedupe_preserve_order(items))


def fetch_bilibili_suggest(client: HttpClient, query: str) -> SuggestSourceResult:
    url = f"https://s.search.bilibili.com/main/suggest?term={urllib.parse.quote(query)}"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return SuggestSourceResult("bilibili", query, False, error=res.error or "Invalid response")
    tags = res.data.get("result", {})
    raw_list = tags.get("tag", []) if isinstance(tags, dict) else []
    items = [
        str(entry.get("value", "")).strip()
        for entry in raw_list
        if isinstance(entry, dict) and entry.get("value")
    ]
    return SuggestSourceResult("bilibili", query, True, suggestions=_dedupe_preserve_order(items))


SUGGEST_FETCHERS = (
    ("baidu", fetch_baidu_suggest),
    ("bing", fetch_bing_suggest),
    ("so360", fetch_so360_suggest),
    ("bilibili", fetch_bilibili_suggest),
)


def query_all_suggests(client: HttpClient, query: str) -> list[SuggestSourceResult]:
    """Query all enabled public suggest APIs for a given string."""
    return [fetcher(client, query) for _, fetcher in SUGGEST_FETCHERS]


def analyze_root(client: HttpClient, root: str, role: str) -> RootSuggestProfile:
    """Measure real-world search demand and game-intent coverage for a root word."""
    profile = RootSuggestProfile(root=root, role=role)
    direct_results = query_all_suggests(client, root)
    all_raw: list[str] = []

    for res in direct_results:
        if not res.ok:
            profile.errors.append(f"{res.source}: {res.error}")
            continue
        profile.raw_by_source[res.source] = res.suggestions
        if res.suggestions:
            profile.source_hit_count += 1
            all_raw.extend(res.suggestions)

    # Expand with gaming intent modifiers so generic words (e.g. 摩天/天际/云端) reveal real gamer queries.
    modifier_queries = (
        f"{root} 游戏",
        f"{root} 小游戏",
    )
    mod_suggestions: list[str] = []
    for mq in modifier_queries:
        for res in (fetch_baidu_suggest(client, mq), fetch_bilibili_suggest(client, mq)):
            if res.ok and res.suggestions:
                mod_suggestions.extend(res.suggestions)

    profile.game_modifier_suggestions = _dedupe_preserve_order(mod_suggestions)
    profile.unique_suggestions = _dedupe_preserve_order(all_raw)

    for s in profile.unique_suggestions:
        kind = classify_suggestion(s)
        if kind == "game":
            profile.game_suggestions.append(s)
        elif kind == "noise":
            profile.noise_suggestions.append(s)

    # Also treat clean modifier suggestions that include the root as game demand evidence.
    mod_game_hits = [
        s
        for s in profile.game_modifier_suggestions
        if root.lower() in s.lower() and classify_suggestion(s) != "noise"
    ]

    # Score root demand (0-100):
    # - Cross-engine suggest breadth (up to 32 pts)
    # - Total distinct suggestions on direct query (up to 24 pts)
    # - Direct game-intent suggestions without modifier (up to 26 pts)
    # - Gaming modifier suggest breadth (up to 18 pts)
    breadth_pts = min(32.0, profile.source_hit_count * 8.0)
    volume_pts = min(24.0, len(profile.unique_suggestions) * 1.1)
    direct_game_pts = min(26.0, len(profile.game_suggestions) * 4.5)
    mod_game_pts = min(18.0, len(mod_game_hits) * 1.8)

    # Penalize heavily if direct query is overwhelmingly non-game noise with 0 direct game hits
    noise_penalty = 0.0
    if len(profile.noise_suggestions) >= 6 and len(profile.game_suggestions) == 0:
        noise_penalty = 8.0

    profile.demand_score = round(
        max(0.0, min(100.0, breadth_pts + volume_pts + direct_game_pts + mod_game_pts - noise_penalty)),
        1,
    )
    profile.suggest_demand_score = profile.demand_score
    return profile


def analyze_candidate_suggest(client: HttpClient, candidate: str) -> CandidateSuggestProfile:
    """Collect autocomplete dropdown signals for a full candidate title."""
    profile = CandidateSuggestProfile(candidate=candidate)
    results = query_all_suggests(client, candidate)
    all_raw: list[str] = []
    organic_raw: list[str] = []
    cand_lower = candidate.lower().strip()

    for res in results:
        if not res.ok:
            profile.errors.append(f"{res.source}: {res.error}")
            continue
        profile.raw_by_source[res.source] = res.suggestions
        if res.suggestions:
            profile.source_hit_count += 1
            all_raw.extend(res.suggestions)
            # 360 Suggest synthesizes "<query>官网/<query>下载/<query>小游戏" templates
            # even when zero organic products exist; exclude it from occupied-product checks.
            if res.source != "so360":
                organic_raw.extend(res.suggestions)

    profile.unique_suggestions = _dedupe_preserve_order(all_raw)
    for s in profile.unique_suggestions:
        kind = classify_suggestion(s)
        if kind == "game":
            profile.game_suggestions.append(s)
        elif kind == "noise":
            profile.noise_suggestions.append(s)

    for s in _dedupe_preserve_order(organic_raw):
        s_lower = s.lower()
        # Detect if full candidate already has real user autocomplete intent for download/site
        if cand_lower in s_lower and any(suf in s_lower for suf in PRODUCT_OCCUPIED_SUFFIXES):
            profile.occupied_product_suggestions.append(s)

    return profile
