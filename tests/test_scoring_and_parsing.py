"""Unit tests for matrix generation, parsing, collision classification, and scoring."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aso_cli.cli import build_candidate_specs, parse_list_arg
from aso_cli.collision import (
    CandidateCollisionReport,
    StoreMatch,
    WebSearchSummary,
    _classify_title_relation,
    bigram_jaccard,
    normalize_title_stem,
)
from aso_cli.http_client import looks_like_captcha
from aso_cli.index_weights import (
    apply_index_weights,
    load_index_weights,
    parse_human_number,
    parse_trend_pct,
    write_index_template_csv,
)
from aso_cli.scoring import CandidateSpec, evaluate_candidate
from aso_cli.subtitle import SubtitleSpec, evaluate_subtitles, score_subtitle_pair
from aso_cli.suggest import CandidateSuggestProfile, RootSuggestProfile, classify_suggestion


class TestMatrixAndParsing(unittest.TestCase):
    def test_parse_list_arg_supports_slashes_and_commas(self) -> None:
        roots = parse_list_arg("反重力/失重，摩天/天际, 反重力")
        self.assertEqual(roots, ["反重力", "失重", "摩天", "天际"])

    def test_build_candidate_specs_dedupes_manual_overlap(self) -> None:
        specs = build_candidate_specs(
            selling_roots=["反重力", "失重"],
            genre_roots=["飞车", "狂飙"],
            extra_candidates=["反重力狂飙", "Zero-G Rush"],
        )
        names = [s.name for s in specs]
        self.assertEqual(names, ["反重力飞车", "反重力狂飙", "失重飞车", "失重狂飙", "Zero-G Rush"])
        anti_rush = next(s for s in specs if s.name == "反重力狂飙")
        self.assertTrue(anti_rush.is_matrix)
        self.assertTrue(anti_rush.is_manual)
        self.assertEqual(anti_rush.selling_root, "反重力")
        self.assertEqual(anti_rush.genre_root, "狂飙")

    def test_captcha_detector(self) -> None:
        self.assertTrue(looks_like_captcha("<title>安全验证码-独立验证</title>"))
        self.assertTrue(looks_like_captcha("<script>antispider check</script>"))
        self.assertFalse(looks_like_captcha("<html><title>狂飙飞车 - 搜索</title></html>"))

    def test_suggestion_classifier(self) -> None:
        self.assertEqual(classify_suggestion("反重力飞车游戏下载"), "game")
        self.assertEqual(classify_suggestion("F1狂飙飞车电影在线观看"), "noise")
        self.assertEqual(classify_suggestion("反重力原理"), "neutral")


class TestCollisionAndScoring(unittest.TestCase):
    def test_title_stem_normalization_and_relation(self) -> None:
        self.assertEqual(normalize_title_stem("云端飞车（测试服）"), "云端飞车")
        rel_exact, sim_exact = _classify_title_relation("云端飞车", "云端飞车（官方版）", "云端", "飞车")
        self.assertEqual(rel_exact, "exact")
        self.assertEqual(sim_exact, 1.0)

        rel_contain, _ = _classify_title_relation("Zero-G Rush", "Zero-G", "", "")
        self.assertEqual(rel_contain, "containment")

        rel_root, _ = _classify_title_relation("反重力狂飙", "狂飙", "反重力", "狂飙")
        self.assertEqual(rel_root, "root_match")

        rel_near, _ = _classify_title_relation("反重力飞车", "反重力赛车", "反重力", "飞车", ["竞速"])
        self.assertEqual(rel_near, "near")

        self.assertGreater(bigram_jaccard("反重力飞车", "反重力赛车"), 0.3)

    def test_taken_verdict_caps_score_below_clean_candidate(self) -> None:
        roots = {
            "失重": RootSuggestProfile(root="失重", role="selling", demand_score=72.0),
            "云端": RootSuggestProfile(root="云端", role="selling", demand_score=76.0),
            "狂飙": RootSuggestProfile(root="狂飙", role="genre", demand_score=84.0),
            "飞车": RootSuggestProfile(root="飞车", role="genre", demand_score=88.0),
        }

        clean_spec = CandidateSpec("失重狂飙", "失重", "狂飙", is_matrix=True)
        clean_ev = evaluate_candidate(
            clean_spec,
            roots,
            CandidateSuggestProfile("失重狂飙"),
            CandidateCollisionReport("失重狂飙", taptap_ok=True, appstore_ok=True, steam_ok=True),
        )

        taken_spec = CandidateSpec("云端飞车", "云端", "飞车", is_matrix=True)
        taken_coll = CandidateCollisionReport(
            candidate="云端飞车",
            taptap_ok=True,
            appstore_ok=True,
            steam_ok=True,
            taptap_matches=[
                StoreMatch(
                    platform="TapTap",
                    app_id="999",
                    title="云端飞车",
                    match_type="exact",
                    fans_count=1500,
                )
            ],
            web_summaries={
                "so360": WebSearchSummary(
                    engine="so360",
                    ok=True,
                    exact_hits=3,
                    title_exact_hits=2,
                    game_site_hits=2,
                    game_title_hits=2,
                )
            },
        )
        taken_ev = evaluate_candidate(
            taken_spec,
            roots,
            CandidateSuggestProfile("云端飞车"),
            taken_coll,
        )

        self.assertEqual(clean_ev.verdict, "CLEAR")
        self.assertEqual(taken_ev.verdict, "TAKEN")
        self.assertLessEqual(taken_ev.total_score, 49.9)
        self.assertGreater(clean_ev.total_score, taken_ev.total_score)

    def test_cross_genre_selling_overlap_not_marked_near_collision(self) -> None:
        rel, _ = _classify_title_relation("云端狂飙", "云端梦旅", "云端", "狂飙", ["女性向", "剧情"])
        self.assertEqual(rel, "selling_overlap")


class TestIndexWeights(unittest.TestCase):
    def test_parse_human_number_and_trend(self) -> None:
        self.assertEqual(parse_human_number("1200万"), 12_000_000.0)
        self.assertEqual(parse_human_number("1.5亿"), 150_000_000.0)
        self.assertEqual(parse_human_number("85k"), 85_000.0)
        self.assertEqual(parse_human_number("12,345"), 12_345.0)
        self.assertIsNone(parse_human_number(""))
        self.assertIsNone(parse_human_number("-"))

        self.assertEqual(parse_trend_pct("+45%"), 45.0)
        self.assertEqual(parse_trend_pct("-12.5%"), -12.5)
        self.assertEqual(parse_trend_pct("20"), 20.0)
        self.assertIsNone(parse_trend_pct(""))

    def test_load_apply_csv_and_json_and_template_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            csv_path = tmp_dir / "weights.csv"
            csv_path.write_text(
                "词根,类型,微信指数,巨量算数,近30天涨幅%,备注\n"
                "开放世界,卖点词,800万,600万,+45%,GTA溢出\n"
                "失重,卖点词,10万,5万,-10%,\n"
                "飞车,品类词,1500万,900万,+10%,\n",
                encoding="utf-8-sig",
            )
            csv_weights = load_index_weights(csv_path)
            self.assertEqual(csv_weights["开放世界"].wechat_index, 8_000_000.0)
            self.assertEqual(csv_weights["开放世界"].trend_pct, 45.0)

            json_path = tmp_dir / "weights.json"
            json_path.write_text(
                json.dumps(
                    {
                        "开放世界": {"wechat_index": "800万", "ocean_index": "600万", "trend_pct": "+45%"},
                        "失重": 100000,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            json_weights = load_index_weights(json_path)
            self.assertEqual(json_weights["失重"].wechat_index, 100_000.0)

            profiles = {
                "开放世界": RootSuggestProfile("开放世界", "selling", demand_score=70.0, suggest_demand_score=70.0),
                "失重": RootSuggestProfile("失重", "selling", demand_score=85.0, suggest_demand_score=85.0),
                "飞车": RootSuggestProfile("飞车", "genre", demand_score=100.0, suggest_demand_score=100.0),
            }
            overridden = apply_index_weights(profiles, csv_weights)
            self.assertEqual(overridden, 3)
            self.assertEqual(profiles["开放世界"].demand_source, "real_index")
            self.assertEqual(profiles["开放世界"].suggest_demand_score, 70.0)
            self.assertGreater(profiles["开放世界"].demand_score, profiles["失重"].demand_score)

            ev_open = evaluate_candidate(
                CandidateSpec("开放世界飞车", "开放世界", "飞车", is_matrix=True),
                profiles,
                CandidateSuggestProfile("开放世界飞车"),
                CandidateCollisionReport("开放世界飞车", taptap_ok=True, appstore_ok=True, steam_ok=True),
            )
            ev_zero = evaluate_candidate(
                CandidateSpec("失重飞车", "失重", "飞车", is_matrix=True),
                profiles,
                CandidateSuggestProfile("失重飞车"),
                CandidateCollisionReport("失重飞车", taptap_ok=True, appstore_ok=True, steam_ok=True),
            )
            self.assertEqual(ev_open.demand_source, "实测指数")
            self.assertGreater(ev_open.total_score, ev_zero.total_score)

            tpl_path = tmp_dir / "template.csv"
            write_index_template_csv(["开放世界", "失重"], ["飞车"], profiles, tpl_path)
            roundtrip = load_index_weights(tpl_path)
            self.assertEqual(set(roundtrip.keys()), {"开放世界", "失重", "飞车"})


class TestSubtitleScoring(unittest.TestCase):
    def test_subtitle_incremental_seo_and_repetition_penalty(self) -> None:
        roots = {
            "反重力": RootSuggestProfile("反重力", "selling", demand_score=78.5),
            "摩天": RootSuggestProfile("摩天", "selling", demand_score=78.5),
            "飞车": RootSuggestProfile("飞车", "genre", demand_score=100.0),
            "飙车": RootSuggestProfile("飙车", "genre", demand_score=100.0),
            "开放世界": RootSuggestProfile("开放世界", "selling", demand_score=100.0),
            "超跑": RootSuggestProfile("超跑", "selling", demand_score=87.5),
            "特技": RootSuggestProfile("特技", "selling", demand_score=78.5),
        }
        main_clean = evaluate_candidate(
            CandidateSpec("反重力飞车", "反重力", "飞车", is_matrix=True),
            roots,
            CandidateSuggestProfile("反重力飞车"),
            CandidateCollisionReport("反重力飞车", taptap_ok=True, appstore_ok=True, steam_ok=True),
        )
        main_motian = evaluate_candidate(
            CandidateSpec("摩天飙车", "摩天", "飙车", is_matrix=True),
            roots,
            CandidateSuggestProfile("摩天飙车"),
            CandidateCollisionReport("摩天飙车", taptap_ok=True, appstore_ok=True, steam_ok=True),
        )

        no_overlap = score_subtitle_pair(main_clean, SubtitleSpec("开放世界超跑特技"), roots)
        with_overlap = score_subtitle_pair(main_motian, SubtitleSpec("摩天楼顶自由飙车"), roots)
        self.assertGreater(no_overlap.seo_incremental_score, with_overlap.seo_incremental_score)
        self.assertEqual(no_overlap.repeated_terms, [])
        self.assertIn("摩天", with_overlap.repeated_terms)

    def test_ip_blacklist_and_evaluate_subtitles_ranking(self) -> None:
        roots = {
            "失重": RootSuggestProfile("失重", "selling", demand_score=74.0),
            "赛车": RootSuggestProfile("赛车", "genre", demand_score=100.0),
            "开放世界": RootSuggestProfile("开放世界", "selling", demand_score=100.0),
        }
        ev_clear = evaluate_candidate(
            CandidateSpec("失重赛车", "失重", "赛车", is_matrix=True),
            roots,
            CandidateSuggestProfile("失重赛车"),
            CandidateCollisionReport("失重赛车", taptap_ok=True, appstore_ok=True, steam_ok=True),
        )
        ev_manual = evaluate_candidate(
            CandidateSpec("反重力狂飙", "反重力", "狂飙", is_manual=True),
            roots,
            CandidateSuggestProfile("反重力狂飙"),
            CandidateCollisionReport("反重力狂飙", taptap_ok=True, appstore_ok=True, steam_ok=True),
        )
        ev_taken = evaluate_candidate(
            CandidateSpec("云端飞车", "云端", "飞车", is_matrix=True),
            roots,
            CandidateSuggestProfile("云端飞车"),
            CandidateCollisionReport(
                "云端飞车",
                taptap_ok=True,
                appstore_ok=True,
                steam_ok=True,
                taptap_matches=[
                    StoreMatch(platform="TapTap", app_id="1", title="云端飞车", match_type="exact", fans_count=500)
                ],
            ),
        )

        ip_bad = score_subtitle_pair(ev_clear, SubtitleSpec("GTA高空超跑"), roots)
        self.assertLessEqual(ip_bad.clean_score, 20.0)

        ranked = evaluate_subtitles(
            evaluations=[ev_clear, ev_manual, ev_taken],
            subtitles=["开放世界高空大回环", "GTA高空超跑"],
            root_profiles=roots,
            top_mains=1,
        )
        mains_used = {r.main_name for r in ranked}
        self.assertIn("失重赛车", mains_used)
        self.assertIn("反重力狂飙", mains_used)
        self.assertNotIn("云端飞车", mains_used)
        self.assertEqual(ranked[0].subtitle, "开放世界高空大回环")


if __name__ == "__main__":
    unittest.main()
