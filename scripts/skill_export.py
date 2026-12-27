"""Prepare offline uploads from the verified public catalog and approved skill files."""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .catalog import replace_files, verify_catalog

SKILL_FILES = (
    "SKILL.md",
    "references/daily.md",
    "references/card.md",
    "references/philosopher.md",
    "references/maintain.md",
)


def _archive(files: dict[str, bytes], prefix: str) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, contents in files.items():
            # Fixed timestamps keep an unchanged package byte-identical.
            archive.writestr(ZipInfo(prefix + path), contents, compress_type=ZIP_DEFLATED)
    return buffer.getvalue()


def export_skill(root: Path) -> Path:
    """Never traverse the skill directory or copy user-specific files into a package."""
    verify_catalog(root)
    source = root / "skills" / "concept-card"
    rules = {name: (source / name).read_text(encoding="utf-8") for name in SKILL_FILES}
    catalog = (root / "catalog.txt").read_bytes()
    files = {name: text.encode("utf-8") for name, text in rules.items()}
    files["references/catalog.txt"] = catalog

    instructions = (
        "本專案啟用 concept-card 日常補例。查卡時讀取專案來源 catalog.txt。"
        "檢查版本、建卡、修卡、建立哲學家主頁、複習、維護或存檔時，先查 concept-card-manual.txt 對應章節。"
        "缺少檔案就說明限制。未經另行授權，只在對話中交付草稿。\n\n"
        + rules["references/daily.md"]
    )
    manual = (
        "concept-card 專案參考手冊\n\n"
        "references/catalog.txt 另見專案來源 catalog.txt。其餘路徑對應下列同名章節。\n\n"
        + "\n\n".join(f"【{name}】\n{text}" for name, text in rules.items())
    )
    outputs = {
        "catalog.txt": catalog,
        "instructions.txt": instructions.encode("utf-8"),
        "concept-card-manual.txt": manual.encode("utf-8"),
        "concept-card.skill": _archive(files, "concept-card/"),
        "gemini-concept-card.zip": _archive(files, ""),
    }
    folder = root / "skill-export"
    folder.mkdir(exist_ok=True)
    replace_files(folder, outputs)
    return folder
