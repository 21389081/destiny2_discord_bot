# 已知裁決：兩個一般版 Hash 的差異

查證日期：2026-11-17（Asia/Taipei）。

## 結論

專案目前的官方繁中 Manifest 中，名稱完全相同、itemType=3、可裝備且 isAdept=false 的「已知裁決」有兩筆：

| 項目 | 舊版 | 重發行版 |
| --- | --- | --- |
| 武器 Hash | 3197270240 | 694500607 |
| 發行背景 | 2021 年琉璃寶庫回歸 | 2025 年「分集：異教」（Heresy）重發行 |
| release trait | releases.v520.season | releases.v820.season |
| 武器種類 | 電弧、能量欄、特殊彈藥霰彈槍 | 相同 |
| 內在特質 | 好戰外觀 | 好戰外觀 |
| 槍管、彈匣池 | 相同 | 相同 |
| 一般特長數量 | 第三欄 6 個、第四欄 6 個 | 第三欄 9 個、第四欄 9 個 |
| 本源特長 | 此定義無本源特長插槽內容 | 失時彈匣 |
| 鍛造 | 此定義無 recipeItemHash | recipeItemHash=3891407057，配方反向輸出 694500607 |
| 強化特長 | 兩個隨機特長池僅有一般特長 | 兩個池均有對應強化特長定義 |
| 收藏品 Hash | 2948791533 | 3929209202 |
| 官方來源文字 | 來源：「琉璃寶庫」掠奪任務 | 相同 |

精確 Hash、特長與數值來自本機官方 Manifest，版本見下方。「2021／2025」是結合 release trait 與 Bungie 官方歷史公告確認的版本身分：

- [Bungie 2021-05-27 TWAB](https://www.bungie.net/7/en/News/article/50388) 記錄琉璃寶庫於前一週末首次在 Destiny 2 開放，並嵌入 2021-05-22 官方首通公告。
- [Bungie 2025-01-30 TWID](https://www.bungie.net/7/en/News/article/twid-01-30-25) 的 Reprised Vault of Glass Weapons 段明確宣布：Heresy 上線時更新武器特長池，解鎖樣式後可以鍛造；同文確認 Heresy 於 2025-02-04 上線。

2025 公告證明該次重發行與鍛造功能；下列完整特長池則是專案目前快照中的資料，不把它當成 2025 上線當天的完整清單。

## 基礎數值

兩筆定義的 stats.stats 全部 16 個 statHash 與 value 完全相同；investmentStats 亦相同。可讀的主要面板值：

| 數值 | 兩版相同的值 |
| --- | --- |
| 命中 | 80 |
| 射程 | 31 |
| 穩定性 | 22 |
| 操作性 | 39 |
| 填裝速度 | 36 |
| 瞄準輔助 | 37 |
| 每分鐘發射量 | 55 |
| 彈匣 | 4 |
| 瞄準焦距 | 12 |
| 後座力方向 | 75 |

這是物品定義中的面板值，不等同玩家某一把帶有特定槍管、彈匣、特長與大師之作後的最終數值。

## 特長池差異

從各版本 socketEntries[3] 與 [4] 的 randomizedPlugSetHash 讀取。排除 crafting.recipes.empty_socket 佔位項目，按一般特長 Hash 去重；強化版另行辨識，不把它計成不同的一般特長。

| 特長欄位 | 兩版共有 | 僅舊版 | 僅重發行版 |
| --- | --- | --- | --- |
| 第三欄（特長一） | 倒流子彈、滑射 | 剩餘、堅毅不撓、自動填裝槍套、全自動扳機系統 | 威脅偵測器、威脅移除器、槍管巨蟒、致命拳師、不盡和諧、超充能彈匣、聚合充能 |
| 第四欄（特長二） | 左右連拳、首發射擊 | 爆破專家、狂熱、殺人旋風、斬殺武器 | 戰壕砲管、起伏風暴、元素珩磨、非常手段、伏特射擊、換檔、二元軌道 |

因此，滑射＋首發射擊在兩版定義中都存在；自動填裝槍套＋斬殺武器屬於這份快照中的舊版組合；槍管巨蟒＋左右連拳與帶伏特射擊的組合則可在重發行版定義中找到。

| 插槽 | 舊版 PlugSet Hash | 重發行版 PlugSet Hash |
| --- | --- | --- |
| 槍管 | 1187995957 | 1187995957 |
| 彈匣 | 3906615109 | 3906615109 |
| 特長一 | 2546560645 | 1619692038 |
| 特長二 | 2309736299 | 532396882 |

重發行版兩個特長池各包含 9 個一般、9 個強化，以及 1 個空插槽定義。這些是靜態定義中的選項，不能據此保證當前掉落管道或掉落機率。

## 本源特長與鍛造

重發行版 socketEntries[8].singleInitialItemHash=2589407652，對應「失時彈匣」（plugCategoryIdentifier=origins）。

官方繁中效果可概述為：使用此武器完成最後一擊會額外獲得超能力能量；超能力結束後，彈匣容量會暫時加倍並從儲備彈藥補彈。舊版對應位置的初始 Hash 為 0，沒有該本源特長。

此新版插槽的 reusablePlugSetHash=215 在快照中只列空的來源插槽，因此比較本源內容時需同時核對固定初始 plug，不能僅依該集合的空項目判定本源不存在。

鍛造關聯已雙向核對：

- 武器 694500607 的 inventory.recipeItemHash=3891407057。
- 配方 3891407057 的 crafting.outputItemHash=694500607。
- 配方的失敗條件包括「尚未解鎖樣式。」。

這只證明版本具備配方，不代表任何玩家已取得樣式。

## 失時版與其他同名資料

一般版兩筆的 isAdept 都是 false。「已知裁決（失時）」另外各有舊、新正式武器定義：

| 版本 | 一般版 | 失時版（isAdept=true） |
| --- | --- | --- |
| 舊版 | 3197270240 | 631439337 |
| 重發行版 | 694500607 | 851296754 |

官方 Manifest 還有名稱相同但 itemType=20 的資料、itemType=30 的配方，以及 itemType=19 的外觀 plug；它們不能全部視為另一把正式武器。

Hash 是一份定義的識別碼；官方名稱可以重複。Hash 的大小也不能用於判定版本新舊。官方欄位語意見 [Bungie DestinyInventoryItemDefinition schema](https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyInventoryItemDefinition.html)。

## 資料來源與查證範圍

- 本機官方版本：245114.26.10.13.2000-1-bnet.66137。
- 版本資訊：data/inspection/manifest.json。
- 官方 SQLite：data/inspection/world.sqlite，以 SQLite URI mode=ro 開啟；沒有修改官方資料庫。
- 同版本 [官方繁中 DestinyInventoryItemDefinition JSON](https://www.bungie.net/common/destiny2_content/json/zh-cht/DestinyInventoryItemDefinition-e677f6ea-2a1e-48d4-a8c8-700a39a62585.json) 的路徑取自該版本 metadata。
- 特長池讀 DestinyPlugSetDefinition，名稱、效果與 plug 類型讀 DestinyInventoryItemDefinition；來源文字讀各版本 collectibleHash 對應的 DestinyCollectibleDefinition。
- 沒有請求玩家帳號資料、讀取憑證或推論持有狀態。本次沒有核對最新線上 Manifest 版本，也沒有查證目前可否掉落。
- 本次為資料調查，沒有修改 bot 程式、模板或選版行為。
