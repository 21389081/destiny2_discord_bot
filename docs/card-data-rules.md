# 卡片資料規則

這份文件描述目前 `/鍛造` 與 `/催化` 必須維持的判定與顯示行為。原始 Bungie JSON 使用官方欄位名稱；轉成卡片模型後使用 snake_case，定義位於 `src/destiny_bot/models.py`。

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
