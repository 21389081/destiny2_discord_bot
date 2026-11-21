# 武器 release 數字排序：五組網路交叉比對

查證日期：2026-11-17（Asia/Taipei）。
本機官方 Manifest：245114.26.10.13.2000-1-bnet.66137。

## 結論與限制

本次刻意挑選五組已知有歷史重發行的同名武器，逐組比對本機 Hash、traitIds 與網路上的 Bungie 官方歷史公告。五組皆符合「releases.v 後的整數較大，對應較晚的發行批次」。本次未發現整數大小與這五組發行先後顛倒的情況。

因此，若目標是為名稱查詢建立實用的預設排序，可以直接抽出 release 整數比較，不必先維護涵蓋每個代碼的「賽季名稱／日期」對照表。這修正了前面將完整人工對照表描述成排序必要條件的說法。

這是抽樣支持的推定規則，沒有取得 Bungie 對該整數永遠嚴格遵守時間順序的明文保證。它也不能獨自保證選出唯一 Hash：同批次、不同版本可能有相同數字，還有缺少標記的例外。發行先後也不證明當前可取得。

## 抽樣資料

下表的「較新版」僅指本次選出的兩筆之間，不表示已列出每把武器在本機快照中的全部版本。例如午夜政變另有 releases.v970.core，本次網路歷史對照選的是原版與 2024 BRAVE 版。

| 武器 | 較舊 Hash／標記 | 較新 Hash／標記 | 網路佐證的歷史先後 | 數字結果 |
| --- | --- | --- | --- | --- |
| 已知裁決（Found Verdict） | 3197270240／releases.v520.season | 694500607／releases.v820.season | 2021 琉璃寶庫回歸 → 2025 異教重發行 | 520 < 820，符合 |
| 宿命（Fixed Odds） | 1642384931／releases.v450.season | 2194955522／releases.v610.season | 2019 萬獸園 → 2022 二元性 | 450 < 610，符合 |
| 狂熱之禮（Zealot's Reward） | 2209003210／releases.v460.season | 2720651699／releases.v810.season | 2019 救贖之園 → 2024 亡靈重發行 | 460 < 810，符合 |
| 天堂暴行（Tyranny of Heaven） | 2721249463／releases.v400.annual | 3388655311／releases.v710.season | 2018 最後遺願 → 2023 深淵賽季鍛造重發行 | 400 < 710，符合 |
| 午夜政變（Midnight Coup） | 1128225405／releases.v300.annual | 2763843898／releases.v730.season | Destiny 2 第一年 → 2024 BRAVE 重發行 | 300 < 730，符合 |

兩兩比較的武器均為 itemType=3、isAdept=false，名稱與 itemSubType 相同。Hash 和發行標記直接取自 SQLite；公告提供歷史背景和功能變化，通常沒有逐筆列出 Hash。時間與 Hash 的連結因此包含本機來源、配方及版本特徵的交叉比對，不宣稱所有關聯都是官方公告明列。

## 每組官方網路證據

### 1. 已知裁決

- [2021-05-27 TWAB](https://www.bungie.net/7/en/News/article/50388)：記錄琉璃寶庫剛於前一週末首次在 Destiny 2 開放，並嵌入 2021-05-22 首通公告。
- [2025-01-30 TWID](https://www.bungie.net/7/en/News/article/twid-01-30-25)：宣布 Heresy 於 2025-02-04 上線，並在 Reprised Vault of Glass Weapons 段說明特長更新與樣式鍛造。
- 本機兩筆來源均指向琉璃寶庫；新版有配方 3891407057，反向輸出 694500607。此組的完整欄位比對另見 found-verdict-versions.md。

### 2. 宿命（Fixed Odds）

- [2019-07-11 TWAB](https://www.bungie.net/7/en/News/article/47986)：Menagerie 武器名單直接列出 Fixed Odds，證明舊版在 2019 年已存在。
- [2022-05-26 TWAB](https://www.bungie.net/7/en/News/article/51392)：記錄 Haunted 當週上線，新地城於 5 月 27 日開放。
- 本機舊版來源為萬獸園；新版來源為二元性，具有配方 2307652914。2022 公告未直接列出 Fixed Odds，因此新版的年份是地城來源與官方新地城時間的交叉比對。
- 英文名稱以 machinegun 類型及 Hash 核對為 Fixed Odds；不可把繁中「宿命」誤認成手持加農炮 Austringer。

### 3. 狂熱之禮

- [2019-08-01 New Launch Window](https://www.bungie.net/7/en/News/article/48032)：宣布 Shadowkeep 的掠奪任務於 2019-10-05 開放，提供原救贖之園批次的時間背景。
- [2024-10-03 TWID](https://www.bungie.net/7/en/News/article/twid_10_03_2024)：宣布 Revenant 於 2024-10-08 上線，更新救贖之園武器，並直接列出 Zealot's Reward 與新版特長組合。
- 本機新版具有配方 1589731829；舊版沒有此配方關聯。

### 4. 天堂暴行

- [2018-08-23 TWAB](https://www.bungie.net/7/en/News/article/47156)：宣布 Last Wish 於同年 9 月 14 日開放。
- [2023-05-23 更新 7.1.0](https://www.bungie.net/7/en/News/article/season-deep-update-7-1-0)：宣布 Last Wish 武器現在可以鍛造。
- 這兩篇公告描述整個掠奪任務／武器批次，沒有逐一列出天堂暴行名稱與 Hash。新版本機具有配方 543990593，並在專案已審核的 Last Wish 輸出 Hash 清單中。
- 資料品質例外：舊版 2721249463 的 collectible 來源文字誤指救贖之園；新版缺少 collectibleHash。此組不能只依 sourceString 建立關聯，必須揭露交叉比對的範圍。

### 5. 午夜政變

- [2024-03-27 Dev Insight: BRAVE Arsenal](https://www.bungie.net/7/en/News/article/dev_insight_brave_arsenal)：直接將 Midnight Coup 歸為 Destiny 2 Year 1 武器，說明本次更新數值與特長池後回歸；同文記錄 Into the Light 在 2024 年 4 月開始推出，以及一般 BRAVE／限量版本並存。
- 此來源足以比較「第一年 → 2024」，本筆結論不需要把 Year 1 擅自縮成某個精確日期。

## 同數字不保證唯一：可重現的資料庫反例

2024 午夜政變兩筆正式定義：

| Hash | release 標記 | isHolofoil |
| --- | --- | --- |
| 2763843898 | releases.v730.season | false |
| 2499720827 | releases.v730.season | true |

它們均為 isAdept=false。整數 730 能區分於原版的 300，但不能區分這兩筆。這是同批次不同變體，不是發行順序顛倒的證據。

目前快照另有更直接的「最大值仍並列」案例：

| 武器 | Hash | release 標記 | isAdept | isHolofoil |
| --- | --- | --- | --- | --- |
| 秋風 | 2150012407 | releases.v970.core | false | false |
| 秋風 | 2459087496 | releases.v970.core | false | false |

同名舊版還有 3110377595／v700、1674742470／v310；單取最大整數 970 仍留下兩筆。此反例只依靜態定義證明無法唯一化，沒有推論兩筆的取得狀態或具體用途。

## 全庫補充檢查

以目前 /武器 的基本條件篩選：itemType=3、排除 redacted／blacklisted、equippable 不為 false，且有名稱：

- 2,208 筆正式武器定義。
- 2,207 筆各有一個 releases.* 標記；1 筆沒有。
- 按完整官方名稱分組，有 581 組包含多筆定義。
- 在發行標記可解析的多筆群組中，有 135 組的最大 release 整數仍對應多筆 Hash。

按名稱分組只是檢查查詢歧義，不等於宣稱所有同名資料都是同一武器家族。

## 可採用的選版規則

1. 只比對官方名稱完全相符、符合正式武器條件的候選。
2. 每筆需要有唯一、符合已支援格式的 release 標記；缺少、格式未知或衝突時保留未確認。
3. 從 releases.v 後擷取整數，而非直接比較整段字串，也不比較武器 Hash 大小。
4. 選擇最大整數代表的發行批次。
5. 若剩下一筆，回傳該 Hash 對應的完整資料。
6. 若仍有多筆，依已明確定義的版本偏好與證據處理；證據不足時回報版本無法唯一確認，不能用隨機順序或 Hash 大小選一筆。

這個排序實作不要求使用者輸入 Hash，也不需要為排序本身維護全部賽季名稱。若要顯示可靠的季名或日期，仍需另外查證對照。

本次只進行唯讀資料調查並新增此文件，沒有修改 bot 行為、官方 SQLite、模板或玩家資料。

## 補充：檢驗裝備、分類與收藏品篩選建議

查證日期：2026-11-17。對使用者提供的外部建議逐項查證，結果如下。

### 裝備條件與物品類別

equippingBlock 描述裝備條件，並不是掉落或發行時間。已知裁決兩筆 3197270240（v520）與 694500607（v820）都是 equippable=true、tierType=5、equippingBlock 非空、redacted=false、blacklisted=false。其 itemCategoryHashes 均為 [3,1,11]，對應特殊武器、武器、霰彈槍，故這些條件無法區分該組新舊。

[官方 InventoryItem schema](https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyInventoryItemDefinition.html) 將 itemCategoryHashes 描述為演算法推導的分類，並提醒有誤分類可能。

[官方 Category schema](https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyItemCategoryDefinition.html) 的 visible 指分類本身是否顯示於 UI；deprecated 指分類被棄用，不是通用的武器不可取得旗標。本機分類 1、3、11 都是 visible=false、deprecated=false。因此不可把「屬於 visible=false 分類」解讀成「武器不可見／已過時」後刪除。

### 來源與收藏品

兩個已知裁決版本都有不同的 collectibleHash，且 sourceString 都是 `來源：「琉璃寶庫」掠奪任務`。故有來源或收藏品關聯，仍不能證明哪一筆是最新。

在同樣的 2,208 筆正式武器定義中，有 348 筆沒有 collectibleHash，包括兩筆 v970 秋風，以及先前已查證的 2023 最後遺願鍛造輸出；不應直接刪除這些資料。

[官方 DestinyCollectibleState](https://bungie-net.github.io/multi/schema_Destiny-DestinyCollectibleState.html) 中 NotAcquired 表示玩家尚未取得，Invisible 表示不應向該使用者顯示，PurchaseDisabled 指禁止從收藏品取出。這些狀態不能當作發行新舊順序或全遊戲掉落清單。收藏品點亮只支持該玩家曾取得，並不證明目前仍可取得或屬於最新版。

### DIM 實際做法

[DIM Armory 搜尋](https://github.com/DestinyItemManager/DIM/blob/1f448cdc8b1619eb9bd6936ac1d0bd03866e9d68/src/app/search/armory-search.ts#L34-L39) 明確承認部分最新重發行物品沒有 collectibleHash；因此採「收藏品關聯或額外補丁表」的啟發式，再依季節排序。這段流程沒有按同名只保留唯一最新版。

[DIM 季節判定](https://github.com/DestinyItemManager/DIM/blob/1f448cdc8b1619eb9bd6936ac1d0bd03866e9d68/src/app/inventory/store/season.ts#L63-L76) 使用 d2ai 的 watermark、來源與物品季節對照；此流程不直接解析 releases.v 整數。

[d2ai 補丁生成器](https://github.com/DestinyItemManager/d2-additional-info/blob/ffb209d5edd58e6b901aa2944e6f25297ded66d0/src/generate-unreferenced-collections-items.ts#L9-L26) 從鍛造配方找缺失收藏品關聯。[該 commit 的補丁輸出](https://github.com/DestinyItemManager/d2-additional-info/blob/ffb209d5edd58e6b901aa2944e6f25297ded66d0/output/unreferenced-collections-items.json) 為 8 筆最後遺願資料，沒有兩筆秋風，不能直接解決該組 v970 並列。

本次查看的 DIM 流程沒有把 Redundant／NotCurrentlyObtainable 當作最新版欄位；未查證 Light.gg 的內部判定，不把畫面標籤直接當成 Bungie Manifest 欄位。

### 對 bot 的結論

可以保留 itemType、equippable、redacted、blacklisted 等基本條件，並參考社群已審核的資料補丁；但不應使用「有收藏品、有來源、收藏品可見／點亮」作為最新版或當前可取得的充分條件。發行排序仍需獨立處理，同批次多筆也仍需有明確版本偏好或保留未確認狀態。

本次沒有修改 bot 的查詢行為。
