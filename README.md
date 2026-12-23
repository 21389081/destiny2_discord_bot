# Destiny 2 Discord Bot

繁體中文的《Destiny 2》Discord 查詢機器人。可在伺服器內查詢玩家的催化劑與鍛造樣式進度、武器資料，以及當週活動與蘇爾商品。Bot 結合 Bungie 公開 API、同版本繁中 Manifest 與Kyber’s Corner 每週清單，將結果製成 PNG 附件回覆在原頻道。

## 指令

| 指令 | 輸入 | 回傳內容 |
| --- | --- | --- |
| `/催化` | 「用戶名稱」填完整 Bungie 名稱，例如 `守護者#1234` | 異域武器催化劑的公開目標進度，依動能、能量、威能分類，最多三張圖。 |
| `/鍛造` | 「用戶名稱」填完整 Bungie 名稱，例如 `守護者#1234` | 武器樣式進度與解鎖狀態，依掠奪任務、DLC／賽季及異域任務分類，最多四張圖。 |
| `/武器` | 「武器名稱」填繁中名稱、`名稱 Hash` 或單獨的 Hash，例如 `分散訊號 2558925366` | 武器分類、框架、基礎數值、同名版本清單與所選版本的特長池。 |
| `/週報` | 無參數 | 本週輪換、每週挑戰、限時活動、自動更新的地城與宗師先鋒隊警報，以及蘇爾公開商品。時間採台灣 UTC+8，內容較長時自動分頁。 |

四個指令都是全域斜線指令，僅限已安裝 Bot 的伺服器使用。每位使用者在每個指令各有 15 秒冷卻時間。查詢結果公開顯示在原頻道。

- 玩家進度取自 Bungie 公開資料。已啟用 Cross Save 的玩家會使用主要平台資料。缺少的進度會顯示為未知，與實際的零進度分開。樣式解鎖與催化目標進度各自呈現。
- `/武器` 提供名稱自動完成。同名武器優先選擇有官方取得來源的版本，再按 Hash 升冪排列。版本編號用於辨識清單中的各版本，特長池各自獨立。來源欄顯示官方資料中的來源文字，目前可掉落與否需另行確認。
- `/武器` 與 `/週報` 都不需要玩家名稱或玩家授權。蘇爾資料暫時無法取得時，週報仍可回傳活動與輪換清單。

## 成果實例

<details>
<summary>武器資料卡｜分散訊號</summary>

![分散訊號的框架、基礎數值與五欄特長池](docs/images/weapon-card.png)

</details>

<details>
<summary>守護者週報｜輪換、挑戰與地城</summary>

![守護者週報範例頁，包含本週輪換、每週挑戰及人工更新的本週地城](docs/images/weekly-card.png)

</details>

<details>
<summary>催化劑進度卡｜動能武器</summary>

![動能武器催化劑目標與進度條](docs/images/catalyst-card.png)

</details>

<details>
<summary>鍛造樣式卡｜掠奪任務</summary>

![按掠奪任務分類的武器鍛造樣式與解鎖進度](docs/images/forging-card.png)

</details>

## 自架教學

準備一台可連上 Discord 與 Bungie 的 Windows 或 Linux 電腦，以及 Python 3.14。Bot 透過 Discord Gateway 主動連線，自架時不需公開網站、設定 Interactions Endpoint URL 或開放路由器連入埠。

### 1. 建立 Discord Bot 並邀請到伺服器

1. 在 [Discord Developer Portal](https://discord.com/developers/applications) 建立 Application，在 **Bot** 頁取得 Token。
2. 在 **Installation** 啟用 **Guild Install**，使用 **Discord Provided Link**。在伺服器安裝設定加入 `bot` 和 `applications.commands` scopes。
3. 在要使用查詢的頻道，讓 Bot 可以查看頻道、傳送訊息與附加檔案，並讓使用者可以使用應用程式指令。
4. 用安裝連結把 Bot 加入你有管理權限的伺服器。特權 intents 可維持關閉。

介面操作可參考 [Discord 的應用程式安裝教學](https://docs.discord.com/developers/quick-start/getting-started#step-1-creating-an-app)。

### 2. 安裝 Python 套件與 Chromium

下載或 clone 本專案，並保留完整的專案目錄。以下指令都從專案根目錄執行。

**Windows PowerShell**

```powershell
git clone https://github.com/21389081/destiny2_discord_bot.git
cd destiny2_discord_bot
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
```

**Linux**

```bash
git clone https://github.com/21389081/destiny2_discord_bot.git
cd destiny2_discord_bot
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install --with-deps chromium
```

Linux 主機還需安裝繁中文字型，例如 Debian／Ubuntu 的 `fonts-noto-cjk`。系統套件安裝可能需要管理者權限。Chromium 需由日後執行 Bot 的帳號安裝，讓該帳號能找到瀏覽器檔案。 [Playwright 瀏覽器安裝文件](https://playwright.dev/python/docs/browsers#install-system-dependencies)

### 3. 設定金鑰

登入 [Bungie.net 應用程式管理頁](https://www.bungie.net/en/Application) 建立應用程式並取得 API Key。將專案的 [`.env.example`](.env.example) 複製為 `.env`，填入下列兩個值。

```dotenv
BUNGIE_API_KEY=你的_Bungie_API_Key
DISCORD_BOT_TOKEN=你的_Discord_Bot_Token
```

首次安裝可留空 `DISCORD_GUILD_ID`。它只用於清除舊版在指定測試伺服器註冊的指令。系統環境變數優先於 `.env`，包含明確設定的空值。請將金鑰保留在自架主機上，避免放入 Git 或貼到 Discord。

### 4. 準備同版本繁中 Manifest

以下兩個檔案需要自行準備。`data/` 由 Git 忽略，下載專案時不會附帶。

```text
data/inspection/manifest.json    # 官方回應中的 Response 物件
data/inspection/world.sqlite     # 同一版本的繁中 SQLite
```

可在 Postman 建立一筆 `GET https://www.bungie.net/Platform/Destiny2/Manifest/` 請求，加入 `X-API-Key` header 並填入自己的 Bungie API Key。收到 `ErrorCode: 1` 後，依序執行以下步驟。 [Bungie Manifest API 文件](https://bungie-net.github.io/multi/operation_get_Destiny2-GetDestinyManifest.html)

1. 建立 `data/inspection/`，把回應中的 `Response` 物件儲存為 `manifest.json`，其中應包含 `version` 和 `mobileWorldContentPaths`。
2. 從同一筆回應取得 `Response.mobileWorldContentPaths["zh-cht"]`，在路徑前加上 `https://www.bungie.net`，用瀏覽器開啟以下載 ZIP。靜態檔案網址可直接下載。
3. 解壓 ZIP，把裡面的 SQLite 資料檔重新命名為 `world.sqlite`，放到 `data/inspection/`。

Bot 每次執行查詢都會核對線上 Manifest 版本。出現版本不符時，先準備好同一筆最新回應及其繁中資料庫，再停止 Bot、一起替換兩個檔案，然後重新啟動。

### 5. 啟動與驗證

```powershell
# Windows PowerShell
.\.venv\Scripts\python.exe -X utf8 -m destiny_bot
```

```bash
# Linux
.venv/bin/python -X utf8 -m destiny_bot
```

終端機顯示已同步四個全域指令及已登入 Discord 後，到伺服器輸入 `/武器` 並查詢 `分散訊號`，確認能收到圖片。再用 `/週報` 確認週報資料可用，並用一個具公開進度的完整 Bungie 名稱測試 `/催化` 與 `/鍛造`。

要長期使用，請讓主機保持連網並避免睡眠。確認手動啟動正常後，可用 Windows 工作排程器或 Linux `systemd` 以相同使用者開機啟動，執行上面的虛擬環境 Python，並將工作目錄設為專案根目錄。

| 症狀 | 檢查方式 |
| --- | --- |
| 找不到斜線指令 | 確認已用 Guild Install 邀請 Bot、勾選兩個 scopes、在伺服器頻道操作，且終端機顯示已同步指令。 |
| 製圖失敗或中文顯示方塊 | 用執行 Bot 的帳號與虛擬環境安裝 Chromium。Linux 另檢查系統依賴與繁中文字型。 |
| 回報 Manifest 缺少或版本過期 | 核對 `data/inspection/` 的兩個檔名，依第 4 步成對替換。 |
| 只有玩家進度查不到 | 核對 Bungie 名稱和 `#` 後的編號，確認玩家資料已公開。未啟用 Cross Save 的玩家若有多個平台帳號，Bot 可能無法唯一選定。 |

## 維護週報與快取

- **每週自動更新**。Bot 登入及每週三台灣時間 01:00 檢查本機快取。缺少當週資料時，從 [Kyber’s Corner](https://kyberscorner.com/destiny2/weekly-reset/) 讀取兩座精選地城及一項宗師警報。失敗每 30 分鐘重試，最多另試 24 次。成功後等待下週。更新既有安裝時執行 `python -m pip install -e .` 並重啟 Bot。
- **資料來源**。僅背景工作連線到該網站。`/週報` 讀取 `data/kyber-weekly.json`，以本機繁中 Manifest 取得名稱與場景圖。採用網站資料時卡片顯示來源與抓取時間，Discord 回覆附原文連結。網站改版或新增活動時，檢查 `src/destiny_bot/kyber.py` 的欄位與名稱對照。
- **人工備援**。當週快取優先。缺少當週快取時，各區採用上次有效快取與人工清單中時間較新的資料，過期內容標示「本週待更新」。編輯 [`assets/weekly-manual.json`](assets/weekly-manual.json) 的 `sections`，以 `id` 區分 `manual_dungeons`（本週地城）與 `manual_grandmaster`（宗師先鋒隊警報）。各區塊的 `activities` 依檔案順序呈現。每筆填寫 `name` 和已核對的官方場景圖 `image_path`，沒有圖片可填 `null`。
- **更新時間**。修改活動時，只更新該區塊的 `updated_at`，使用帶時區的 ISO 8601 時間，例如 `2026-12-04T16:48:00+08:00`。清空某區塊的 `activities` 可移除該區人工備援。完整存檔後，下一次 `/週報` 就會讀取新內容。
- **武器卡快取**。同一個 Bot 程序可跨伺服器重用版本與版型相同的武器卡，保留七天。預設路徑是 `data/weapon-cards`，可用 `DESTINY_WEAPON_CACHE_DIR` 指定其他可寫目錄。每個快取目錄供單一 Bot 程序使用。

## 開發與驗證

`src/destiny_bot/` 放置指令、查詢和製圖程式，`templates/` 放置 HTML 與樣式，`assets/` 放置靜態映射、預覽資料及人工週報清單。完整資料與顯示規則見 [卡片資料規則](docs/card-data-rules.md)，同名武器的選版背景見 [版本差異](docs/found-verdict-versions.md) 與 [發行標記研究](docs/weapon-release-order-research.md)。

使用已啟用虛擬環境的 `python` 執行以下指令。預設回歸測試使用離線合成資料。

```powershell
python -m pip install -e '.[dev]'
python -m ruff check src scripts tests
python -m ruff format --check src scripts tests
python -B -X utf8 -m unittest discover -s tests -v
```

已安裝 Chromium 時，可在 PowerShell 設定 `$env:DESTINY_RENDER_TESTS = '1'` 後重跑測試，再以 `Remove-Item Env:DESTINY_RENDER_TESTS` 清除設定。關於製圖預覽，`scripts/preview_weapon_card.py` 使用固定範例，可加 `--download-assets` 取得圖示，`scripts/preview_weekly_card.py` 則透過 API Key 查詢當週公開資料。兩者都把結果寫到 `output/`，不傳送 Discord 訊息。修改武器卡的產圖結果時，也請更新 `src/destiny_bot/rendering/weapon_card.py` 的 `WEAPON_CARD_LAYOUT_VERSION`。
