"""Main CLI orchestrator: Sync (read-only Dir A -> Dir B) -> Lint -> Build -> Safe Git Preview."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

# Allow running both via `python scripts/sync_and_build.py` and `python -m scripts.sync_and_build`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.builder import build_site
from scripts.catalog import CATALOG_FILES, verify_catalog
from scripts.linter import render_lint_report_md, run_lint
from scripts.parser import parse_card_file, parse_philosopher_file
from scripts.skill_export import export_skill
from scripts.syncer import SyncResult, sync_from_source


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"找不到設定檔：{config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def _run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=repo_root,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )


def _print_sync_summary(res: SyncResult) -> None:
    print("\n=== [1/4] 單向同步（雲端目錄 A → 本地目錄 B，嚴格唯讀來源）===")
    for sub in (res.cards, res.philosophers):
        print(
            f"  - {sub.subdir}/：新增 {len(sub.added)}、更新 {len(sub.updated)}、"
            f"移除 {len(sub.removed)}、無變動 {sub.unchanged}"
        )
    if res.all_skipped_old:
        print(f"  ⚠️  偵測到 {len(res.all_skipped_old)} 份 _old 殘檔（已跳過，請手動清理）：")
        for p in res.all_skipped_old:
            print(f"      - {p}")
    if res.all_skipped_non_md:
        print(f"  ⚠️  偵測到 {len(res.all_skipped_non_md)} 份非 .md 檔（已跳過）：")
        for p in res.all_skipped_non_md:
            print(f"      - {p}")


def _print_lint_summary(report, report_path: Path) -> None:
    print("\n=== [2/4] 格式健檢（Linter）===")
    print(
        f"  掃描：{report.card_count} 張概念卡、{report.phil_count} 位哲學家主頁"
    )
    print(
        f"  結果：{len(report.errors)} 筆 Error、{len(report.warnings)} 筆 Warning"
    )
    if report.errors:
        ec = Counter(i.code for i in report.errors)
        print("  Error 分類：" + "、".join(f"{k}={v}" for k, v in ec.most_common()))
    if report.warnings:
        wc = Counter(i.code for i in report.warnings)
        print("  Warning 分類：" + "、".join(f"{k}={v}" for k, v in wc.most_common()))
    if report.unmatched_philosophers:
        top5 = ", ".join(
            f"{u.label}({u.count})" for u in report.unmatched_philosophers[:5]
        )
        print(f"  未建主頁高頻哲學家（前 5）：{top5}")
    print(f"  完整報表已輸出：{report_path}")


def _git_preview_and_optional_push(
    repo_root: Path,
    auto_push: bool,
    no_prompt: bool,
) -> int:
    print("\n=== [4/4] Safe Git Preview ===")
    st = _run_git(repo_root, "status", "--short", "-uall")
    if st.returncode != 0:
        print(f"  ⚠️  無法取得 git status：{st.stderr.strip()}")
        return 1

    status_lines = [ln for ln in st.stdout.splitlines() if ln.strip()]
    if not status_lines:
        print("  工作區沒有任何變更，無需 commit 或 push。")
        return 0

    # Categorize card & philosopher changes
    summary: dict[str, list[str]] = {
        "cards_added": [],
        "cards_modified": [],
        "cards_deleted": [],
        "phils_added": [],
        "phils_modified": [],
        "phils_deleted": [],
        "other": [],
    }
    for ln in status_lines:
        code = ln[:2]
        path_str = ln[3:].strip().strip('"')
        if path_str.startswith("cards/"):
            if "?" in code or "A" in code:
                summary["cards_added"].append(path_str)
            elif "D" in code:
                summary["cards_deleted"].append(path_str)
            else:
                summary["cards_modified"].append(path_str)
        elif path_str.startswith("philosophers/"):
            if "?" in code or "A" in code:
                summary["phils_added"].append(path_str)
            elif "D" in code:
                summary["phils_deleted"].append(path_str)
            else:
                summary["phils_modified"].append(path_str)
        else:
            summary["other"].append(f"{code.strip()} {path_str}")

    print(
        f"  概念卡變更：新增 {len(summary['cards_added'])}、修改 {len(summary['cards_modified'])}、移除 {len(summary['cards_deleted'])}"
    )
    print(
        f"  哲學家變更：新增 {len(summary['phils_added'])}、修改 {len(summary['phils_modified'])}、移除 {len(summary['phils_deleted'])}"
    )
    if summary["other"]:
        print("  其他檔案變更：" + "、".join(summary["other"]))

    diff_stat = _run_git(repo_root, "diff", "--stat")
    if diff_stat.stdout.strip():
        print("\n--- git diff --stat ---")
        print(diff_stat.stdout.rstrip())

    if no_prompt and not auto_push:
        print("\n（已停在預覽階段，未執行 commit／push。）")
        return 0

    should_push = auto_push
    if not auto_push:
        try:
            ans = input("\n是否立即 commit 並推送至 GitHub Pages？[y/N] ").strip().lower()
        except EOFError:
            ans = "n"
        should_push = ans in {"y", "yes"}

    if not should_push:
        print("已取消推送（本機編譯結果已保留，可隨時檢查後手動 commit／push）。")
        return 0

    # Stage tracked & synced outputs (lint_report.md is excluded by .gitignore)
    try:
        verify_catalog(repo_root)
    except (OSError, ValueError) as exc:
        print(f"卡目驗證失敗，已停止發布。{exc}")
        return 1
    add_res = _run_git(
        repo_root, "add", "cards", "philosophers", "index.html",
        "哲學概念索引.csv", "哲學家索引.csv", "data/id_map.json", *CATALOG_FILES,
    )
    if add_res.returncode != 0:
        print(f"git add 失敗：{add_res.stderr.strip()}")
        return 1

    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    msg = (
        f"同步並更新哲學概念庫（{ts}）\n\n"
        f"- 概念卡：+{len(summary['cards_added'])} / ~{len(summary['cards_modified'])} / -{len(summary['cards_deleted'])}\n"
        f"- 哲學家：+{len(summary['phils_added'])} / ~{len(summary['phils_modified'])} / -{len(summary['phils_deleted'])}"
    )
    c_res = _run_git(repo_root, "commit", "-m", msg)
    if c_res.returncode != 0:
        print(f"git commit 失敗：{c_res.stderr.strip() or c_res.stdout.strip()}")
        return 1
    print(c_res.stdout.strip())

    p_res = _run_git(repo_root, "push")
    if p_res.returncode != 0:
        print(f"git push 失敗：{p_res.stderr.strip()}")
        return 1
    print("已成功推送至 GitHub（GitHub Pages 約 1–2 分鐘內自動更新）。")
    return 0


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="哲學概念庫：唯讀同步 → 格式健檢 → 靜態編譯 → Safe Git Preview"
    )
    parser.add_argument("--config", default="config.json", help="設定檔路徑（預設 config.json）")
    parser.add_argument("--strict", action="store_true", help="嚴格模式：任何 Warning 也會中止編譯")
    parser.add_argument(
        "--force-build",
        action="store_true",
        help="容錯強制編譯：即使存在 Error 也嘗試產出網頁與 CSV",
    )
    parser.add_argument("--no-sync", action="store_true", help="跳過雲端同步，直接對本地檔案健檢與編譯")
    parser.add_argument("--lint-only", action="store_true", help="只執行同步與健檢，不編譯與不預覽 Git")
    parser.add_argument("--push", action="store_true", help="確認無誤後自動 commit 並 push 至 GitHub")
    parser.add_argument("--no-prompt", action="store_true", help="不等待互動輸入，僅顯示預覽後結束")
    args = parser.parse_args(argv)

    config_path = (REPO_ROOT / args.config).resolve() if not Path(args.config).is_absolute() else Path(args.config)
    config = _load_config(config_path)

    # 1. Sync
    sync_result: SyncResult | None = None
    if not args.no_sync:
        sync_result = sync_from_source(
            source_dir=Path(config["source_dir"]),
            dest_dir=REPO_ROOT,
            cards_subdir=config.get("cards_subdir", "cards"),
            philosophers_subdir=config.get("philosophers_subdir", "philosophers"),
            exclude_globs=config.get("exclude_globs"),
        )
        _print_sync_summary(sync_result)
    else:
        print("\n=== [1/4] 單向同步（已略過 --no-sync）===")

    # 2. Parse & Lint
    cards_dir = REPO_ROOT / config.get("cards_subdir", "cards")
    phils_dir = REPO_ROOT / config.get("philosophers_subdir", "philosophers")
    card_files = sorted(cards_dir.glob("*.md")) if cards_dir.is_dir() else []
    phil_files = sorted(phils_dir.glob("*.md")) if phils_dir.is_dir() else []

    cards = [parse_card_file(p) for p in card_files]
    philosophers = [parse_philosopher_file(p) for p in phil_files]

    lint_report = run_lint(cards, philosophers, config, sync_result=sync_result)
    report_path = REPO_ROOT / config.get("lint_report_path", "lint_report.md")
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_path.write_text(render_lint_report_md(lint_report, generated_at), encoding="utf-8")
    _print_lint_summary(lint_report, report_path)

    if args.lint_only:
        if lint_report.errors or (args.strict and lint_report.warnings):
            return 2
        return 0

    preview_only = bool(lint_report.errors or (args.strict and lint_report.warnings))
    if preview_only and not args.force_build:
        reason = "Error" if lint_report.errors else "Warning（--strict 模式）"
        print(
            f"\n❌ 偵測到格式 {reason}，依預設規則中止編譯。請先檢視 {report_path.name}。"
        )
        print("   若需先以容錯模式產出網頁，可加上 --force-build 參數執行。")
        return 2

    # 3. Build
    print("\n=== [3/4] 靜態編譯（網頁、CSV、共用卡目）===")
    try:
        build_res = build_site(
            REPO_ROOT, cards, philosophers, config, include_catalog=not preview_only
        )
    except (OSError, ValueError) as exc:
        print(f"編譯失敗，已停止發布。{exc}")
        return 1
    print(
        f"  已產出：{build_res.html_path.name}（{build_res.cards_count} 張卡、{build_res.phils_count} 位哲學家）"
    )
    print(f"  已產出：{build_res.cards_csv_path.name}、{build_res.phils_csv_path.name}（UTF-8 with BOM）")
    if build_res.new_card_ids:
        print(
            "  新分配概念卡編號："
            + "、".join(f"{cid}({name})" for cid, name in build_res.new_card_ids)
        )
    if build_res.new_phil_ids:
        print(
            "  新分配哲學家編號："
            + "、".join(f"{pid}({name})" for pid, name in build_res.new_phil_ids)
        )

    if build_res.catalog is None:
        print("容錯預覽有未通過項目，未更新共用卡目與更新包，已停止發布。")
        return 2
    try:
        folder = export_skill(REPO_ROOT)
    except (OSError, ValueError) as exc:
        print(f"卡目或更新包驗證失敗，已停止發布。{exc}")
        return 1
    print(f"  公開卡目 {build_res.catalog['version']}（{build_res.catalog['count']} 張）"
          f"  {'、'.join(CATALOG_FILES)}")
    print(f"  各平台更新檔在 {folder}，請比對版本後手動更新。")

    # 4. Safe Git Preview
    return _git_preview_and_optional_push(
        REPO_ROOT, auto_push=args.push, no_prompt=args.no_prompt
    )


if __name__ == "__main__":
    raise SystemExit(main())
