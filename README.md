# WayToGo

**English** · [繁體中文](README.tw.md)

WayToGo is a self-hosted trip planner for small groups. Start with a trip name, invite friends, and build a daily itinerary together in the browser. You can vote on places, compare travel dates, track bookings, and split expenses. Changes appear as you plan, so everyone can follow along without refreshing.

The app uses Traditional Chinese. This guide pairs the labels you see on screen with their English meanings.

**Got an invitation?** Open the link, enter a nickname if asked, and select **加入旅程** (Join trip). If you have a code, open the menu on your friend’s WayToGo site and select **輸入邀請碼** (Enter invitation code). Guests can join without installing anything or signing in with Google.

[Local setup](#run-waytogo-on-your-computer) · [First trip](#create-your-first-trip) · [Invite friends on other devices](#cross-device-invitations) · [Troubleshooting](#troubleshooting) · [Development and checks](#development-and-checks)

## Run WayToGo on your computer

For a first run, you need Docker with Compose, Python 3, and a copy of this repository. Start Docker and open a terminal in the folder that contains `compose.yaml`. You can try the app locally without a Google account.

<details>
<summary>Need help installing the tools or downloading the project?</summary>

### 1. Install two tools

- **Docker Desktop** runs WayToGo. Follow the guide for your system, open Docker Desktop, and wait for the Docker engine to start. [Windows guide](https://docs.docker.com/desktop/setup/install/windows-install/) · [macOS guide](https://docs.docker.com/desktop/setup/install/mac-install/) · [Linux guide](https://docs.docker.com/desktop/setup/install/linux/)
- **Python 3** creates your settings and local account the first time you run WayToGo. If you already have Python 3, you can use it. On Linux, you can also install `python3` with your system’s package manager. [Download Python 3](https://www.python.org/downloads/)

### 2. Download WayToGo and open a terminal

1. Open [WayToGo on GitHub](https://github.com/Cairoger/way-to-go). Choose the branch or tag that matches the guide you are reading, then select **Code → Download ZIP**. For an exact commit, replace `COMMIT_SHA` in `https://github.com/Cairoger/way-to-go/archive/COMMIT_SHA.zip` with its full commit ID and open that address.
2. Extract the ZIP. On Windows, right-click it and select **Extract All**. On macOS, double-click it. On Linux, right-click it and choose the extract option. Open the extracted folders until you see `compose.yaml`, `backend`, and `frontend` together.
3. Open a terminal in that folder. A terminal is a window where you type commands.

   | System | How to open the terminal |
   | --- | --- |
   | Windows | In File Explorer, type `powershell` in the address bar at the top and press Enter. |
   | macOS | Press Command + Space, search for **Terminal**, and open it. Type `cd`, press the space bar once, drag the folder containing `compose.yaml` from Finder into Terminal, and press Return. |
   | Linux | In your file manager, right-click an empty area inside the folder and select **Open in Terminal**. If that option is missing, press Ctrl + L and then Ctrl + C to copy the full folder path. In a terminal, type `cd`, a space, and a double quote. Paste the path, add a closing double quote, and press Enter. For example, `cd "/home/alex/Travel Projects/way-to-go-main"`. |

</details>

### First run

Run the commands for your system one at a time. The first creates `.env`. The second creates a local account named `tester`. **Save the password now.** It appears only once, next to `密碼` (password). Keep `.env` private. The last command builds and starts the site.

**macOS or Linux**

```sh
python3 deploy/init_env.py
python3 deploy/create_test_login.py
docker compose up -d --build --wait
```

**Windows (PowerShell)**

```powershell
py -3 deploy/init_env.py
py -3 deploy/create_test_login.py
docker compose up -d --build --wait
```

If Windows cannot find `py`, run `python --version`. If it reports Python 3, replace `py -3` with `python` in the first two commands.

When the last command finishes, open **[http://localhost:3000](http://localhost:3000)** on the same computer. Look for **旅程總覽** (Trip overview). If you already set up the site, use [Stop and return later](#stop-and-return-later) to restart it.

## Create your first trip

To see an example before signing in, select **翻開旅程手札** (Open trip journal) on the home page. Choose **Day 1** or **Day 2** to browse the read-only itinerary. Select **旅程總覽** (Trip overview) to return.

1. Select **建立旅程** (Create trip). In the **本機測試帳號** (Local test account) section, enter `tester` and your saved password, then select **使用測試帳號登入** (Sign in with test account).
2. Under **旅程名稱** (Trip name), enter “Tainan weekend” and select **建立旅程** (Create trip). You can decide on dates later.
3. In **每日行程** (Daily itinerary), select **新增活動** (Add activity) on the first day. Under **活動名稱** (Activity name), enter “Meet at Tainan Station” and select **儲存活動** (Save activity). Your activity now appears on the first day’s itinerary.

<details>
<summary>See the trip overview screen</summary>

![WayToGo trip overview with the Create trip button and example journals](docs/assets/workspace.webp)

</details>

### Invite a travel companion

1. In your new trip, select **旅伴** (Members), then **產生邀請** (Generate invitation) and **複製連結** (Copy link).
2. Open a private or incognito browser window on the same computer and paste the link. Enter a different nickname and select **加入旅程** (Join trip). You can now see “Meet at Tainan Station” from the guest’s window too.
3. Keep **每日行程** (Daily itinerary) open in the guest window. When you see **即時同步** (Live sync), add another activity in the original window. The guest should see it without refreshing.

Invitations last **7 days** by default. Choose **邀請期限** (Invitation period) before you generate one. You can also share the QR code or select **用 Email 邀請** (Invite by email) to open a draft in your mail app. Select **撤銷** (Revoke) to stop new joins through that invitation. People who already joined keep their access.

`localhost` refers to the computer you are using. A fresh installation on another server has its own database. Your practice trip stays on this computer. For a trip you want to share, first set up a site your friends can reach over HTTPS, then create the trip and its invitation there. [Set up cross-device invitations](#cross-device-invitations)

### What else can I do?

| What you want to do | Where to go |
| --- | --- |
| Decide where and when to go | Save places under **候選景點** (Places), mark days you are free under **日期協調** (Availability), or let the group choose under **投票** (Polls). |
| Check poll reminders | Select the bell to see polls that close within 24 hours and still need your vote. Select **前往投票** (Go to poll). The reminder disappears when you vote. You can opt out under **通知偏好** (Notification preferences). |
| Remind companions to vote | Trip owners can check eligible counts under **通知中心 → 提醒管理** (Notification center → Manage reminders) or select **提醒未投票者** (Remind non-voters) on the poll and confirm. Each person can receive one manual in-app reminder per round per hour. |
| Manage bookings, packing, and costs | Use **交通與住宿** (Transport and lodging) for bookings, **行前清單** (Checklist) for tasks, and **預算與分帳** (Budget and expenses) to record who paid and who shares the cost. Settle payments outside WayToGo. |
| See the day’s stops on a map | Open **旅程地圖** (Trip map). Under **行程序列連線** (Connect stops), pick a day. The dashed line shows the order of stops. Use a navigation app for the actual route. |
| Restore a deleted trip | The owner can open **回收區** (Trash) and select **復原** (Restore) before 30 days have passed. Archived trips are under **已封存** (Archived). |
| Read the itinerary offline | On the trip page, expand **離線閱讀** (Offline reading) and select **儲存離線旅程** (Save offline trip). Update it there before you leave. Signing out clears that account’s offline copy. |

## Stop and return later

Return to the folder where you installed WayToGo, the one containing `compose.yaml`. On your own computer, open Docker Desktop first. To manage the Ubuntu server, sign in over SSH and enter the project folder there. Your saved trips are kept when you stop the site.

| What you want to do | Your computer (Docker Desktop) | Ubuntu server (Docker Engine) |
| --- | --- | --- |
| Stop WayToGo | `docker compose down` | `sudo docker compose down` |
| Start it again | `docker compose up -d --wait` | `sudo docker compose up -d --wait` |

Open the same address that worked last time. The local default is [http://localhost:3000](http://localhost:3000). For a public site, use its HTTPS address.

## Troubleshooting

The `.env` file is in the same folder as `compose.yaml`. To see hidden files, press Command + Shift + period (`.`) in macOS Finder, or Ctrl + H in most Linux file managers. On Windows, you can open the file by typing `notepad .env` in PowerShell in that folder.

| What you see | What to do |
| --- | --- |
| `py`, `python3`, or `docker` is not recognized | Check that Docker and Python 3 are installed, then open a new terminal. On Windows, run `py -3 --version` or `python --version`. On macOS or Linux, run `python3 --version`. You should see a Python 3 version. Use `docker compose version` to check that Docker Compose is available. |
| The terminal cannot find `deploy/init_env.py` or says `no configuration file provided` | Go back to the extracted folder where you can see `compose.yaml`, then open a terminal there as shown in the local setup guide. |
| You see `.env already exists` or `測試帳號已設定` (test account already configured) | That step was completed earlier. Keep the existing settings and saved password, and continue with the next step. |
| The sign-in window has no **本機測試帳號** (Local test account) section | Open the site at its local address. If you skipped account creation, run the second command under [First run](#first-run) for your system, then stop and start WayToGo. |
| You forgot the `tester` password | Stop the site and open `.env` in a text editor. Clear only the values after `=` for `LOCAL_TEST_USERNAME` and `LOCAL_TEST_PASSWORD_HASH`. Save the file, run the second command under [First run](#first-run) to generate a new password, then start the site. |
| An activity is locked for editing | Close the editor in the other tab. If the connection dropped, try again after 90 seconds from the last lock renewal. Reopen the activity to load the latest version. |
| Docker cannot connect, or the home page will not open | Open Docker Desktop, wait for the engine to start, and run `docker compose up -d --build --wait` again. If it fails, run `docker compose ps -a` to check each service, then `docker compose logs --tail=50 db api frontend web` for details. |
| `port is already allocated` or `address already in use` | Another program is using port 3000. In `.env`, set `HTTP_PORT` to `3001` and `PUBLIC_ORIGIN` to `http://localhost:3001`. Run the start command again and open the new address. |

## Deployment and backups

### Google sign-in

The local `tester` account can create trips. To enable Google sign-in, create a **Web application** OAuth client in Google Cloud. Register `http://localhost:3000/api/v1/auth/google/callback` as an authorized redirect URI and set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`. If you changed the local port, use that port in the URI. For a shared site, use its actual HTTPS address with the same callback path. To apply the settings, use the stop and start commands in the column for your system under “Stop and return later.” [Google sign-in setup](https://developers.google.com/identity/openid-connect/openid-connect)

### Cross-device invitations

<details>
<summary>Set up an HTTPS address that friends can open on their phones</summary>

This example uses an Ubuntu server with a public IP address and a domain you can manage. Replace every instance of `trips.example.com` with your own hostname.

1. **Point the domain at your server.** In your domain’s DNS settings, add an `A` record pointing to the server’s public IPv4 address. Allow incoming TCP ports 80 and 443 in the server and cloud firewalls so Caddy can accept connections and obtain an HTTPS certificate. [Caddy HTTPS requirements](https://caddyserver.com/docs/automatic-https#overview)
2. **Download WayToGo on the server.** Sign in to Ubuntu over SSH and follow the official steps to install Docker Engine and the Compose plugin. For a fresh installation, run these commands in the SSH terminal. The example downloads `main`. To install a different branch or tag, replace `main` with its name before you run `git clone`. [Install Docker on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)

   ```sh
   sudo apt update
   sudo apt install git python3 nano
   git clone --depth 1 --branch main https://github.com/Cairoger/way-to-go.git way-to-go
   cd way-to-go
   ```

   You should now see `compose.yaml` in this folder. On a fresh installation, run `python3 deploy/init_env.py`. Run `nano .env` and change `PUBLIC_ORIGIN` to `https://trips.example.com`. Check that `BIND_ADDRESS=127.0.0.1` and `HTTP_PORT=3000`. In nano, press Ctrl + O and Enter to save, then Ctrl + X to exit.
3. **Set up sign-in for the trip owner.** Follow the Google sign-in instructions above. Register `https://trips.example.com/api/v1/auth/google/callback` as an authorized redirect URI and add the Google client ID and secret to `.env`. If the external OAuth app is in testing, add the trip owner’s Google account as a test user. Save the file and run `sudo docker compose up -d --build --wait`. [Google consent screen and test users](https://developers.google.com/workspace/guides/configure-oauth-consent)
4. **Forward HTTPS traffic to WayToGo.** Install Caddy directly on the same server using its Ubuntu package instructions. Run `sudo nano /etc/caddy/Caddyfile` and add the block below. If WayToGo uses another port, replace `3000` with your `HTTP_PORT` value, then save the file. [Install Caddy](https://caddyserver.com/docs/install#debian-ubuntu-raspbian) · [Reverse proxy guide](https://caddyserver.com/docs/quick-starts/reverse-proxy)

   ```caddyfile
   trips.example.com {
       reverse_proxy 127.0.0.1:3000
   }
   ```

5. **Apply the settings.** Run `sudo caddy validate --config /etc/caddy/Caddyfile`. Once it confirms the configuration is valid, run `sudo systemctl reload caddy`. [Manage the Caddy service](https://caddyserver.com/docs/running)
6. **Check from a phone.** On your computer, open the new HTTPS address, select **建立旅程** (Create trip) and **使用 Google 登入** (Sign in with Google). Create a trip and its first activity, then open **旅伴** (Members) and generate a new invitation. Send the link to your phone, switch to mobile data, open the link, enter a nickname, and select **加入旅程** (Join trip). You should see the activity you just created.

</details>

<details>
<summary>Manage backups, the editable sample, and optional push notifications</summary>

If you followed the Ubuntu server example, also prefix the `docker compose` commands below with `sudo`.

- **Backups.** PostgreSQL stores trips and attachments. The backup service writes to `backups/` on startup and every 24 hours. After a successful backup, it removes backups older than seven days. Set `BACKUP_DIR` to another storage device and keep a separate, secure copy of `.env` and any fixed `INVITATION_SIGNING_KEY`. Use `docker compose logs restore-drill` to see automatic restore results, or run `docker compose run --rm --no-deps restore-drill --all` to check all retained daily backups.
- **Editable sample.** Run `docker compose exec api python seed_demo.py` to create a Tainan trip and receive a member invitation valid for 24 hours. Each run creates a new trip.
- **Browser push notifications.** Push alerts cover mentions in comments. Poll reminders stay in the app. Run the command below on a running site. Save its output privately as `VAPID_PRIVATE_KEY` in `.env` and set `VAPID_SUBJECT` to a `mailto:` address for the site administrator. Stop and start the site. Users can then select **啟用這台裝置的推播** (Enable push on this device) in the notification center.

```sh
docker compose exec api python -c "import base64; from cryptography.hazmat.primitives.asymmetric import ec; print(base64.urlsafe_b64encode(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, 'big')).rstrip(b'=').decode())"
```

You can also set attachment limits and configure place search, weather, and exchange rates in the [settings template](.env.example).

</details>

## Development and checks

<details>
<summary>Run the backend and frontend from source or run tests</summary>

These macOS and Linux examples use Python 3.12, Node.js 24, and `pnpm@11.25.0`. Stop any local site using port 3000 first. Open two terminals in the project folder.

In the first terminal, start FastAPI with a separate SQLite development database.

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

In the second terminal, start Next.js.

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Open `http://localhost:3000` in your browser. Next.js forwards API and WebSocket requests to port 8000. For a sample trip, run `python seed_demo.py` in the first terminal after the migration and before starting Uvicorn. Open the invitation it prints once both servers are running. To create your own trips, pass the sign-in settings to the backend process.

- In `backend` with the virtual environment active, run `python -m pytest -q`, `alembic check`, and `ruff check .`. In `frontend`, run `pnpm typecheck`, `pnpm lint`, `pnpm format:check`, `pnpm test`, and `pnpm build`.
- On the Docker site, open the [API reference](http://localhost:3000/docs) or the [health check](http://localhost:3000/health). If you changed the port, append `/docs` or `/health` to the address you use. A healthy site returns `{"status":"ok"}`.

</details>

### Test with Chromium

Once the dependencies above are installed, open a terminal at the repository root and activate the backend virtual environment. These tests use a temporary site, database, and test account. They cover email invitation drafts, live itinerary updates, maps without background tiles, and poll reminders.

```sh
cd frontend
pnpm exec playwright install chromium
cd ..
python backend/run_live_acceptance.py --browser chromium tests/live-planner-contracts.spec.ts tests/live-poll-reminders.spec.ts
```

See the [browser testing guide (in Chinese)](docs/README.md#瀏覽器驗收) for more scenarios.

[Documentation (in Chinese)](docs/README.md) · [Product requirements (in Chinese)](docs/spec.md) · [Data model (in Chinese)](docs/data_model.md)
