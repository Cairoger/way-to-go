# WayToGo 文件索引

| 想找的資料 | 從這裡開始 |
| --- | --- |
| 安裝、部署及執行測試 | [繁體中文](../README.tw.md) · [English](../README.md) |
| 產品需求與業務規則 | [需求規格與驗收標準](spec.md) |
| 資料表與實體關聯 | [資料模型對照](data_model.md) |

## 瀏覽器驗收

先依[開發與驗證](../README.tw.md#開發與驗證)安裝前後端依賴，再到 `frontend` 執行 `pnpm exec playwright install chromium`。

啟用後端虛擬環境後，從專案根目錄執行下列指令，驗證登入、邀請和多人協作。[驗收腳本](../backend/run_live_acceptance.py)會自動啟動獨立測試站，並建立臨時帳號和資料庫。

```sh
python backend/run_live_acceptance.py tests/live-preparations.spec.ts tests/live-collaboration.spec.ts
```

若要用 Chromium 驗證 Email 邀請與撤銷、旅伴間的行程即時同步、地圖服務失效時的顯示及投票提醒，請從專案根目錄執行以下指令。腳本會另建隔離的測試環境。

```sh
python backend/run_live_acceptance.py --browser chromium tests/live-planner-contracts.spec.ts tests/live-poll-reminders.spec.ts
```
