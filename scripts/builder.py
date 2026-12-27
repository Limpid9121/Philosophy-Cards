"""Deterministic static site builder (index.html + UTF-8 BOM CSV snapshots) with stable IDs."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .catalog import write_catalog
from .linter import PhilosopherMatcher
from .parser import ParsedCard, ParsedPhilosopher

CARDS_PLACEHOLDER = "__CARDS_DATA_JSON__"
PHILS_PLACEHOLDER = "__PHILOSOPHERS_DATA_JSON__"


@dataclass
class BuildResult:
    html_path: Path
    cards_csv_path: Path
    phils_csv_path: Path
    id_map_path: Path
    cards_count: int
    phils_count: int
    new_card_ids: list[tuple[str, str]]
    new_phil_ids: list[tuple[str, str]]
    catalog: dict[str, Any] | None


def _id_sort_key(item_id: str) -> tuple[int, str]:
    m = re.search(r"(\d+)$", item_id)
    return (int(m.group(1)) if m else 999999, item_id)


def _safe_inline_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    # Escape closing tags and HTML comment openers so content can never break <script>
    return raw.replace("</", "<\\/").replace("<!--", "<\\!--")


def load_id_map(path: Path) -> dict[str, Any]:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("next_card_num", 1)
        data.setdefault("next_phil_num", 1)
        data.setdefault("cards", {})
        data.setdefault("card_files", {})
        data.setdefault("philosophers", {})
        data.setdefault("phil_files", {})
        return data
    return {
        "next_card_num": 1,
        "next_phil_num": 1,
        "cards": {},
        "card_files": {},
        "philosophers": {},
        "phil_files": {},
    }


def _assign_stable_ids(
    cards: list[ParsedCard],
    philosophers: list[ParsedPhilosopher],
    id_map: dict[str, Any],
) -> tuple[dict[str, str], dict[str, str], list[tuple[str, str]], list[tuple[str, str]]]:
    """Assign persistent IDs preserving existing card-XX / phil-XX bindings."""
    card_ids: dict[str, str] = {}
    phil_ids: dict[str, str] = {}
    new_cards: list[tuple[str, str]] = []
    new_phils: list[tuple[str, str]] = []

    cards_by_file: dict[str, str] = id_map["card_files"]
    cards_by_name: dict[str, str] = id_map["cards"]
    phils_by_file: dict[str, str] = id_map["phil_files"]
    phils_by_name: dict[str, str] = id_map["philosophers"]

    # First pass: resolve existing cards; sort unmatched deterministically before allocating new IDs
    pending_cards: list[ParsedCard] = []
    for c in cards:
        cid = cards_by_file.get(c.filename) or cards_by_name.get(c.name_zh)
        if cid:
            card_ids[c.filename] = cid
            cards_by_file[c.filename] = cid
            if c.name_zh and c.name_zh not in cards_by_name:
                cards_by_name[c.name_zh] = cid
        else:
            pending_cards.append(c)

    for c in sorted(pending_cards, key=lambda x: (x.date or "9999-99-99", x.name_zh, x.filename)):
        num = int(id_map["next_card_num"])
        cid = f"card-{num:02d}"
        id_map["next_card_num"] = num + 1
        card_ids[c.filename] = cid
        cards_by_file[c.filename] = cid
        if c.name_zh:
            cards_by_name[c.name_zh] = cid
        new_cards.append((cid, c.name_zh or c.filename))

    pending_phils: list[ParsedPhilosopher] = []
    for p in philosophers:
        pid = phils_by_file.get(p.filename) or phils_by_name.get(p.name_zh)
        if pid:
            phil_ids[p.filename] = pid
            phils_by_file[p.filename] = pid
            if p.name_zh and p.name_zh not in phils_by_name:
                phils_by_name[p.name_zh] = pid
        else:
            pending_phils.append(p)

    for p in sorted(pending_phils, key=lambda x: (x.date or "9999-99-99", x.name_zh, x.filename)):
        num = int(id_map["next_phil_num"])
        pid = f"phil-{num:02d}"
        id_map["next_phil_num"] = num + 1
        phil_ids[p.filename] = pid
        phils_by_file[p.filename] = pid
        if p.name_zh:
            phils_by_name[p.name_zh] = pid
        new_phils.append((pid, p.name_zh or p.filename))

    return card_ids, phil_ids, new_cards, new_phils


def _card_to_json(c: ParsedCard, cid: str) -> dict[str, Any]:
    return {
        "id": cid,
        "name_zh": c.name_zh,
        "name_orig": c.name_orig,
        "philosopher": c.philosopher,
        "source": c.source,
        "aliases": c.aliases,
        "topics": c.topics,
        "traditions": c.traditions,
        "date": c.date,
        "status": c.status,
        "definition": c.definition,
        "context": c.context,
        "expand": c.expand,
        "relations": c.relations,
        "life": c.life,
    }


def _phil_to_json(p: ParsedPhilosopher, pid: str) -> dict[str, Any]:
    return {
        "id": pid,
        "name_zh": p.name_zh,
        "name_orig": p.name_orig,
        "dates": p.dates,
        "traditions": p.traditions,
        "date": p.date,
        "status": p.status,
        "intro": p.intro,
        "background": p.background,
        "core_concepts": p.core_concepts,
        "relations": p.relations,
        "intro_reading": p.intro_reading,
        "advanced_reading": p.advanced_reading,
    }


def build_site(
    repo_root: Path,
    cards: list[ParsedCard],
    philosophers: list[ParsedPhilosopher],
    config: dict[str, Any],
    *,
    include_catalog: bool = True,
) -> BuildResult:
    template_path = repo_root / config["template_path"]
    id_map_path = repo_root / config["id_map_path"]
    html_path = repo_root / config["output_html"]
    cards_csv_path = repo_root / config["output_cards_csv"]
    phils_csv_path = repo_root / config["output_philosophers_csv"]

    template = template_path.read_text(encoding="utf-8")
    if CARDS_PLACEHOLDER not in template or PHILS_PLACEHOLDER not in template:
        raise ValueError(
            f"模板缺少必要佔位符（{CARDS_PLACEHOLDER} / {PHILS_PLACEHOLDER}）：{template_path}"
        )

    id_map = load_id_map(id_map_path)
    card_ids, phil_ids, new_cards, new_phils = _assign_stable_ids(cards, philosophers, id_map)

    sorted_cards = sorted(cards, key=lambda c: _id_sort_key(card_ids[c.filename]))
    sorted_phils = sorted(philosophers, key=lambda p: _id_sort_key(phil_ids[p.filename]))

    cards_payload = [_card_to_json(c, card_ids[c.filename]) for c in sorted_cards]
    phils_payload = [_phil_to_json(p, phil_ids[p.filename]) for p in sorted_phils]
    catalog = write_catalog(repo_root, cards_payload) if include_catalog else None

    out_html = template.replace(CARDS_PLACEHOLDER, _safe_inline_json(cards_payload), 1).replace(
        PHILS_PLACEHOLDER, _safe_inline_json(phils_payload), 1
    )
    html_path.write_text(out_html, encoding="utf-8")

    # Persist updated stable ID map
    id_map_path.parent.mkdir(parents=True, exist_ok=True)
    id_map_path.write_text(
        json.dumps(id_map, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # Write UTF-8 with BOM CSV snapshots (Excel-friendly CRLF)
    with cards_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\r\n")
        writer.writerow(
            [
                "ID",
                "概念中文",
                "原文",
                "別名",
                "哲學家",
                "出處",
                "一句話定義",
                "主題",
                "傳統",
                "建卡日",
                "狀態",
                "檔名",
            ]
        )
        for c in sorted_cards:
            writer.writerow(
                [
                    card_ids[c.filename],
                    c.name_zh,
                    c.name_orig,
                    " / ".join(c.aliases),
                    c.philosopher,
                    c.source,
                    c.definition,
                    "、".join(c.topics),
                    "、".join(c.traditions),
                    c.date,
                    c.status,
                    c.filename,
                ]
            )

    matcher = PhilosopherMatcher(sorted_phils, config.get("phil_extra_aliases"))
    card_count_by_phil: dict[str, int] = {p.name_zh: 0 for p in sorted_phils}
    for c in sorted_cards:
        for pzh in matcher.matched_zh_names(c.philosopher):
            if pzh in card_count_by_phil:
                card_count_by_phil[pzh] += 1

    with phils_csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, lineterminator="\r\n")
        writer.writerow(
            ["ID", "姓名中文", "原文姓名", "生卒年", "傳統", "建檔日", "狀態", "相關卡片數", "檔名"]
        )
        for p in sorted_phils:
            writer.writerow(
                [
                    phil_ids[p.filename],
                    p.name_zh,
                    p.name_orig,
                    p.dates,
                    "、".join(p.traditions),
                    p.date,
                    p.status,
                    card_count_by_phil.get(p.name_zh, 0),
                    p.filename,
                ]
            )

    return BuildResult(
        html_path=html_path,
        cards_csv_path=cards_csv_path,
        phils_csv_path=phils_csv_path,
        id_map_path=id_map_path,
        cards_count=len(cards_payload),
        phils_count=len(phils_payload),
        new_card_ids=new_cards,
        new_phil_ids=new_phils,
        catalog=catalog,
    )
