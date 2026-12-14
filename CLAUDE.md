# 哲學概念庫

<!-- 建立日期：2026-12-15。這份是專案自己的規則，優先於上一層 AI Projects\CLAUDE.md。保持在 80 行以內，細節放 docs\ 或交班本。 -->

**先讀 `HANDOFF.md`（現況、決定、待辦）**，再開始工作。每做完一件事、做了決定或發現問題，都要更新它。

## 這是什麼

個人「哲學概念庫」的雙層維護與自動編譯管線：唯讀同步 Google 雲端硬碟上的 Markdown 概念卡與哲學家主頁，做靜態格式健檢，確定性編譯成手機優先的單檔 `index.html` 與 UTF-8 BOM CSV 索引，並透過 Git 發布到 GitHub Pages（`Limpid9121/Philosophy-Cards`）。

## 形式與環境

- 形式：Python 命令列管線（零外部套件）＋ Windows 一鍵批次檔（`run_sync.bat`）＋ 單檔深色主題 `index.html`
- 執行環境：Brandon 的 Windows 筆電（Python 3.14、Git 2.55；一律用 `python`，不用 `python3`）
- 編譯與瀏覽器驗證：共用 Node 套件資料夾（`%USERPROFILE%\.node_modules\_shared\node_modules` 內的 `jsdom`）

## 跟 Brandon 合作

- 繁體中文、台灣用語，先講結論，不貼程式碼。要他決定時，給 2～3 個選項並標出建議。
- 每次同步與編譯後先呈現 `git status` 與 `git diff --stat` 摘要，由他確認後才推送到 GitHub。

## 中央大腦裡跟這個專案相關的頁面

碰到下表的情況，先讀那一頁；其他情況查 `../_中央大腦/索引.md`。

| 情況 | 讀 |
|---|---|
| 改單檔 HTML 畫面、深色主題或手機版驗收 | `../_中央大腦/踩坑/介面偏好.md`、`../_中央大腦/踩坑/瀏覽器與畫面驗證.md`、`../_中央大腦/工作流/驗收.md` |
| 處理中文 Markdown、UTF-8 BOM CSV 或字元跳脫 | `../_中央大腦/踩坑/編碼與檔案格式.md` |
| 設計 Linter 規則、門檻或自動比對邏輯 | `../_中央大腦/踩坑/計算與規則.md` |
| Windows 命令列、Python 路徑與執行環境 | `../_中央大腦/踩坑/環境.md`、`../_中央大腦/踩坑/安裝與搬遷.md` |

## 做事規則

「一句話定義」以 60 字內為目標，複雜概念可寫到 80 字。保留核心命題、必要限定與思想張力，例證、背景、論證和延伸討論放在「完整展開」。健檢以解析後的文字計數，含標點和空格。81–100 字列一般警告，101 字起標為優先精簡。

1. 動手前先查現成工具（`../_中央大腦/可重用零件.md` → `../Github 索引及探索/starred-projects.md` → GitHub），記下找過哪些與取捨原因。
2. 下載、安裝、改全域設定之前先問 Brandon。
3. **目錄 A（`G:\我的雲端硬碟\哲學概念庫`）絕對唯讀**：絕不修改、覆寫、刪除目錄 A 內任何檔案，也絕不在目錄 A 初始化 `.git`。
4. **保護手機 `localStorage`**：保留所有既有 `philcard:` 與 `philosopher:` 鍵名與格式；透過 `data/id_map.json` 鎖定既有 `card-XX`／`phil-XX` 流水號，新卡往後遞增、已刪編號不重用。
5. `lint_report.md` 留在本地供檢視，加入 `.gitignore` 不推送至公開倉庫。

## 驗收

- Python 自動單元測試（解析、空傳統欄修正、Linter Error/Warning 分級、ID 鎖定、CSV UTF-8 BOM）全部通過。
- 用共用 `jsdom` 實際載入產出的 `index.html`，驗證 JSON 解析、搜尋、篩選、概念與哲學家跳轉、反向連結、`localStorage` 讀寫零錯誤。
- 確認目錄 A 零改動；手機視覺與手感由 Brandon 實機確認。

## git

- 在合適的時刻自動在本機 commit（規則見 `../_中央大腦/工作流/溝通與git.md`），**push 一定要他明說**；訊息用繁體中文。
- 本 repo 使用者設定為 Brandon Chen、`48398758+Limpid9121@users.noreply.github.com`。
