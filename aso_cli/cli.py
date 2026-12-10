"""CLI orchestration for game naming SEO/ASO initial screening."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .collision import check_candidate_collisions
from .http_client import HttpClient
from .index_weights import apply_index_weights, load_index_weights, write_index_template_csv
from .report import (
    format_terminal_summary,
    write_csv_report,
    write_json_report,
    write_markdown_report,
    write_subtitle_csv_report,
)
from .scoring import CandidateEvaluation, CandidateSpec, evaluate_candidate
from .subtitle import evaluate_subtitles
from .suggest import CandidateSuggestProfile, RootSuggestProfile, analyze_candidate_suggest, analyze_root

ROOT_SPLIT_RE = re.compile(r"[,，/|;\n]+")


def parse_list_arg(raw: str | None) -> list[str]:
    """Split comma/slash/newline-delimited roots cleanly while preserving order."""
    if not raw:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for part in ROOT_SPLIT_RE.split(raw):
        cleaned = part.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def build_candidate_specs(
    selling_roots: list[str],
    genre_roots: list[str],
    extra_candidates: list[str],
    connectors: list[str] | None = None,
    include_reverse: bool = False,
) -> list[CandidateSpec]:
    """Build deduplicated candidate matrix plus manual extra candidates."""
    conns = connectors if connectors else [""]
    by_key: dict[str, CandidateSpec] = {}
    ordered_keys: list[str] = []

    def add_spec(spec: CandidateSpec) -> None:
        key = spec.name.strip().lower()
        if not key:
            return
        if key in by_key:
            existing = by_key[key]
            existing.is_matrix = existing.is_matrix or spec.is_matrix
            existing.is_manual = existing.is_manual or spec.is_manual
            if not existing.selling_root and spec.selling_root:
                existing.selling_root = spec.selling_root
            if not existing.genre_root and spec.genre_root:
                existing.genre_root = spec.genre_root
            return
        by_key[key] = spec
        ordered_keys.append(key)

    for sell in selling_roots:
        for genre in genre_roots:
            for conn in conns:
                add_spec(
                    CandidateSpec(
                        name=f"{sell}{conn}{genre}",
                        selling_root=sell,
                        genre_root=genre,
                        is_matrix=True,
                    )
                )
                if include_reverse and sell != genre:
                    add_spec(
                        CandidateSpec(
                            name=f"{genre}{conn}{sell}",
                            selling_root=sell,
                            genre_root=genre,
                            is_matrix=True,
                        )
                    )

    for raw_name in extra_candidates:
        name = raw_name.strip()
        if not name:
            continue
        matched_sell = next((s for s in selling_roots if s in name), "")
        matched_genre = next((g for g in genre_roots if g in name), "")
        add_spec(
            CandidateSpec(
                name=name,
                selling_root=matched_sell,
                genre_root=matched_genre,
                is_manual=True,
            )
        )

    return [by_key[k] for k in ordered_keys]


def _default_base_dir() -> Path:
    pkg_root = Path(__file__).resolve().parent.parent
    if (pkg_root / "presets").exists():
        return pkg_root
    return Path.cwd()


def _default_preset_path() -> Path:
    pkg_preset = Path(__file__).resolve().parent.parent / "presets" / "flying_car.json"
    if pkg_preset.exists():
        return pkg_preset
    return Path.cwd() / "presets" / "flying_car.json"


def _load_preset(preset_path: Path) -> dict:
    if not preset_path.exists():
        raise FileNotFoundError(f"Preset file not found: {preset_path}")
    return json.loads(preset_path.read_text(encoding="utf-8"))


def build_arg_parser() -> argparse.ArgumentParser:
    base_dir = _default_base_dir()
    parser = argparse.ArgumentParser(
        prog="aso-screen",
        description="轻量级本地游戏起名 SEO/ASO 初筛 CLI（TapTap / 微信小游戏 / 抖音小游戏）",
    )
    parser.add_argument(
        "--preset",
        type=Path,
        default=_default_preset_path(),
        help="词根配置 JSON 路径（未传 --selling/--genres 时默认加载高空飞车预设）",
    )
    parser.add_argument(
        "--selling",
        type=str,
        default="",
        help="卖点词根列表，逗号或斜杠分隔，如：反重力/失重/摩天/天际/云端/凌空/飞跃",
    )
    parser.add_argument(
        "--genres",
        type=str,
        default="",
        help="品类词根列表，逗号或斜杠分隔，如：飞车/狂飙/飙车/赛车/竞速",
    )
    parser.add_argument(
        "--extra",
        type=str,
        default="",
        help="额外手动候选名，逗号或斜杠分隔，如：反重力狂飙,Zero-G Rush",
    )
    parser.add_argument(
        "--connectors",
        type=str,
        default="",
        help="词根连接符（默认直接拼接；可用逗号分隔多个，如 ',：'）",
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="额外生成「品类词 + 卖点词」反向组合",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=15,
        help="终端与 Markdown 重点展示前 N 名（默认 15）",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=base_dir / "output",
        help="报告输出目录（默认 aso-cli/output）",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=base_dir / ".cache",
        help="本地 HTTP 缓存目录（默认 aso-cli/.cache）",
    )
    parser.add_argument(
        "--cache-ttl",
        type=int,
        default=24,
        help="缓存有效期（小时，默认 24）",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="忽略本地缓存，强制实时抓取公开接口",
    )
    parser.add_argument(
        "--skip-web",
        action="store_true",
        help="跳过 360/Bing 网页精确搜索，仅查公开下拉联想与 TapTap/AppStore/Steam",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="并发线程数（默认 8）",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.20,
        help="同域名请求最小间隔秒数（默认 0.20）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="额外导出结构化 JSON 原始结果",
    )
    parser.add_argument(
        "--project-desc",
        type=str,
        default="",
        help="可选项目简介，写入报告头部",
    )
    parser.add_argument(
        "--index-file",
        type=Path,
        default=None,
        help="导入微信指数/巨量算数实测 CSV/JSON 文件，替换词根下拉估算需求分",
    )
    parser.add_argument(
        "--export-index-template",
        type=Path,
        default=None,
        help="可选自定义路径导出微信指数/巨量算数实测填报 CSV 模板（默认仍自动输出到 output/latest_index_template.csv）",
    )
    parser.add_argument(
        "--subtitles",
        type=str,
        default="",
        help="副标题候选列表（逗号或斜杠分隔），将与头部主名交叉打分；未传时读取 preset 中的 subtitle_candidates",
    )
    parser.add_argument(
        "--subtitle-top-mains",
        type=int,
        default=6,
        help="选取前多少个非撞名主名参与副标题组合打分（默认 6，另自动包含中文手动备选名）",
    )
    return parser


def run_cli(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    preset_data: dict = {}
    if args.preset and args.preset.exists():
        preset_data = _load_preset(args.preset)

    selling_roots = parse_list_arg(args.selling) or list(preset_data.get("selling_roots", []))
    genre_roots = parse_list_arg(args.genres) or list(preset_data.get("genre_roots", []))
    extra_candidates = parse_list_arg(args.extra) if args.extra else list(preset_data.get("extra_candidates", []))
    subtitle_candidates = parse_list_arg(args.subtitles) if args.subtitles else list(
        preset_data.get("subtitle_candidates", [])
    )
    project_desc = args.project_desc or str(preset_data.get("project_desc", ""))

    if not selling_roots and not genre_roots and not extra_candidates:
        parser.error("请至少提供 --selling/--genres、--extra 或有效 --preset。")

    connectors = [c for c in args.connectors.split(",")] if args.connectors else [""]
    specs = build_candidate_specs(
        selling_roots=selling_roots,
        genre_roots=genre_roots,
        extra_candidates=extra_candidates,
        connectors=connectors,
        include_reverse=args.reverse,
    )

    client = HttpClient(
        cache_dir=args.cache_dir,
        cache_ttl_seconds=max(0, args.cache_ttl) * 3600,
        min_delay=args.delay,
        use_cache=not args.no_cache,
    )

    # Phase 1: Profile individual roots
    root_tasks: list[tuple[str, str]] = [(r, "selling") for r in selling_roots] + [
        (r, "genre") for r in genre_roots if r not in selling_roots
    ]
    root_profiles: dict[str, RootSuggestProfile] = {}

    print(
        f"[1/3] 正在采集 {len(root_tasks)} 个词根的公开下拉联想词（百度/必应/360/B站）...",
        file=sys.stderr,
    )
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(analyze_root, client, root, role): root for root, role in root_tasks}
        for fut in as_completed(futs):
            root = futs[fut]
            root_profiles[root] = fut.result()

    index_override_count = 0
    if args.index_file is not None:
        weights = load_index_weights(args.index_file)
        index_override_count = apply_index_weights(root_profiles, weights)
        print(
            f"    已导入实测指数权重（{args.index_file}）：覆盖 {index_override_count}/{len(root_profiles)} 个词根",
            file=sys.stderr,
        )

    # Phase 2: Profile each candidate (suggest + stores + web collisions)
    print(
        f"[2/3] 正在检测 {len(specs)} 个候选名的 TapTap / AppStore / Steam / 全网撞名与拥挤度...",
        file=sys.stderr,
    )

    def process_candidate(spec: CandidateSpec) -> CandidateEvaluation:
        cand_sug: CandidateSuggestProfile = analyze_candidate_suggest(client, spec.name)
        coll = check_candidate_collisions(
            client=client,
            candidate=spec.name,
            selling_root=spec.selling_root,
            genre_root=spec.genre_root,
            include_web=not args.skip_web,
        )
        return evaluate_candidate(spec, root_profiles, cand_sug, coll)

    evaluations: list[CandidateEvaluation] = []
    completed = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = [pool.submit(process_candidate, spec) for spec in specs]
        for fut in as_completed(futs):
            evaluations.append(fut.result())
            completed += 1
            if completed % 10 == 0 or completed == len(specs):
                print(f"    进度: {completed}/{len(specs)}", file=sys.stderr)

    evaluations.sort(
        key=lambda ev: (ev.total_score, ev.uniqueness_score, ev.demand_score),
        reverse=True,
    )

    subtitle_evaluations = (
        evaluate_subtitles(
            evaluations=evaluations,
            subtitles=subtitle_candidates,
            root_profiles=root_profiles,
            top_mains=args.subtitle_top_mains,
        )
        if subtitle_candidates
        else []
    )

    # Phase 3: Write reports
    print("[3/3] 正在生成排序报告（Markdown + CSV）...", file=sys.stderr)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir: Path = args.output_dir
    md_path = out_dir / f"report_{stamp}.md"
    csv_path = out_dir / f"report_{stamp}.csv"
    latest_md = out_dir / "latest_report.md"
    latest_csv = out_dir / "latest_report.csv"
    template_csv = out_dir / "latest_index_template.csv"
    subtitles_csv = out_dir / f"subtitles_{stamp}.csv"
    latest_subtitles_csv = out_dir / "latest_subtitles.csv"

    write_index_template_csv(selling_roots, genre_roots, root_profiles, template_csv)
    if args.export_index_template is not None:
        write_index_template_csv(selling_roots, genre_roots, root_profiles, args.export_index_template)

    preset_used = args.preset if (args.preset and args.preset.exists() and not args.selling and not args.genres) else None

    write_markdown_report(
        evaluations=evaluations,
        selling_roots=selling_roots,
        genre_roots=genre_roots,
        root_profiles=root_profiles,
        path=md_path,
        top_n=args.top,
        project_desc=project_desc,
        include_web=not args.skip_web,
        index_override_count=index_override_count,
        index_file=args.index_file,
        template_path=template_csv,
        preset_path=preset_used,
        subtitle_evaluations=subtitle_evaluations,
    )
    write_markdown_report(
        evaluations=evaluations,
        selling_roots=selling_roots,
        genre_roots=genre_roots,
        root_profiles=root_profiles,
        path=latest_md,
        top_n=args.top,
        project_desc=project_desc,
        include_web=not args.skip_web,
        index_override_count=index_override_count,
        index_file=args.index_file,
        template_path=template_csv,
        preset_path=preset_used,
        subtitle_evaluations=subtitle_evaluations,
    )
    write_csv_report(evaluations, csv_path)
    write_csv_report(evaluations, latest_csv)

    if subtitle_evaluations:
        write_subtitle_csv_report(subtitle_evaluations, subtitles_csv)
        write_subtitle_csv_report(subtitle_evaluations, latest_subtitles_csv)

    if args.json:
        json_path = out_dir / f"report_{stamp}.json"
        write_json_report(evaluations, root_profiles, json_path, subtitle_evaluations=subtitle_evaluations)
        write_json_report(
            evaluations,
            root_profiles,
            out_dir / "latest_report.json",
            subtitle_evaluations=subtitle_evaluations,
        )

    print(
        format_terminal_summary(
            evaluations=evaluations,
            selling_roots=selling_roots,
            genre_roots=genre_roots,
            root_profiles=root_profiles,
            top_n=args.top,
            index_override_count=index_override_count,
            subtitle_evaluations=subtitle_evaluations,
        )
    )
    print("")
    print(f"Markdown 报告: {md_path}")
    print(f"CSV 报告:      {csv_path}")
    if subtitle_evaluations:
        print(f"副标题评分CSV: {subtitles_csv} (快捷副本: {latest_subtitles_csv})")
    print(f"指数填报模板:  {template_csv}")
    if args.export_index_template is not None:
        print(f"自定义模板:    {args.export_index_template}")
    print(f"最新快捷副本:  {latest_md} / {latest_csv}")
    return 0


def main() -> None:
    """Console script entrypoint."""
    raise SystemExit(run_cli(sys.argv[1:]))
