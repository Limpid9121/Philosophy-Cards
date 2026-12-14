# 交班本：哲學概念庫

<!-- `## 下一步`、`## 等 Brandon 做的事` 這兩個標題不要改名，待辦總表靠它們抓內容。 只放現在真正重要的資訊。歷史紀錄變長時，移到 HANDOFF-歷史.md，並在最後留一張「要查什麼看第幾節」的索引。 -->

最後更新：2026-12-15

## 現在的狀態

已完成遠端倉庫（`Limpid9121/Philosophy-Cards`）clone、既有 `index.html` 與雲端目錄 A 盤點、以及中央大腦環境建置與計畫書撰寫。即將開始執行 Phase 1（抽離模板與鎖定 ID 映射表）與 Phase 2（同步、健檢、編譯管線與自動測試）。

## 下一步

1. 執行 Phase 1：從既有 `index.html` 抽離 `templates/index.template.html`，並建立鎖定 200 張既有卡片與 44 位哲學家編號的 `data/id_map.json`。
2. 執行 Phase 2：建立 `config.json`、`scripts/` 模組化腳本（`syncer.py`、`parser.py`、`linter.py`、`builder.py`、`sync_and_build.py`）與 `run_sync.bat`，並補上 Python 單元測試與 `jsdom` 網頁驗證。
3. 實跑完整管線並驗證輸出（`index.html`、`哲學概念索引.csv`、`哲學家索引.csv`、`lint_report.md`）。

## 等 Brandon 做的事

- Phase 2 完成並驗收後，決定是否 `git push` 至 GitHub Pages，並討論 Phase 3（`localStorage` JSON 匯出／匯入與格式正規化工具）。

## 已做的決定

- 2026-12-15　目錄 A（`G:\我的雲端硬碟\哲學概念庫`）嚴格唯讀，目錄 B（`C:\Users\Brandon Chen\Documents\Brandon\AI Projects\哲學概念庫`）負責 Git 與編譯發布（理由：避免多雲端 AI 寫入與 Git 衝突）。
- 2026-12-15　`lint_report.md` 加入 `.gitignore` 只留本地，不推上 GitHub；`cards/` 與 `philosophers/` 同步後的乾淨備份一併推送（理由：Brandon 確認）。
- 2026-12-15　使用 `data/id_map.json` 鎖定既有 `card-01`..`card-200` 與 `phil-01`..`phil-44` 編號，新卡自 `card-201` 遞增、已刪編號不重用（理由：保護手機瀏覽器內既有 `localStorage` 閱讀紀錄與重述草稿不跑位）。
- 2026-12-15　管線以 Python 標準函式庫實作（零外部相依），網頁自動驗證復用大腦共用 `jsdom`（理由：查過可重用零件與 Starred 專案，既有圖譜工具皆不符本專案特定繁中 Schema 與既有深色單檔 UI 要求）。

## 刻意不做的事（不是遺漏）

- Phase 3 功能（`index.html` 新增 `localStorage` JSON 匯出／匯入按鈕、格式正規化輔助工具）：刻意留待 Phase 2 驗證完成後再討論實作。
- 不自動修改目錄 A 的任何 Markdown 檔案（即便 Linter 發現 Warning 或 Error，也僅產報表供人工或雲端 AI 修正）。

## 已知問題

- 既有舊版 `index.html` 在卡片「傳統」欄留空時（如〈本體論的三層區分〉）誤把下一行「建卡日」吃進傳統欄（影響：篩選與建卡日顯示錯誤；狀態：將在 Phase 2 新解析器中修正）。
- 舊版 `index.html` 收錄 200 張卡，與目錄 A 目前 208 張卡對照少 9 張新卡、多 1 張「拒絕被收編的否定」（影響：保留原 ID 不重用即可；狀態：已記錄）。

## 要避開的坑

- 既有網頁的 `localStorage` 鍵名綁定流水號（`philcard:card-01:...`），不可依檔名排序重新編號，否則手機上既有重述草稿會全數錯位。
- Windows 環境一律使用 `python` 而非 `python3`，且 `.bat` 檔需設 `chcp 65001` 確保中文路徑與 UTF-8 輸出正常。
