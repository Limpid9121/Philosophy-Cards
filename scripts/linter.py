"""Static Markdown Linter for concept cards and philosopher pages."""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .parser import ParsedCard, ParsedPhilosopher
from .syncer import SyncResult

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LATIN_RE = re.compile(r"[A-Za-z\u00C0-\u024F]")

EXPECTED_CARD_SECTIONS = [
    "一句話定義",
    "本次脈絡",
    "完整展開",
    "概念關係",
    "這概念在生活裡的樣子",
    "我的重述",
]
EXPECTED_PHIL_SECTIONS = [
    "簡介",
    "學術脈絡",
    "核心概念",
    "與其他哲學家的關聯",
    "入門書單",
    "進階書單",
    "我的筆記",
]


@dataclass
class LintIssue:
    severity: str  # "ERROR" | "WARNING"
    code: str
    file: str
    message: str
    line: int | None = None


@dataclass
class UnmatchedPhilosopherStat:
    label: str
    count: int
    cards: list[str]


@dataclass
class TbdEntry:
    file: str
    title: str
    line: int
    snippet: str


@dataclass
class LintReport:
    errors: list[LintIssue] = field(default_factory=list)
    warnings: list[LintIssue] = field(default_factory=list)
    unmatched_philosophers: list[UnmatchedPhilosopherStat] = field(default_factory=list)
    tbd_entries: list[TbdEntry] = field(default_factory=list)
    skipped_old: list[str] = field(default_factory=list)
    skipped_non_md: list[str] = field(default_factory=list)
    card_count: int = 0
    phil_count: int = 0

    def add(
        self,
        severity: str,
        code: str,
        file: str,
        message: str,
        line: int | None = None,
    ) -> None:
        issue = LintIssue(severity=severity, code=code, file=file, message=message, line=line)
        if severity == "ERROR":
            self.errors.append(issue)
        else:
            self.warnings.append(issue)


class PhilosopherMatcher:
    """Shared longest-match-first matcher compatible with templates/index.template.html."""

    def __init__(
        self,
        philosophers: list[ParsedPhilosopher],
        extra_aliases: dict[str, list[str]] | None = None,
    ) -> None:
        self.extra_aliases = extra_aliases or {}
        self.by_zh: dict[str, ParsedPhilosopher] = {}
        self.name_to_zh: dict[str, str] = {}

        zh_surname_counts: Counter[str] = Counter()
        orig_surname_counts: Counter[str] = Counter()

        for p in philosophers:
            if not p.name_zh:
                continue
            self.by_zh[p.name_zh] = p
            parts = [x for x in re.split(r"[・·]", p.name_zh) if x]
            if len(parts) > 1 and len(parts[-1]) >= 2:
                zh_surname_counts[parts[-1]] += 1
            orig_tokens = [t.rstrip(".,") for t in p.name_orig.split() if t.strip()]
            if len(orig_tokens) > 1 and len(orig_tokens[-1]) >= 4:
                orig_surname_counts[orig_tokens[-1].lower()] += 1

        def register(key: str, target_zh: str) -> None:
            k = key.strip()
            if k and k not in self.name_to_zh:
                self.name_to_zh[k] = target_zh

        for p in philosophers:
            zh = p.name_zh.strip()
            if not zh:
                continue
            register(zh, zh)
            if "・" in zh:
                register(zh.replace("・", "·"), zh)
                register(zh.replace("・", ""), zh)
            if "·" in zh:
                register(zh.replace("·", "・"), zh)
                register(zh.replace("·", ""), zh)
            parts = [x for x in re.split(r"[・·]", zh) if x]
            if len(parts) > 1 and len(parts[-1]) >= 2 and zh_surname_counts[parts[-1]] == 1:
                register(parts[-1], zh)
            for alias in self.extra_aliases.get(zh, []):
                register(alias, zh)
            if p.name_orig.strip():
                register(p.name_orig.strip(), zh)
                orig_tokens = [t.rstrip(".,") for t in p.name_orig.split() if t.strip()]
                if (
                    len(orig_tokens) > 1
                    and len(orig_tokens[-1]) >= 4
                    and orig_surname_counts[orig_tokens[-1].lower()] == 1
                ):
                    register(orig_tokens[-1], zh)

        self._entries = [
            (k, k.lower(), v, bool(LATIN_RE.match(k[0])))
            for k, v in sorted(self.name_to_zh.items(), key=lambda kv: len(kv[0]), reverse=True)
        ]

    @staticmethod
    def _match_at(text: str, lower_text: str, i: int, k: str, lk: str, is_latin: bool) -> bool:
        if not lower_text.startswith(lk, i):
            return False
        if not is_latin:
            return True
        before = text[i - 1] if i > 0 else ""
        after = text[i + len(k)] if i + len(k) < len(text) else ""
        if before and LATIN_RE.match(before):
            return False
        if after and LATIN_RE.match(after):
            return False
        return True

    def matched_zh_names(self, text: str) -> list[str]:
        if not text:
            return []
        lower_text = text.lower()
        found: list[str] = []
        seen: set[str] = set()
        i = 0
        n = len(text)
        while i < n:
            matched_len = 0
            for k, lk, target_zh, is_latin in self._entries:
                if self._match_at(text, lower_text, i, k, lk, is_latin):
                    if target_zh not in seen:
                        seen.add(target_zh)
                        found.append(target_zh)
                    matched_len = len(k)
                    break
            i += matched_len if matched_len else 1
        return found


def _main_title(name: str) -> str:
    return re.split(r"[：:]", name, maxsplit=1)[0].strip()


class CardResolver:
    """Same lookup order as findTargetCard() in templates/index.template.html."""

    def __init__(self, cards: list[ParsedCard]) -> None:
        self.cards = [c for c in cards if c.name_zh]

    def resolve(self, concept: str, exclude: ParsedCard | None = None) -> ParsedCard | None:
        text = concept.strip()
        if not text:
            return None
        others = [c for c in self.cards if c is not exclude]
        for c in others:
            if c.name_zh == text:
                return c
        by_main = [c for c in others if _main_title(c.name_zh) == text]
        if len(by_main) == 1:
            return by_main[0]
        contained = [c for c in others if c.name_zh in text]
        return max(contained, key=lambda c: len(c.name_zh)) if contained else None


def _is_person_label(label: str) -> bool:
    return not label.startswith(("本次對話", "跨"))


def _extract_unmatched_label(raw_philosopher: str) -> str:
    base = re.split(r"[（(]", raw_philosopher, maxsplit=1)[0].strip()
    return base or raw_philosopher.strip()


def _find_best_fuzzy(target: str, candidates: list[str], cutoff: float = 0.65) -> str | None:
    if not target or len(target) < 2:
        return None
    matches = difflib.get_close_matches(target, candidates, n=1, cutoff=cutoff)
    return matches[0] if matches else None


def run_lint(
    cards: list[ParsedCard],
    philosophers: list[ParsedPhilosopher],
    config: dict[str, Any],
    sync_result: SyncResult | None = None,
) -> LintReport:
    report = LintReport(card_count=len(cards), phil_count=len(philosophers))
    valid_topics = set(config.get("valid_topics", []))
    valid_rel_types = set(config.get("valid_relation_types", []))
    valid_statuses = set(config.get("valid_statuses", ["定稿", "暫定"]))
    def_max = int(config.get("definition_max_chars", 80))
    def_priority = int(config.get("definition_priority_chars", 100))
    matcher = PhilosopherMatcher(philosophers, config.get("phil_extra_aliases"))
    resolver = CardResolver(cards)

    # 0. Skipped _old / non-md reminders from sync
    if sync_result is not None:
        report.skipped_old = list(sync_result.all_skipped_old)
        report.skipped_non_md = list(sync_result.all_skipped_non_md)
        for rel_path in report.skipped_old:
            report.add(
                "WARNING",
                "old_backup_file",
                rel_path,
                "偵測到 _old 殘留備份檔，已自動跳過同步，請至雲端硬碟手動清理或移入 _archive",
            )
        for rel_path in report.skipped_non_md:
            report.add(
                "WARNING",
                "non_md_file",
                rel_path,
                "偵測到非 .md 檔案，已自動跳過同步",
            )

    # Duplicate title tracking
    card_title_files: dict[str, list[str]] = defaultdict(list)
    phil_title_files: dict[str, list[str]] = defaultdict(list)
    for c in cards:
        if c.name_zh:
            card_title_files[c.name_zh].append(f"cards/{c.filename}")
    for p in philosophers:
        if p.name_zh:
            phil_title_files[p.name_zh].append(f"philosophers/{p.filename}")

    for title, files in card_title_files.items():
        if len(files) > 1:
            report.add(
                "ERROR",
                "duplicate_title",
                ", ".join(files),
                f"概念卡標題「{title}」重複出現於 {len(files)} 個檔案",
            )
    for title, files in phil_title_files.items():
        if len(files) > 1:
            report.add(
                "ERROR",
                "duplicate_title",
                ", ".join(files),
                f"哲學家主頁標題「{title}」重複出現於 {len(files)} 個檔案",
            )

    all_card_names = [c.name_zh for c in cards if c.name_zh]
    all_phil_names = [p.name_zh for p in philosophers if p.name_zh]

    # Tradition order duplicate tracking: frozenset(traditions) -> set of raw ordered tuples
    tradition_order_variants: dict[frozenset[str], dict[tuple[str, ...], list[str]]] = defaultdict(
        lambda: defaultdict(list)
    )
    unmatched_phil_cards: dict[str, list[str]] = defaultdict(list)

    # 1. Lint Cards
    long_defs: list[tuple[int, str]] = []
    for c in cards:
        rel_file = f"cards/{c.filename}"
        for err in c.parse_errors:
            report.add("ERROR", "parse_error", rel_file, err)

        # Required fields
        for field_name, val in [
            ("哲學家", c.philosopher),
            ("主題", c.raw_topics),
            ("建卡日", c.date),
            ("狀態", c.status),
            ("一句話定義", c.definition),
        ]:
            if not val:
                report.add("ERROR", "missing_required_field", rel_file, f"缺少必要欄位或內容：{field_name}")

        # Date & status format warnings
        if c.date and not DATE_RE.match(c.date):
            report.add("WARNING", "invalid_date", rel_file, f"建卡日格式非 YYYY-MM-DD：「{c.date}」")
        if c.status and c.status not in valid_statuses:
            report.add("WARNING", "invalid_status", rel_file, f"狀態不在允許值內：「{c.status}」")

        # Definition length
        if len(c.definition) > def_max:
            long_defs.append((len(c.definition), rel_file))

        # Topic separator & controlled vocabulary
        if c.raw_topics and re.search(r"[/,，／]", c.raw_topics):
            report.add(
                "WARNING",
                "topic_separator_drift",
                rel_file,
                f"主題欄混用非標準分隔符（應一律使用全形頓號「、」）：「{c.raw_topics}」",
            )
        if valid_topics:
            for t in c.topics:
                if t not in valid_topics:
                    report.add(
                        "WARNING",
                        "invalid_topic",
                        rel_file,
                        f"主題「{t}」不在 11 個標準主題詞彙內",
                    )

        # Track multi-tradition ordering
        if len(c.traditions) >= 2:
            tradition_order_variants[frozenset(c.traditions)][tuple(c.traditions)].append(rel_file)

        # Missing or extra sections
        for sec in EXPECTED_CARD_SECTIONS:
            if sec not in c.sections:
                report.add("WARNING", "missing_section", rel_file, f"缺少標準章節：## {sec}")
        for sec in c.section_order:
            if sec not in EXPECTED_CARD_SECTIONS:
                report.add("WARNING", "extra_section", rel_file, f"包含非標準章節：## {sec}")

        # Unmatched philosopher check
        if c.philosopher:
            matched_phils = matcher.matched_zh_names(c.philosopher)
            if not matched_phils:
                label = _extract_unmatched_label(c.philosopher)
                if _is_person_label(label):
                    unmatched_phil_cards[label].append(c.name_zh or c.filename)

        # Relations syntax & fuzzy broken-link check
        for rl in c.raw_relations:
            if not rl.has_bracket:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"概念關係缺少 `[型別]` 語法：{rl.raw[:70]}",
                    line=rl.line_no,
                )
                continue
            if rl.rel_type not in valid_rel_types:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"概念關係使用了非標準型別 `[{rl.rel_type}]`（僅允許張力／呼應／批判／繼承／對話）",
                    line=rl.line_no,
                )
            if not rl.has_colon:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"概念關係缺少全形冒號「：」：{rl.raw[:70]}",
                    line=rl.line_no,
                )
                continue
            target = resolver.resolve(rl.concept, exclude=c)
            if rl.slash_count == 0:
                # The target card already states its philosopher.
                if target is None:
                    report.add(
                        "WARNING",
                        "card_relation_missing_philosopher",
                        rel_file,
                        f"概念關係缺少「／哲學家」且對不到卡片（目前僅寫「{rl.left}」）",
                        line=rl.line_no,
                    )
            elif not rl.concept or not rl.philosopher:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"概念關係的斜線「／」前後缺少概念或哲學家：「{rl.left}」",
                    line=rl.line_no,
                )
            elif any(
                seg.strip() in matcher.name_to_zh for seg in rl.concept.split("／")[1:]
            ):
                # Concept names may contain "／"; a philosopher there means two were joined by it.
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"多位哲學家不可用「／」並列，請改用「與」：「{rl.left}」",
                    line=rl.line_no,
                )

            # Fuzzy broken link check (only when the page itself cannot link it)
            concept = rl.concept
            if concept and target is None:
                suggestion = _find_best_fuzzy(concept, [n for n in all_card_names if n != c.name_zh])
                if suggestion:
                    report.add(
                        "WARNING",
                        "suspected_broken_link",
                        rel_file,
                        f"關係指向「{concept}」查無此卡，疑似指向既有的「{suggestion}」",
                        line=rl.line_no,
                    )

        # 待查 scan
        for line_no, line in enumerate(c.raw_text.splitlines(), start=1):
            if "待查" in line:
                report.tbd_entries.append(
                    TbdEntry(
                        file=rel_file,
                        title=c.name_zh or c.filename,
                        line=line_no,
                        snippet=line.strip()[:120],
                    )
                )

    # Longest first, so the ones worth trimming head the list
    for length, rel_file in sorted(long_defs, key=lambda x: (-x[0], x[1])):
        mark = "【優先精簡】" if length > def_priority else ""
        report.add(
            "WARNING",
            "definition_too_long",
            rel_file,
            f"{mark}一句話定義共 {length} 字（上限 {def_max} 字）",
        )

    # 2. Lint Philosophers
    for p in philosophers:
        rel_file = f"philosophers/{p.filename}"
        for err in p.parse_errors:
            report.add("ERROR", "parse_error", rel_file, err)

        for field_name, val in [
            ("生卒年", p.dates),
            ("建檔日", p.date),
            ("狀態", p.status),
            ("簡介", p.intro),
        ]:
            if not val:
                report.add("ERROR", "missing_required_field", rel_file, f"缺少必要欄位或內容：{field_name}")

        if p.date and not DATE_RE.match(p.date):
            report.add("WARNING", "invalid_date", rel_file, f"建檔日格式非 YYYY-MM-DD：「{p.date}」")
        if p.status and p.status not in valid_statuses:
            report.add("WARNING", "invalid_status", rel_file, f"狀態不在允許值內：「{p.status}」")

        if len(p.traditions) >= 2:
            tradition_order_variants[frozenset(p.traditions)][tuple(p.traditions)].append(rel_file)

        for sec in EXPECTED_PHIL_SECTIONS:
            if sec not in p.sections:
                report.add("WARNING", "missing_section", rel_file, f"缺少標準章節：## {sec}")
        for sec in p.section_order:
            if sec not in EXPECTED_PHIL_SECTIONS:
                report.add("WARNING", "extra_section", rel_file, f"包含非標準章節：## {sec}")

        for rl in p.raw_relations:
            if not rl.has_bracket:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"哲學家關聯缺少 `[型別]` 語法：{rl.raw[:70]}",
                    line=rl.line_no,
                )
                continue
            if rl.rel_type not in valid_rel_types:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"哲學家關聯使用了非標準型別 `[{rl.rel_type}]`（僅允許張力／呼應／批判／繼承／對話）",
                    line=rl.line_no,
                )
            if not rl.has_colon:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"哲學家關聯缺少全形冒號「：」：{rl.raw[:70]}",
                    line=rl.line_no,
                )
                continue
            if rl.slash_count > 0:
                report.add(
                    "ERROR",
                    "relation_syntax_error",
                    rel_file,
                    f"哲學家關聯左半部不可包含全形斜線「／」：「{rl.left}」",
                    line=rl.line_no,
                )

            if rl.target_name and not matcher.matched_zh_names(rl.target_name):
                suggestion = _find_best_fuzzy(
                    rl.target_name, [n for n in all_phil_names if n != p.name_zh]
                )
                if suggestion:
                    report.add(
                        "WARNING",
                        "suspected_broken_link",
                        rel_file,
                        f"關聯指向「{rl.target_name}」查無主頁，疑似拼寫接近「{suggestion}」",
                        line=rl.line_no,
                    )

        for line_no, line in enumerate(p.raw_text.splitlines(), start=1):
            if "待查" in line:
                report.tbd_entries.append(
                    TbdEntry(
                        file=rel_file,
                        title=p.name_zh or p.filename,
                        line=line_no,
                        snippet=line.strip()[:120],
                    )
                )

    # 3. Tradition order duplicates across corpus
    for _, order_map in tradition_order_variants.items():
        if len(order_map) > 1:
            variants_str = " vs ".join(
                f"「{'、'.join(k)}」（{len(v)} 檔）" for k, v in sorted(order_map.items())
            )
            sample_files = sorted({f for files in order_map.values() for f in files})[:5]
            report.add(
                "WARNING",
                "tradition_order_duplicate",
                ", ".join(sample_files),
                f"傳統標籤組合相同但順序不一致：{variants_str}",
            )

    # 4. Aggregate unmatched philosophers & TBD warnings
    report.unmatched_philosophers = sorted(
        [
            UnmatchedPhilosopherStat(label=lbl, count=len(cs), cards=sorted(cs))
            for lbl, cs in unmatched_phil_cards.items()
        ],
        key=lambda x: (-x.count, x.label),
    )
    for tbd in report.tbd_entries:
        report.add(
            "WARNING",
            "tbd_marker",
            tbd.file,
            f"含「待查」標記：{tbd.snippet}",
            line=tbd.line,
        )

    return report


def render_lint_report_md(report: LintReport, generated_at: str) -> str:
    err_by_code = Counter(i.code for i in report.errors)
    warn_by_code = Counter(i.code for i in report.warnings)

    lines: list[str] = [
        "# 哲學概念庫｜格式健檢報表",
        "",
        f"- 產生時間：{generated_at}",
        f"- 掃描範圍：{report.card_count} 張概念卡、{report.phil_count} 位哲學家主頁",
        f"- 總計：**{len(report.errors)} 筆 Error**、**{len(report.warnings)} 筆 Warning**",
        "",
        "## 一、摘要統計",
        "",
        "| 等級 | 項目代碼 | 筆數 |",
        "|---|---|---|",
    ]
    for code, cnt in err_by_code.most_common():
        lines.append(f"| ERROR | `{code}` | {cnt} |")
    for code, cnt in warn_by_code.most_common():
        lines.append(f"| WARNING | `{code}` | {cnt} |")
    if not err_by_code and not warn_by_code:
        lines.append("| OK | 無異常 | 0 |")

    lines.extend(["", "## 二、Errors（預設會中止編譯）", ""])
    if not report.errors:
        lines.append("（無 Error）")
    else:
        for i in report.errors:
            loc = f"{i.file}:{i.line}" if i.line else i.file
            lines.append(f"- **[{i.code}]** `{loc}` — {i.message}")

    lines.extend(["", "## 三、可考慮建主頁的哲學家（不算格式問題）", ""])
    if not report.unmatched_philosophers:
        lines.append("（全部卡片皆已對應到哲學家主頁）")
    else:
        lines.append("| 哲學家欄字串 | 出現卡片數 | 代表概念卡 |")
        lines.append("|---|---|---|")
        for st in report.unmatched_philosophers:
            sample = "、".join(st.cards[:5]) + ("…" if len(st.cards) > 5 else "")
            lines.append(f"| {st.label} | {st.count} | {sample} |")

    lines.extend(["", "## 四、含「待查」標記清單", ""])
    if not report.tbd_entries:
        lines.append("（無「待查」標記）")
    else:
        for t in report.tbd_entries:
            lines.append(f"- `{t.file}:{t.line}`（{t.title}）：{t.snippet}")

    lines.extend(["", "## 五、其他 Warnings（依類別分組）", ""])
    grouped_warns: dict[str, list[LintIssue]] = defaultdict(list)
    for w in report.warnings:
        if w.code == "tbd_marker":
            continue
        grouped_warns[w.code].append(w)

    if not grouped_warns:
        lines.append("（無其他 Warning）")
    else:
        for code, items in sorted(grouped_warns.items()):
            lines.append(f"### `{code}`（{len(items)} 筆）")
            lines.append("")
            for it in items:
                loc = f"{it.file}:{it.line}" if it.line else it.file
                lines.append(f"- `{loc}` — {it.message}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"
