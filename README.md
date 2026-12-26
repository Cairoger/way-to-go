# WayToGo

[English](README.en.md)

WayToGo 讓旅伴一起排每日行程、投票選景點、記錄開銷和分帳。所有人都用瀏覽器操作。

**收到旅伴的邀請了嗎？** 如果旅伴已經架好網站，直接開啟邀請連結，依提示填寫暱稱，再按 **加入旅程**。如果拿到的是邀請碼，到對方的 WayToGo 網站，在選單按 **輸入邀請碼**。想在自己的電腦建立旅程，請從下面開始。

## 在本機啟動

### 1. 準備兩個工具

- **Docker Desktop** 用來執行 WayToGo。依你的系統安裝，安裝後開啟程式，等到 Docker 引擎開始執行。 [Windows 安裝說明](https://docs.docker.com/desktop/setup/install/windows-install/) · [macOS 安裝說明](https://docs.docker.com/desktop/setup/install/mac-install/) · [Linux 安裝說明](https://docs.docker.com/desktop/setup/install/linux/)
- **Python 3** 用來產生第一次啟動所需的設定和帳號。電腦已有 Python 3 就可以沿用。Linux 也可從系統的軟體管理工具安裝 `python3`。 [下載 Python 3](https://www.python.org/downloads/)

### 2. 下載 WayToGo，開啟指令視窗

1. 到專案頁按綠色的 **Code**，選 **Download ZIP**。 [WayToGo 專案頁](https://github.com/Cairoger/way-to-go)
2. 解壓縮下載的 ZIP。Windows 可以按右鍵選 **解壓縮全部**，macOS 可以點兩下 ZIP，Linux 可以按右鍵選擇解壓縮。打開解壓縮後的資料夾，直到看見 `compose.yaml`、`backend` 和 `frontend`。
3. 在這個資料夾開啟「終端機」，也就是輸入指令的視窗。依你的系統操作。

   | 系統 | 怎麼開 |
   | --- | --- |
   | Windows | 在檔案總管上方的網址列輸入 `powershell`，按 Enter。 |
   | macOS | 按 Command + 空白鍵，搜尋並開啟「終端機」。輸入 `cd`，按一下空白鍵，把含有 `compose.yaml` 的資料夾從 Finder 拖進終端機，再按 Return。 |
   | Linux | 在檔案管理員內，於該資料夾的空白處按右鍵，選「在終端機開啟」。若選單沒有這一項，按 Ctrl + L 再按 Ctrl + C 複製資料夾的完整路徑。在終端機輸入 `cd`、一個空白和雙引號，貼上路徑後補上雙引號並按 Enter。例如 `cd "/home/alex/Travel Projects/way-to-go-main"`。 |

### 3. 建立本機帳號，啟動網站

只在第一次安裝時，執行自己系統對應的兩行指令。每次複製一行，貼到剛開好的終端機，按 Enter。

**Windows（PowerShell）**

在 PowerShell 先執行 `py -3 --version`。若顯示 Python 3 的版本號，就執行以下兩行。

```powershell
py -3 deploy/init_env.py
py -3 deploy/create_test_login.py
```

若 `py -3 --version` 無法顯示 Python 3 的版本號，改試 `python --version`。如果這次顯示 Python 3，就用以下兩行。

```powershell
python deploy/init_env.py
python deploy/create_test_login.py
```

若兩個指令都找不到 Python 3，請先啟用已安裝的 Python 3 環境，或依第 1 步安裝後重新開啟 PowerShell。

**macOS 或 Linux**

```sh
python3 deploy/init_env.py
python3 deploy/create_test_login.py
```

第一行會建立設定檔 `.env`。第二行會顯示帳號 `tester` 和隨機密碼，密碼只會顯示這一次，請存到密碼管理工具。下次登入仍用這組帳密。第一行輸出提到的 Google 登入是選用功能。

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

`localhost` 指的是目前使用的這台電腦。如果在另一台伺服器全新架站，新站台會有自己的資料庫，本機練習的旅程會留在這台電腦。打算和朋友共用的旅程，請先架好大家都能連到的 HTTPS 站台，再到該站建立旅程、產生邀請。[跨裝置邀請設定](#跨裝置邀請)

### 接下來可以做什麼

| 你想做的事 | 到哪裡操作 |
| --- | --- |
| 決定去哪裡、何時出發 | 在 **候選景點** 收藏地點，在 **日期協調** 標記有空的日子，或到 **投票** 讓大家表決。 |
| 查看投票提醒 | 點右上角的鈴鐺。截止前 24 小時內，尚未投票的成員會在 **通知中心** 看到提醒。點 **前往投票** 可直接開啟該投票，投票後提醒就會消失。可在 **通知偏好** 關閉。 |
| 提醒未投票的旅伴 | 旅程擁有者可在 **通知中心 → 提醒管理** 查看可提醒人數，或從投票卡片按 **提醒未投票者** 並確認送出。提醒只送到站內，同一輪每人每小時最多收到一次手動提醒。 |
| 整理訂位、行李和費用 | 在 **交通與住宿** 記錄預訂，用 **行前清單** 分配任務，在 **預算與分帳** 記錄誰先付款、誰要分攤。 |
| 斷網時查看行程 | 在旅程頁面展開 **離線閱讀**，按 **儲存離線旅程**。出發前可在同一處更新，登出會清除這個帳號的離線副本。 |

## 停止與下次開啟

回到原本安裝 WayToGo、含有 `compose.yaml` 的資料夾。在自己的電腦上先開啟 Docker Desktop。管理 Ubuntu 伺服器時，先用 SSH 登入再進入該資料夾。停止網站後，已儲存的旅程會保留。

| 你想做的事 | 本機（Docker Desktop） | Ubuntu 伺服器（Docker Engine） |
| --- | --- | --- |
| 停止 WayToGo | `docker compose down` | `sudo docker compose down` |
| 下次繼續使用 | `docker compose up -d --wait` | `sudo docker compose up -d --wait` |

重新啟動後，開啟上次成功使用的網址。本機預設是 [http://localhost:3000](http://localhost:3000)，公開站台則使用自己的 HTTPS 網址。

## 遇到問題時

下表提到的 `.env` 和 `compose.yaml` 在同一個資料夾。macOS 的 Finder 可按 Command + Shift + 句點（`.`）顯示隱藏檔，Linux 的檔案管理員通常可按 Ctrl + H。在 Windows 可以直接於該資料夾的 PowerShell 輸入 `notepad .env` 開啟。

| 你看到的情況 | 可以怎麼做 |
| --- | --- |
| 找不到 `py`、`python3` 或 `docker` | 確認第 1 步的工具已安裝，重新開啟終端機。在 Windows 執行 `py -3 --version` 或 `python --version`，在 macOS 或 Linux 執行 `python3 --version`，應顯示 Python 3 的版本。用 `docker compose version` 確認 Docker Compose 已安裝。 |
| 找不到 `deploy/init_env.py`，或出現 `no configuration file provided` | 回到解壓縮後能看見 `compose.yaml` 的資料夾，依第 2 步在該處開啟終端機。 |
| 顯示 `.env already exists` 或「測試帳號已設定」 | 代表那一步已經完成。保留現有設定與密碼，接著執行下一步。 |
| 登入視窗沒有「本機測試帳號」 | 用本機網址開啟網站。若之前略過建立帳號，補跑第 3 步的第二行，然後停止並重新啟動 WayToGo。 |
| 忘了 `tester` 密碼 | 停止網站，用文字編輯器開啟 `.env`，只清空 `LOCAL_TEST_USERNAME` 和 `LOCAL_TEST_PASSWORD_HASH` 等號後的值。儲存後，執行第 3 步的第二行產生新密碼，再啟動網站。 |
| Docker 無法連線，或瀏覽器打不開首頁 | 開啟 Docker Desktop，等引擎啟動，再執行 `docker compose up -d --build --wait`。若指令失敗，執行 `docker compose ps -a` 查看各服務狀態，再用 `docker compose logs --tail=50 db api frontend web` 查看原因。 |
| 顯示 `port is already allocated` 或 `address already in use` | 連接埠 3000 已被占用。可在 `.env` 將 `HTTP_PORT` 改成 `3001`、`PUBLIC_ORIGIN` 改成 `http://localhost:3001`，再次執行啟動指令，再開啟新網址。 |

## 部署與備份

### Google 登入

本機使用 `tester` 即可建立旅程。要開放 Google 登入，在 Google Cloud 建立「網頁應用程式」OAuth 用戶端，將 `http://localhost:3000/api/v1/auth/google/callback` 加入授權重新導向 URI，並在 `.env` 填入 `GOOGLE_CLIENT_ID` 和 `GOOGLE_CLIENT_SECRET`。若改過連接埠，請換成實際使用的埠號。公開站台請將 URI 開頭改為實際 HTTPS 網址。套用設定時，請依上方「停止與下次開啟」表格，選用對應環境的指令。 [Google 登入設定說明](https://developers.google.com/identity/openid-connect/openid-connect)

### 跨裝置邀請

<details>
<summary>在 Ubuntu 伺服器上建立能從手機開啟的 HTTPS 網址</summary>

以下範例使用一台有公開 IP 的 Ubuntu 伺服器，以及一個你可以管理的網域。請把範例中的 `trips.example.com` 全部換成自己的網域。

1. **讓網域連到伺服器。** 到網域管理頁新增 `A` 記錄，指向伺服器的公開 IPv4 位址。在主機和雲端防火牆允許連入 TCP 80、443，讓 Caddy 可以接收連線並自動取得 HTTPS 憑證。 [Caddy 的 HTTPS 條件](https://caddyserver.com/docs/automatic-https#overview)
2. **在伺服器下載 WayToGo。** 用 SSH 登入 Ubuntu，依官方步驟安裝 Docker Engine 和 Compose 外掛。首次安裝時，在 SSH 視窗逐行執行下列指令。`git clone` 會下載並展開專案到 `way-to-go` 資料夾。 [Ubuntu 的 Docker 安裝步驟](https://docs.docker.com/engine/install/ubuntu/)

   ```sh
   sudo apt update
   sudo apt install git python3 nano
   git clone --depth 1 https://github.com/Cairoger/way-to-go.git way-to-go
   cd way-to-go
   ```

   在這個資料夾會看到 `compose.yaml`。首次設定請執行 `python3 deploy/init_env.py`。用 `nano .env` 將 `PUBLIC_ORIGIN` 改為 `https://trips.example.com`，確認 `BIND_ADDRESS=127.0.0.1`、`HTTP_PORT=3000`。在 nano 按 Ctrl + O、Enter 儲存，再按 Ctrl + X 離開。
3. **設定旅程建立者的登入。** 依上方 Google 登入步驟，把 `https://trips.example.com/api/v1/auth/google/callback` 登記為授權重新導向 URI，在 `.env` 填入 Google 用戶端 ID 和密鑰。若外部 OAuth 應用程式仍在測試階段，將建立旅程的 Google 帳號加入測試使用者。儲存後執行 `sudo docker compose up -d --build --wait`。 [Google 同意畫面與測試使用者](https://developers.google.com/workspace/guides/configure-oauth-consent)
4. **讓 Caddy 將 HTTPS 連線轉給 WayToGo。** 在同一台伺服器依官方 Ubuntu 套件說明安裝 Caddy。用 `sudo nano /etc/caddy/Caddyfile` 加入下方區塊。若 WayToGo 用另一個連接埠，把 `3000` 換成 `HTTP_PORT` 的值。[安裝 Caddy](https://caddyserver.com/docs/install#debian-ubuntu-raspbian) · [反向代理教學](https://caddyserver.com/docs/quick-starts/reverse-proxy)

   ```caddyfile
   trips.example.com {
       reverse_proxy 127.0.0.1:3000
   }
   ```

5. **套用設定。** 執行 `sudo caddy validate --config /etc/caddy/Caddyfile`。確認設定有效後執行 `sudo systemctl reload caddy`。 [管理 Caddy 服務](https://caddyserver.com/docs/running)
6. **用手機驗證。** 在電腦用新的 HTTPS 網址開啟首頁，按 **建立旅程** → **使用 Google 登入**，建立旅程和第一個活動，再到 **旅伴** 產生新邀請。把連結傳到手機，切換到行動網路後開啟，輸入暱稱並按 **加入旅程**。手機看得到剛才的活動，就完成了。

</details>

<details>
<summary>管理備份、可編輯的範例與選用推播</summary>

若你依上方 Ubuntu 伺服器範例安裝，以下的 `docker compose` 指令同樣要在前面加上 `sudo`。

- **備份**　旅程和附件存於 PostgreSQL。備份服務啟動時及每隔 24 小時把檔案寫入 `backups/`，成功後清理超過七天的備份。可將 `BACKUP_DIR` 指向另一個儲存裝置，並另行安全保存 `.env` 和固定的 `INVITATION_SIGNING_KEY`（若有設定）。用 `docker compose logs restore-drill` 查看還原演練結果，或用 `docker compose run --rm --no-deps restore-drill --all` 檢查所有保留的每日備份。
- **可編輯的範例**　執行 `docker compose exec api python seed_demo.py` 會建立一趟台南旅程並顯示 24 小時有效的成員邀請。每次執行都會建立新旅程。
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
. .venv/bin/activate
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
- 在獨立測試站驗證登入與多人協作，請參考[瀏覽器驗收指引](docs/README.md#瀏覽器驗收)。
- Docker 站台可用瀏覽器查看 [API 文件](http://localhost:3000/docs) 和 [健康檢查](http://localhost:3000/health)。若改過連接埠，請在上次使用的網址後加上 `/docs` 或 `/health`。正常時健康檢查會顯示 `{"status":"ok"}`。

</details>

[文件索引](docs/README.md) · [需求規格](docs/spec.md) · [資料模型](docs/data_model.md)
