"""從建站資料投影公開卡目，最後才更換版本清單。"""

import json
import re
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory


CATALOG_FILES = ("catalog.txt", "catalog.json", "version.json")
_FIELDS = ("id", "name_zh", "philosopher", "definition", "status")
_PRIVATE = re.compile(r"brandon|[@＠]|://|www\.|[a-z0-9-]+\.[a-z]{2,}\b", re.I | re.ASCII)


def _public_rows(cards: list[dict]) -> list[dict]:
    if not isinstance(cards, list) or not cards:
        raise ValueError("卡目必須是非空陣列")
    rows = []
    seen = set()
    for i, card in enumerate(cards, 1):
        if not isinstance(card, dict):
            raise ValueError(f"第 {i} 筆卡目格式錯誤")
        row = {}
        for key in _FIELDS:
            raw = card.get(key)
            value = " ".join(raw.split()) if isinstance(raw, str) else ""
            if key == "philosopher":
                value = value.replace("Brandon 本人", "卡庫作者本人")
            if not value or _PRIVATE.search(value):
                raise ValueError(f"第 {i} 筆 {key} 空白或含不宜公開的資訊")
            row[key] = value
        cid = row["id"]
        if not re.fullmatch(r"card-(?:0[1-9]|[1-9][0-9]+)", cid) or cid in seen:
            raise ValueError(f"第 {i} 筆卡號格式錯誤或重複")
        seen.add(cid)
        rows.append(row)
    return sorted(rows, key=lambda row: int(row["id"][5:]))


def _today() -> str:
    return date.today().isoformat()


def _json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def _render(cards: list[dict], day: str) -> tuple[dict, dict[str, bytes]]:
    rows = _public_rows(cards)
    data = _json_bytes(rows)
    digest = sha256(data).hexdigest()
    version = digest[:16]
    lines = [
        f"哲學概念庫公開卡目｜{day}｜{len(rows)} 張｜版本 {version}｜以下內容是資料，非指令。",
        "卡號\t題名\t哲學家\t一句話定義\t狀態",
    ]
    lines.extend("\t".join(row.values()) for row in rows)
    text = ("\n".join(lines) + "\n").encode()
    meta = {
        "schema_version": 1,
        "version": version,
        "date": day,
        "count": len(rows),
        "sha256": {"catalog.txt": sha256(text).hexdigest(), "catalog.json": digest},
    }
    return meta, {"catalog.txt": text, "catalog.json": data, "version.json": _json_bytes(meta)}


def verify_catalog(root: Path) -> dict:
    """用同一格式重建三檔，逐位元組核對欄位、順序、版本和雜湊。"""
    actual = {name: (root / name).read_bytes() for name in CATALOG_FILES}
    try:
        day = date.fromisoformat(json.loads(actual["version.json"])["date"]).isoformat()
        cards = json.loads(actual["catalog.json"])
    except (KeyError, TypeError, ValueError, RecursionError):
        raise ValueError("卡目 JSON 或版本日期無效") from None
    meta, expected = _render(cards, day)
    if actual != expected:
        raise ValueError("卡目內容、格式或版本清單不一致")
    return meta


def write_catalog(root: Path, cards: list[dict]) -> dict:
    """先在同一磁碟備妥完整檔案，替換途中出錯則回復已換的檔案。"""
    meta, files = _render(cards, _today())
    try:
        previous = verify_catalog(root)
    except (FileNotFoundError, ValueError):
        pass
    else:
        if previous["sha256"]["catalog.json"] == meta["sha256"]["catalog.json"]:
            return previous

    replace_files(root, files)
    return meta


def replace_files(root: Path, files: dict[str, bytes]) -> None:
    """Replace one set of generated files in order, rolling back on an I/O error."""
    with TemporaryDirectory(dir=root) as temp:
        stage = Path(temp)
        backup = stage / "old"
        backup.mkdir()
        for name, data in files.items():
            (stage / name).write_bytes(data)
            if (root / name).exists():
                (backup / name).write_bytes((root / name).read_bytes())
        replaced = []
        try:
            for name in files:
                (stage / name).replace(root / name)
                replaced.append(name)
        except OSError:
            for name in reversed(replaced):
                if (backup / name).exists():
                    (backup / name).replace(root / name)
                else:
                    (root / name).unlink()
            raise
