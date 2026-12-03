# WayToGo 旅伴手札

[English](README.en.md)

WayToGo 讓旅伴一起排每日行程、投票選景點、記錄開銷和分帳。所有人都用瀏覽器操作。

**收到旅伴的邀請了嗎？** 如果旅伴已經架好網站，直接開啟邀請連結，輸入暱稱，再按 **加入旅程**。如果拿到的是邀請碼，到對方的 WayToGo 網站按 **輸入邀請碼**。想在自己的電腦建立旅程，請從下面開始。

## 在本機啟動

### 1. 準備兩個工具

- **Docker Desktop** 用來執行 WayToGo。依你的系統安裝，安裝後開啟程式，等到 Docker 引擎開始執行。 [Windows 安裝說明](https://docs.docker.com/desktop/setup/install/windows-install/) · [macOS 安裝說明](https://docs.docker.com/desktop/setup/install/mac-install/) · [Linux 安裝說明](https://docs.docker.com/desktop/setup/install/linux/)
- **Python 3** 用來產生第一次啟動所需的設定和帳號。電腦已有 Python 3 就可以沿用。 [下載 Python 3](https://www.python.org/downloads/)

### 2. 下載 WayToGo，開啟指令視窗

1. 到專案頁按綠色的 **Code**，選 **Download ZIP**。 [WayToGo 專案頁](https://github.com/Cairoger/way-to-go)
2. 解壓縮下載的 ZIP。Windows 可以按右鍵選 **解壓縮全部**，macOS 可以點兩下 ZIP。打開解壓縮後的資料夾，直到看見 `compose.yaml`、`backend` 和 `frontend`。
3. 在這個資料夾開啟「終端機」，也就是輸入指令的視窗。依你的系統操作。

   | 系統 | 怎麼開 |
   | --- | --- |
   | Windows | 在檔案總管上方的網址列輸入 `powershell`，按 Enter。 |
   | macOS | 按 Command + 空白鍵，搜尋並開啟「終端機」。輸入 `cd`，按一下空白鍵，把含有 `compose.yaml` 的資料夾從 Finder 拖進終端機，再按 Return。 |
   | Linux | 在檔案管理員內，於該資料夾的空白處按右鍵，選「在終端機開啟」。也可以在終端機用 `cd` 切換到該資料夾。 |

### 3. 建立本機帳號，啟動網站

只在第一次安裝時，執行自己系統對應的兩行指令。每次複製一行，貼到剛開好的終端機，按 Enter。

**Windows（PowerShell）**

```powershell
py -3 deploy/init_env.py
py -3 deploy/create_test_login.py
```

**macOS 或 Linux**

```sh
python3 deploy/init_env.py
python3 deploy/create_test_login.py
```

第一行會建立設定檔 `.env`。第二行會顯示帳號 `tester` 和隨機密碼，請立刻把密碼存到密碼管理工具。下次登入仍用這組帳密。第一行輸出提到的 Google 登入是選用功能。

接著，所有系統都在同一個視窗執行這一行。第一次會透過網路下載並建置程式，請等到終端機可以再次輸入指令。

```sh
docker compose up -d --build --wait
```

在同一台電腦用瀏覽器開啟 **[http://localhost:3000](http://localhost:3000)**。看到「旅程總覽」就可以開始使用。

## 建立第一趟旅程

想先看看成品，可以在登入前按首頁的 **翻開旅程手札**，點 **Day 1**、**Day 2** 翻閱唯讀示範，再按 **旅程總覽** 回到首頁。

1. 按 **建立旅程**。在登入視窗找到 **本機測試帳號**，輸入 `tester` 和剛保存的密碼，按 **使用測試帳號登入**。
2. 在 **旅程名稱** 輸入「台南週末遊」，按 **建立旅程**。日期可以之後再決定。
3. 在 **每日行程** 的第一天按 **新增活動**。在 **活動名稱** 輸入「台南車站集合」，按 **儲存活動**。你會在第一天的行程表看到這筆活動。

<details>
<summary>查看「旅程總覽」的畫面</summary>

![WayToGo 旅程總覽，顯示建立旅程按鈕和示範手札](docs/assets/workspace.webp)

</details>

### 邀請一位旅伴

1. 在剛建立的旅程中，點 **旅伴** → **產生邀請** → **複製連結**。
2. 在同一台電腦開一個無痕或私密瀏覽視窗，貼上連結。輸入另一個暱稱，按 **加入旅程**。從這個視窗也能看到「台南車站集合」。

`localhost` 指的是目前使用的這台電腦。要讓朋友用自己的手機或電腦加入，需要先將 WayToGo 部署到大家都能連到的 HTTPS 網址，再從該站產生邀請。

### 接下來可以做什麼

| 你想做的事 | 到哪裡操作 |
| --- | --- |
| 決定去哪裡、何時出發 | 在 **候選景點** 收藏地點，在 **日期協調** 標記有空的日子，或到 **投票** 讓大家表決。 |
| 整理訂位、行李和費用 | 在 **交通與住宿** 記錄預訂，用 **行前清單** 分配任務，在 **預算與分帳** 記錄誰先付款、誰要分攤。 |
| 斷網時查看行程 | 在 **每日行程** 展開 **離線閱讀**，按 **儲存離線旅程**。出發前可在同一處更新，登出會清除這個帳號的離線副本。 |

## 停止與下次開啟

在含有 `compose.yaml` 的資料夾執行。停止後，已儲存的旅程會保留。

| 你想做的事 | 指令 |
| --- | --- |
| 停止 WayToGo | `docker compose down` |
| 下次繼續使用 | 先開啟 Docker Desktop，再執行 `docker compose up -d --wait`，然後回到 [旅程總覽](http://localhost:3000)。 |

## 遇到問題時

| 你看到的情況 | 可以怎麼做 |
| --- | --- |
| 找不到 `py`、`python3` 或 `docker` | 確認第 1 步的工具已安裝，重新開啟終端機。在 Windows 執行 `py -3 --version`，在 macOS 或 Linux 執行 `python3 --version`，應顯示 Python 3 的版本。用 `docker compose version` 確認 Docker Compose 已安裝。 |
| 找不到 `deploy/init_env.py`，或出現 `no configuration file provided` | 回到解壓縮後能看見 `compose.yaml` 的資料夾，依第 2 步在該處開啟終端機。 |
| 顯示 `.env already exists` 或「測試帳號已設定」 | 代表那一步已經完成。保留現有設定與密碼，接著執行下一步。 |
| Docker 無法連線，或瀏覽器打不開首頁 | 開啟 Docker Desktop，等引擎啟動，再執行 `docker compose up -d --build --wait`。若指令失敗，執行 `docker compose ps -a` 查看各服務狀態，再用 `docker compose logs --tail=50 db api frontend web` 查看原因。 |
| 顯示 `port is already allocated` 或 `address already in use` | 連接埠 3000 已被占用。可在 `.env` 將 `HTTP_PORT` 改成 `3001`、`PUBLIC_ORIGIN` 改成 `http://localhost:3001`，再次執行啟動指令，再開啟新網址。 |

## 部署與備份

### Google 登入

本機使用 `tester` 即可建立旅程。要開放 Google 登入，在 Google Cloud 建立「網頁應用程式」OAuth 用戶端，將 `http://localhost:3000/api/v1/auth/google/callback` 加入授權重新導向 URI，並在 `.env` 填入 `GOOGLE_CLIENT_ID` 和 `GOOGLE_CLIENT_SECRET`。公開站台請將 URI 開頭改為實際 HTTPS 網址。套用設定時，依上方步驟停止並重新啟動網站。 [Google 登入設定說明](https://developers.google.com/identity/openid-connect/openid-connect)

<details>
<summary>管理公開網址、備份與選用推播</summary>

- **公開網址**　將 `PUBLIC_ORIGIN` 設為實際 HTTPS 網址，由反向代理將連線轉送到 WayToGo 並支援 WebSocket。預設只在 `127.0.0.1:3000` 接收連線。本機測試帳號只在本機 HTTP 網址啟用。
- **備份**　旅程和附件存於 PostgreSQL。備份服務啟動時及每隔 24 小時把檔案寫入 `backups/`，成功後清理超過七天的備份。可將 `BACKUP_DIR` 指向另一個儲存裝置，並另行安全保存 `.env` 和固定的 `INVITATION_SIGNING_KEY`（若有設定）。用 `docker compose logs restore-drill` 查看還原演練結果。
- **瀏覽器推播**　在已啟動的站台執行下方指令，把輸出私密保存為 `.env` 的 `VAPID_PRIVATE_KEY`。將 `VAPID_SUBJECT` 設為維護者的 `mailto:` 聯絡信箱，再停止並重新啟動網站。使用者可在通知中心按 **啟用這台裝置的推播**。

```sh
docker compose exec api python -c "import base64; from cryptography.hazmat.primitives.asymmetric import ec; print(base64.urlsafe_b64encode(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, 'big')).rstrip(b'=').decode())"
```

其他設定（含附件大小、地點搜尋、天氣和匯率服務）列於 [設定範本](.env.example)。

</details>

## 開發與驗證

<details>
<summary>從原始碼啟動前後端、執行測試</summary>

以下範例使用 macOS 或 Linux 終端機、Python 3.12、Node.js 24 和 `pnpm@11.25.0`。先停止佔用 3000 埠的本機站台。在專案資料夾開兩個終端機視窗。

第一個視窗啟動 FastAPI 和獨立的 SQLite 開發資料庫。

```sh
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export DATABASE_URL=sqlite:///./dev.db
export PUBLIC_ORIGIN=http://localhost:3000
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

第二個視窗啟動 Next.js。

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

瀏覽器開啟 `http://localhost:3000`。前端將 API 和 WebSocket 轉送到 8000 埠，登入設定也須傳給後端程序。

- 後端檢查可在已啟用虛擬環境的 `backend` 執行 `python -m pytest -q`、`alembic check`、`ruff check .`。前端可在 `frontend` 執行 `pnpm typecheck`、`pnpm lint`、`pnpm format:check`、`pnpm test` 和 `pnpm build`。
- 瀏覽器測試請使用獨立測試站。如何重跑實際登入、雙人協作等情境，見 [驗收與重跑指引](docs/reviews/review-fixes.md)。
- Docker 站台可用瀏覽器查看 [API 文件](http://localhost:3000/docs) 和 [健康檢查](http://localhost:3000/health)。正常時健康檢查會顯示 `{"status":"ok"}`。

</details>

[文件索引與驗收紀錄](docs/README.md) · [需求規格](docs/spec.md) · [資料模型](docs/data-model.md)
