# 官方 Manifest 資料驗證紀錄

驗證日期：2026-11-16（Asia/Taipei）。
Manifest 版本：245114.26.10.13.2000-1-bnet.66137。
目標：驗證官方資料是否支援武器基本資訊、Perk Pool 與官方取得來源。使用者已指定停在 Postman 資料驗證，且只列官方提供的資料。

## 結果

Postman CLI 真實執行：7 個請求、63 個斷言，全部通過，退出碼 0。
同版本 SQLite：quick_check 為 ok，1,277 項資料交叉核對通過。
JSON 與 SQLite 是同一個官方資料來源的不同格式；相互吻合不等於獨立確認遊戲當前掉落規則。

| 樣本 | Hash | 主要特點插槽的結果 |
| --- | --- | --- |
| 宿命使者 | 2171478765 | 兩個插槽各 6 個一般隨機候選 |
| 無名的午夜 | 996109059 | 兩個插槽各 12 個一般候選與 12 個強化選項 |
| 已知裁決（失時） | 631439337 | 兩個插槽各 6 個一般隨機候選 |
| 黑桃A | 347366834 | 固定特點螢火蟲；沒有隨機 Plug Set |
| 阿米特AR2 | 2119346509 | 兩個插槽各 7 個一般候選與 7 個強化選項 |
| 叛徒的命運 | 2683682447 | 舊版劍樣本，無 collectibleHash；輸出省略 officialSource |

一般隨機候選指 randomizedPlugSetHash 的項目，且 currentlyCanRoll=true、不是依本次繁中類型標記辨識的強化選項。
這是 Manifest 的分類結果，不額外推測目前掉落情況。每個選項保留原始 Hash、類型、tier、集合來源、currentlyCanRoll 與 craftingRequirements，方便核對。

宿命使者這個 Hash 的兩組特點為：

- 倒流子彈、殺人旋風、專注視野、滲透、刨除、爆炸彈頭。
- 風暴之眼、擊殺彈匣、狂熱、首發射擊、腎上腺素成癮者、螢火蟲。

官方來源文字為「來源：『琉璃寶庫』掠奪任務」（JSON 保留官方原文字形與標點）。

## 與交接文件相比，實測補充

1. 官方繁中武器名稱是「宿命使者」，不是交接範例的「命運使者」。
2. 官方 .content 下載內容是 ZIP；本次解壓後 SQLite 為 358,985,728 bytes。Inventory 表欄位為 id INTEGER、json BLOB，JSON 可正常解析繁中。
3. SQLite id 是 signed 32-bit，JSON Hash 是 uint32。例如宿命使者 2171478765 對應 SQL id -2123488531。查詢需轉換。
4. 宿命使者的兩個主要 Plug Set 各有 7 筆，但各有一筆重複 Hash；去重後各 6 個。
5. 阿米特AR2 的隨機 Plug Set 含一般、強化與 crafting.recipes.empty_socket 空插槽，不能直接把全陣列當作一般隨機池。
6. 實測也出現官方類型「強化槍管」「強化彈匣」，因此依繁中類型以「強化」開頭的選項另外標記；這是樣本解析規則，不是官方提供的 enhanced 布林欄位。
7. 部分武器使用 reusablePlugSetHash，或具有 initial／socketReusable 選項；這些保留來源，但不標成隨機掉落。
8. 最初 Python 請求曾免金鑰收到 Manifest；Postman 實測則回傳 ErrorCode 2102。正式 Collection 使用 X-API-Key，不依賴免金鑰行為。
9. 未初始化 Git，也未設定 GitHub remote，這次未建立 Issue 或提交程式碼。

## 範圍與輸出規則

- 只使用 Bungie 官方 Manifest；缺少官方來源時不建立 officialSource，不補入替代文字或第三方資訊。
- socketCategoryHash 的武器特長與內在特質分類，加上 Plug category 判斷選取插槽；沒有假設固定 socket index 是第三／第四欄。
- JSON 的 sockets.index 只是原始插槽位置。每個插槽保留 socketTypeHash、類別與集合來源。
- 未認得、隱藏或不屬於測試範圍的插槽記錄於 excludedSockets；異類 Plug 記錄於 excludedOptions，未靜默混入。
- classification、enhanced、evidence、排除理由屬驗證工具的衍生標記；名稱、描述、圖示、類型、Hash、集合關聯與來源文字才是官方原始資料。
- 沒有加入掉落關卡、機率、當前能否取得、玩家實際持有 Perk 等官方靜態資料未能確認的內容。
- 尚未驗證所有武器、催化劑等其他插槽，以及未提供初始 Plug 的武器。這份 Collection 不是全遊戲的完整 Perk 解析器。
- 沒有 Discord、OAuth、模糊搜尋、英文回退、衍生搜尋索引或定時更新功能。

## 官方參考

- https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyItemSocketEntryDefinition.html
- https://bungie-net.github.io/multi/schema_Destiny-Definitions-Sockets-DestinyPlugSetDefinition.html
- https://bungie-net.github.io/multi/schema_Destiny-Definitions-DestinyItemSocketEntryPlugItemRandomizedDefinition.html
- https://www.bungie.net/Platform/Destiny2/Manifest/

可重跑的斷言在 postman/destiny-validation.postman_collection.json，驗證報告在 reports/weapon-validation.json 和 reports/sqlite-cross-check.json。

