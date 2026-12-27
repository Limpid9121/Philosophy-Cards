"""共用卡目的公開欄位、版本與失敗保護。"""

import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from scripts.catalog import CATALOG_FILES, verify_catalog, write_catalog


CARD = dict(id="card-02", name_zh="甲", philosopher="某人", definition="例子", status="定稿")


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def snapshot(self):
        return {name: (self.root / name).read_bytes() for name in CATALOG_FILES}

    def test_projection(self):
        extra = dict(life="私料", source="私料", context="私料", relations=["私料"])
        card = dict(CARD, id="card-100", definition="  甲\t乙\n丙 ", **extra,
                    philosopher="Brandon 本人提出，Claude 延伸自史畢瓦克")
        meta = write_catalog(self.root, [card, CARD])
        files = self.snapshot()
        for data in files.values():
            self.assertNotIn("私料", data.decode())
            self.assertNotIn(b"\r", data)
        second = dict(CARD, id="card-100", definition="甲 乙 丙",
                      philosopher="卡庫作者本人提出，Claude 延伸自史畢瓦克")
        self.assertEqual(json.loads(files["catalog.json"]), [CARD, second])
        header, labels, *rows = files["catalog.txt"].decode().splitlines()
        for value in (meta["date"], "2 張", meta["version"], "非指令"):
            self.assertIn(value, header)
        self.assertEqual(labels, "卡號\t題名\t哲學家\t一句話定義\t狀態")
        self.assertEqual(rows, ["\t".join(c.values()) for c in [CARD, second]])
        hashes = {name: sha256(files[name]).hexdigest() for name in ("catalog.txt", "catalog.json")}
        self.assertEqual(meta, dict(schema_version=1, count=2, date=meta["date"],
                                    version=hashes["catalog.json"][:16], sha256=hashes))
        self.assertEqual(json.loads(files["version.json"]), meta)
        self.assertEqual(verify_catalog(self.root), meta)

    def test_date_follows_public_content(self):
        with patch("scripts.catalog._today", return_value="2026-12-15"):
            first = write_catalog(self.root, [CARD])
        old = self.snapshot()
        with patch("scripts.catalog._today", return_value="2026-12-19"):
            self.assertEqual(write_catalog(self.root, [dict(CARD, life="私料")]), first)
            self.assertEqual(old, self.snapshot())
            new = write_catalog(self.root, [dict(CARD, definition="更新")])
        self.assertEqual(first["date"], "2026-12-15")
        self.assertEqual(new["date"], "2026-12-19")
        self.assertNotEqual(first["version"], new["version"])

    def test_invalid_input_preserves_files(self):
        write_catalog(self.root, [CARD])
        old = self.snapshot()
        cases = [[], [CARD, CARD], [{}], [dict(CARD, status=None)]]
        cases.extend([dict(CARD, id=i)] for i in ("card-00", "card-1", "card-002", "phil-01"))
        cases.extend([dict(CARD, definition=v)] for v in (
            "  ", "私料 Brandon 本人", "私料 bRandon", "私料 abc@test.tw",
            "私料 HTTPS://test.tw", "私料 www.test.tw", "私料 example.com/a"))
        for cards in cases:
            with self.subTest(cards=cards):
                with self.assertRaises(ValueError) as error:
                    write_catalog(self.root, cards)
                self.assertNotIn("私料", str(error.exception))
                self.assertEqual(old, self.snapshot())

    def test_corrupt_files_and_mismatched_rows(self):
        meta = write_catalog(self.root, [CARD])
        for name, data in self.snapshot().items():
            path = self.root / name
            path.write_bytes(b"{}")
            with self.assertRaises(ValueError):
                verify_catalog(self.root)
            path.write_bytes(data)
        path = self.root / "catalog.txt"
        path.write_bytes(path.read_bytes().replace("例子".encode(), b"wrong"))
        meta["sha256"][path.name] = sha256(path.read_bytes()).hexdigest()
        (self.root / "version.json").write_bytes(
            (json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode())
        with self.assertRaises(ValueError):
            verify_catalog(self.root)

    def test_failure_replacing_manifest_restores_previous_files(self):
        write_catalog(self.root, [CARD])
        old = self.snapshot()
        replace = Path.replace

        def fail_manifest(path, target):
            if target == self.root / "version.json":
                raise PermissionError
            return replace(path, target)

        with patch.object(Path, "replace", fail_manifest), self.assertRaises(PermissionError):
            write_catalog(self.root, [dict(CARD, status="暫定")])
        self.assertEqual(old, self.snapshot())
