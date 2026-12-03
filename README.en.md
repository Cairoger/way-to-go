# WayToGo Travel Planner

[繁體中文](README.md)

Use WayToGo to plan daily activities, vote on places to visit, and split travel costs with friends. Everyone uses a web browser. The app is in Traditional Chinese, so this guide gives the Chinese labels alongside their English meanings.

**Already have an invitation?** If a friend is hosting WayToGo, open their invitation link, enter a nickname, and select **加入旅程** (Join trip). If they sent you a code, open their WayToGo site and select **輸入邀請碼** (Enter invitation code). To run WayToGo on your own computer, start below.

## Run WayToGo on your computer

### 1. Install two tools

- **Docker Desktop** runs WayToGo. Follow the guide for your system, open Docker Desktop, and wait for the Docker engine to start. [Windows guide](https://docs.docker.com/desktop/setup/install/windows-install/) · [macOS guide](https://docs.docker.com/desktop/setup/install/mac-install/) · [Linux guide](https://docs.docker.com/desktop/setup/install/linux/)
- **Python 3** creates your settings and local account the first time you run WayToGo. If you already have Python 3, you can use it. [Download Python 3](https://www.python.org/downloads/)

### 2. Download WayToGo and open a terminal

1. On the project page, click the green **Code** button and choose **Download ZIP**. [WayToGo on GitHub](https://github.com/Cairoger/way-to-go)
2. Extract the ZIP. On Windows, right-click it and select **Extract All**. On macOS, double-click it. Open the extracted folders until you see `compose.yaml`, `backend`, and `frontend` together.
3. Open a terminal in that folder. A terminal is a window where you type commands.

   | System | How to open the terminal |
   | --- | --- |
   | Windows | In File Explorer, type `powershell` in the address bar at the top and press Enter. |
   | macOS | Press Command + Space, search for **Terminal**, and open it. Type `cd`, press the space bar once, drag the folder containing `compose.yaml` from Finder into Terminal, and press Return. |
   | Linux | In your file manager, right-click an empty area inside the folder and select **Open in Terminal**. You can also use `cd` in a terminal to enter that folder. |

### 3. Create your local account and start the site

Run the two commands for your system on the first installation. Copy one line at a time into the terminal and press Enter after each line.

**Windows (PowerShell)**

```powershell
py -3 deploy/init_env.py
py -3 deploy/create_test_login.py
```

**macOS or Linux**

```sh
python3 deploy/init_env.py
python3 deploy/create_test_login.py
```

The first command creates a settings file called `.env`. The second prints `帳號` (username), which is `tester`, and `密碼` (password), which is randomly generated. Save the password in a password manager now. You will use it again the next time you sign in. The Google sign-in mentioned in the first command’s output is optional.

On all systems, run the following command in the same terminal. The first run downloads and builds the app, so keep your internet connection active and wait for the command prompt to return.

```sh
docker compose up -d --build --wait
```

Open **[http://localhost:3000](http://localhost:3000)** in a browser on the same computer. When you see **旅程總覽** (Trip overview), the site is ready.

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

`localhost` refers to the computer you are using. To invite friends on their own phones or computers, first deploy WayToGo at an HTTPS address they can reach, then generate an invitation on that site.

### What else can I do?

| What you want to do | Where to go |
| --- | --- |
| Decide where and when to go | Save places under **候選景點** (Places), mark days you are free under **日期協調** (Availability), or let the group choose under **投票** (Polls). |
| Manage bookings, packing, and costs | Use **交通與住宿** (Transport and lodging) for bookings, **行前清單** (Checklist) for tasks, and **預算與分帳** (Budget and expenses) to record who paid and who shares the cost. |
| Read the itinerary offline | In **每日行程** (Daily itinerary), expand **離線閱讀** (Offline reading) and select **儲存離線旅程** (Save offline trip). Update it there before you leave. Signing out clears that account’s offline copy. |

## Stop and return later

Run these commands in the folder containing `compose.yaml`. Your saved trips are kept when you stop WayToGo.

| What you want to do | Command |
| --- | --- |
| Stop WayToGo | `docker compose down` |
| Use it again | Open Docker Desktop, run `docker compose up -d --wait`, and return to the [trip overview](http://localhost:3000). |

## Troubleshooting

| What you see | What to do |
| --- | --- |
| `py`, `python3`, or `docker` is not recognized | Check that the tools in step 1 are installed, then open a new terminal. On Windows, run `py -3 --version`. On macOS or Linux, run `python3 --version`. You should see a Python 3 version. Use `docker compose version` to check that Docker Compose is available. |
| The terminal cannot find `deploy/init_env.py` or says `no configuration file provided` | Go back to the extracted folder where you can see `compose.yaml`, then open a terminal there as in step 2. |
| You see `.env already exists` or `測試帳號已設定` (test account already configured) | That step was completed earlier. Keep the existing settings and saved password, and continue with the next step. |
| Docker cannot connect, or the home page will not open | Open Docker Desktop, wait for the engine to start, and run `docker compose up -d --build --wait` again. If it fails, run `docker compose ps -a` to check each service, then `docker compose logs --tail=50 db api frontend web` for details. |
| `port is already allocated` or `address already in use` | Another program is using port 3000. In `.env`, set `HTTP_PORT` to `3001` and `PUBLIC_ORIGIN` to `http://localhost:3001`. Run the start command again and open the new address. |

## Deployment and backups

### Google sign-in

The local `tester` account can create trips. To enable Google sign-in, create a **Web application** OAuth client in Google Cloud. Register `http://localhost:3000/api/v1/auth/google/callback` as an authorized redirect URI and set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`. For a shared site, use its actual HTTPS address with the same callback path. Stop and start the site as described above to apply the settings. [Google sign-in setup](https://developers.google.com/identity/openid-connect/openid-connect)

<details>
<summary>Manage the public address, backups, and optional push notifications</summary>

- **Public address.** Set `PUBLIC_ORIGIN` to the actual HTTPS address. Use a reverse proxy that forwards traffic to WayToGo and supports WebSocket connections. By default, WayToGo listens on `127.0.0.1:3000`. Local test sign-in is available only on local HTTP addresses.
- **Backups.** PostgreSQL stores trips and attachments. The backup service writes to `backups/` on startup and every 24 hours. After a successful backup, it removes backups older than seven days. Set `BACKUP_DIR` to another storage device and keep a separate, secure copy of `.env` and any fixed `INVITATION_SIGNING_KEY`. Use `docker compose logs restore-drill` to see the results of automatic restore checks.
- **Browser push notifications.** Run the command below on a running site. Save its output privately as `VAPID_PRIVATE_KEY` in `.env` and set `VAPID_SUBJECT` to a `mailto:` address for the site administrator. Stop and start the site. Users can then select **啟用這台裝置的推播** (Enable push on this device) in the notification center.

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
source .venv/bin/activate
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

Open `http://localhost:3000` in your browser. The frontend forwards API and WebSocket requests to port 8000. Pass any sign-in settings to the backend process as well.

- In `backend` with the virtual environment active, run `python -m pytest -q`, `alembic check`, and `ruff check .`. In `frontend`, run `pnpm typecheck`, `pnpm lint`, `pnpm format:check`, `pnpm test`, and `pnpm build`.
- Run browser tests against a separate test site. The [acceptance guide (in Chinese)](docs/reviews/review-fixes.md) covers sign-in and two-person collaboration tests.
- On the Docker site, open the [API reference](http://localhost:3000/docs) or the [health check](http://localhost:3000/health). A healthy site returns `{"status":"ok"}`.

</details>

[Documentation and acceptance records (in Chinese)](docs/README.md) · [Product requirements (in Chinese)](docs/spec.md) · [Data model (in Chinese)](docs/data-model.md)
