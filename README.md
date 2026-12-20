# A Cribbage Game of Cribbage Games

Track long-running cribbage matches on a real-looking cribbage board.

The concept of "A Cribbage Game of Cribbage Games" comes from **Bill Williams**. The cribbage-board scoreboard was designed by **Scott Pettigrew**.

- Each cribbage game won pegs **1 point** on the big board. A **skunk** (loser under 91) pegs **2**; a **double skunk** (loser under 61) pegs **3**.
- Pick a match length when you create a match: **121** (full), **61** or **31**. Every cribbage game is
  still played to 121 and scores the same 1 / 2 / 3; only the number of points needed to win the match
  changes. The length can't be changed after the match is created.
- Match skunks use the same proportions on every length: the loser is skunked short of ¾ of the board
  and double-skunked short of halfway.

  | Match length | Skunked (loser under) | Double-skunked (loser under) |
  |---|---|---|
  | 121 | 91 | 61 |
  | 61  | 46 | 31 |
  | 31  | 23 | 16 |
- Run as many matches as you like. Each one has its own page with the board, a game-entry form and a scrolling history.
- On phones the board is hidden and the page shows the numeric scores.
- Stats for each player follow tournament scorecards (American Cribbage Congress): **spread** is 121 minus the
  loser's score, plus for the winner and minus for the loser, totaled over the match. Alongside it: average winning
  margin, best winning run, and the match's average margin of victory. These use games where a loser's score
  was entered, and show once there are at least 3 of them.
- Optional: lock a match with a **4-digit PIN** so only people who know it can record or change games.
- Optional: show the current match on a [TRMNL](https://trmnl.com) e-ink display.
- The 121 board is one continuous track of 120 holes per player: start → around the far end → back → around the near end → finish. 61 and 31 matches get a single straight track from START to FINISH. Each player has their own lane, and pegs leapfrog just like on a real board.

Flask + SQLite + gunicorn, packaged as one small Docker image. No external services required.

## Install

A ready-built image is published to GitHub Container Registry on every change to `main`:

```
ghcr.io/scottkuma/cribbage-tracker:latest
```

It runs on x86-64 and ARM64. The container listens on port **8080** and keeps everything (the SQLite
database and `pins.csv`) in **`/data`**. Mount a folder there so your history survives updates.

### Docker (any Linux server, Mac or Windows)

```bash
docker run -d --name cribbage \
  -p 8121:8080 \
  -v /path/to/cribbage-data:/data \
  -e TZ=America/New_York \
  --restart unless-stopped \
  ghcr.io/scottkuma/cribbage-tracker:latest
```

Then open `http://<server>:8121`.

**Docker Compose:** download [`docker-compose.yml`](docker-compose.yml) (or clone the repo), adjust the
data path and time zone if you like, then:

```bash
docker compose up -d
```

**Updating:**

```bash
docker compose pull && docker compose up -d
```

With plain `docker run`, pull the image, then remove the container and run the same command again; the data folder is kept.

**Building it yourself instead:**

```bash
git clone https://github.com/scottkuma/cribbage-tracker.git
cd cribbage-tracker
docker build -t cribbage-tracker .
```

Then use `cribbage-tracker` in place of the `ghcr.io/...` image name, or uncomment `build: .` in the
compose file.

### Unraid

**Option A: Unraid's Docker tab with the template (recommended)**

1. Open the Unraid web terminal (the `>_` icon top right) and download the template:
   ```bash
   wget -O /boot/config/plugins/dockerMan/templates-user/my-cribbage-tracker.xml \
     https://raw.githubusercontent.com/scottkuma/cribbage-tracker/main/unraid-template.xml
   ```
2. Go to **Docker → Add Container**. In the **Template** dropdown pick **cribbage-tracker** (under *User templates*).
3. Check the fields:
   - **Web UI Port:** `8121`
   - **Data:** `/mnt/user/appdata/cribbage`
   - **TRMNL Webhook URL:** optional; see the TRMNL section below
   - **TZ:** under *Show more settings*
4. Click **Apply**. Unraid pulls the image and starts it. Click the container icon → **WebUI** to open it.

**Updating:** Unraid shows "update ready" on the Docker tab when a new image is published. Click
**apply update**, or use **Check for Updates**. Your data in `/mnt/user/appdata/cribbage` is kept.

**Option B: Docker Compose Manager plugin**

1. Install **Docker Compose Manager** from **Apps** if you don't have it.
2. **Docker → Compose → Add New Stack**, name it `cribbage`.
3. Click the gear → **Edit Stack → Compose File**, paste the contents of [`docker-compose.yml`](docker-compose.yml)
   and change the volume line to:
   ```yaml
   - /mnt/user/appdata/cribbage:/data
   ```
4. Save, then **Compose Up**.

To update: **Update Stack** (or `docker compose pull && docker compose up -d` in the stack folder).

**Backups:** everything lives in `/mnt/user/appdata/cribbage` (`cribbage.db` and `pins.csv`). Include it
in your appdata backup.

## Settings

| Variable  | Default             | Purpose                      |
|-----------|---------------------|------------------------------|
| `PORT`    | `8080`              | Port inside the container    |
| `DB_PATH` | `/data/cribbage.db` | SQLite file location         |
| `PINS_PATH` | `/data/pins.csv` (next to the database) | Match PIN list, see below |
| `TZ`      | (none)              | Sets the default game date   |
| `TRMNL_WEBHOOK_URL`  | (none) | TRMNL plugin webhook URL or UUID. Blank = off |
| `TRMNL_MIN_INTERVAL` | `300`  | Seconds between TRMNL pushes (minimum 120)    |

There is no login. Keep it on your LAN or behind your reverse proxy or Tailscale.

## Match PINs

When you create a match you can give it a 4-digit PIN. A locked match shows 🔒. Anyone can still
view it, but recording a game, deleting a game, editing the match or deleting it asks for the PIN.
Once entered, the PIN is remembered for that browser tab. Tick "Remember on this device" to keep it
on that browser. The "🔓 Unlocked" button locks it again. You can set, change or remove a PIN later
under **Edit match**; this needs the current PIN.

**How PINs are stored.** The app never keeps the PIN itself. The database holds a salted, slow
(PBKDF2) hash of it, and the PIN people type is checked against that hash.

**Lost a PIN, or need to unlock a match?** The file `pins.csv` next to the database (on Unraid
`/mnt/user/appdata/cribbage/pins.csv`) is the admin's switch. It lists every match, and the `pin`
column shows `locked` or is blank. It never shows the PIN:

```
match_id,pin,player1,player2,match_name
1,,Scott,Dana,Kitchen Table Series
4,locked,Ann,Bob,Ann vs. Bob
```

Edit the `pin` column, and the change applies on the next click, with no restart:

- **Unlock a match:** clear the `locked` cell.
- **Reset a forgotten PIN, or lock an open match:** type a new 4-digit PIN in the cell. The app
  hashes it into the database and changes the cell back to `locked`. If a spreadsheet turns `0427`
  into `427`, the app reads it as `0427`.

A lost PIN can't be looked up, only reset. Anything else in the cell is ignored and logged, and the
cell is put back to match the database. Deleting a row or the whole file changes nothing; the app
writes it again. The names are only there so you can tell the rows apart.

**Upgrading from an older version:** older versions kept PINs in plain text in this file. On the
first start of the new version, those PINs are hashed into the database and replaced with `locked`,
so nobody has to enter them again.

This is a guard against accidental or casual changes, not real security. A 4-digit PIN has only
10,000 possibilities, so someone with a copy of the database and a script could find it. The app
doesn't limit how many PINs someone can try.

## TRMNL e-ink display

The app pushes the current match to TRMNL through a **Private Plugin with the Webhook strategy**.
Your server only sends data out to TRMNL. Nothing on your network has to be reachable from the internet.

1. In TRMNL, go to **Plugins → Private Plugin → New**. Name it (e.g. "Cribbage"), set **Strategy: Webhook**, and save.
   Copy the **Webhook URL** it shows (`https://trmnl.com/api/custom_plugins/<uuid>`).
2. Click **Edit Markup**. Paste the contents of `app/trmnl/full.liquid` into the **Full** tab.
   Optionally, paste `app/trmnl/half_horizontal.liquid` into the **Half Horizontal** tab for mashups.
   A running copy of the app also serves these at `/trmnl/markup/full` and `/trmnl/markup/half_horizontal`.
3. Set `TRMNL_WEBHOOK_URL` on the container (it's a field in the Unraid template) and restart it.
4. Add the plugin to a playlist on your device.

**Which match is shown:** by default, the match with the most recently recorded game. Use the
**📟 Show on TRMNL** button on a match page to pin that match; click it again to go back to automatic.

**When it updates:** right after startup and after any change. Pushes are batched so the app never sends
more than one every `TRMNL_MIN_INTERVAL` seconds. The default of 300 fits the standard limit of 12 per hour.
With TRMNL+ (30 per hour) you can set it to 120. Hover over the TRMNL button to see when the last push
happened or why one failed.

The screen mirrors the match page: the same board shape as the website (the spiral for 121, a straight track for 61 and 31), with red's lane and score card shaded by a pixel dither and blue's left white; the two score cards with their stats; and an outlined history box with the latest games (4 under the spiral board, up to 10 under a straight one). **After updating the app, paste `full.liquid` (and `half_horizontal.liquid`, if you use it) into TRMNL again** — the old markup won't understand the new data.

**Preview:** `http://<server>:8121/trmnl/preview` renders both layouts with your live data. The preview is
approximate: on the device, TRMNL's own fonts and framework CSS are used.

The data sent to TRMNL is also available at `/api/trmnl/payload`, if you'd rather use TRMNL's Polling strategy
(that requires the app to be reachable from the internet).

To change the e-ink design, edit `tools/gen_trmnl_markup.py`, then run
`python tools/gen_trmnl_markup.py app/trmnl` and paste the new markup into TRMNL.

## Local development

```bash
git clone https://github.com/scottkuma/cribbage-tracker.git && cd cribbage-tracker
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cd app && DB_PATH=./dev.db python app.py   # http://localhost:8080
# with TRMNL: add TRMNL_WEBHOOK_URL=... in front
```

## Credits

- **Concept:** Bill Williams came up with "A Cribbage Game of Cribbage Games", where each game won pegs a point toward a match.
- **Scoreboard:** Scott Pettigrew designed the cribbage-board scoreboard that tracks each match.

## License

[MIT](LICENSE)
