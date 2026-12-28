# §7 資料模型 v1.1

2026-11-25，專案擁有者決定沿用當時 Alembic revision `0009` 的結構，保留歷史選票、分派紀錄及訂位資料。存取權與產品行為依 [PRD](spec.md) 驗收。

| v1.0 需求 | v1.1 儲存方式 |
| --- | --- |
| DB-POLLS | `polls` 記錄所屬旅程（`trip_id`）、發起者（`created_by`）與目前可編輯者（`editable_by`）。 |
| DB-POLL-ROUNDS | `poll_rounds` 以 `(poll_id, number)` 唯一識別每一輪，分別記錄投票類型、方式及截止時間。 |
| DB-POLL-OPTIONS | `poll_options` 以 `round_id` 關聯輪次，以 `created_by` 記錄提案者。同一輪的 `option_text` 不可重複。 |
| DB-TASK-LISTS | `tasks.scope` 區分共用與個人清單，個人清單依 `created_by` 分組。`task_assignees.state` 記錄各負責人的進度。 |
| DB-FLIGHTS | 機票預訂的 `bookings.kind` 為 `flight`，各航段依序存入 `segments[]`。 |
| DB-FLIGHT-PASSENGERS | 每個航段的 `passengers[]` 記錄乘客的成員 ID（`user_id`）、座位（`seat`）及行李（`baggage`）。 |
| DB-ACCOMMODATIONS | 每間住宿各有一筆 `bookings` 預訂，`kind` 為 `stay`。`stay` 保存住宿資料，`item_id` 可關聯行程項目。 |
| DB-ACCOMMODATION-GUESTS | `bookings.stay.guests[]` 保存住客的成員 ID。 |

新增至預訂的乘客或住客必須仍是旅程成員。成員退出後，既有預訂可保留其紀錄。

[資料庫契約](../backend/tests/test_contracts.py)驗證欄位、外鍵與唯一鍵。[投票與歷史輪次](../backend/tests/test_decisions.py)及[任務與預訂](../backend/tests/test_preparations.py)測試涵蓋讀寫、排序與權限。

## 投票提醒

[遷移 0011](../backend/migrations/versions/0011_poll_reminders.py) 在 `notification_preferences` 加入預設開啟的 `poll_reminders`。新表 `poll_reminders` 以 `(user_id, round_id)` 為主鍵，僅在手動提醒或成員標為已讀時保存狀態。刪除輪次會連同狀態清除。

讀取通知時，系統按目前輪次、成員資格、選票及截止時間產生提醒，無須排程。手動提醒以 `sent_at` 計算一小時的重送間隔。進入截止前 24 小時或再次收到手動提醒時，若最新提醒時間晚於 `read_at`，同一張卡片會再顯示未讀。詳見[投票提醒測試](../backend/tests/test_poll_reminders.py)。
