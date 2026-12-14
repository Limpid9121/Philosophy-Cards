"""Automated unit tests for syncer, parser, linter, and builder."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.builder import build_site
from scripts.linter import PhilosopherMatcher, run_lint
from scripts.parser import parse_card_file, parse_philosopher_file
from scripts.syncer import sync_from_source


SAMPLE_CARD_EMPTY_TRADITION = """# 本體論的三層區分｜Three Senses of Ontology

- **哲學家**：跨傳統（奎因、海德格）
- **出處**：綜合框架
- **別名**：本體論的層次辨識 / ontology A/B/C
- **主題**：本體論、認識論
- **傳統**：
- **建卡日**：2026-08-23
- **狀態**：定稿

## 一句話定義

本體論指存在清單、存在方式或實在構成方式三件事。

## 本次脈絡

導讀脈絡。

## 完整展開

第一段內容。

第二段內容，包含 </script> 測試字元。

## 概念關係

- [對話] 存在的意義（Sein／Seinsfrage）／海德格：層次 B 的核心

## 這概念在生活裡的樣子

**文本裡：**範例文本。

**生活裡：**範例生活。

## 我的重述

---
對話：https://example.com
"""

SAMPLE_PHIL = """# 雅克・拉岡｜Jacques Lacan

- **生卒年**：1901–1981
- **傳統**：精神分析、結構主義
- **建檔日**：2026-08-24
- **狀態**：定稿

## 簡介

法國精神分析師。

## 學術脈絡

脈絡段落。

## 核心概念

- **大他者**：象徵秩序。
- **生卒年**：這行在核心概念裡，不可覆蓋上方生卒年。

## 與其他哲學家的關聯

- [繼承] 佛洛伊德：重返佛洛伊德

## 入門書單

- 書單一

## 進階書單

- 書單二

## 我的筆記

---
對話：背景資料
"""


class PipelineTests(unittest.TestCase):
    def test_syncer_excludes_old_and_cleans_stale_without_touching_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "dir_a"
            dst = root / "dir_b"
            (src / "cards").mkdir(parents=True)
            (src / "philosophers").mkdir(parents=True)
            (dst / "cards").mkdir(parents=True)
            (dst / "philosophers").mkdir(parents=True)

            (src / "cards" / "a.md").write_text("# A", encoding="utf-8")
            (src / "cards" / "a_old_20261215.md").write_text("# Old", encoding="utf-8")
            (src / "cards" / "note.txt").write_text("ignore", encoding="utf-8")
            (src / "philosophers" / "p.md").write_text("# P", encoding="utf-8")
            (dst / "cards" / "stale.md").write_text("# Stale", encoding="utf-8")

            before_src = {
                p.relative_to(src).as_posix(): p.read_bytes()
                for p in src.rglob("*")
                if p.is_file()
            }

            res = sync_from_source(src, dst)

            after_src = {
                p.relative_to(src).as_posix(): p.read_bytes()
                for p in src.rglob("*")
                if p.is_file()
            }
            self.assertEqual(before_src, after_src)
            self.assertEqual(res.cards.added, ["a.md"])
            self.assertEqual(res.cards.removed, ["stale.md"])
            self.assertEqual(res.cards.skipped_old, ["a_old_20261215.md"])
            self.assertEqual(res.cards.skipped_non_md, ["note.txt"])
            self.assertFalse((dst / "cards" / "stale.md").exists())
            self.assertFalse((dst / "cards" / "a_old_20261215.md").exists())

    def test_parser_empty_tradition_and_phil_metadata_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cpath = root / "card.md"
            ppath = root / "phil.md"
            cpath.write_text(SAMPLE_CARD_EMPTY_TRADITION, encoding="utf-8")
            ppath.write_text(SAMPLE_PHIL, encoding="utf-8")

            card = parse_card_file(cpath)
            self.assertEqual(card.traditions, [])
            self.assertEqual(card.date, "2026-08-23")
            self.assertEqual(card.status, "定稿")
            self.assertEqual(len(card.relations), 1)
            self.assertEqual(card.relations[0]["concept"], "存在的意義（Sein／Seinsfrage）")
            self.assertEqual(card.relations[0]["philosopher"], "海德格")
            self.assertEqual(card.raw_relations[0].slash_count, 2)

            phil = parse_philosopher_file(ppath)
            self.assertEqual(phil.dates, "1901–1981")
            self.assertEqual(phil.traditions, ["精神分析", "結構主義"])
            self.assertEqual(len(phil.core_concepts), 2)

    def test_linter_errors_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c1 = root / "c1.md"
            c2 = root / "c2.md"
            p1 = root / "p1.md"
            c1.write_text(
                "# 測試卡｜Test\n\n"
                "- **哲學家**：康德（Immanuel Kant）\n"
                "- **出處**：純粹理性批判\n"
                "- **別名**：無\n"
                "- **主題**：本體論 / 認識論\n"
                "- **傳統**：A、B\n"
                "- **建卡日**：2026-08-23\n"
                "- **狀態**：定稿\n\n"
                "## 一句話定義\n\n" + ("超長定義測試字元" * 12) + "\n\n"
                "## 本次脈絡\n\n待查脈絡。\n\n"
                "## 完整展開\n\n段落。\n\n"
                "## 概念關係\n\n"
                "- [錯誤型別] 測試卡二／康德：說明\n"
                "- [呼應] 測試卡二：缺少哲學家但對得到卡\n"
                "- [呼應] 庫外概念：缺少哲學家也對不到卡\n\n"
                "## 這概念在生活裡的樣子\n\n**文本裡：**無\n\n"
                "## 我的重述\n",
                encoding="utf-8",
            )
            c2.write_text(
                "# 測試卡二｜Test2\n\n"
                "- **哲學家**：Jacques Lacan\n"
                "- **出處**：研討班\n"
                "- **別名**：無\n"
                "- **主題**：主體\n"
                "- **傳統**：B、A\n"
                "- **建卡日**：2026-08-23\n"
                "- **狀態**：定稿\n\n"
                "## 一句話定義\n\n簡短定義。\n\n"
                "## 本次脈絡\n\n脈絡。\n\n"
                "## 完整展開\n\n展開。\n\n"
                "## 概念關係\n\n"
                "- [對話] 測試卡／康德：說明\n\n"
                "## 這概念在生活裡的樣子\n\n**文本裡：**無\n\n"
                "## 我的重述\n",
                encoding="utf-8",
            )
            p1.write_text(SAMPLE_PHIL, encoding="utf-8")

            cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
            cards = [parse_card_file(c1), parse_card_file(c2)]
            phils = [parse_philosopher_file(p1)]
            report = run_lint(cards, phils, cfg)

            err_codes = {e.code for e in report.errors}
            warn_codes = {w.code for w in report.warnings}
            self.assertIn("relation_syntax_error", err_codes)
            self.assertIn("definition_too_long", warn_codes)
            self.assertIn("topic_separator_drift", warn_codes)
            self.assertIn("tradition_order_duplicate", warn_codes)
            missing = [w for w in report.warnings if w.code == "card_relation_missing_philosopher"]
            self.assertEqual(len(missing), 1)
            self.assertIn("庫外概念", missing[0].message)
            self.assertNotIn("unmatched_philosopher", warn_codes)
            self.assertIn("tbd_marker", warn_codes)
            # Jacques Lacan matched 雅克・拉岡, so only 康德 should be unmatched
            self.assertEqual([u.label for u in report.unmatched_philosophers], ["康德"])

    def test_definition_warning_boundaries(self) -> None:
        config = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
        defaults = {k: v for k, v in config.items() if not k.startswith("definition_")}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.md"
            path.write_text(SAMPLE_CARD_EMPTY_TRADITION, encoding="utf-8")
            card = parse_card_file(path)
            for cfg in (config, defaults):
                for length in (60, 61, 80, 81, 100, 101):
                    with self.subTest(length=length, defaults=cfg is defaults):
                        card.definition = "字" * (length - 1) + "。"
                        report = run_lint([card], [], cfg)
                        warnings = [w for w in report.warnings if w.code == "definition_too_long"]
                        self.assertEqual(len(warnings), int(length > 80))
                        if warnings:
                            self.assertEqual("【優先精簡】" in warnings[0].message, length > 100)

    def _lint_relations(self, relations: list[str], extra_titles: list[str], philosopher: str = "拉岡"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "p.md").write_text(SAMPLE_PHIL, encoding="utf-8")
            base = SAMPLE_CARD_EMPTY_TRADITION.replace("跨傳統（奎因、海德格）", philosopher)
            rel = "- [對話] 存在的意義（Sein／Seinsfrage）／海德格：層次 B 的核心"
            texts = [base.replace(rel, "\n".join(relations))]
            texts += [base.replace("本體論的三層區分", t).replace(rel, "") for t in extra_titles]
            cards = []
            for i, text in enumerate(texts):
                path = root / f"c{i}.md"
                path.write_text(text, encoding="utf-8")
                cards.append(parse_card_file(path))
            cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
            return run_lint(cards, [parse_philosopher_file(root / "p.md")], cfg)

    def test_relation_resolves_by_unique_main_title(self) -> None:
        rel = ["- [呼應] 好奇的科學：說明"]
        report = self._lint_relations(rel, ["好奇的科學：問對問題"])
        codes = {w.code for w in report.warnings}
        self.assertNotIn("card_relation_missing_philosopher", codes)
        self.assertNotIn("suspected_broken_link", codes)
        # Two cards share the main title: must not guess
        report = self._lint_relations(rel, ["好奇的科學：問對問題", "好奇的科學：另一張"])
        self.assertIn("card_relation_missing_philosopher", {w.code for w in report.warnings})

    def test_slash_allowed_in_concept_but_not_between_philosophers(self) -> None:
        ok = self._lint_relations(
            ["- [對話] 存在的意義（Sein／Seinsfrage）／海德格：甲", "- [張力] 溝通理性／溝通行動／哈伯瑪斯：乙"], []
        )
        self.assertEqual(ok.errors, [])
        for bad in ("- [對話] 某概念／拉岡／德勒茲：丙", "- [對話] 某概念／：丁"):
            self.assertEqual(
                [e.code for e in self._lint_relations([bad], []).errors], ["relation_syntax_error"], bad
            )

    def test_non_person_labels_are_not_suggested_for_pages(self) -> None:
        report = self._lint_relations([], [], philosopher="本次對話原創分析")
        self.assertEqual(report.unmatched_philosophers, [])

    def test_philosopher_matcher_no_false_butler_barthes_collision(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_barthes = root / "barthes.md"
            p_butler = root / "butler.md"
            p_barthes.write_text(
                "# 羅蘭巴特｜Roland Barthes\n\n- **生卒年**：1915–1980\n- **建檔日**：2026-08-22\n- **狀態**：定稿\n\n## 簡介\n\nA\n",
                encoding="utf-8",
            )
            p_butler.write_text(
                "# 巴特勒｜Judith Butler\n\n- **生卒年**：1956–\n- **建檔日**：2026-08-22\n- **狀態**：定稿\n\n## 簡介\n\nB\n",
                encoding="utf-8",
            )
            cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
            matcher = PhilosopherMatcher(
                [parse_philosopher_file(p_barthes), parse_philosopher_file(p_butler)],
                cfg.get("phil_extra_aliases"),
            )
            self.assertEqual(matcher.matched_zh_names("巴特勒（Judith Butler）"), ["巴特勒"])
            self.assertEqual(matcher.matched_zh_names("羅蘭·巴特（Roland Barthes）"), ["羅蘭巴特"])

    def test_builder_stable_ids_safe_json_and_bom_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "templates").mkdir()
            (root / "data").mkdir()
            (root / "templates" / "index.template.html").write_text(
                '<html><script id="cards-data" type="application/json">__CARDS_DATA_JSON__</script>'
                '<script id="philosophers-data" type="application/json">__PHILOSOPHERS_DATA_JSON__</script></html>',
                encoding="utf-8",
            )
            (root / "data" / "id_map.json").write_text(
                json.dumps(
                    {
                        "next_card_num": 11,
                        "next_phil_num": 2,
                        "cards": {"本體論的三層區分": "card-10"},
                        "card_files": {},
                        "philosophers": {"雅克・拉岡": "phil-01"},
                        "phil_files": {},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cpath = root / "c1.md"
            cnew = root / "c2.md"
            ppath = root / "p1.md"
            cpath.write_text(SAMPLE_CARD_EMPTY_TRADITION, encoding="utf-8")
            cnew.write_text(
                SAMPLE_CARD_EMPTY_TRADITION.replace("本體論的三層區分", "全新概念卡"),
                encoding="utf-8",
            )
            ppath.write_text(SAMPLE_PHIL, encoding="utf-8")

            cfg = json.loads((REPO_ROOT / "config.json").read_text(encoding="utf-8"))
            res = build_site(
                root,
                [parse_card_file(cpath), parse_card_file(cnew)],
                [parse_philosopher_file(ppath)],
                cfg,
            )

            html_text = res.html_path.read_text(encoding="utf-8")
            self.assertNotIn("</script> 測試字元", html_text)
            self.assertIn("<\\/script> 測試字元", html_text)
            self.assertIn('"id":"card-10"', html_text)
            self.assertIn('"id":"card-11"', html_text)
            self.assertIn('"id":"phil-01"', html_text)
            self.assertEqual(res.new_card_ids, [("card-11", "全新概念卡")])

            # Verify UTF-8 BOM on both CSVs
            self.assertTrue(res.cards_csv_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertTrue(res.phils_csv_path.read_bytes().startswith(b"\xef\xbb\xbf"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
