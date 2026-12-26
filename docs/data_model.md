# §7 資料模型對照 v1.1

2026-11-25，專案擁有者決定沿用既有結構（當時的 Alembic revision 為 `0009`），以保留歷史選票、分派紀錄及訂位資料。以下八個 v1.0 需求名稱對應核定的儲存方式。使用者可見行為及存取權仍依 [PRD 的 FR 與 BR](spec.md) 驗收。

| v1.0 驗收項 | v1.1 儲存方式 |
| --- | --- |
| DB-POLLS | `polls` 保存旅程與作者、編輯者，投票規則及截止時間屬於各輪。 |
| DB-POLL-ROUNDS | `poll_rounds` 以 `(poll_id, number)` 區分輪次。 |
| DB-POLL-OPTIONS | `poll_options` 的選項與作者屬於特定輪次，以 `round_id` 關聯。 |
| DB-TASK-LISTS | 共用及個人清單由 `tasks.scope` 區分，個人清單依 `created_by` 分組。各負責人的進度存於 `task_assignees`。 |
| DB-FLIGHTS | 航班為 `bookings.kind=flight`，各航段依序存於 `segments`。 |
| DB-FLIGHT-PASSENGERS | 各航段的 `passengers[]` 保存旅客的成員 ID、座位及行李。新增旅客須為本旅程成員。 |
| DB-ACCOMMODATIONS | 每間住宿為獨立的 `bookings.kind=stay` 預訂，住宿資料在 `stay`，並可關聯行程項目。 |
| DB-ACCOMMODATION-GUESTS | `bookings.stay.guests[]` 保存住宿成員 ID；變更住客時檢查旅程成員資格。 |

[投票輪次測試](../backend/tests/test_decisions.py)及[任務與訂位測試](../backend/tests/test_preparations.py)涵蓋讀寫、排序與權限。[CI](../.github/workflows/ci.yml)會將資料庫升到目前的 migration head，並與 ORM 模型比對。

## 投票提醒

[遷移 0011](../backend/migrations/versions/0011_poll_reminders.py) 在 `notification_preferences` 加入預設開啟的 `poll_reminders`。新表 `poll_reminders` 以 `(user_id, round_id)` 為主鍵，僅在手動提醒或成員標為已讀時保存狀態。刪除輪次會連同狀態清除。

讀取通知時，系統按目前輪次、成員資格、選票及截止時間產生提醒，無須排程。手動提醒以 `sent_at` 計算一小時的重送間隔。進入截止前 24 小時或再次收到手動提醒時，若最新提醒時間晚於 `read_at`，同一張卡片會再顯示未讀。詳見[投票提醒測試](../backend/tests/test_poll_reminders.py)。
