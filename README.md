# Destiny 2 Discord Bot

提供繁體中文的 `/鍛造`、`/催化` 玩家進度、`/武器` 資料卡與 `/週報` 公開活動查詢。程式讀取公開 Bungie API，結合同版本繁中 Manifest，填入 HTML 模板，再以 Chromium 產生 PNG 回覆 Discord。

## 目前進度

- `/催化`：依動能、能量、威能分類，公開回覆最多三張進度圖片。
- `/鍛造`：依掠奪任務、DLC／賽季與異域任務彙總分類，公開回覆最多四張樣式圖片。
- `/武器`：輸入官方繁中武器名稱即公開回覆一張武器資料卡，包含武器圖標、版本清單、分類、框架、數值與特長池。
- `/週報`：不需參數，呈現本週輪換、每週挑戰、限時活動、人工維護的本週地城／宗師先鋒隊警報及蘇爾公開商品，包含官方圖片與商品數量。
- 四個指令全域註冊，限已加入的伺服器使用，各有獨立的每人 15 秒冷卻。
- 已完成應用套件拆分、共用查詢與製圖流程、圖示快取容錯及回歸測試。

| 指令 | 輸入 | 資料範圍 |
| --- | --- | --- |
| `/催化`、`/鍛造` | 完整 Bungie 名稱，例如 `守護者#1234` | 指定帳號的公開進度與完整官方目錄 |
| `/武器` | 繁中名稱、`名稱 Hash` 或 Hash | 所選版本的官方靜態資料，不查玩家 |
| `/週報` | 無參數 | 公開里程碑、蘇爾商品與人工更新清單，不查玩家 |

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

### 武器卡快取

同一個 Bot 程序的各個伺服器可共用 `/武器` 的 PNG。每次查詢仍會核對 Manifest 並選定武器版本，武器 Hash、Manifest 版本及卡片版型一致時才可共用。圖片自產出起保留七天，命中沿用原到期時間。Bot 啟動後會清理到期檔案，之後每小時檢查一次。

預設目錄為 `data/weapon-cards`。可在 `.env` 或環境變數設定 `DESTINY_WEAPON_CACHE_DIR`，相對路徑以專案根目錄為準。Docker 部署可將持久化 volume 掛載到容器內的專用快取路徑，例如 `/var/cache/destiny-weapon-cards`，再將變數設成該路徑。每個目錄由單一 Bot 程序使用。

修改武器卡樣式、模板或產圖結果時，請更新 `src/destiny_bot/rendering/weapon_card.py` 的 `WEAPON_CARD_LAYOUT_VERSION`。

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

bot 安裝需包含 `bot` 與 `applications.commands` scopes；不需要 Message Content、Server Members 或 Presence 等特權 intents。啟動時同步四個全域指令。`DISCORD_GUILD_ID` 有設定時，只在全域同步成功後移除該舊伺服器中已遷移或停用的既有斜線指令；其他名稱與類型會保留。

輸入 `/催化` 或 `/鍛造`，在「用戶名稱」填入 `守護者#1234`。程式會選擇 Cross Save 主要平台；多個未啟用 Cross Save 的帳號無法唯一選定時會回報說明。查詢結果為公開圖片，頻道內的人可查看。停止本機程式後 bot 也會離線。

輸入 `/武器`，在「武器名稱」直接輸入 `薄荷逆行` 即可，不必提供 Hash。
同名多版本時優先顯示有官方取得來源的版本；同一來源狀態以 Hash 升冪維持清單順序。
圖片會列出 `#版本1 Hash 42435996`、`#版本2 Hash …`，並標示目前顯示的版本。
版本編號是這份清單的識別，不代表官方發行先後，也不表示目前可掉落。

需要指定版本時，可在同一欄輸入 `薄荷逆行 1715391576`；會同時核對完整名稱與 Hash，
不相符時回報錯誤。仍支援單獨輸入 Hash。名稱完全相符優先於部分相符；部分相符若涉及
多把不同名稱的武器，需輸入更完整的名稱。不同版本的特長池不會混合。
自動完成按名稱去重，普通名稱建議仍以名稱查詢，只有明確輸入名稱與 Hash 才指定該版本。
此指令不需要 Bungie 玩家名稱，也不讀取玩家帳號。自動完成僅提供本機目錄建議，
實際查詢仍會核對線上 Manifest 版本。

特長池會排除空插槽與非武器特長；若官方可重用集合只有空佔位項，仍保留同一插槽明確指定的固定本源特長。
缺少隨機集合時會維持「未完整提供」，不以初始特長補成完整池。選版依據與歷史調查見
[同名版本差異](docs/found-verdict-versions.md) 與 [發行標記研究](docs/weapon-release-order-research.md)；
研究中的發行數字推定尚未用於目前的預設選版排序。

## 資料與圖片行為

輸入 `/週報` 即公開回覆當週活動與蘇爾商品圖片，不需要玩家名稱或 OAuth。活動資料取自
`Destiny2/Milestones/` 本次回傳的清單；API 區塊不補推未回傳的鋼鐵旗幟（鐵騎）或其他活動，
也不把未列出解讀成未開放。地城與宗師先鋒隊警報另依人工清單呈現。API 活動名稱與場景圖由相同版本的繁中 Manifest
按 Hash 查找。日期顯示台灣時間，過期、尚未開始或格式異常的時間區間不會列為本週活動。
掠奪任務保留「本週輪換／每週挑戰」的區分：本次啟用「每週掠奪任務挑戰」的副本列為輪換，
其他本週目標（例如最新副本的遭遇戰目標）列在每週挑戰。掠奪任務判斷只依本次啟用的目標，
不以靜態挑戰清單推算。「本週地城」與「宗師先鋒隊警報」由管理者人工提供，不從 API 判斷。
沒有本週目標的一般公開里程碑不再列出。
蘇爾商品讀取 `Destiny2/Vendors/?components=400,402`，依當次販售項目顯示名稱、圖示、
職業／類型與數量，排除官方選單、說明、階級獎勵與委託分類。商品不以靜態完整目錄補齊，
缺少數量時顯示未提供；商品不列售價與異域裝備隨機數值，也不新增 OAuth。
商品讀取失敗不影響活動圖片，週報會顯示該區塊暫時無法提供資料。
若本次回傳的挑戰缺少定義，圖片保留 Hash 與「未提供」，不視為沒有該項內容。
週報不顯示活動調整項目、標題旁的副標或 footer。
活動會完整分頁，最多十張附件；超過限制會明確回報錯誤。
詳見 [卡片資料規則](docs/card-data-rules.md#週報與公開活動)。

### 人工維護地城與宗師警報

編輯 `assets/weekly-manual.json`，分別維護 `manual_dungeons`（本週地城）與
`manual_grandmaster`（宗師先鋒隊警報）的 `activities` 和 `updated_at`。
`updated_at` 使用帶時區的時間，例如 `2026-11-24T15:26:48+08:00`；標題旁會顯示
「人力更新，目前更新時間為……（台灣時間）」，每次查詢不會自動改寫這個時間。
內容會保留至下一次人工編輯，不隨 API 回應或每週重置自動變更。

每個項目的 `name` 是正式顯示名稱，`image_path` 是已核對的官方場景圖；改名時也應確認圖片，
沒有對應圖片可設為 `null`，製圖會使用占位。圖片來源版本與參考 Hash 保留在同一檔案供追溯，
不作為當週活動開放的判定。完整保存 JSON 後，下一次 `/週報` 即讀取新內容，不需再重啟。
清空某分類的 `activities` 可暫停顯示該分類；不會改用 API 資料補齊。

兩個分類的更新時間可不同；更新其中一類時，只修改該類的 `updated_at`，另一類時間保持原值。
建議先編輯副本，確認 JSON 完整後再替換正式檔案，避免查詢讀到只寫入一半的內容。
可在專案根目錄離線檢查格式（不讀金鑰、不呼叫 API）：

```powershell
python -B -X utf8 -c "from destiny_bot.manual_weekly import load_manual_weekly; print('人工活動筆數：', len(load_manual_weekly()))"
```

### 共用進度卡與交付行為

- 每張圖寬 1440px。催化與鍛造每列四把武器；武器詳情維持五欄特長池，圖標放在名稱旁，並列出各版本 Hash。催化分類為空時不產生圖片；鍛造依分類標題與卡片列數平衡最多四張圖片，續圖保留分類標題。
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
  weapons.py             # 武器名稱／Hash、版本選擇與官方特長池
  weekly.py              # 公開里程碑、當週區間、輪換與活動分類
  manual_weekly.py        # 明確的人工活動來源與各分類更新時間
  xur.py                 # 蘇爾公開商品正規化與更新狀態
  rendering/
    browser.py           # 有界 Chromium 製圖與損壞圖示占位
    icons.py             # 官方圖示下載、上限與原子快取
    templates.py         # 模板替換與共用 CSS 內嵌
    catalyst_card.py      # 催化 HTML 與分類分頁
    pattern_card.py       # 鍛造 HTML 與高度平衡分頁
    weapon_card.py        # 已確認武器詳情模板的資料填入
    weekly_card.py        # 週報場景圖、活動摘要與完整分頁
scripts/                  # 相容啟動入口與固定範例設計預覽
templates/                # 四份 HTML、共用 card.css 與武器／週報專用 CSS
assets/                   # 催化映射、正式人工週報清單與獨立武器預覽範例
tests/                    # 離線回歸與選擇性 Chromium 測試
```

## 開發與驗證

### 武器資料卡設計預覽

`templates/weapon-card.html` 與 `weapon-card.css` 已供 `/武器` 使用；以下工具可另行重現固定範例。
`assets/weapon-preview.json` 固定使用薄荷逆行（Hash `42435996`）的官方繁中 Manifest
資料，保留來源與版本；同名其他版本的特長不會混入。
取得來源顯示於武器名稱下方，官方武器圖標放在名稱旁；不再下載或顯示武器全圖。
分類下方列出版本編號與 Hash，彈藥分類使用 Bungie 官方圖示。
特長池依序顯示發射器、彈匣、特長一、特長二與本源特長五欄，不另列 footer 或備註。

```powershell
# 首次下載官方武器圖標與特長圖示，先核對線上 Manifest 版本。
python -B -X utf8 scripts/preview_weapon_card.py --download-assets
# 之後可離線調整版型並重新產圖。
python -B -X utf8 scripts/preview_weapon_card.py
```

輸出為 `output/weapon-preview/mint-retrograde.html` 與同名 PNG。HTML 的圖片與樣式均內嵌，
Chromium 製圖時封鎖網路；缺少或損壞圖片會顯示占位。此稿顯示一般版特長，未提供官方組合
使用率，收藏品來源文字也不代表目前掉落狀態。這是固定範例的製圖工具，並非武器搜尋實作。

### 即時週報預覽

```powershell
python -B -X utf8 scripts/preview_weekly_card.py
```

此工具以既有 API Key 查詢目前的公開里程碑及蘇爾商品，輸出 `output/weekly-preview/weekly-1.html`、
同名 PNG 與必要續頁，不傳送 Discord 訊息。週報採獨立的 1440px 圖文版型，
API 活動以雙欄場景圖呈現，人工清單另列圖卡並保留各自更新時間，蘇爾商品使用三欄圖示卡；
內容不會因分頁而遺失，圖片裁至實際高度。預覽同樣讀取正式人工清單，不會改寫其更新時間。
活動圖片上限 5 MB，使用不帶憑證的官方靜態下載、原子快取與損壞圖片占位。

### 回歸測試

```powershell
python -m pip install -e '.[dev]'
python -m ruff check src scripts tests
python -m ruff format --check src scripts tests
python -B -X utf8 -m unittest discover -s tests -v
```

預設測試使用合成資料，不需要金鑰、不發送 HTTP 或 Discord 訊息；實際瀏覽器測試預設略過。安裝 Chromium 後可一併執行：

```powershell
$env:DESTINY_RENDER_TESTS = '1'
python -B -X utf8 -m unittest discover -s tests -v
Remove-Item Env:DESTINY_RENDER_TESTS
```

實際產圖測試核對四種卡片的損壞圖示占位、武器圖標與活動場景圖容錯、PNG 寬度、三／四張進度卡分頁及週報長文字／續頁。其他測試包含公開附件、暫存清理、資料隱私、Manifest 版本、帳號選擇、來源優先選版、名稱與 Hash 核對、完整版本清單與特長池、分類與進度未知語義，以及週報過期區間與靜態挑戰不代表當週啟用。

先前進度卡重構的測試、圖片比對及線上查詢結果見 [重構驗證紀錄](docs/refactor-validation.md)。
武器與週報的新增驗證以本次 PR 的測試結果為準。
