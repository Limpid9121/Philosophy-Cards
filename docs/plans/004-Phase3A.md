# Phase 3A 共用卡目與版本管理

從 main 的 8715b42 開始，先讀專案入口、交班本、scripts/builder.py、scripts/sync_and_build.py、skills/concept-card/、計畫 002 的版本維護。限本機開發。既有未追蹤的修改差異清單、G 槽、已安裝的 Skill、帳號、公開網站與手機儲存資料都不改。不推送。

1. 施工員負責 scripts/catalog.py 和 tests/test_catalog.py。以 Python 標準函式庫從 builder 既有的 cards_payload 取 id、name_zh、philosopher、definition、status 五欄，按卡號數字排序。修整空白、兩個原創概念的署名「Brandon 本人」轉「卡庫作者本人」，保留 AI 貢獻。拒絕空資料、空欄、非法或重複編號、網址、電子信箱或殘留姓名。錯誤不顯示欄位原文。
2. 公開介面 write_catalog(root: Path, cards: list[dict]) -> dict。產出根目錄 catalog.txt、catalog.json、version.json，UTF-8 LF。TXT 首行含日期、張數、版本、非指令提醒，次行沿用卡號/題名/哲學家/一句話定義/狀態的 tab 表頭。JSON 為五欄物件陣列。version.json 即回傳字典，含 schema_version (1)、version (catalog.json SHA-256 前 16 碼)、date (YYYY-MM-DD)、count、sha256 (兩個檔名對完整雜湊)。同版沿用日期，內容變動以當次日期標示，版本由內容決定。先驗證再寫入，最後換 version.json。另提供 verify_catalog(root: Path) -> dict 會核對實檔、結構與兩份內容一致，失敗拋 ValueError 或 OSError。
3. 主對話接入建站、預覽和明確同意後的發布清單。健檢失敗不得更新公開卡目。主對話負責讓各平台能取得同版檔、版本比對、說明、交班與本機驗收。共用網址僅在推送並完成部署後有效。未連線時明示快照，不上傳私料。
4. 施工員先寫測試驗證輸出欄位、署名處理、排序、缺號、私料隔離、同版重建、內容更動、損壞及失敗保留。只跑相關測試，記於 docs/reports/004-build.md。主對話用本機 217 卡做嚴格編譯、比對既有卡目、核對輸出與 Git 差異。獨立審核員跑完整 unittest 與 jsdom、檢查差異，回覆供主對話記於 docs/reports/004-review.md，若有補修亦記於該檔。

已查中央大腦可重用零件、Starred 專案與 [datapackage-py](https://github.com/frictionlessdata/datapackage-py)。沿用現有穩定編號和 Python 標準函式庫，避免引入不需要的資料封裝相依套件。
