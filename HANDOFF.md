# 交班本：哲學概念庫

<!-- `## 下一步`、`## 等 Brandon 做的事` 這兩個標題不要改名，待辦總表靠它們抓內容。 只放現在真正重要的資訊。歷史紀錄變長時，移到 HANDOFF-歷史.md，並在最後留一張「要查什麼看第幾節」的索引。 -->

最後更新：2026-12-15

## 現在的狀態

Phase 1 與 Phase 2 已完成並通過全部自動化驗證（Python 單元測試 5/5 通過、`jsdom` 實際載入編譯後 `index.html` 零錯誤通過），本機已同步雲端 208 張概念卡與 44 位哲學家，產出 `index.html`、`哲學概念索引.csv`、`哲學家索引.csv` 與本地 `lint_report.md`（不推上 GitHub）。目前所有變更僅在本機 commit，尚未 `git push` 至 GitHub Pages。

## 下一步

1. 等 Brandon 檢視 `lint_report.md`（目前有 20 筆既有關係語法 Error 與 343 筆 Warning）並決定：先在雲端修正這 20 筆 Error 後再重跑一次，或是直接將目前容錯編譯版本推送上 GitHub Pages。
2. Phase 2 驗證上線後，與 Brandon 討論並展開 Phase 3（在 `index.html` 新增本機 `localStorage` JSON 匯出／匯入按鈕，以及可選的格式正規化輔助工具）。

## 等 Brandon 做的事

- 檢視本地 `lint_report.md` 中的 20 筆關係語法 Error（若需直接套用預設模式編譯，先回 Google 雲端硬碟補齊這 20 行即可；否則目前容錯編譯版 `--force-build` 已就緒）。
- 用瀏覽器打開本機 `index.html` 抽查深色畫面、卡片與哲學家跳轉手感，確認無誤後告知是否執行 `git push` 上線。

## 已做的決定

- 2026-12-15　目錄 A（`G:\我的雲端硬碟\哲學概念庫`）嚴格唯讀，目錄 B（`C:\Users\Brandon Chen\Documents\Brandon\AI Projects\哲學概念庫`）負責 Git 與編譯發布（理由：避免多雲端 AI 寫入與 Git 衝突）。
- 2026-12-15　`lint_report.md` 加入 `.gitignore` 只留本地，不推上 GitHub；`cards/` 與 `philosophers/` 同步後的乾淨備份一併推送（理由：Brandon 確認）。
- 2026-12-15　使用 `data/id_map.json` 鎖定既有 `card-01`..`card-200` 與 `phil-01`..`phil-44` 編號，9 張新卡已分配為 `card-201`..`card-209`，已刪卡「拒絕被收編的否定」原編號保留不重用（理由：保護手機瀏覽器內既有 `localStorage` 閱讀紀錄與重述草稿不跑位）。
- 2026-12-15　管線以 Python 標準函式庫實作（零外部相依），網頁自動驗證復用大腦共用 `jsdom`（理由：查過可重用零件與 Starred 專案，既有圖譜工具皆不符本專案特定繁中 Schema 與既有深色單檔 UI 要求）。

## 刻意不做的事（不是遺漏）

- Phase 3 功能（`index.html` 新增 `localStorage` JSON 匯出／匯入按鈕、格式正規化輔助工具）：刻意留待 Phase 2 驗證完成後再討論實作。
- 不自動修改目錄 A 的任何 Markdown 檔案（即便 Linter 發現 Warning 或 Error，也僅產報表供人工或雲端 AI 修正）。

## 已知問題

- 雲端既有語料目前有 20 筆關係語法 Error（含 3 筆缺全形冒號、9 筆非五類關係型別、4 筆概念卡雙斜線、4 筆哲學家關聯含斜線），因此預設模式會依規格中止編譯，須先修正或加 `--force-build` 容錯編譯（影響：已完整列出於 `lint_report.md`；狀態：待 Brandon 決定是否先修雲端）。
- 概念卡與哲學家主頁共有 137 筆定義超 40 字、116 筆概念關係缺 `／哲學家`、53 筆哲學家尚未建主頁、7 筆主題分隔符混用、7 筆「待查」標記、1 筆傳統順序重複（影響：列為 Warning 不擋編譯；狀態：供後續整理）。

## 要避開的坑

- 既有網頁的 `localStorage` 鍵名綁定流水號（`philcard:card-01:...`），不可依檔名排序重新編號，否則手機上既有重述草稿會全數錯位。
- 原本 `index.html` 的點擊事件委派先判斷 `[data-toggle]` 才判斷 `[data-jump-phil]`，導致點卡片標題列的哲學家連結只會收合卡片而不跳轉；已在 `templates/index.template.html` 修正並由 `tests/verify_html.cjs` 鎖住回歸測試。
- 舊版編譯器在 `- **傳統**：` 留空時會把下一行「建卡日」吃進傳統欄；已改為逐行解析並鎖進 `tests/test_pipeline.py` 回歸測試。
- `git status --short` 預設會折疊未追蹤資料夾並轉義中文檔名；已在 `scripts/sync_and_build.py` 改用 `git -c core.quotepath=false status --short -uall`。
