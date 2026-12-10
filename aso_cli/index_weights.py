"""Real WeChat Index & OceanEngine Index weight import and CSV template helpers."""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .suggest import RootSuggestProfile

NUMBER_UNIT_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*(亿|万|千|[kmb])?$", re.IGNORECASE)

UNIT_MULTIPLIERS = {
    "亿": 1e8,
    "万": 1e4,
    "千": 1e3,
    "k": 1e3,
    "m": 1e6,
    "b": 1e9,
}

EMPTY_TOKENS = {"", "-", "--", "n/a", "na", "none", "null"}


@dataclass
class IndexWeightEntry:
    """User-supplied real index values for one root keyword."""

    root: str
    wechat_index: float | None = None
    ocean_index: float | None = None
    trend_pct: float | None = None
    note: str = ""


def parse_human_number(raw: Any) -> float | None:
    """Parse numeric strings with commas or Chinese/SI scale suffixes (万/亿/千/k/m/b)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return None if math.isnan(val) or math.isinf(val) else val

    cleaned = str(raw).strip().replace(",", "").replace("，", "").replace(" ", "")
    if cleaned.lower() in EMPTY_TOKENS:
        return None

    m = NUMBER_UNIT_RE.match(cleaned)
    if not m:
        return None
    base = float(m.group(1))
    unit = (m.group(2) or "").lower()
    mult = UNIT_MULTIPLIERS.get(unit, 1.0)
    return base * mult


def parse_trend_pct(raw: Any) -> float | None:
    """Parse percentage strings such as '+45%', '-12.5%', or '20' into float."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return None if math.isnan(val) or math.isinf(val) else val

    cleaned = str(raw).strip().replace(",", "").replace("，", "").replace("%", "").replace("+", "").replace(" ", "")
    if cleaned.lower() in EMPTY_TOKENS:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _pick_field(row: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for alias in aliases:
        if alias in row and row[alias] not in (None, ""):
            return row[alias]
        low = alias.lower()
        if low in lower_map and lower_map[low] not in (None, ""):
            return lower_map[low]
    return None


def _entry_from_dict(root: str, row: dict[str, Any]) -> IndexWeightEntry:
    wx_raw = _pick_field(row, ("微信指数", "wechat_index", "wechat", "wx"))
    oc_raw = _pick_field(row, ("巨量算数", "ocean_index", "ocean", "juliang"))
    tr_raw = _pick_field(row, ("近30天涨幅%", "近30天涨幅", "涨幅%", "涨幅", "trend_pct", "trend"))
    note_raw = _pick_field(row, ("备注", "note", "notes", "comment"))
    return IndexWeightEntry(
        root=root.strip(),
        wechat_index=parse_human_number(wx_raw),
        ocean_index=parse_human_number(oc_raw),
        trend_pct=parse_trend_pct(tr_raw),
        note=str(note_raw).strip() if note_raw is not None else "",
    )


def load_index_weights(path: Path) -> dict[str, IndexWeightEntry]:
    """Load real WeChat/OceanEngine index weights from CSV (UTF-8/SIG) or JSON."""
    if not path.exists():
        raise FileNotFoundError(f"Index weights file not found: {path}")

    suffix = path.suffix.lower()
    entries: dict[str, IndexWeightEntry] = {}

    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            for key, val in payload.items():
                root = str(key).strip()
                if not root:
                    continue
                if isinstance(val, dict):
                    entries[root] = _entry_from_dict(root, val)
                else:
                    entries[root] = IndexWeightEntry(root=root, wechat_index=parse_human_number(val))
        elif isinstance(payload, list):
            for item in payload:
                if not isinstance(item, dict):
                    continue
                root_raw = _pick_field(item, ("词根", "root", "keyword", "name"))
                root = str(root_raw).strip() if root_raw is not None else ""
                if root:
                    entries[root] = _entry_from_dict(root, item)
        else:
            raise ValueError("JSON index weights must be an object or list of row objects.")
        return entries

    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            if not row:
                continue
            root_raw = _pick_field(row, ("词根", "root", "keyword", "name"))
            root = str(root_raw).strip() if root_raw is not None else ""
            if root:
                entries[root] = _entry_from_dict(root, row)
    return entries


def compute_real_demand_score(entry: IndexWeightEntry, max_observed: float) -> float | None:
    """Convert WeChat/OceanEngine raw index values and 30d trend into a 0-100 demand score."""
    wx = entry.wechat_index if entry.wechat_index is not None and entry.wechat_index > 0 else None
    oc = entry.ocean_index if entry.ocean_index is not None and entry.ocean_index > 0 else None
    if wx is None and oc is None:
        return None

    platform_scores: list[float] = []
    if max_observed >= 1000.0:
        if wx is not None:
            wx_score = min(96.0, max(5.0, (math.log10(max(1.0, wx)) - 3.0) / 5.0 * 92.0))
            platform_scores.append(wx_score)
        if oc is not None:
            oc_score = min(96.0, max(5.0, (math.log10(max(1.0, oc)) - 2.5) / 4.5 * 92.0))
            platform_scores.append(oc_score)
    else:
        denom = max(1.0, max_observed)
        if wx is not None:
            platform_scores.append(min(94.0, max(20.0, (wx / denom) * 94.0)))
        if oc is not None:
            platform_scores.append(min(94.0, max(20.0, (oc / denom) * 94.0)))

    base_score = sum(platform_scores) / len(platform_scores)
    if entry.trend_pct is not None:
        base_score += max(-10.0, min(12.0, entry.trend_pct * 0.15))

    return round(max(0.0, min(100.0, base_score)), 1)


def apply_index_weights(
    root_profiles: dict[str, RootSuggestProfile],
    weights: dict[str, IndexWeightEntry],
) -> int:
    """Override matching root demand scores with imported WeChat/OceanEngine index weights."""
    positive_vals: list[float] = []
    for entry in weights.values():
        if entry.wechat_index is not None and entry.wechat_index > 0:
            positive_vals.append(entry.wechat_index)
        if entry.ocean_index is not None and entry.ocean_index > 0:
            positive_vals.append(entry.ocean_index)

    max_observed = max(positive_vals) if positive_vals else 0.0
    overridden = 0

    for root, prof in root_profiles.items():
        entry = weights.get(root)
        if entry is None:
            continue
        score = compute_real_demand_score(entry, max_observed)
        if score is None:
            continue
        prof.demand_score = score
        prof.demand_source = "real_index"
        prof.wechat_index = entry.wechat_index
        prof.ocean_index = entry.ocean_index
        prof.trend_pct = entry.trend_pct
        prof.index_note = entry.note
        overridden += 1

    return overridden


def format_compact_index(value: float | None) -> str:
    """Format raw index number concisely for Markdown display (e.g. 1200万 / 8.5万 / 3200)."""
    if value is None:
        return "-"
    if value >= 1e8:
        return f"{value / 1e8:.2f}".rstrip("0").rstrip(".") + "亿"
    if value >= 1e4:
        return f"{value / 1e4:.1f}".rstrip("0").rstrip(".") + "万"
    return f"{int(round(value)):,}"


def write_index_template_csv(
    selling_roots: list[str],
    genre_roots: list[str],
    root_profiles: dict[str, RootSuggestProfile],
    path: Path,
) -> None:
    """Export a ready-to-fill UTF-8-SIG CSV template for WeChat Index & OceanEngine data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered_roots: list[tuple[str, str]] = []
    seen: set[str] = set()
    for r in selling_roots:
        if r not in seen:
            seen.add(r)
            ordered_roots.append((r, "卖点词"))
    for r in genre_roots:
        if r not in seen:
            seen.add(r)
            ordered_roots.append((r, "品类词"))

    fieldnames = ["词根", "类型", "当前下拉估算分", "微信指数", "巨量算数", "近30天涨幅%", "备注"]
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for idx, (root, role_label) in enumerate(ordered_roots):
            prof = root_profiles.get(root)
            est = prof.suggest_demand_score if prof else 0.0
            writer.writerow(
                {
                    "词根": root,
                    "类型": role_label,
                    "当前下拉估算分": est,
                    "微信指数": "",
                    "巨量算数": "",
                    "近30天涨幅%": "",
                    "备注": "支持填 1200万 / 85万 / +35%（留空则沿用下拉估算分）" if idx == 0 else "",
                }
            )
