"""Integration tests for the published catalog and offline handoff."""
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts import sync_and_build as cli
from scripts.catalog import CATALOG_FILES, verify_catalog
from scripts.skill_export import SKILL_FILES, export_skill


class SkillExportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        for name in ("templates", "cards", "philosophers", "skills/concept-card/references"):
            (root / name).mkdir(parents=True)
        for name in SKILL_FILES:
            (root / "skills/concept-card" / name).write_text(name, encoding="utf-8")
        (root / "skills/concept-card/references/extra.txt").write_text("PRIVATE")
        (root / "templates/index.template.html").write_text(
            "__CARDS_DATA_JSON__ __PHILOSOPHERS_DATA_JSON__"
        )
        (root / "config.json").write_bytes((cli.REPO_ROOT / "config.json").read_bytes())
        self.card = root / "cards/example.md"
        self.card.write_text(
            "# 測試｜Test\n\n- **哲學家**：甲\n- **狀態**：定稿\n\n"
            "## 一句話定義\n\n原定義。\n\n## 我的重述\n\nPRIVATE\n", encoding="utf-8"
        )

    def run_cli(self, *args, errors=False):
        with (patch.object(cli, "REPO_ROOT", self.root),
              patch.object(cli, "run_lint") as lint,
              patch.object(cli, "render_lint_report_md", return_value=""),
              patch.object(cli, "_print_lint_summary"),
              patch.object(cli, "_git_preview_and_optional_push", return_value=0) as preview,
              redirect_stdout(StringIO())):
            lint.return_value.errors = ["error"] if errors else []
            lint.return_value.warnings = []
            code = cli.main(["--no-sync", "--no-prompt", *args])
            return code, preview.called

    def test_cli_exports_only_expected_files_and_refreshes_them(self):
        self.assertEqual(self.run_cli("--strict"), (0, True))
        first = verify_catalog(self.root)
        dest = self.root / "skill-export"
        self.assertEqual(first["count"], 1)
        for word in ("原定義", "新定義"):
            if word == "新定義":
                self.card.write_text(self.card.read_text(encoding="utf-8").replace("原定義", word),
                                     encoding="utf-8")
                self.assertEqual(self.run_cli(), (0, True))
                self.assertNotEqual(verify_catalog(self.root)["version"], first["version"])
            snapshot = (self.root / "catalog.txt").read_bytes()
            self.assertIn(word, snapshot.decode())
            self.assertEqual(snapshot, (dest / "catalog.txt").read_bytes())
            for package, base in (("concept-card.skill", "concept-card/"),
                                  ("gemini-concept-card.zip", "")):
                with ZipFile(dest / package) as z:
                    self.assertEqual(set(z.namelist()),
                                     {base + name for name in (*SKILL_FILES, "references/catalog.txt")})
                    self.assertEqual(z.read(base + "references/catalog.txt"), snapshot)
                    self.assertIsNone(z.testzip())
            self.assertNotIn(b"PRIVATE", (dest / "concept-card-manual.txt").read_bytes())
            self.assertIn("daily.md", (dest / "instructions.txt").read_text(encoding="utf-8"))
        (self.root / "catalog.txt").write_text("tampered")
        with self.assertRaises(ValueError):
            export_skill(self.root)
        self.assertEqual((dest / "catalog.txt").read_bytes(), snapshot)

    def test_export_failure_restores_old_packages_and_stops_release(self):
        self.assertEqual(self.run_cli(), (0, True))
        dest = self.root / "skill-export"
        previous = {p.name: p.read_bytes() for p in dest.iterdir()}
        self.card.write_text(self.card.read_text(encoding="utf-8").replace("原定義", "更新"),
                             encoding="utf-8")
        replace = Path.replace

        def locked_file(path, target):
            if target == dest / "gemini-concept-card.zip":
                raise PermissionError
            return replace(path, target)

        with patch.object(Path, "replace", locked_file):
            self.assertEqual(self.run_cli("--push"), (1, False))
        self.assertEqual({p.name: p.read_bytes() for p in dest.iterdir()}, previous)

    def test_no_catalog_or_release_on_error_or_lint_only(self):
        self.assertEqual(self.run_cli("--lint-only"), (0, False))
        self.assertEqual(self.run_cli(errors=True), (2, False))
        self.assertEqual(self.run_cli("--force-build", "--push", errors=True), (2, False))
        self.assertTrue((self.root / "index.html").exists())
        for name in (*CATALOG_FILES, "skill-export"):
            self.assertFalse((self.root / name).exists())

    def test_push_stages_public_outputs_only(self):
        def fake_git(root, *args):
            status = " M catalog.json\n" if args[0] == "status" else ""
            return subprocess.CompletedProcess(args, 0, stdout=status, stderr="")
        self.assertEqual(self.run_cli(), (0, True))
        with patch.object(cli, "_run_git", side_effect=fake_git) as git, redirect_stdout(StringIO()):
            self.assertEqual(cli._git_preview_and_optional_push(self.root, True, True), 0)
        staged, = [c.args[2:] for c in git.call_args_list if c.args[1] == "add"]
        self.assertTrue(set(CATALOG_FILES).issubset(staged))
        self.assertFalse(any("skill-export" in path for path in staged))
