"""Public store and web collision checkers (TapTap, App Store CN, Steam CN, 360, Bing)."""

from __future__ import annotations

import html
import re
import urllib.parse
from dataclasses import dataclass, field

from .http_client import HttpClient

TAPTAP_X_UA = (
    "V=1&PN=WebApp&LANG=zh_CN&VN_CODE=102&VN=0.1.0&"
    "LOC=CN&PLT=PC&DS=Android&UID=123456&DT=PC&OS=Mac&OSV=10.15.7"
)

TITLE_STRIP_RE = re.compile(r"[\s：:·\-_—/|()（）【】\[\]《》'\".,!！?？]+")
SUFFIX_STRIP_RE = re.compile(
    r"(测试服|体验服|先行服|抢先版|官方版|正式版|测试版|手游|正版|安卓版|苹果版|pc版|hd)$",
    re.IGNORECASE,
)

GAME_PORTAL_DOMAINS = (
    "taptap.cn",
    "taptap.com",
    "4399.com",
    "7k7k.com",
    "3839.com",
    "game.xiaomi.com",
    "9game.cn",
    "wandoujia.com",
    "52pk.com",
    "k73.com",
    "17173.com",
    "18183.com",
    "gamersky.com",
    "ali213.net",
    "3dmgame.com",
    "store.steampowered.com",
    "apps.apple.com",
    "sj.qq.com",
    "myapp.com",
    "2344.com",
    "youxihe.com",
    "doyo.cn",
    "pc6.com",
    "cr173.com",
)

GAME_PORTAL_TITLE_MARKERS = (
    "taptap",
    "4399",
    "7k7k",
    "好游快爆",
    "小米游戏中心",
    "九游",
    "豌豆荚",
    "应用宝",
    "小游戏免费在线玩",
    "小游戏在线玩",
    "小游戏",
    "手游下载",
    "安卓版下载",
    "安卓预约下载",
    "官方版下载",
    "微信小游戏",
    "抖音小游戏",
    "游民星空",
    "游侠网",
)

NONGAME_IP_MARKERS = (
    "电影",
    "豆瓣",
    "在线观看",
    "完整版",
    "高清",
    "小说",
    "漫画",
    "歌词",
    "mv",
    "门票",
    "公园",
    "旅游",
    "有限公司",
    "股份",
    "浏览器",
    "百科",
    "滑索",
    "跳伞",
)

RACING_TAG_MARKERS = ("竞速", "赛车", "飞车", "漂移", "狂飙", "飙车", "汽车", "驾驶")


def normalize_title(text: str) -> str:
    """Lowercase and strip punctuation/spaces for comparison."""
    return TITLE_STRIP_RE.sub("", text).lower()


def normalize_title_stem(text: str) -> str:
    """Normalize title and strip trailing store/edition qualifiers."""
    norm = normalize_title(text)
    while True:
        stripped = SUFFIX_STRIP_RE.sub("", norm)
        if stripped == norm:
            break
        norm = stripped
    return norm


def bigram_jaccard(a: str, b: str) -> float:
    """Compute character bigram Jaccard similarity between two normalized strings."""
    na, nb = normalize_title(a), normalize_title(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if len(na) < 2 or len(nb) < 2:
        return 1.0 if na in nb or nb in na else 0.0
    sa = {na[i : i + 2] for i in range(len(na) - 1)}
    sb = {nb[i : i + 2] for i in range(len(nb) - 1)}
    union = sa | sb
    return len(sa & sb) / len(union) if union else 0.0


@dataclass
class StoreMatch:
    """Single store hit on TapTap, App Store, or Steam."""

    platform: str
    app_id: str
    title: str
    match_type: str  # exact | containment | near | root_match | genre_competitor
    fans_count: int = 0
    hits_total: int = 0
    reserve_count: int = 0
    rating: float = 0.0
    is_game: bool = True
    tags: list[str] = field(default_factory=list)
    seller: str = ""
    url: str = ""
    similarity: float = 0.0


@dataclass
class WebHit:
    """Parsed organic web SERP hit."""

    engine: str
    title: str
    url: str
    snippet: str
    has_exact_text: bool
    has_exact_title: bool
    is_game_site: bool
    is_nongame_ip: bool


@dataclass
class WebSearchSummary:
    """Web collision stats from one public search engine."""

    engine: str
    ok: bool
    blocked: bool = False
    reported_count: int = 0
    effective_count: int = 0
    total_parsed: int = 0
    exact_hits: int = 0
    title_exact_hits: int = 0
    game_site_hits: int = 0
    game_title_hits: int = 0
    nongame_ip_hits: int = 0
    top_exact_hits: list[WebHit] = field(default_factory=list)
    error: str = ""


@dataclass
class CandidateCollisionReport:
    """Aggregated cross-platform collision check for one candidate name."""

    candidate: str
    taptap_ok: bool = False
    taptap_error: str = ""
    taptap_matches: list[StoreMatch] = field(default_factory=list)
    appstore_ok: bool = False
    appstore_error: str = ""
    appstore_matches: list[StoreMatch] = field(default_factory=list)
    steam_ok: bool = False
    steam_error: str = ""
    steam_matches: list[StoreMatch] = field(default_factory=list)
    web_summaries: dict[str, WebSearchSummary] = field(default_factory=dict)


def _classify_title_relation(
    candidate: str,
    other_title: str,
    selling_root: str = "",
    genre_root: str = "",
    tags: list[str] | None = None,
) -> tuple[str, float]:
    cand_norm = normalize_title(candidate)
    other_norm = normalize_title(other_title)
    cand_stem = normalize_title_stem(candidate)
    other_stem = normalize_title_stem(other_title)
    sim = bigram_jaccard(candidate, other_title)

    if not cand_norm or not other_norm:
        return "other", 0.0
    if cand_stem == other_stem:
        return "exact", 1.0

    # Candidate is fully contained inside an existing app title (e.g. "Zero-G" in "Zero-G VR")
    if len(cand_norm) >= 3 and cand_norm in other_norm:
        return "containment", max(sim, 0.78)
    # Existing app title (>=3 chars) is contained inside candidate (e.g. "Zero-G" in "Zero-G Rush")
    if len(other_norm) >= 3 and other_norm in cand_norm:
        return "containment", max(sim, 0.72)

    sell_norm = normalize_title(selling_root)
    genre_norm = normalize_title(genre_root)
    shares_selling = bool(sell_norm and len(sell_norm) >= 2 and sell_norm in other_norm)
    shares_genre = bool(genre_norm and genre_norm in other_norm)
    tag_text = " ".join(tags or []).lower()
    has_racing_tag = any(m in tag_text or m in other_norm for m in RACING_TAG_MARKERS)

    if shares_selling and (shares_genre or has_racing_tag):
        return "near", max(sim, 0.65)
    if sim >= 0.45:
        return "near", sim
    if len(other_norm) >= 2 and other_norm in cand_norm:
        return "root_match", sim
    if shares_selling:
        return "selling_overlap", max(sim, 0.40)
    if shares_genre or has_racing_tag:
        return "genre_competitor", sim
    return "other", sim


def check_taptap(
    client: HttpClient,
    candidate: str,
    selling_root: str = "",
    genre_root: str = "",
    limit: int = 12,
) -> tuple[bool, list[StoreMatch], str]:
    """Query TapTap public search API for game title collisions."""
    params = urllib.parse.urlencode(
        {
            "kw": candidate,
            "from": 0,
            "limit": limit,
            "X-UA": TAPTAP_X_UA,
        }
    )
    url = f"https://www.taptap.cn/webapiv2/search/v2/app?{params}"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return False, [], res.error or "TapTap request failed"

    items = res.data.get("data", {}).get("list", [])
    matches: list[StoreMatch] = []
    for entry in items:
        if not isinstance(entry, dict):
            continue
        app = entry.get("app")
        if not isinstance(app, dict) or not app.get("title"):
            continue
        app_id = str(app.get("id", ""))
        title = str(app.get("title", "")).strip()
        stat = app.get("stat") or {}
        rating_obj = stat.get("rating") or {}
        try:
            rating = float(rating_obj.get("score") or 0.0)
        except (TypeError, ValueError):
            rating = 0.0
        tags = [str(t.get("value", "")) for t in (app.get("tags") or []) if isinstance(t, dict) and t.get("value")]
        rel, sim = _classify_title_relation(candidate, title, selling_root, genre_root, tags)
        if rel == "other":
            continue
        matches.append(
            StoreMatch(
                platform="TapTap",
                app_id=app_id,
                title=title,
                match_type=rel,
                fans_count=int(stat.get("fans_count") or 0),
                hits_total=int(stat.get("hits_total") or 0),
                reserve_count=int(stat.get("reserve_count") or 0),
                rating=rating,
                is_game=True,
                tags=tags[:4],
                url=f"https://www.taptap.cn/app/{app_id}" if app_id else "",
                similarity=round(sim, 2),
            )
        )
    return True, matches, ""


def check_appstore_cn(
    client: HttpClient,
    candidate: str,
    selling_root: str = "",
    genre_root: str = "",
    limit: int = 8,
) -> tuple[bool, list[StoreMatch], str]:
    """Query Apple iTunes Search API (CN storefront) for app name collisions."""
    params = urllib.parse.urlencode(
        {
            "term": candidate,
            "country": "cn",
            "entity": "software",
            "limit": limit,
        }
    )
    url = f"https://itunes.apple.com/search?{params}"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return False, [], res.error or "App Store request failed"

    matches: list[StoreMatch] = []
    for item in res.data.get("results", []):
        if not isinstance(item, dict) or not item.get("trackName"):
            continue
        title = str(item.get("trackName", "")).strip()
        genre = str(item.get("primaryGenreName", ""))
        genres = [str(g) for g in (item.get("genres") or [])]
        is_game = genre in ("Games", "游戏") or "Games" in genres or "游戏" in genres
        rel, sim = _classify_title_relation(candidate, title, selling_root, genre_root, genres)
        if rel not in ("exact", "containment", "near"):
            continue
        matches.append(
            StoreMatch(
                platform="AppStoreCN",
                app_id=str(item.get("trackId", "")),
                title=title,
                match_type=rel,
                fans_count=int(item.get("userRatingCount") or 0),
                rating=float(item.get("averageUserRating") or 0.0),
                is_game=is_game,
                tags=genres[:3],
                seller=str(item.get("sellerName", "")),
                url=str(item.get("trackViewUrl", "")),
                similarity=round(sim, 2),
            )
        )
    return True, matches, ""


def check_steam_cn(
    client: HttpClient,
    candidate: str,
    selling_root: str = "",
    genre_root: str = "",
) -> tuple[bool, list[StoreMatch], str]:
    """Query Steam storesearch API (CN/schinese) for PC/indie game collisions."""
    params = urllib.parse.urlencode({"term": candidate, "l": "schinese", "cc": "CN"})
    url = f"https://store.steampowered.com/api/storesearch/?{params}"
    res = client.get_json(url)
    if not res.ok or not isinstance(res.data, dict):
        return False, [], res.error or "Steam request failed"

    matches: list[StoreMatch] = []
    for item in res.data.get("items", []):
        if not isinstance(item, dict) or not item.get("name"):
            continue
        title = str(item.get("name", "")).strip()
        rel, sim = _classify_title_relation(candidate, title, selling_root, genre_root)
        if rel not in ("exact", "containment", "near"):
            continue
        app_id = str(item.get("id", ""))
        matches.append(
            StoreMatch(
                platform="SteamCN",
                app_id=app_id,
                title=title,
                match_type=rel,
                is_game=True,
                url=f"https://store.steampowered.com/app/{app_id}" if app_id else "",
                similarity=round(sim, 2),
            )
        )
    return True, matches, ""


def _strip_tags(fragment: str) -> str:
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    cleaned = re.sub(r"</?(?:em|b|strong|i|font)[^>]*>", "", cleaned, flags=re.I)
    txt = re.sub(r"<[^>]+>", " ", cleaned)
    txt = html.unescape(txt)
    return re.sub(r"\s+", " ", txt).strip()


def _parse_int_count(raw: str) -> int:
    digits = re.sub(r"[^\d]", "", raw)
    return int(digits) if digits else 0


def _build_web_hit(engine: str, candidate: str, title: str, url: str, snippet: str) -> WebHit:
    cand_lower = candidate.lower().strip()
    title_lower = title.lower()
    url_lower = url.lower()
    visible_text = f"{title} {snippet}".lower()
    has_exact_title = cand_lower in title_lower
    has_exact_text = has_exact_title or (cand_lower in visible_text)
    is_game_site = any(dom in url_lower for dom in GAME_PORTAL_DOMAINS) or any(
        marker in title_lower for marker in GAME_PORTAL_TITLE_MARKERS
    )
    is_nongame_ip = any(m in visible_text for m in NONGAME_IP_MARKERS) and not is_game_site
    return WebHit(
        engine=engine,
        title=title,
        url=url,
        snippet=snippet[:180],
        has_exact_text=has_exact_text,
        has_exact_title=has_exact_title,
        is_game_site=is_game_site,
        is_nongame_ip=is_nongame_ip,
    )


def _accumulate_web_hit(summary: WebSearchSummary, hit: WebHit) -> None:
    if not hit.has_exact_text:
        return
    summary.exact_hits += 1
    if hit.has_exact_title:
        summary.title_exact_hits += 1
    if hit.is_game_site:
        summary.game_site_hits += 1
        if hit.has_exact_title:
            summary.game_title_hits += 1
    if hit.is_nongame_ip:
        summary.nongame_ip_hits += 1
    if len(summary.top_exact_hits) < 5:
        summary.top_exact_hits.append(hit)


def check_so360_web(client: HttpClient, candidate: str) -> WebSearchSummary:
    """Check exact-phrase web presence on 360 Search (public HTML)."""
    q = f'"{candidate}"'
    url = f"https://www.so.com/s?q={urllib.parse.quote(q)}"
    res = client.get_text(url, check_captcha=True)
    if not res.ok:
        return WebSearchSummary(engine="so360", ok=False, blocked=res.blocked, error=res.error)

    cards = re.findall(r'<li[^>]*class="[^"]*\bres-list\b[^"]*"[^>]*>(.*?)</li>', res.text, re.S)
    summary = WebSearchSummary(engine="so360", ok=True, total_parsed=len(cards))

    for card in cards:
        h3 = re.search(r"<h3[^>]*>(.*?)</h3>", card, re.S)
        href_m = re.search(r'<a[^>]*href="([^"]+)"', h3.group(1) if h3 else card)
        title = _strip_tags(h3.group(1)) if h3 else ""
        href = html.unescape(href_m.group(1)) if href_m else ""
        snippet = _strip_tags(card)
        _accumulate_web_hit(summary, _build_web_hit("so360", candidate, title, href, snippet))

    summary.effective_count = summary.exact_hits
    return summary


def check_bing_web(client: HttpClient, candidate: str) -> WebSearchSummary:
    """Check exact-phrase web presence & noise on Bing CN (public HTML)."""
    q = f'"{candidate}"'
    url = f"https://cn.bing.com/search?q={urllib.parse.quote(q)}"
    res = client.get_text(url, check_captcha=True)
    if not res.ok:
        return WebSearchSummary(engine="bing", ok=False, blocked=res.blocked, error=res.error)

    cnt_m = re.search(r'class="sb_count"[^>]*>(.*?)</span>', res.text, re.S)
    reported = _parse_int_count(_strip_tags(cnt_m.group(1))) if cnt_m else 0
    cards = re.findall(r'<li[^>]*class="[^"]*\bb_algo\b[^"]*"[^>]*>(.*?)</li>', res.text, re.S)
    summary = WebSearchSummary(
        engine="bing",
        ok=True,
        reported_count=reported,
        total_parsed=len(cards),
    )

    for card in cards:
        h2 = re.search(r"<h2[^>]*>(.*?)</h2>", card, re.S)
        href_m = re.search(r'<a[^>]*href="([^"]+)"', h2.group(1) if h2 else card)
        title = _strip_tags(h2.group(1)) if h2 else ""
        href = html.unescape(href_m.group(1)) if href_m else ""
        snippet = _strip_tags(card)
        _accumulate_web_hit(summary, _build_web_hit("bing", candidate, title, href, snippet))

    # Bing CN falls back to single-character matching when exact phrase has 0 SERP hits;
    # only treat sb_count as genuine when exact substring hits appear on page 1.
    summary.effective_count = reported if summary.exact_hits > 0 else 0
    return summary


def check_candidate_collisions(
    client: HttpClient,
    candidate: str,
    selling_root: str = "",
    genre_root: str = "",
    include_web: bool = True,
) -> CandidateCollisionReport:
    """Run all store and web collision checks for a single candidate name."""
    report = CandidateCollisionReport(candidate=candidate)

    tap_ok, tap_matches, tap_err = check_taptap(client, candidate, selling_root, genre_root)
    report.taptap_ok = tap_ok
    report.taptap_matches = tap_matches
    report.taptap_error = tap_err

    ios_ok, ios_matches, ios_err = check_appstore_cn(client, candidate, selling_root, genre_root)
    report.appstore_ok = ios_ok
    report.appstore_matches = ios_matches
    report.appstore_error = ios_err

    stm_ok, stm_matches, stm_err = check_steam_cn(client, candidate, selling_root, genre_root)
    report.steam_ok = stm_ok
    report.steam_matches = stm_matches
    report.steam_error = stm_err

    if include_web:
        report.web_summaries["so360"] = check_so360_web(client, candidate)
        report.web_summaries["bing"] = check_bing_web(client, candidate)

    return report
