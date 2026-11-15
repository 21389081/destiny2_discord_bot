# Destiny 2 武器資料驗證

目前只進行官方資料驗證，尚未整合 Discord。使用 Postman CLI 1.90.0 與 Python 3.14（標準函式庫，無 pip 依賴）。

## 重跑測試

1. 在專案根目錄建立 .env，內容為 BUNGIE_API_KEY=你的金鑰；可參考 .env.example。
2. 執行：

~~~powershell
python -X utf8 scripts/run_postman.py
~~~

這會執行七個真實 Bungie HTTP 請求，從最新 Manifest 取得繁中 JSON 定義路徑。結果：

- reports/weapon-validation.json：武器、各插槽的 Perk 名稱與描述、官方來源（有提供才列）。
- reports/postman-run.log：請求與斷言結果，執行入口會遮蔽金鑰。
- 出錯時回傳非零退出碼；失敗不會覆寫上次成功的 JSON，請先看退出碼與 validatedAt。

金鑰只用於 Manifest API，靜態定義檔請求不附帶金鑰。腳本以暫存 Environment 傳入，結束時刪除暫存檔；不要自行開啟 CLI 的 --output 原始請求報告，該報告會含 request headers。

## 在 Postman App 使用

已建立於個人的 My Workspace：

https://go.postman.co/collection/42807991-de6022b6-3d51-4fa9-bb99-331093d919a5

也可匯入 postman/destiny-validation.postman_collection.json，以及 postman/local.postman_environment.example.json。
在自己的 Environment 本機值設定 BUNGIE_API_KEY，選取該 Environment，執行整份 Collection。
不要只單獨執行中間的請求，它們依賴前一步產生的變數。完整結果存於 validation_report Collection 變數。
weapon_hashes 是樣本 Hash 陣列，可以替換；這是繁中資料驗證工具，尚未提供依武器名稱搜尋的 API。

## SQLite 交叉核對

這次已從官方 mobileWorldContentPaths.zh-cht 下載 SQLite，存放在 data/inspection/world.sqlite；同版本 metadata 存於 manifest.json。
若這兩個本機檔案仍存在，可執行：

~~~powershell
python -X utf8 scripts/check_sqlite.py
~~~

結果為 reports/sqlite-cross-check.json。若官方版本更新，腳本會拒絕比較不同版本；需先重新下載對應版本的 SQLite。
原始資料庫以唯讀方式開啟，沒有建立自訂表或修改官方資料。data/ 和 reports/ 均已加入 .gitignore。

詳細實測結果與資料限制見 docs/manifest-validation.md。

