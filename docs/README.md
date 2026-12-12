# WayToGo 文件索引

| 想找的資料 | 從這裡開始 |
| --- | --- |
| 安裝、部署及執行測試 | [專案使用說明](../README.md) |
| 產品需求與業務規則 | [需求規格與驗收標準](spec.md) |
| 資料表與實體關聯 | [資料模型對照](data_model.md) |

## 瀏覽器驗收

先依[開發與驗證](../README.md#開發與驗證)安裝前後端依賴，再到 `frontend` 執行 `pnpm exec playwright install chromium`。

啟用後端虛擬環境後，從專案根目錄執行下列指令，驗證登入、邀請和多人協作。[驗收腳本](../backend/run_live_acceptance.py)會自動啟動獨立測試站，並建立臨時帳號和資料庫。

```sh
python backend/run_live_acceptance.py tests/live-preparations.spec.ts tests/live-collaboration.spec.ts
```
