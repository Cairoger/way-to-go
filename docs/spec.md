# WayToGo
## Product Requirements Document（PRD）& Software Requirements Specification（SRS）

**文件版本：** 1.0  
**建立日期：** 2026-11-19  
**文件狀態：** 正式需求基準初版  
**產品平台：** Responsive Web Application / PWA  
**開發方式：** 多人協作開發  
**部署原則：** Docker、自行部署、零付費外部服務

---

# 1. 產品概述（Product Overview）

## 1.1 產品定位

本系統是一個以多人共同決策與即時協作為核心的旅遊規劃平台，協助旅遊成員從旅程建立、景點蒐集、意見投票到每日行程安排，共同完成旅遊計畫。

產品主要服務 2–5 人的小型旅遊團體，包括朋友、家庭及情侶或伴侶。

2–5 人屬於主要設計與測試規模，而非系統硬性人數上限。

## 1.2 MVP 成功標準

Google 使用者可建立旅程，訪客可透過邀請加入。團體能在手機與電腦共同蒐集景點、投票及安排每日行程，無須手動重新整理。系統整合交通、住宿、任務與旅費。權限與衝突處理須保護每位成員的資料。團隊可用 Docker Compose 在本機啟動服務，無須付費平台。

---

# 2. 使用者與權限（Users & Permissions）

## 2.1 使用者身分

Google 使用者可建立及參與多個旅程，管理個人資料與通知偏好。訪客以暱稱和邀請加入，權限依旅程角色與第 3.1 節判定。

訪客清除瀏覽器資料或遺失有效 Session 時，可能無法直接恢復身分。系統應明確提示此限制，不提供不安全的暱稱認領機制。

## 2.2 旅程角色

每個旅程只有一位 Owner，其餘為 Member。

| 操作 | Owner | Member |
|---|---|---|
| 建立旅程 | 是 | 否 |
| 修改旅程基本設定 | 是 | 否 |
| 邀請及移除成員 | 是 | 否 |
| 管理邀請期限 | 是 | 否 |
| 轉移所有權 | 是 | 否 |
| 建立景點及行程 | 是 | 是 |
| 編輯目前有編輯權的景點或行程 | 是 | 是 |
| 移動目前有編輯權的行程項目 | 是 | 是 |
| 編輯或移動由其他成員持有編輯權的項目 | 否 | 否 |
| 接手退出或遭移除成員的景點及行程編輯權 | 是 | 否 |
| 參與及發起投票 | 是 | 是 |
| 手動提醒未投票者 | 是 | 否 |
| 新增留言 | 是 | 是 |
| 刪除自己的留言 | 是 | 是 |
| 刪除其他人的留言 | 是 | 否 |
| 封存及刪除旅程 | 是 | 否 |
| 自行退出旅程 | 須先轉移所有權 | 是 |

後端必須驗證所有操作，包括自動化請求。成員退出或遭移除時，立即撤銷旅程存取權。景點及行程保留原作者（`created_by`），離開者持有的編輯權（`editable_by`）移交給 Owner。私人附件仍依個別授權控管。詳見[退出與移除測試](../backend/tests/test_planning.py)。

---

# 3. 功能需求（Functional Requirements）

需求以 `FR` 編號管理。功能優先級分為 P0（MVP）、P1（第二階段）、P2（第三階段）。

## 3.1 帳號及身分驗證

**FR-AUTH-01 [P0]** 支援 Google OAuth / OpenID Connect 登入。

**FR-AUTH-02 [P0]** 訪客透過有效邀請，輸入暱稱後加入旅程。

**FR-AUTH-03 [P0]** 使用安全 Cookie Session，支援同一瀏覽器恢復登入狀態。

**FR-AUTH-04 [P1]** 訪客登入 Google 後，可將原有身分、旅程、投票與留言合併。

**FR-AUTH-05 [P0]** 訪客不得建立旅程。

**FR-AUTH-06 [P0]** Session 失效、登出或被撤銷時，立即失去受保護資源的存取權限。

## 3.2 旅程管理

- P0 · FR-TRIP-01、FR-TRIP-02、FR-TRIP-03　建立旅程只需名稱。目的地、日期、天數、封面、描述及主要幣別可稍後補上。系統記錄建立者與建立時間，成員可讀取旅程，Owner 可修改、封存或刪除。
- P0 · FR-TRIP-04、FR-TRIP-05　規劃順序由使用者決定。旅程狀態分為規劃中、已確認、旅遊中及已完成。完成後仍可編輯。詳見[旅程生命週期測試](../backend/tests/test_core.py)。
- P1 · FR-TRIP-06、FR-TRIP-07　封存只影響列表顯示，旅程狀態不變。刪除後先移入回收區，Owner 可在刪除後未滿 30 天時復原。滿 30 天後，旅程會從回收區消失，也無法再復原。詳見[邊界測試](../backend/tests/test_core.py)。
- P1 · FR-TRIP-08　複製旅程時保留景點、每日行程及關聯安排，排除原成員、邀請、投票、分帳、訂位代號與私人文件。詳見[旅程複本測試](../backend/tests/test_trip_copy.py)。

## 3.3 成員邀請

- P0 · FR-INV-01、FR-INV-02　可用邀請連結或邀請碼加入。QR Code 必須指向同一份連結。
- P1 · FR-INV-03　支援 Email 邀請。手動郵件只帶入這次產生的邀請，撤銷後移除郵件入口。詳見[邀請流程測試](../frontend/tests/live-planner-contracts.spec.ts)。
- P0 · FR-INV-04、FR-INV-05　邀請預設有效 7 天。Owner 可調整期限、撤銷邀請、重新產生連結及移除成員。邀請到期或撤銷後，該邀請立即失效，已加入的成員仍保有權限。
- P0 · FR-INV-06、FR-INV-07　取得有效邀請即可直接加入，無須 Owner 審核。同一人重複接受邀請只保留一筆成員紀錄。詳見[邀請測試](../backend/tests/test_core.py)與[QR Code 測試](../backend/tests/test_member_workflows.py)。

## 3.4 景點管理

**FR-PLACE-01 [P0]** 支援手動建立景點及地點搜尋。

**FR-PLACE-02 [P1]** 支援解析可識別的 Google Maps 地點連結，無法取得資料時允許手動補充。

- P0 · FR-PLACE-03、FR-PLACE-04　景點可記錄名稱、地址、座標、國家、城市、分類、標籤、停留時間、預估費用、營業時間、網站、照片及備註。系統保留建立者與修改紀錄。狀態分為必去、想去、備選及不考慮。外部資料無法免費合法取得時，允許手動輸入。
- P0 · FR-PLACE-05、FR-PLACE-06　同一景點可排入多天。從候選清單移除後，已排定的行程仍保留該景點。詳見[景點測試](../backend/tests/test_planning.py)。
- P0 · FR-PLACE-07　僅授權目前的編輯者修改或移除原始景點，見[版本與復原測試](../backend/tests/test_planning_extensions.py)。

## 3.5 每日行程管理

- P0 · FR-PLAN-01、FR-PLAN-02　未定日期時以 Day 1、Day 2 規劃，確認日期後依序對應實際日期。詳見[旅程測試](../backend/tests/test_core.py)和[每日行程測試](../backend/tests/test_planning.py)。
- P0 · FR-PLAN-03　可加入景點、餐飲、交通、住宿、航班及自訂活動。各類型對應[行程活動類型](../backend/app/planning.py)（`ItemType`）。
- P0 · FR-PLAN-04、FR-PLAN-05　成員只能拖曳自己有編輯權的項目，可在同日排序或跨日移動。其他項目可隨之重新排序，內容及版本維持不變。詳見[排序與權限測試](../backend/tests/test_planning.py)。
- P0 · FR-PLAN-06、FR-PLAN-07　可不指定時間，或只填開始時間。若再填結束時間或停留時間，兩者只能擇一。時間重疊時須警告並允許儲存。詳見[活動時間測試](../backend/tests/test_member_workflows.py)。
- P1 · FR-PLAN-08、FR-PLAN-09　重新排序後重算建議時間，保留其他成員手動設定的時間。依目的地的 IANA 時區換算並支援跨時區顯示。詳見[排程測試](../backend/tests/test_planning_extensions.py)。

## 3.6 即時多人協作

**FR-COLLAB-01 [P0]** 新增、修改及刪除行程後，其他在線成員立即收到更新。

**FR-COLLAB-02 [P0]** 顯示在線成員與正在編輯的項目。

**FR-COLLAB-03、FR-COLLAB-04 [P0]** 同一景點或活動一次只能由一個工作階段持有編輯鎖。鎖定預設有效 90 秒。原工作階段可在到期前續期，從續期時重新計算 90 秒。

**FR-COLLAB-05、FR-COLLAB-06 [P0]** 離線或離開編輯模式時允許釋放鎖定。鎖定到期後須重新取得。後端每次修改景點或活動時都要檢查編輯權、版本與鎖定，拒絕舊版本覆寫。詳見[編輯測試](../backend/tests/test_planning.py)。

**FR-COLLAB-07 [P0]** 即時連線中斷後，恢復連線時重新取得最新資料。

## 3.7 投票系統

**FR-VOTE-01 [P0]** 支援景點與日期的單選、多選投票。

**FR-VOTE-02 [P1]** 擴充評分投票及排序投票。

**FR-VOTE-03 [P0]** 所有旅程成員都能建立投票及補充候選選項。

**FR-VOTE-04 [P0]** 發起者可以修改、結束、刪除投票。持有投票編輯權的成員退出或遭移除時，由 Owner 接手。

**FR-VOTE-05 [P0]** 截止時間為選填；未設定時可保持開放。

- P0 · FR-VOTE-06、FR-VOTE-07　投票期間可查看及修改自己的選票，隱藏即時得票數與他人選擇。結束後向旅程成員公開得票統計及每人選擇。
- P0 · FR-VOTE-08、FR-VOTE-09　不設最低參與人數。零票時顯示「無結果」，平票可另開一輪重投。
- P0 · FR-VOTE-10　投票結果不會自動更動行程。有權新增行程的成員可手動採用勝出選項，保留原有項目。
- P1 · FR-VOTE-11　重開投票時建立新輪次，保留歷史結果與既有行程。詳見[投票測試](../backend/tests/test_decisions.py)。

有選票後，涉及公平性的規則變更須另開一輪。新增選項須提醒已投票成員檢視選票。

## 3.8 旅遊日期協調

**FR-DATE-01 [P1]** 支援單日及日期區間選擇。

**FR-DATE-02 [P1]** 成員可以標記可以、可能、不行。

**FR-DATE-03 [P1]** 統計共同可用日期並推薦重疊度較高的區間。

**FR-DATE-04 [P1]** 日期協調與正式日期投票分開。

**FR-DATE-05 [P1]** 日期確認後可套用至每日行程；再次修改時保留原有行程，必要的個別調整由使用者手動完成。

## 3.9 留言與討論

**FR-COMMENT-01 [P0]** 每個旅程具有共用討論區。

**FR-COMMENT-02 [P0]** 支援留言、回覆、編輯及刪除。

**FR-COMMENT-03 [P0]** 留言即時同步。

**FR-COMMENT-04 [P1]** 支援 @成員 提及通知。

**FR-COMMENT-05 [P2]** 支援留言圖片附件。

**FR-COMMENT-06 [P0]** Member 只能修改或刪除自己的留言；Owner 可以刪除任一留言。

## 3.10 任務管理

**FR-TASK-01 [P1]** 支援共用待辦與個人行前清單。

**FR-TASK-02 [P1]** 任務包含標題、描述、負責人、截止日期、優先程度及狀態。

**FR-TASK-03 [P1]** 一個任務可指定多個負責人。

**FR-TASK-04 [P1]** 只有負責人可以完成自己的任務。

**FR-TASK-05 [P1]** 任務可以關聯景點或行程項目。

**FR-TASK-06 [P2]** 支援重複任務與附件。

## 3.11 預算及多人分帳

**FR-FIN-01 [P1]** 支援旅程、個人及類別預算。

**FR-FIN-02 [P1]** 區分預估支出與實際支出。

**FR-FIN-03 [P1]** 支援多幣別及自動取得參考匯率。

**FR-FIN-04 [P1]** 超出預算時顯示警告，不阻止記帳。

**FR-FIN-05 [P1]** 分帳支援平均、自訂金額及比例分配。

**FR-FIN-06 [P1]** 一筆費用可以有多個付款人，且只由部分成員分攤。

**FR-FIN-07 [P1]** 提供淨額結算及轉帳次數較少的結算建議。

**FR-FIN-08 [P1]** 記錄未結清、部分結清及已結清狀態。

**FR-FIN-09 [P1]** 成員退出後，保留歷史財務資料。

**FR-FIN-10 [P1]** 不直接處理金流，不整合銀行或第三方支付。

所有金額採精確十進位計算，匯率換算須保存使用匯率及時間，並依幣別精度處理尾差。

## 3.12 交通與住宿資訊

- P1 · FR-BOOK-01、FR-BOOK-02　航班可含多個航段，每段可有不同乘客。記錄航空公司、班號、航廈、起降時間、座位、行李、價格與訂位資訊。
- P1 · FR-BOOK-03、FR-BOOK-04　可分別記錄多間住宿的入住與退房日期、房型、住客、費用及狀態。機票與住宿均可關聯每日行程。詳見[機票與住宿模型](../backend/app/preparations.py)。
- P1 · FR-BOOK-05　訂位代號僅限建立者與該筆預訂的旅客查看。座位及行李限建立者與該名乘客本人查看。私人文件依第 3.13 節授權。詳見[預訂測試](../backend/tests/test_preparations.py)。

**FR-BOOK-06 [P1]** 允許手動更新，並提供外部航班資訊或導航連結，不承諾免費即時航班追蹤。

## 3.13 文件與附件

**FR-FILE-01 [P2]** 支援常見圖片、PDF 與 Office 文件。

**FR-FILE-02 [P2]** 支援分類、預覽、下載與批次上傳。

**FR-FILE-03 [P2]** 檔案可關聯旅程、行程、任務或費用。

**FR-FILE-04、FR-FILE-05 [P2]** 成員管理自己的附件，私人附件僅限擁有者和獲授權的旅程成員讀取。刪除後先進入回收區，仍計入旅程配額。

**FR-FILE-06 [P2]** 預設每個檔案上限 10 MiB，每個旅程合計 500 MiB。部署時可依免費儲存空間調整 `FILE_MAX_BYTES` 與 `TRIP_FILE_QUOTA_BYTES`。詳見[附件測試](../backend/tests/test_files_recurrence.py)。

## 3.14 地圖、天氣、提醒與匯出

**FR-MAP-01 [P0]** 顯示景點地圖與不同類型的標記。

**FR-MAP-02 [P0]** 提供 Google Maps 搜尋及導航外部連結。

**FR-MAP-03 [P1]** 支援依行程順序顯示景點間連線，但不得將直線距離標示為實際道路路程。

**FR-MAP-04 [P2]** 實際交通路線、預估交通時間及路線最佳化，須有符合免費條件且可穩定使用的方案才能啟用。

**FR-WEATHER-01 [P1]** 顯示每日天氣、氣溫及降雨機率。

**FR-WEATHER-02 [P1]** 尚無預報時顯示「尚無可用天氣預報」。

**FR-NOTIFY-01 [P1]** 提供網站內通知紀錄、已讀狀態及通知偏好。

**FR-NOTIFY-02 [P1]** 支援符合瀏覽器條件的 Web Push。

**FR-NOTIFY-03 [P1]** Email 發送僅使用符合零付費條件的服務，否則改用手動郵件邀請或站內通知。

**FR-NOTIFY-04 [P1]** 投票提醒預設開啟，可獨立於討論提及通知關閉。截止前 24 小時內，仍未投票的旅程成員在通知中心可查看提醒、標為已讀及前往該投票。每輪僅顯示一則提醒。已投票、截止、關閉、刪除或失去旅程存取權時即移除。

**FR-NOTIFY-05 [P1]** 旅程擁有者可在通知中心或進行中的投票卡片確認送出站內提醒，包含未設定截止時間的投票。送出時重新檢查收件人，排除本人、已投票者、已離開者、關閉投票提醒者及同一輪一小時內已收到手動提醒者。只顯示人數，不列出成員或選票內容。投票提醒不使用瀏覽器推播或電子郵件。

**FR-PDF-01 [P1]** 提供每日行程 PDF 匯出，可選擇日期與詳細程度。

**FR-PDF-02 [P1]** PDF 預設排除訂位代號、私人文件及分帳細節。

**FR-OFFLINE-01 [P2]** PWA 可離線查看已儲存的行程文字、地址及基本資料。

**FR-OFFLINE-02 [P2]** 不提供離線編輯與離線多人資料合併。

**FR-HISTORY-01 [P1]** 記錄重要資料異動及原始操作者。

**FR-HISTORY-02 [P1]** 允許有權限的成員復原單筆資料，不提供整趟旅程資料庫時間回溯。

---

# 4. 關鍵業務規則（Business Rules）

| 編號 | 規則 |
|---|---|
| BR-001 | 每個旅程恰好有一位有效 Owner |
| BR-002 | Owner 退出前必須先轉移所有權 |
| BR-003 | 成員退出或遭移除後，立即撤銷其旅程存取權 |
| BR-004 | 移除候選景點不連帶刪除已排程項目 |
| BR-005 | 每一行程項目均需保留原作者與目前編輯權持有者 |
| BR-006 | 拖曳只允許移動自己具有編輯權的項目 |
| BR-007 | 編輯鎖定不取代後端授權及版本驗證 |
| BR-008 | 投票結果採用不能直接覆寫其他成員擁有的行程 |
| BR-009 | 投票重新開啟必須保留歷史輪次 |
| BR-010 | 不可因自動時間計算覆寫他人的手動時間 |
| BR-011 | 結算僅更新帳本，款項由成員自行支付（見 FR-FIN-10） |
| BR-012 | 封存、回收區與完成狀態必須分開管理 |
| BR-013 | 敏感附件按檔案逐一授權，旅程成員僅能讀取自己有權查看的私人文件 |
| BR-014 | 外部免費服務失效不能阻止使用者存取已保存的核心旅程資料 |

---

# 5. 非功能需求（Non-Functional Requirements）

## 5.1 效能

以下是 MVP 在 2–5 人測試場景下的驗收目標，不代表正式 SLA。

- 一般 API 請求 P95 回應時間低於 500 ms，不計外部 API 等待。
- 正常測試網路下，即時編輯事件的跨客戶端可見延遲 P95 低於 2 秒。
- 長時間開啟旅程頁面不得產生持續增加的重複 WebSocket 連線。
- 外部服務逾時應提供重試或降級，不得造成核心頁面無限載入。

## 5.2 安全性

- 公開部署使用 HTTPS。
- Session Cookie 使用 HttpOnly、Secure 及適當的 SameSite 設定。
- 登入及身分升級時更新 Session。
- OAuth 憑證與其他 Secrets 不得提交至 Git。
- 每次 API 及 WebSocket 操作均驗證身分與旅程權限。
- 對邀請、登入、搜尋與上傳進行 Rate Limiting。
- 預防 XSS、CSRF、SQL Injection 及未授權物件存取。
- 附件下載應經過權限驗證，並禁止任意檔案路徑存取。
- 紀錄敏感操作，但不在日誌保存 Session Token 或完整訂位代號。

## 5.3 可用性與相容性

- 支援桌面及手機 RWD。
- 優先支援主流 Chrome、Safari、Firefox、Edge 的近期正式版本。
- 主要操作需有清楚的載入、成功、失敗與衝突狀態。
- 表單驗證提供可理解的繁體中文訊息。
- 主要互動遵循 WCAG 2.2 AA 的適用要求。

## 5.4 備份與復原

- PostgreSQL 使用持久化 Volume。
- 正式部署環境預設每日資料庫備份、保留 7 天，容量不足時發出警示。
- 備份應存放在與正式資料分開的位置，並定期測試還原。
- 附件備份與資料庫備份須保持一致。
- 沒有額外備份裝置或儲存位置時，不宣稱系統具備完整災難復原能力。

## 5.5 零付費限制

- 不使用需綁定信用卡才能啟用的 API。
- 不依賴可自動超額扣款的服務。
- 不以短期試用金替代長期免費方案。
- 免費方案的流量、資料使用及授權限制必須遵守。
- 需要付費才能實作的功能不得暗中啟用，介面顯示「付費功能開發中」。
- 免費服務異常時，優先提供手動操作或外部連結。

---

# 6. 系統技術架構（System Architecture）

## 6.1 模組化單體

Next.js 前端透過 FastAPI 讀寫 PostgreSQL。後端須先成功提交資料庫交易，再透過 WebSocket 發布異動。提交失敗時，其他成員不應收到該筆更新。詳見[提交與發布順序](../backend/tests/test_commit_visibility.py)。

外部 API 以可替換、可停用的 Provider Adapter 封裝。介面採 shadcn/ui 元件模式。Leaflet 地圖須使用合規來源。

擴充[部署](../compose.yaml)到多實例前，先評估跨實例事件傳播是否需要 Redis 或訊息佇列。

## 6.2 即時協作

[編輯鎖與版本](../backend/tests/test_planning.py)及[五位成員的 WebSocket 同步與撤權](../backend/tests/test_core.py)由後端驗證。[行程同步](../frontend/tests/live-planner-contracts.spec.ts) · [斷線重連](../frontend/tests/live-collaboration.spec.ts)

---

# 7. 資料模型（Data Model）

[儲存決策與測試](data_model.md)對應八項 v1.1 核定差異。[CI](../.github/workflows/ci.yml) 比對 migration 與 ORM。旅程、成員帳號、行程日及活動使用 UUID 識別。時間戳記以 UTC 儲存，旅遊當地時間以 IANA 時區解讀及呈現。新增 migration 時依資料完整性與查詢需求設計限制條件和索引。

---

# 8. API 規格（API Contract）

[FastAPI](../backend/app/main.py) 在 `/openapi.json` 提供 REST 規格。前端透過型別化 Client 呼叫 API。

- 受保護端點須驗證 Session，旅程端點另驗成員資格。編輯請求須附版本或 `If-Match`，依端點規格提供。重要建立及財務寫入操作須支援冪等性。
- 未登入回傳 `401`，無權操作回傳 `403`，版本衝突回傳 `409`，編輯鎖被占用或已失效回傳 `423`。詳見[編輯測試](../backend/tests/test_planning.py)。
- 錯誤回應提供 `code`、`message` 及 `request_id`，其中 `request_id` 須與回應標頭 `X-Request-ID` 一致。詳見 [v1 契約測試](../backend/tests/test_contracts.py)。

---

# 9. MVP 範圍與開發里程碑

| 階段 | 完成條件 |
|---|---|
| 1 基礎 | 新開發者可依 README 啟動 Compose 服務，分支、PR、migration、檢查及測試流程可用。 |
| 2 帳號與旅程 | Google 使用者可建立旅程，透過連結、邀請碼或 QR Code 邀請訪客，成員列表與權限正確。 |
| 3 每日規劃 | 成員能安排多日行程，按權限排序及刪除，看到衝突、地圖標記與導航。 |
| 4 協作與決策 | 五個並行 Client 能共同規劃、投票及留言，不會遺失資料或遭未授權覆寫。 |
| 5 展示 | 通過 E2E、安全、RWD 與基本無障礙檢查。提供可重現的部署、API、架構、展示資料與已知限制。 |

MVP 穩定後再實作 P1、P2。

---

# 10. 核心驗收標準（Acceptance Criteria）

| 編號 | 測試情境 | 預期結果 | 驗證方式 |
|---|---|---|---|
| AC-001 | 訪客嘗試建立旅程 | 系統拒絕並提示 Google 登入 | [旅程與邀請](../backend/tests/test_core.py) |
| AC-002 | 訪客透過有效邀請加入 | 建立 Member 身分，重複加入不產生重複紀錄 | [旅程與邀請](../backend/tests/test_core.py) |
| AC-003 | 使用過期邀請加入 | 拒絕加入，既有成員不受影響 | [旅程與邀請](../backend/tests/test_core.py) |
| AC-004 | Member 未經授權修改他人的行程 | API 拒絕寫入 | [行程與權限](../backend/tests/test_planning.py) |
| AC-005 | Member 拖曳目前有編輯權的行程項目 | 移動成功，其他項目可隨之重新排序，內容及版本維持不變 | [行程與權限](../backend/tests/test_planning.py) |
| AC-006 | 從候選清單移除已排入行程的景點 | 每日行程仍保留該景點 | [行程與權限](../backend/tests/test_planning.py) |
| AC-007 | 兩位成員同時編輯同一項目 | 僅一人取得編輯鎖，其他人看到提示 | 雙人操作 |
| AC-008 | 編輯者異常斷線 | 鎖定逾時後可重新取得 | [行程與權限](../backend/tests/test_planning.py) |
| AC-009 | 使用舊版本更新資料 | API 回報版本衝突，不覆蓋最新資料 | [行程與權限](../backend/tests/test_planning.py) |
| AC-010 | 投票期間查看結果 | 只能查看自己的選票，不顯示他人選擇 | [投票](../backend/tests/test_decisions.py) |
| AC-011 | 投票結束後查看結果 | 顯示得票統計與個別成員選擇 | [投票](../backend/tests/test_decisions.py) |
| AC-012 | 投票平票 | 可建立新輪次，原始結果保留 | [投票](../backend/tests/test_decisions.py) |
| AC-013 | 已採用投票重新開啟 | 不自動修改既有行程 | [投票](../backend/tests/test_decisions.py) |
| AC-014 | Owner 嘗試修改其他成員的景點 | 未取得合法編輯權時遭拒絕 | [行程與權限](../backend/tests/test_planning.py)、[景點版本](../backend/tests/test_planning_extensions.py) |
| AC-015 | 成員退出旅程 | 歷史資料保留，存取權撤銷，景點及行程編輯權轉給 Owner | [行程與權限](../backend/tests/test_planning.py) |
| AC-016 | 時間重疊 | 顯示警告，但允許儲存 | [行程與權限](../backend/tests/test_planning.py)＋畫面驗收 |
| AC-017 | 地圖外部服務失敗 | 已保存景點及行程仍可讀取 | [離線地圖](../frontend/tests/live-planner-contracts.spec.ts) |
| AC-018 | 未授權讀取敏感附件 | 回傳權限錯誤，不洩露檔案 | [附件](../backend/tests/test_files_recurrence.py) |
| AC-019 | 超出預算 | 顯示警告，不阻止合法記帳 | [預算](../backend/tests/test_finance.py)＋畫面驗收 |
| AC-020 | 部署必要憑證缺失 | 服務明確回報設定錯誤，不使用不安全預設值 | 部署驗收 |

AC-007、AC-016、AC-017、AC-019 仍須在完整操作流程中確認提示與畫面結果。AC-020 在缺少必要憑證的部署環境中驗收。

其他規則可查閱[自動排程與手動時間](../backend/tests/test_planning_extensions.py)（BR-010）、[結算紀錄](../backend/tests/test_finance.py)（BR-011）和[封存、回收與完成狀態](../backend/tests/test_core.py)（BR-012）。

---

# 11. 明確不納入目前範圍的功能

為維持產品品質與可維護性，目前不實作：

- 旅遊社群、動態牆與公開貼文
- 商業訂房或機票購買
- 銀行轉帳及第三方支付
- AI 自動生成完整旅遊行程
- 離線編輯及多人離線同步衝突合併
- 自動下載完整離線地圖
- 依賴付費 API 的景點、道路交通及即時航班服務
- 原生 iOS / Android App
- 微服務架構及 Kubernetes

未來如有新增需求，需重新評估優先級、成本及與現有功能的關係。

---

# 12. 參考文件與實作依據

- [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started)
- [Google Places API Billing](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing/)
- [OpenStreetMap Tile Usage Policy](https://operations.osmfoundation.org/policies/tiles/)
- [Nominatim Usage Policy](https://operations.osmfoundation.org/policies/nominatim/)
- [Open-Meteo](https://open-meteo.com/)
- [Frankfurter Exchange Rate API](https://frankfurter.dev/)
- [Brevo Free Plan](https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan)
- [OWASP Session Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet)
- [Apple Web Push Documentation](https://developer.apple.com/documentation/usernotifications/sending-web-push-notifications-in-web-apps-and-browsers)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Next.js Documentation](https://nextjs.org/docs)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)

**文件結束：PRD / SRS v1.0**
