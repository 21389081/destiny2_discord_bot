# Destiny 2 武器資料驗證

提供 Discord 的 `/催化` 圖片查詢與 `/鍛造` 圖片查詢，也保留官方資料驗證工具。使用 Python 3.14；bot 依賴請見 requirements.txt。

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


## 玩家鍛造與催化劑資料測試

已新增獨立 Collection：postman/player-query.postman_collection.json。執行入口會從 .env 載入金鑰、建立暫存 Environment，並只查詢指定帳號目前允許讀取的資料，不傳送 OAuth token。

~~~powershell
python -B -X utf8 scripts/query_player.py '玩家名稱#1234' --platform 3
python -B -X utf8 scripts/summarize_player.py
~~~

platform 3 代表 Steam。流程先確認 Manifest 與本機 SQLite 同版本，再搜尋正確平台／Cross Save 存檔，最後讀取 Profiles、Characters、Records、Craftables。

結果保存在已被 Git 忽略的 reports/player-query/：

- public-profile.json：相關官方回應資料（只保留樣式／催化劑紀錄與塑形資料）。
- unlock-summary.json：帶判定依據的整理結果。
- 查詢結果.md：可閱讀的武器樣式解鎖清單與催化劑目標紀錄。
- postman-run.log：執行紀錄。

樣式解鎖以本次繁中定義的「尚未解鎖樣式。」條件及官方 failedRequirementIndexes 判斷，保留各角色的證據。看不到或無法判定的資料不當作未解鎖。
催化劑目前保留官方紀錄／目標；尚未把所有紀錄轉為「已取得／未取得」。不能以紀錄未完成或隱藏旗標直接推斷取得狀態。

每次執行會覆寫此資料夾的成功結果；請先確認程式退出碼及報告 queriedAt。不要將玩家查詢報告或金鑰上傳到共用 Collection。

## Discord 機器人

使用 Python 與 discord.py，全域提供 `/ping`、`/催化` 與 `/鍛造`，可在所有已加入的伺服器使用。指令仍限伺服器頻道，不開放私人訊息或使用者安裝。

1. 安裝依賴：`python -m pip install -r requirements.txt`。
2. 在根目錄現有 `.env` 加入 `DISCORD_BOT_TOKEN=你的機器人Token` ；`DISCORD_GUILD_ID` 為選填，僅供移除舊測試伺服器的同名專用指令，保留既有 Bungie 設定。支援單純 KEY=value 與整行註解；環境變數優先。
3. 執行：`python -X utf8 scripts/discord_bot.py`。
4. 看見登入與同步成功紀錄後，在已加入 bot 的伺服器輸入 `/ping`，應收到只有自己看得到的 Pong 回覆。
5. 按 Ctrl+C 停止；本機程式停止時 bot 也會離線。

伺服器 ID 可在 Discord 開啟「使用者設定 → 進階 → 開發者模式」後，右鍵伺服器複製 ID。
安裝需要 bot 與 applications.commands scopes；這個版本不需要 Message Content、Server Members 或 Presence 等特權 intents。
啟動時同步三個全域指令，之後加入的新伺服器也可使用。若設定舊的 DISCORD_GUILD_ID，會在全域同步成功後，只移除該伺服器中同名的斜線指令，保留其他名稱與其他類型的指令。遷移完成後可移除 DISCORD_GUILD_ID。全域指令清單受 Discord 客戶端快取影響，必要時重新啟動 Discord 或稍候。各伺服器仍可限制指令與頻道權限。
Token 只存本機環境或已被 Git 忽略的 .env，請勿貼到聊天、日誌或提交版本控制。


## 催化劑進度圖片

`/催化` 現在以三張分類 PNG 資訊卡回覆（動能、能量、威能），取代原本的文字分頁。輸入完整 Bungie 名稱（例如 `守護者#1234`），bot 會先公開延後回覆，查詢最新公開紀錄，再填入 HTML 模板、以 Playwright Chromium 製圖，最後在同一則公開回覆上傳三張圖片附件，讓頻道內的人都能查看；不需要另架網站。

安裝製圖依賴及瀏覽器：

~~~powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
~~~

更新後重新啟動 `python -X utf8 scripts/discord_bot.py`。Windows 使用系統的 Microsoft JhengHei 中文字型；Linux 部署需另安裝繁中文字型，否則中文可能無法正確顯示。

每張圖片為 1440px 寬、每列四把武器，依「動能武器 → 能量武器 → 威能武器」分成三張，每張保留玩家標題、分類與完整卡片，不從武器中間裁切。空分類不產生圖片；未來新增的分類保留在最後一張。名稱旁列出官方完成條件，下方顯示原始數值與進度條；數值超過需求時仍保留原值，進度條最高 100%。「插入催化劑」的原始 progress 大於 1 顯示綠色方框，其餘已知數值顯示紅色方框。缺少紀錄／進度不補成 0，也不以零進度判斷催化劑未取得；缺少插入數值時顯示「未提供」，不填紅框。

清單取自同版本繁中 Manifest 的完整催化劑分類樹，不再只列玩家可見紀錄。公開 Profile Records 無法讀取時仍回覆錯誤，不把整份隱私受限資料當成零進度。保留 Cross Save 主要平台選擇、Manifest 版本檢查與每人 15 秒冷卻。

實作位置：

- `scripts/catalyst_query.py`：查詢與官方分類樹、武器及目標定義的整合。
- `scripts/catalyst_card.py`：HTML 填值、公開圖示快取與非同步 Chromium 截圖。
- `templates/catalyst-card.html`：已核准的四欄版面，可在此調整樣式。
- `assets/catalyst-weapons.json`：已核對的紀錄 Hash → 武器 Hash 對照快照，來源為 DIM 的 [exotic-to-catalyst-record.json](https://github.com/DestinyItemManager/DIM/blob/master/src/data/d2/exotic-to-catalyst-record.json)。名稱、圖示與完成條件仍從本機官方 Manifest 讀取。新紀錄沒有對照時，僅在名稱與圖示能唯一對應時回退；無法對應則保留紀錄並標示未提供，不任意猜武器。

每次查詢使用獨立的系統暫存目錄，成功、失敗或超過附件限制後均清理玩家 HTML／PNG；不在報告資料夾長期保存玩家查詢。只有官方靜態圖示快取在 `data/card-icons/`，不帶 API Key，下載失敗則以圖示占位保留查詢結果。最多同時執行兩個渲染，製圖逾時或缺少 Chromium 時顯示可讀錯誤。上傳前以互動的附件大小限制檢查圖片。

驗證：

~~~powershell
python -B -X utf8 -m unittest discover -s tests -v
~~~

## 鍛造樣式查詢

重啟後使用 `/鍛造`，在「用戶名稱」欄位輸入 `名稱#1234`。結果先獨立各掠奪任務，其餘依賽季／DLC 分類，同一分類合併異域與傳說武器，各分類標題下列出武器與稀有度與「已取得樣式／未取得樣式／無法確認」，以四張公開圖片回覆，每列四把武器。已取得代表解鎖鍛造樣式，並非武器本體持有狀態。

清單從同版本繁中 Manifest 的 crafting.outputItemHash 與輸出武器 inventory.recipeItemHash 雙向對照建立，排除 isAdept、redacted、blacklisted 與非武器項目；不以帳號回傳的可見配方作為全目錄。分類先以直接收藏品 sourceString 的掠奪任務名稱獨立分組；最後遺願重發行版缺少 collectibleHash，另以 LAST_WISH_WEAPONS 明確對照 8 個輸出武器 Hash（含來源有誤的舊版天堂暴行），不以同名比對猜測關係。保留原始 source，releaseEvidence 記錄分類依據。其餘分類優先使用 seasonHash → DestinySeasonDefinition；未提供時以 forging_query.py 中明確維護的 RELEASE_SEASONS／RELEASE_DLCS 對照 releases.* trait。賽季名稱從同版本 Manifest 取得；DLC 名稱與發行標籤對照由程式維護，屬分類規則而非官方直接提供的 DLC 欄位。按發行順序排列，同分類的異域、傳說武器混合列出並標示稀有度。未知或矛盾標籤不猜測分類，異域另列「其他異域武器」、其他項目列「其他傳說武器」。重發行武器依本次配方輸出版本的標籤分類，並非推論最初登場或樣式開放的賽季。保留 collectibleHash → sourceString 原文供追溯，掠奪任務分類使用該直接來源；分類不保證當前掉落或活動開放情況。

樣式以各角色 Craftables 的 failedRequirementIndexes 對照官方繁中「尚未解鎖樣式。」條件判斷，不把 DLC／職業等其他失敗條件當成未取得樣式。缺少資料、格式不符或各角色狀態矛盾均顯示無法確認。公開資料受限時仍保留完整配方清單並標示未知。查詢沿用 BUNGIE_API_KEY、Manifest 版本檢查、Cross Save 選擇、15 秒冷卻；回覆改為公開圖片附件。


### 異域任務彙總

`/鍛造` 先顯示各掠奪任務，其餘依 DLC／賽季分類，同分類保留異域與傳說武器。最後追加「異域任務」，重複列出完整目錄中的所有異域武器，包含原分類只有一把或同分類有其他武器的項目。若原分類總共只有一把武器且為異域，不再顯示該原分類，只在最後彙總列出；若分類仍有其他武器，則保留異域與傳說混合清單。此判斷依完整目錄，與分頁或帳號是否解鎖無關。

彙總屬於顯示規則，不代表 API 已確認每項武器的任務取得途徑。原始目錄不重複新增資料；解鎖總數只計算每把武器一次。


### 鍛造樣式圖片與數值進度

`/鍛造` 沿用催化劑的四欄圖片樣式與圖示快取，在同一則公開回覆上傳四張圖片，依分類標題與四欄卡片列數平衡各張高度；資料少於四把時不產生空圖。分類保持掠奪任務、DLC／賽季及異域任務彙總；過長時僅在武器卡片之間換圖，續圖保留分類標題。製圖使用獨立暫存目錄，附件回傳後清理。

每把武器列出樣式解鎖狀態；數值進度取自 components=900 的公開 Records 目標。靜態紀錄限定 completionInfo.toastStyle=8（CraftingRecipeUnlocked），且必須在配方目錄及樣式紀錄中皆只有一個同名項目才建立對應。這是保守的名稱關聯，並非官方提供的直接 Hash 關聯。缺少或有歧義時不猜進度；零值與未提供分開顯示，不以已解鎖自動補滿數值。多個紀錄範圍數值矛盾時顯示未提供。解鎖狀態仍獨立以原本 Craftables 條件判斷。

實作：`scripts/forging_card.py`、`templates/forging-card.html`；共用 `scripts/catalyst_card.py` 的有界 Chromium 製圖流程。數值及分類測試位於 `tests/test_forging_cards.py`。
