# Destiny 2 Discord Bot

提供繁體中文的 `/鍛造`、`/催化` 圖片查詢。用戶輸入完整 Bungie 名稱，程式讀取公開 Bungie API 資料，結合同版本繁中 Manifest，填入 HTML 模板，再以 Chromium 產生 PNG 回覆 Discord。

## 目前進度

- `/催化`：依動能、能量、威能分類，公開回覆最多三張進度圖片。
- `/鍛造`：依掠奪任務、DLC／賽季與異域任務彙總分類，公開回覆最多四張樣式圖片。
- 兩個指令全域註冊，限已加入的伺服器使用。鍛造與催化各有每人 15 秒冷卻。
- 已完成應用套件拆分、共用查詢與製圖流程、圖示快取容錯及回歸測試。

## 安裝與設定

需求：Python 3.14、可使用的 Bungie API Key、Discord Bot Token，以及 Playwright Chromium。Windows 使用 Microsoft JhengHei；Linux 需安裝繁中文字型。

在專案根目錄執行：

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
```

`requirements.txt` 會以 editable 模式安裝本專案；依賴統一宣告於 `pyproject.toml`。搬移到新資料夾或更換 Python 環境時，請重新安裝。本專案目前依賴 repository 內的模板、資產及本機 Manifest，請保留整個目錄。

若尚未建立 `.env`，複製 `.env.example`，填入：

```dotenv
BUNGIE_API_KEY=你的Bungie金鑰
DISCORD_BOT_TOKEN=你的DiscordToken
# 選填：只用來清除舊測試伺服器的同名專用指令。
DISCORD_GUILD_ID=
```

設定支援 `KEY=value`、引號及整行註解。環境變數優先於 `.env`，包含明確設定的空值；必要金鑰為空時會回報設定錯誤。請保留本機既有 `.env` 的設定，不要將金鑰放入日誌或版本控制。

### 準備繁中 Manifest

查詢需要下列本機檔案；它們位於 Git 忽略的 `data/`，不會隨 repository 提供：

```text
data/inspection/manifest.json    # 官方 Manifest 的 Response，至少包含 version
data/inspection/world.sqlite     # 同一版本的繁中官方資料庫
```

管理者目前需手動準備或更新：

1. 以 `X-API-Key` 呼叫 `https://www.bungie.net/Platform/Destiny2/Manifest/`，確認 `ErrorCode=1`，保存完整 `Response` 為 `manifest.json`。
2. 取得該 Response 的 `mobileWorldContentPaths["zh-cht"]`，接上 `https://www.bungie.net` 下載。靜態檔案下載不需要附 API Key。
3. 官方下載內容為 ZIP；解壓其中 SQLite 資料檔，另存為 `world.sqlite`。兩個檔案必須來自同一版本。
4. 更新時先停止 bot，完整替換兩個檔案後再啟動。bot 以唯讀模式開啟資料庫，每次查詢都核對線上 Manifest 版本；版本過期時會提示更新。


## 啟動

```powershell
python -X utf8 -m destiny_bot
```

也保留原有入口：

```powershell
python -X utf8 scripts/discord_bot.py
```

bot 安裝需包含 `bot` 與 `applications.commands` scopes；不需要 Message Content、Server Members 或 Presence 等特權 intents。啟動時同步兩個全域指令。`DISCORD_GUILD_ID` 有設定時，只在全域同步成功後移除該舊伺服器中已遷移或停用的既有斜線指令；其他名稱與類型會保留。

輸入 `/催化` 或 `/鍛造`，在「用戶名稱」填入 `守護者#1234`。程式會選擇 Cross Save 主要平台；多個未啟用 Cross Save 的帳號無法唯一選定時會回報說明。查詢結果為公開圖片，頻道內的人可查看。停止本機程式後 bot 也會離線。

## 資料與圖片行為

- 每張圖寬 1440px、每列四把武器，保留完整卡片。催化分類為空時不產生圖片；鍛造依分類標題與卡片列數平衡最多四張圖片，續圖保留分類標題。
- 樣式已取得代表鍛造樣式解鎖，與武器本體持有狀態不同。催化顯示公開目標進度，不據此推論催化劑取得狀態。
- 缺少、受限或矛盾資料保留為未知，與真實零值分開。原始數值超過需求時仍保留，進度條最高 100%。催化的「插入催化劑」原始值嚴格大於 1 才顯示綠框。
- 每次互動使用獨立暫存目錄。成功、製圖失敗、取消、超過附件限制或上傳失敗後都會清理玩家 HTML／PNG。
- 同時最多兩個製圖工作。圖示僅下載官方靜態檔案，不帶 API Key；快取不可寫、下載失敗或圖片解碼失敗時使用記憶體資料或占位圖。快取以完整寫入後原子替換，損壞圖示會嘗試淘汰。

分類依據、保守關聯與顯示例外詳見 [卡片資料規則](docs/card-data-rules.md)。

## 專案結構

```text
src/destiny_bot/
  __main__.py            # python -m destiny_bot
  discord_bot.py         # 全域指令、舊 guild 遷移、共用附件交付
  config.py              # 路徑、.env 與環境變數
  errors.py              # 可安全顯示給用戶的錯誤
  models.py              # snake_case 卡片資料型別
  bungie.py              # 公開 API、Bungie 名稱、Cross Save 與查詢逾時
  manifest.py            # 版本核對、唯讀 SQLite、signed Hash 查找
  catalysts.py           # 催化目錄與玩家進度
  patterns.py            # 鍛造目錄、分類、解鎖與進度
  rendering/
    browser.py           # 有界 Chromium 製圖與損壞圖示占位
    icons.py             # 官方圖示下載、上限與原子快取
    templates.py         # 模板替換與共用 CSS 內嵌
    catalyst_card.py      # 催化 HTML 與分類分頁
    pattern_card.py       # 鍛造 HTML 與高度平衡分頁
scripts/                  # 相容啟動入口
templates/                # 兩份 HTML 與共用 card.css
assets/                   # 已核對的催化紀錄→武器 Hash 快照
tests/                    # 離線回歸與選擇性 Chromium 測試
```

## 開發與驗證

```powershell
python -m pip install -e '.[dev]'
python -m ruff check src scripts tests
python -m ruff format --check src scripts tests
python -B -X utf8 -m unittest discover -s tests -v
```

預設測試使用合成資料，不需要金鑰、不發送 HTTP 或 Discord 訊息；兩項實際瀏覽器測試預設略過。安裝 Chromium 後可一併執行：

```powershell
$env:DESTINY_RENDER_TESTS = '1'
python -B -X utf8 -m unittest discover -s tests -v
Remove-Item Env:DESTINY_RENDER_TESTS
```

實際產圖測試核對兩種卡片的損壞圖示占位、PNG 寬度與三／四張分頁。其他測試包含公開附件、暫存清理、資料隱私、Manifest 版本、帳號選擇、分類與進度未知語義。

本次重構的測試、圖片比對及線上查詢結果見 [重構驗證紀錄](docs/refactor-validation.md)。
