"""Deterministic line-by-line Markdown parser for concept cards and philosopher pages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

H1_RE = re.compile(r"^#\s+(.+?)\s*$")
H2_RE = re.compile(r"^##\s+(.+?)\s*$")
META_RE = re.compile(r"^-\s*\*\*(.+?)\*\*\s*[：:]\s*(.*)$")
REL_RE = re.compile(r"^-\s*\[([^\]]+)\]\s*(.+)$")
HR_RE = re.compile(r"^-{3,}\s*$")
BULLET_RE = re.compile(r"^-\s+(.*)$")


@dataclass
class RawRelationLine:
    line_no: int
    raw: str
    rel_type: str | None = None
    has_bracket: bool = False
    has_colon: bool = False
    left: str = ""
    explanation: str = ""
    slash_count: int = 0
    concept: str = ""
    philosopher: str = ""
    target_name: str = ""


@dataclass
class ParsedCard:
    filename: str
    path: Path
    raw_text: str
    title_raw: str = ""
    name_zh: str = ""
    name_orig: str = ""
    meta: dict[str, str] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    section_order: list[str] = field(default_factory=list)
    philosopher: str = ""
    source: str = ""
    aliases: list[str] = field(default_factory=list)
    raw_topics: str = ""
    topics: list[str] = field(default_factory=list)
    raw_traditions: str = ""
    traditions: list[str] = field(default_factory=list)
    date: str = ""
    status: str = ""
    definition: str = ""
    context: str = ""
    expand: list[str] = field(default_factory=list)
    raw_relations: list[RawRelationLine] = field(default_factory=list)
    relations: list[dict[str, str]] = field(default_factory=list)
    life: list[str] = field(default_factory=list)
    footer: str = ""
    parse_errors: list[str] = field(default_factory=list)


@dataclass
class ParsedPhilosopher:
    filename: str
    path: Path
    raw_text: str
    title_raw: str = ""
    name_zh: str = ""
    name_orig: str = ""
    meta: dict[str, str] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    section_order: list[str] = field(default_factory=list)
    dates: str = ""
    raw_traditions: str = ""
    traditions: list[str] = field(default_factory=list)
    date: str = ""
    status: str = ""
    intro: str = ""
    background: list[str] = field(default_factory=list)
    core_concepts: list[str] = field(default_factory=list)
    raw_relations: list[RawRelationLine] = field(default_factory=list)
    relations: list[dict[str, str]] = field(default_factory=list)
    intro_reading: list[str] = field(default_factory=list)
    advanced_reading: list[str] = field(default_factory=list)
    footer: str = ""
    parse_errors: list[str] = field(default_factory=list)


def _split_title(title_raw: str) -> tuple[str, str]:
    if "｜" in title_raw:
        left, right = title_raw.split("｜", 1)
        return left.strip(), right.strip()
    if "|" in title_raw:
        left, right = title_raw.split("|", 1)
        return left.strip(), right.strip()
    return title_raw.strip(), ""


def _split_paragraphs(body: str) -> list[str]:
    paras: list[str] = []
    buf: list[str] = []
    for line in body.splitlines():
        s = line.strip()
        if not s:
            if buf:
                paras.append("\n".join(buf))
                buf = []
        else:
            buf.append(s)
    if buf:
        paras.append("\n".join(buf))
    return paras


def _split_bullets(body: str) -> list[str]:
    items: list[str] = []
    for line in body.splitlines():
        s = line.strip()
        if not s:
            continue
        m = BULLET_RE.match(s)
        if m:
            items.append(m.group(1).strip())
        elif items:
            items[-1] = f"{items[-1]} {s}"
        else:
            items.append(s)
    return items


def _clean_placeholder_list(items: list[str]) -> list[str]:
    placeholders = {"", "無", "（無）", "(無)", "—", "-", "無固定", "無固定別名"}
    return [x for x in items if x not in placeholders]


def _split_header_and_sections(
    text: str,
) -> tuple[str, dict[str, str], dict[str, str], list[str], dict[str, list[tuple[int, str]]], str]:
    """Parse H1 title, top-level metadata (strictly before first H2), H2 sections, and trailing footer."""
    lines = text.splitlines()
    title_raw = ""
    meta: dict[str, str] = {}
    sections_lines: dict[str, list[tuple[int, str]]] = {}
    section_order: list[str] = []
    current_sec: str | None = None

    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if current_sec is None:
            if not title_raw:
                m_h1 = H1_RE.match(stripped)
                if m_h1:
                    title_raw = m_h1.group(1).strip()
                    continue
            m_h2 = H2_RE.match(stripped)
            if m_h2:
                current_sec = m_h2.group(1).strip()
                if current_sec not in sections_lines:
                    sections_lines[current_sec] = []
                    section_order.append(current_sec)
                continue
            m_meta = META_RE.match(stripped)
            if m_meta:
                key = m_meta.group(1).strip()
                val = m_meta.group(2).strip()
                meta[key] = val
        else:
            m_h2 = H2_RE.match(stripped)
            if m_h2:
                current_sec = m_h2.group(1).strip()
                if current_sec not in sections_lines:
                    sections_lines[current_sec] = []
                    section_order.append(current_sec)
                continue
            sections_lines[current_sec].append((idx, raw_line))

    footer = ""
    if section_order:
        last_sec = section_order[-1]
        last_lines = sections_lines[last_sec]
        hr_pos = None
        for i, (_, ln) in enumerate(last_lines):
            if HR_RE.match(ln.strip()):
                hr_pos = i
                break
        if hr_pos is not None:
            footer = "\n".join(ln for _, ln in last_lines[hr_pos + 1 :]).strip()
            sections_lines[last_sec] = last_lines[:hr_pos]

    sections_text = {
        sec: "\n".join(ln for _, ln in sec_lines).strip()
        for sec, sec_lines in sections_lines.items()
    }
    return title_raw, meta, sections_text, section_order, sections_lines, footer


def _parse_relation_lines(
    sec_lines: list[tuple[int, str]],
    kind: str,
) -> tuple[list[RawRelationLine], list[dict[str, str]]]:
    raw_rels: list[RawRelationLine] = []
    parsed_rels: list[dict[str, str]] = []

    for line_no, raw_line in sec_lines:
        s = raw_line.strip()
        if not s or not s.startswith("-"):
            continue
        item = RawRelationLine(line_no=line_no, raw=s)
        m = REL_RE.match(s)
        if not m:
            raw_rels.append(item)
            continue
        item.has_bracket = True
        item.rel_type = m.group(1).strip()
        rest = m.group(2).strip()

        if "：" in rest:
            item.has_colon = True
            left, expl = rest.split("：", 1)
            item.left = left.strip()
            item.explanation = expl.strip()
        else:
            item.left = rest
            item.explanation = ""

        item.slash_count = item.left.count("／")

        if kind == "card":
            if "／" in item.left:
                # Split on the LAST fullwidth slash so concepts with parenthetical
                # slashes like "存在的意義（Sein／Seinsfrage）／海德格" stay intact.
                concept, phil = item.left.rsplit("／", 1)
                item.concept = concept.strip()
                item.philosopher = phil.strip()
            else:
                item.concept = item.left.strip()
                item.philosopher = ""
            parsed_rels.append(
                {
                    "type": item.rel_type,
                    "concept": item.concept,
                    "philosopher": item.philosopher,
                    "text": item.explanation,
                }
            )
        else:
            item.target_name = item.left.strip()
            parsed_rels.append(
                {
                    "type": item.rel_type,
                    "name": item.target_name,
                    "text": item.explanation,
                }
            )
        raw_rels.append(item)

    return raw_rels, parsed_rels


def parse_card_file(path: Path) -> ParsedCard:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        card = ParsedCard(filename=path.name, path=path, raw_text="")
        card.parse_errors.append(f"無法讀取 UTF-8 檔案：{exc}")
        return card

    title_raw, meta, sections, section_order, sections_lines, footer = (
        _split_header_and_sections(text)
    )
    card = ParsedCard(
        filename=path.name,
        path=path,
        raw_text=text,
        title_raw=title_raw,
        meta=meta,
        sections=sections,
        section_order=section_order,
        footer=footer,
    )

    if not title_raw:
        card.parse_errors.append("缺少一級標題（# 概念中文｜原文）")
    else:
        card.name_zh, card.name_orig = _split_title(title_raw)
        if card.name_orig in {"無", "無固定原文", "無固定德文術語", "（無）"}:
            card.name_orig = ""

    card.philosopher = meta.get("哲學家", "").strip()
    card.source = meta.get("出處", "").strip()

    raw_aliases = meta.get("別名", "").strip()
    if raw_aliases:
        card.aliases = _clean_placeholder_list(
            [a.strip() for a in raw_aliases.split("/")]
        )

    card.raw_topics = meta.get("主題", "").strip()
    if card.raw_topics:
        card.topics = _clean_placeholder_list(
            [t.strip() for t in re.split(r"[、,/，／]+", card.raw_topics)]
        )

    card.raw_traditions = meta.get("傳統", "").strip()
    if card.raw_traditions:
        card.traditions = _clean_placeholder_list(
            [t.strip() for t in re.split(r"[、,，]+", card.raw_traditions)]
        )

    card.date = meta.get("建卡日", "").strip()
    card.status = meta.get("狀態", "").strip()

    def_paras = _split_paragraphs(sections.get("一句話定義", ""))
    card.definition = " ".join(p.replace("\n", " ").strip() for p in def_paras).strip()

    ctx_paras = _split_paragraphs(sections.get("本次脈絡", ""))
    card.context = "\n".join(ctx_paras).strip()

    card.expand = _split_paragraphs(sections.get("完整展開", ""))
    card.raw_relations, card.relations = _parse_relation_lines(
        sections_lines.get("概念關係", []), kind="card"
    )
    card.life = _split_paragraphs(sections.get("這概念在生活裡的樣子", ""))
    return card


def parse_philosopher_file(path: Path) -> ParsedPhilosopher:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except Exception as exc:
        phil = ParsedPhilosopher(filename=path.name, path=path, raw_text="")
        phil.parse_errors.append(f"無法讀取 UTF-8 檔案：{exc}")
        return phil

    title_raw, meta, sections, section_order, sections_lines, footer = (
        _split_header_and_sections(text)
    )
    phil = ParsedPhilosopher(
        filename=path.name,
        path=path,
        raw_text=text,
        title_raw=title_raw,
        meta=meta,
        sections=sections,
        section_order=section_order,
        footer=footer,
    )

    if not title_raw:
        phil.parse_errors.append("缺少一級標題（# 姓名中文｜原文姓名）")
    else:
        phil.name_zh, phil.name_orig = _split_title(title_raw)

    phil.dates = meta.get("生卒年", "").strip()
    phil.raw_traditions = meta.get("傳統", "").strip()
    if phil.raw_traditions:
        phil.traditions = _clean_placeholder_list(
            [t.strip() for t in re.split(r"[、,，]+", phil.raw_traditions)]
        )
    phil.date = meta.get("建檔日", "").strip()
    phil.status = meta.get("狀態", "").strip()

    intro_paras = _split_paragraphs(sections.get("簡介", ""))
    phil.intro = "\n".join(intro_paras).strip()
    phil.background = _split_paragraphs(sections.get("學術脈絡", ""))
    phil.core_concepts = _split_bullets(sections.get("核心概念", ""))
    phil.raw_relations, phil.relations = _parse_relation_lines(
        sections_lines.get("與其他哲學家的關聯", []), kind="phil"
    )
    phil.intro_reading = _split_bullets(sections.get("入門書單", ""))
    phil.advanced_reading = _split_bullets(sections.get("進階書單", ""))
    return phil
