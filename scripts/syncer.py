"""One-way read-only mirror sync from Cloud Drive (Dir A) to local Git repo (Dir B).

STRICT INVARIANT: This module NEVER writes, modifies, renames, or deletes any
file or directory inside `source_dir` (Directory A).
"""

from __future__ import annotations

import fnmatch
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


@dataclass
class SubdirSyncResult:
    subdir: str
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    skipped_old: list[str] = field(default_factory=list)
    skipped_non_md: list[str] = field(default_factory=list)


@dataclass
class SyncResult:
    source_dir: Path
    dest_dir: Path
    cards: SubdirSyncResult
    philosophers: SubdirSyncResult

    @property
    def all_skipped_old(self) -> list[str]:
        return [
            *[f"{self.cards.subdir}/{n}" for n in self.cards.skipped_old],
            *[f"{self.philosophers.subdir}/{n}" for n in self.philosophers.skipped_old],
        ]

    @property
    def all_skipped_non_md(self) -> list[str]:
        return [
            *[f"{self.cards.subdir}/{n}" for n in self.cards.skipped_non_md],
            *[f"{self.philosophers.subdir}/{n}" for n in self.philosophers.skipped_non_md],
        ]


def _matches_any(name: str, globs: Iterable[str]) -> bool:
    lower = name.lower()
    return any(fnmatch.fnmatch(lower, g.lower()) for g in globs)


def _is_old_backup(name: str) -> bool:
    return "_old" in name.lower()


def sync_subdir(
    source_root: Path,
    dest_root: Path,
    subdir: str,
    exclude_globs: list[str],
) -> SubdirSyncResult:
    src_dir = source_root / subdir
    dst_dir = dest_root / subdir

    if not src_dir.is_dir():
        raise FileNotFoundError(f"來源目錄不存在：{src_dir}")

    dst_dir.mkdir(parents=True, exist_ok=True)
    result = SubdirSyncResult(subdir=subdir)
    valid_names: set[str] = set()

    for entry in sorted(src_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        name = entry.name

        if _is_old_backup(name):
            result.skipped_old.append(name)
            continue

        if _matches_any(name, exclude_globs):
            result.skipped_non_md.append(name)
            continue

        if entry.suffix.lower() != ".md":
            result.skipped_non_md.append(name)
            continue

        valid_names.add(name)
        dst_file = dst_dir / name
        src_bytes = entry.read_bytes()

        if not dst_file.exists():
            dst_file.write_bytes(src_bytes)
            result.added.append(name)
        else:
            if dst_file.read_bytes() != src_bytes:
                dst_file.write_bytes(src_bytes)
                result.updated.append(name)
            else:
                result.unchanged += 1

    # Remove stale files in Directory B that no longer exist in Directory A
    for existing in sorted(dst_dir.iterdir(), key=lambda p: p.name):
        if existing.is_file() and existing.name not in valid_names:
            existing.unlink()
            result.removed.append(existing.name)

    return result


def sync_from_source(
    source_dir: Path,
    dest_dir: Path,
    cards_subdir: str = "cards",
    philosophers_subdir: str = "philosophers",
    exclude_globs: list[str] | None = None,
) -> SyncResult:
    """Mirror cards and philosophers from read-only source_dir into dest_dir."""
    if not source_dir.is_dir():
        raise FileNotFoundError(
            f"找不到雲端來源目錄（請確認 Google 雲端硬碟已掛載）：{source_dir}"
        )

    globs = exclude_globs or ["*_old*", "*.tmp", "*.bak", "desktop.ini", ".DS_Store"]
    cards_res = sync_subdir(source_dir, dest_dir, cards_subdir, globs)
    phils_res = sync_subdir(source_dir, dest_dir, philosophers_subdir, globs)
    return SyncResult(
        source_dir=source_dir,
        dest_dir=dest_dir,
        cards=cards_res,
        philosophers=phils_res,
    )
