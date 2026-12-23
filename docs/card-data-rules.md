# 卡片資料規則

這份文件描述 `/鍛造`、`/催化`、`/武器` 與 `/週報` 必須維持的判定與顯示行為。原始 Bungie JSON 使用官方欄位名稱；轉成卡片模型後使用 snake_case，定義位於 `src/destiny_bot/models.py`。

## 共用界線

- 使用公開 API Key，不使用玩家 OAuth。Cross Save 啟用時選主要平台；無法唯一選定帳號時回報錯誤，不任意挑選。
- 每次線上查詢核對 Manifest 版本，靜態名稱、圖示、目標與來源使用同版本繁中 SQLite。官方資料庫以唯讀方式開啟，uint32 Hash 查找時轉為 signed 32-bit ID。
- 缺少資料、格式不符或矛盾數值保留未知。靜態目錄與玩家紀錄分開建立，玩家可見紀錄不是全遊戲目錄。
- 官方來源文字供追溯，不能保證當前掉落、活動開放、掉落機率或每週取得途徑。

## 催化

- 沿官方催化分類樹根節點 `2744330515` 建立完整目錄，分類依動能、能量、威能；未來新增分類保留在最後一張，空分類略過。
- `assets/catalyst-weapons.json` 是已核對的 record→weapon Hash 快照，來源為 DIM 的 [exotic-to-catalyst-record.json](https://github.com/DestinyItemManager/DIM/blob/master/src/data/d2/exotic-to-catalyst-record.json)。名稱、圖示與目標仍讀官方 Manifest。
- 沒有 Hash 對照時，只在同名候選具有唯一官方名稱與圖示組合時回退；無法對應則保留紀錄並標示未提供。
- 公開 Profile Records 不可讀時回覆錯誤，不能將整份隱私受限資料當成零進度。個別缺少紀錄或目標則顯示未提供。
- 原始目標數值不截斷；進度條介於 0–100%。「插入催化劑」原始 progress 大於 1 為綠框，其餘已知整數為紅框，缺值顯示未提供。
- 不以紀錄未完成、隱藏旗標或零進度推論催化劑是否已取得。

## 鍛造目錄與分類

- 以配方 `crafting.outputItemHash` 和輸出武器 `inventory.recipeItemHash` 雙向核對建立目錄，排除 isAdept、redacted、blacklisted 與非武器項目，按輸出武器 Hash 去重。
- 直接收藏品 `collectibleHash → sourceString` 的掠奪任務名稱優先形成獨立分類。
- 最後遺願重發行版缺少 collectibleHash，使用 `LAST_WISH_WEAPONS` 明確維護 8 個輸出 Hash，包含來源有誤的舊版天堂暴行；不以同名猜測關係。
- 其餘優先用 `seasonHash → DestinySeasonDefinition`；不足時使用明確維護的 `RELEASE_SEASONS`／`RELEASE_DLCS` 對照 `releases.*` trait。賽季名稱讀官方定義，DLC 名稱與 release trait 對照是程式維護的分類規則。
- 未知或互相矛盾的 release trait 保留為其他異域／其他傳說武器。重發行依本次配方輸出版本分類，不推論最初登場或樣式開放賽季。
- `source` 保留官方原文，`release_evidence` 記錄分類依據。同分類混合異域與傳說武器並列出稀有度。

## 鍛造解鎖與數值

- 樣式解鎖以各角色 Craftables 的 `failedRequirementIndexes` 對照官方繁中「尚未解鎖樣式。」條件判定。其他 DLC／職業失敗條件不代表未取得樣式。
- 缺少有效狀態、索引格式不符或各角色狀態矛盾時為未知。資料受限仍保留完整目錄。
- 數值進度取自公開 Records（components=900），限定靜態紀錄 `completionInfo.toastStyle=8`。配方目錄與樣式紀錄中必須各只有一個同名項目才關聯。
- 名稱關聯是保守推導，並非官方直接 Hash 關聯；缺少或有歧義時不猜數值。多個回傳紀錄範圍數值矛盾時為未知；不以已解鎖自動補滿進度。

## 異域任務彙總與圖片

- 最後追加「異域任務」，重複顯示完整目錄中的所有異域武器。原分類只有單一異域武器時只保留彙總；原分類還有其他武器時維持混合清單。
- 彙總僅供顯示，不代表 API 確認了每把武器的任務取得途徑。原始目錄與解鎖數量只計算每把武器一次。
- 判斷依完整目錄，與帳號解鎖及分頁無關。圖片依分類標題及四欄卡片列數平衡最多四張，過長分類只在卡片間換圖，續圖保留分類標題。

## 武器查詢與資料卡

- `/武器` 接受官方繁中名稱、「名稱 Hash」或單獨的 uint32 Hash。名稱經 NFKC 與大小寫正規化比對，官方原始名稱仍原樣顯示。完整名稱優先於部分相符，也優先於尾端數字的 Hash 解析，避免把正式名稱中的數字誤認為 Hash。
- 名稱單獨查詢的同名多版本依「有實際官方來源優先、相同來源狀態按 uint32 Hash 升冪」排序，選第一筆顯示完整資料；這是顯示偏好，不宣稱最新或目前可取得。名稱與 Hash 同時提供時必須完全對應，不能靜默退回其他版本。
- 同張圖片列出所有同名定義的 `#版本N` 與 Hash，以選中 Hash 標記目前顯示項目。編號依上述完整清單產生，精確選版時不重新編號；版本編號不代表官方發行先後。同名項目不會因自動完成上限被截斷，特長資料只讀取所選 Hash，不跨版本合併。
- 自動完成最多 25 個不同名稱；普通建議回填名稱，使直接名稱查詢維持來源優先行為。明確輸入名稱加 Hash 時才回填精確查詢。部分名稱若對應多個不同完整名稱，仍要求進一步縮小範圍，不以版本預設規則猜測另一把武器。
- 查詢只讀 Manifest 版本 API 與同版本繁中 SQLite，不請求玩家帳號、持有狀態或配裝資料。自動完成允許讀本機目錄提供建議，正式查詢仍須核對線上版本。
- 框架讀內在特質；特長依武器 socket 的 `randomizedPlugSetHash`、其次 `reusablePlugSetHash`，沒有集合引用時讀 `reusablePlugItems` 或固定初始插槽。已引用但缺少的集合不可用初始 roll 假裝完整特長池。
- 固定本源特長是同一 socket 的明確內容；沒有隨機池時，即使可重用集合僅提供空佔位項，也保留其 `singleInitialItemHash` 指向的有效本源。此例外不把缺失集合標為已完整，也不適用於隨機特長池。
- 只列武器特長插槽，排除空插槽、著色器、模組、大師之作及擊殺追蹤器。本源特長排在最後。同一插槽集合中，一般／強化版本只有官方名稱與圖示完全相同時才合併呈現；不同圖示與僅有強化版的特長保留。
- 未提供或缺少部分定義的特長池保留未知／未完整狀態，不顯示成已知零項。數值的真實零值與未知分開；數值條依官方顯示上限縮放，不捏造缺值或填裝秒數。
- 來源只讀該版本 `collectibleHash → sourceString`，原文供追溯，不代表目前掉落。欄位、傷害類型與彈藥分類分開顯示；缺少定義保留未提供。
- 名稱旁的武器圖標讀取所選版本 `displayProperties.icon`，不再下載或顯示 `screenshot`。特長與傷害圖示使用 Manifest，彈藥圖示使用 Bungie 官方靜態檔案。圖片請求不帶 API Key，圖示上限 2 MB，沿用原子快取、解碼容錯及兩個共用製圖名額。
- 正式查詢不使用設計稿範例資料，也不捏造英文名稱或官方未提供的組合使用率。卡片維持 1440px、五欄特長池及無 footer／備註設計，武器 PNG 裁至卡片實際高度；附件公開回覆並沿用互動暫存清理規則。
- 每次確認本機與線上 Manifest 版本相符並選定武器後，才讀取符合武器 Hash、Manifest 與卡片版型版本的完整 PNG 組。單一 Bot 程序共用製圖結果，產圖完成後保留七天。每次互動各自檢查附件大小並清理上傳檔，快取故障時使用當次產圖結果。

## 週報與公開活動

- `/週報` 無參數，公開資料只查 `Destiny2/Manifest/`、`Destiny2/Milestones/` 與 `Destiny2/Vendors/?components=400,402`；不查玩家、不使用 OAuth，也不新增預設參考帳號。API 區塊只顯示本次回應中的內容，不使用網路攻略、歷史排程或本機完整活動目錄補齊；地城／宗師警報使用下述獨立來源。
- 依公開 `milestoneHash`、`activityHash` 查相同版本的 `DestinyMilestoneDefinition`、`DestinyActivityDefinition`、活動類型、目標與調整項目。名稱與圖片按 Hash 關聯，不模糊比對同名副本。缺少定義時保留 Hash 與未提供狀態，不任意替換另一個活動。
- 掠奪任務保留「本週輪換／每週挑戰」的區分：本次 `challengeObjectiveHashes` 包含官方繁中標題完全相符的「每週掠奪任務挑戰」時列為「本週輪換」，其他目標（例如最新副本的本週遭遇戰）列為「每週挑戰」。類型或模式須相符；缺少目標定義時保留 Hash 與未提供文字，無法確認掠奪輪換時維持一般挑戰。這是顯示分類，不是官方獨立的 `isRotator` 欄位，也不代表可農、掉落率或巔峰獎勵。
- 「本週地城」與「宗師先鋒隊警報」優先使用 [Kyber’s Corner](https://kyberscorner.com/destiny2/weekly-reset/) 的當週快取。背景工作核對網站重置時間（週二 17:00 UTC），只接受兩個不同的精選地城和一項宗師警報。以明確的英文名稱對照活動 Hash，再讀取同版本繁中 Manifest。缺項、未知名稱、日期錯誤或無法對應時保留原快取。禁止依歷史排程或靜態目錄補齊。
- 自動資料保存於 `data/kyber-weekly.json`，顯示來源及台灣抓取時間，回覆附來源網址。缺少有效當週快取時，各區取上次有效快取與 `assets/weekly-manual.json` 中較新的清單。跨週資料標示本週待更新。抓取、預覽與查詢均不寫入人工檔案。
- 人工分類各自保存帶時區的 `updated_at`，標題旁顯示「人力更新，目前更新時間為……（台灣時間）」。此時間不取查詢時間、不自動更新，也不推算活動起迄。清單持續顯示至下一次人工更新；空分類或缺少檔案不捏造內容，格式錯誤回覆明確的設定錯誤。
- 人工項目的官方場景圖為本機 Manifest 核對後保存的靜態映射，來源版本與參考活動 Hash 隨資料檔保存。圖像只供美術顯示，不構成當週開放證據；不為人工分類新增活動 API 呼叫。缺少圖片仍保留人工項目並使用占位，人工名稱同樣須跳脫 HTML。
- 本週目標只使用本次啟用的目標 Hash；調整項目仍依即時 `modifierHashes` 保留在資料模型中，週報不顯示該欄位。靜態活動定義內的 `challenges`、`modifiers` 代表可能內容，不能用來宣稱當週啟用。特殊里程碑（`milestoneType=5`）與回傳的鋼鐵旗幟活動列在限時活動；沒有本週目標的一般公開里程碑不再呈現，以蘇爾當週商品區塊取代。
- 同一里程碑內，僅以官方 `originalDisplayProperties.name` 與相同分類合併標準／大師等版本；沒有原始名稱時使用完整顯示名稱，不自行刪除難度字串猜測。合併後保留所有活動 Hash 與版本名稱；資料模型中的調整項目保留回傳版本的聯集。不跨里程碑合併同名活動。
- 日期轉為台灣 UTC+8 顯示。已結束（含結束瞬間）、尚未開始、起迄反轉或無時區的活動不列為當前內容；缺少起迄保留未提供。頁首區間取本次回應中最常見的有效七日區間，不硬算重置時間；各活動仍顯示自己的區間。無資料時產生明確的空白狀態，不標示活動未開放。
- 活動場景圖使用活動的 `pgcrImage`，其次同一里程碑的 `image`；商品使用當次販售 Hash 的 `displayProperties.icon`。僅允許官方 PGCR 圖片路徑與受限圖示格式；場景圖上限 5 MB、圖示 2 MB，下載不帶 API Key，沿用原子快取、損壞圖片占位、樣式／圖片內嵌與瀏覽器網路封鎖。
- 蘇爾依序列出主商店（`2190858386`）與怪異裝備優惠（`3751514131`），排除更多怪異優惠（`537912098`）。每間商店獨立驗證啟用狀態與刷新時間，只在該頁有商品時顯示分類及各自的更新時間。兩店均無可顯示商品時保留區塊說明。各店只列本次 `sales.data[vendorHash].saleItems` 的項目，依 `vendorItemIndex` 保留各筆報價，不以相同物品 Hash 合併。名稱、職業、類型、圖示與貨幣名稱讀同版本定義；成本與數量只取即時資料，未知與真實零值分開。僅當靜態販售索引與即時物品 Hash 相符時，才使用其官方分類排除選單／說明、階級獎勵與委託；未知分類保留。
- 蘇爾須由本次回應明確標示啟用；已超過 `nextRefreshDate` 或時間格式異常時不顯示商品，缺少日期則保持未知，不依星期推算是否出現。公開商人請求失敗、資料受限、元件停用或未提供時，顯示該區塊的說明並保留正常活動資料；即使受限或停用元件仍附帶 data，也不得顯示該內容。公開商品不保證完整，也不保證個別玩家可購買。
- 蘇爾商品顯示名稱、圖示、職業／類型與數量，不列售價或當週隨機防具數值；資料模型仍保留公開報價，不以 Manifest 的零值佔位當成實際裝備數值，也不新增管理者 OAuth。
- 使用獨立的 `weekly-card.html`、`weekly-card.css`，寬度維持 1440px；重點活動雙欄，奇數尾項改為橫幅，蘇爾商品三欄。每頁最多六個活動或十二個商品，少量活動可與商品同頁；所有選定活動與商品各出現一次，超過十張附件時回覆明確錯誤，不靜默截斷。共用每人 15 秒冷卻、兩個製圖名額與互動暫存／上傳關閉規則。
- 標題僅顯示「守護者週報」，不加「本週，前往何處？」副標；不顯示 footer、備註或頁尾頁碼。圖片裁至卡片內容高度。

官方欄位依據：[GetPublicMilestones](https://bungie-net.github.io/multi/operation_get_Destiny2-GetPublicMilestones.html)、
[公開里程碑與時間](https://bungie-net.github.io/multi/schema_Destiny-Milestones-DestinyPublicMilestone.html)、
[本次啟用的挑戰與調整項目](https://bungie-net.github.io/multi/schema_Destiny-Milestones-DestinyPublicMilestoneChallengeActivity.html)、
[活動定義與 PGCR 圖片](https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyActivityDefinition.html)、
[GetPublicVendors](https://bungie-net.github.io/multi/operation_get_Destiny2-GetPublicVendors.html)、
[公開商人回應的資料範圍](https://bungie-net.github.io/multi/schema_Destiny-Responses-DestinyPublicVendorsResponse.html)。
