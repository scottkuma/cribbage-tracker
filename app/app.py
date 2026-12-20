"""A Cribbage Game of Cribbage Games.

Each cribbage game (always played to 121) pegs 1 point on the big board,
2 for a skunk (loser under 91), 3 for a double skunk (loser under 61).
First player to the match length (31, 61 or 121) wins the match.
"""
import json
import logging
import os
import sqlite3
from datetime import date, datetime, timezone

from flask import Flask, Response, abort, g, jsonify, request, send_from_directory

import boardgeo
import pins
import trmnl

DB_PATH = os.environ.get("DB_PATH", "/data/cribbage.db")
PINS_PATH = os.environ.get("PINS_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(DB_PATH)), "pins.csv")
TARGET = 121          # default match length; also the length of every cribbage game
MATCH_LENGTHS = (31, 61, 121)
SKUNK_LINE = 91       # game loser below this = skunk
DOUBLE_SKUNK_LINE = 61  # game loser below this = double skunk
MIN_STAT_GAMES = 3    # games with a loser's score needed before showing averages
MAX_NAME = 60
MAX_NOTES = 500

# Show INFO messages (TRMNL pushes and errors) in the container log.
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")

app = Flask(__name__, static_folder="static", static_url_path="/static")

SCHEMA = """
CREATE TABLE IF NOT EXISTS matches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    player1     TEXT NOT NULL,
    player2     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    target      INTEGER NOT NULL DEFAULT 121 CHECK (target IN (31, 61, 121)),
    pin_hash    TEXT    -- salted PBKDF2 hash of the match PIN, NULL if unlocked
);
CREATE TABLE IF NOT EXISTS games (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id     INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    winner       INTEGER NOT NULL CHECK (winner IN (1, 2)),
    skunk        INTEGER NOT NULL DEFAULT 0 CHECK (skunk IN (0, 1, 2)),  -- 0 none, 1 skunk, 2 double
    loser_score  INTEGER CHECK (loser_score IS NULL OR (loser_score BETWEEN 0 AND 120)),
    played_on    TEXT NOT NULL,
    notes        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_games_match ON games(match_id, id);
CREATE TABLE IF NOT EXISTS settings (
    key    TEXT PRIMARY KEY,
    value  TEXT
);
"""


# ---------------------------------------------------------------- database

def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = connect()
    try:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
        except sqlite3.OperationalError:
            pass  # another process is initialising; WAL is a nice-to-have
        migrate(conn)
        conn.executescript(SCHEMA)
        conn.commit()
        # Pick up pins.csv (hashing any PINs typed into it, including the plain-text
        # PINs older versions kept there) and make sure it lists every match.
        pin_store.reconcile(conn)
    finally:
        conn.close()


def migrate(conn):
    """Bring older databases up to date."""
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(matches)")]
    if cols and "target" not in cols:   # match length added later; old matches were to 121
        conn.execute("ALTER TABLE matches ADD COLUMN target INTEGER NOT NULL DEFAULT 121"
                     " CHECK (target IN (31, 61, 121))")
    if cols and "pin_hash" not in cols:  # PINs used to live only in pins.csv, in plain text
        conn.execute("ALTER TABLE matches ADD COLUMN pin_hash TEXT")
    # Older databases only allowed skunk 0/1; widen to 0/1/2 (double skunk).
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'games'"
    ).fetchone()
    if row is None or "IN (0, 1))" not in row["sql"]:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript("""
        BEGIN;
        ALTER TABLE games RENAME TO games_old;
        DROP INDEX IF EXISTS idx_games_match;
    """ + SCHEMA + """
        INSERT INTO games SELECT * FROM games_old;
        DROP TABLE games_old;
        COMMIT;
    """)
    conn.execute("PRAGMA foreign_keys = ON")


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- helpers

def bad_request(msg, code=400):
    resp = jsonify({"error": msg})
    resp.status_code = code
    abort(resp)


def clean_name(value, field):
    value = (value or "").strip() if isinstance(value, str) else ""
    if not value:
        bad_request(f"{field} is required")
    if len(value) > MAX_NAME:
        bad_request(f"{field} must be {MAX_NAME} characters or fewer")
    return value


def auto_skunk(loser_score):
    """Skunk level implied by the loser's score: 2 double, 1 single, 0 none."""
    if loser_score is None:
        return 0
    if loser_score < DOUBLE_SKUNK_LINE:
        return 2
    return 1 if loser_score < SKUNK_LINE else 0


def get_match_row(match_id):
    row = db().execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if row is None:
        bad_request("Match not found", 404)
    return row


pin_store = pins.PinStore(PINS_PATH)


def sync_pins(conn, changes=None):
    """Apply PIN changes ({match_id: pin or None}) and rewrite pins.csv."""
    pin_store.apply(conn, changes)


@app.before_request
def pick_up_pin_edits():
    """Apply any edits the admin made to pins.csv before handling an API call."""
    if request.path.startswith("/api/"):
        pin_store.reconcile(db())


def require_pin(match_id):
    """Abort with 403 unless the request carries this match's PIN (if it has one)."""
    if not pin_store.check(db(), match_id, request.headers.get("X-Match-PIN")):
        resp = jsonify({"error": "This match is locked. Enter its PIN.", "pin_required": True})
        resp.status_code = 403
        abort(resp)


def clean_pin(value):
    """A new PIN from a request: 4 digits, or empty/None for no PIN."""
    if value in (None, ""):
        return None
    if not pins.valid_pin(value):
        bad_request("The PIN must be exactly 4 digits")
    return value


def match_skunk_lines(target):
    """Match-level skunk lines, in the same proportion as 91/61 on a 121 board:
    the loser is skunked short of 3/4 of the way, double-skunked short of halfway."""
    return 1 + round(0.75 * (target - 1)), 1 + (target - 1) // 2


def summarize(match, games, locked=False):
    """Replay games in order to get scores, peg history and stats."""
    T = match["target"]
    skunk_line, double_line = match_skunk_lines(T)
    score = {1: 0, 2: 0}
    pegs = {1: [0], 2: [0]}          # cumulative score after each win
    wins = {1: 0, 2: 0}
    skunks = {1: 0, 2: 0}
    doubles = {1: 0, 2: 0}
    winner = None
    out = []
    for i, gm in enumerate(games, start=1):
        w = gm["winner"]
        pts = 1 + gm["skunk"]
        score[w] += pts
        pegs[w].append(score[w])
        wins[w] += 1
        skunks[w] += gm["skunk"] == 1
        doubles[w] += gm["skunk"] == 2
        if winner is None and score[w] >= T:
            winner = w
        out.append({
            "id": gm["id"],
            "number": i,
            "winner": w,
            "skunk": gm["skunk"],
            "points": pts,
            "loser_score": gm["loser_score"],
            "played_on": gm["played_on"],
            "notes": gm["notes"],
            "score1": min(score[1], T),
            "score2": min(score[2], T),
        })

    streak = None
    if out:
        last = out[-1]["winner"]
        n = 0
        for gm in reversed(out):
            if gm["winner"] != last:
                break
            n += 1
        streak = {"player": last, "count": n}

    # Best winning streak per player.
    best = {1: 0, 2: 0}
    run_player, run = None, 0
    for gm in out:
        run = run + 1 if gm["winner"] == run_player else 1
        run_player = gm["winner"]
        best[run_player] = max(best[run_player], run)

    # Tournament-style spread (American Cribbage Congress scorecards): each game's
    # spread is 121 minus the loser's score, plus for the winner and minus for the
    # loser. Only games with a loser's score count, and nothing shows until there
    # are MIN_STAT_GAMES of them.
    scored = [gm for gm in out if gm["loser_score"] is not None]
    enough = len(scored) >= MIN_STAT_GAMES
    stats = {"scored_games": len(scored), "min_games": MIN_STAT_GAMES, "margin": None}
    if enough:
        stats["margin"] = round(sum(TARGET - gm["loser_score"] for gm in scored) / len(scored), 1)
    for p in (1, 2):
        plus = [TARGET - gm["loser_score"] for gm in scored if gm["winner"] == p]
        minus = [TARGET - gm["loser_score"] for gm in scored if gm["winner"] != p]
        stats[f"best{p}"] = best[p]
        stats[f"spread{p}"] = sum(plus) - sum(minus) if enough else None
        stats[f"plus{p}"] = sum(plus) if enough else None
        stats[f"margin{p}"] = round(sum(plus) / len(plus), 1) if enough and plus else None

    match_skunk = None
    if winner:
        loser_score = score[3 - winner]
        if loser_score < double_line:
            match_skunk = "double"
        elif loser_score < skunk_line:
            match_skunk = "single"

    return {
        "id": match["id"],
        "name": match["name"],
        "player1": match["player1"],
        "player2": match["player2"],
        "created_at": match["created_at"],
        "locked": locked,
        "target": T,
        "skunk_line": skunk_line,
        "double_line": double_line,
        "score1": min(score[1], T),
        "score2": min(score[2], T),
        "pegs1": [min(p, T) for p in pegs[1]],
        "pegs2": [min(p, T) for p in pegs[2]],
        "wins1": wins[1], "wins2": wins[2],
        "skunks1": skunks[1], "skunks2": skunks[2],
        "doubles1": doubles[1], "doubles2": doubles[2],
        "games_played": len(out),
        "last_played": out[-1]["played_on"] if out else None,
        "winner": winner,
        "match_skunk": match_skunk,
        "streak": streak,
        "stats": stats,
        "games": out,
    }


def load_match(match_id):
    match = get_match_row(match_id)
    games = db().execute(
        "SELECT * FROM games WHERE match_id = ? ORDER BY id", (match_id,)
    ).fetchall()
    return summarize(match, games, locked=bool(match["pin_hash"]))


# ---------------------------------------------------------------- TRMNL

TRMNL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trmnl")
TRMNL_LAYOUTS = ("full", "half_horizontal")
SKUNK_TAGS = ("", "Skunk", "Double skunk")


def get_setting(conn, key):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(conn, key, value):
    if value is None:
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))
    else:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


def trmnl_pinned_id(conn):
    value = get_setting(conn, "trmnl_match_id")
    if value is None:
        return None
    row = conn.execute("SELECT id FROM matches WHERE id = ?", (value,)).fetchone()
    return row["id"] if row else None


def trmnl_match_id(conn):
    """The pinned match, else the one with the most recent game, else the newest match."""
    pinned = trmnl_pinned_id(conn)
    if pinned is not None:
        return pinned
    row = conn.execute("SELECT match_id FROM games ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return row["match_id"]
    row = conn.execute("SELECT id FROM matches ORDER BY id DESC LIMIT 1").fetchone()
    return row["id"] if row else None


def short_date(iso):
    d = date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def trmnl_payload(conn):
    """Merge variables for the TRMNL markup. Must stay under 5 KB."""
    match_id = trmnl_match_id(conn)
    if match_id is None:
        return {"has_match": False}
    match = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    games = conn.execute(
        "SELECT * FROM games WHERE match_id = ? ORDER BY id", (match_id,)
    ).fetchall()
    m = summarize(match, games)

    names = {1: m["player1"], 2: m["player2"]}
    st = m["stats"]
    diff = m["score1"] - m["score2"]
    streak = ""
    if m["streak"] and m["streak"]["count"] > 1:
        streak = f"{m['streak']['count']} in a row for {names[m['streak']['player']]}"

    def plural(n, word):
        return f"{n} {word}{'' if n == 1 else 's'}"

    def line1(p):
        parts = [plural(m[f"wins{p}"], "win")]
        if m[f"skunks{p}"]:
            parts.append(plural(m[f"skunks{p}"], "skunk"))
        if m[f"doubles{p}"]:
            parts.append(plural(m[f"doubles{p}"], "double"))
        return " · ".join(parts)

    def line2(p):
        parts = []
        if st[f"spread{p}"] is not None:
            parts.append(f"Spread {st[f'spread{p}']:+d}".replace("-", "\u2212"))
        if st[f"margin{p}"] is not None:
            parts.append(f"avg win {round(st[f'margin{p}'])}")
        if st[f"best{p}"] > 1:
            parts.append(f"best run {st[f'best{p}']}")
        text = " · ".join(parts)
        return text[:1].upper() + text[1:]

    recent = [{
        "n": gm["number"],
        "p": gm["winner"],
        "who": names[gm["winner"]],
        "pts": gm["points"],
        "tag": SKUNK_TAGS[gm["skunk"]],
        "date": short_date(gm["played_on"]),
        "ls": "" if gm["loser_score"] is None else gm["loser_score"],
        "run": f"{gm['score1']}-{gm['score2']}",
    } for gm in reversed(m["games"][-10:])]

    payload = {
        "has_match": True,
        "match": m["name"],
        "p1": names[1], "p2": names[2],
        "s1": m["score1"], "s2": m["score2"],
        "target": m["target"],
        "go1": "match winner" if m["winner"] == 1 else f"{m['target'] - m['score1']} to go",
        "go2": "match winner" if m["winner"] == 2 else f"{m['target'] - m['score2']} to go",
        "l1a": line1(1), "l1b": line2(1),
        "l2a": line1(2), "l2b": line2(2),
        "lead": abs(diff),
        "leader": names[1] if diff > 0 else names[2] if diff < 0 else "",
        "winner": names[m["winner"]] if m["winner"] else "",
        "match_skunk": m["match_skunk"] or "",
        "games": m["games_played"],
        "streak": streak,
        "skunks": m["skunks1"] + m["skunks2"],
        "doubles": m["doubles1"] + m["doubles2"],
        "margin": "" if st["margin"] is None else round(st["margin"]),
        "recent": recent,
        "updated": short_date(date.today().isoformat()),
        **boardgeo.peg_positions(m["target"], m["pegs1"], m["pegs2"]),
    }
    while len(json.dumps(payload)) > 4500 and payload["recent"]:
        payload["recent"].pop()
    return payload


def _payload_for_pusher():
    conn = connect()
    try:
        return trmnl_payload(conn)
    finally:
        conn.close()


pusher = trmnl.TrmnlPusher(
    trmnl.webhook_url_from_env(), trmnl.min_interval_from_env(), _payload_for_pusher
)


def changed():
    """Call after any write that could change what TRMNL shows."""
    pusher.notify()


# ---------------------------------------------------------------- pages

@app.get("/")
def index_page():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/match/<int:match_id>")
def match_page(match_id):
    return send_from_directory(app.static_folder, "match.html")


@app.get("/rules")
def rules_page():
    return send_from_directory(app.static_folder, "rules.html")


@app.get("/healthz")
def healthz():
    db().execute("SELECT 1")
    return {"ok": True}


# ---------------------------------------------------------------- API

@app.get("/api/matches")
def list_matches():
    rows = db().execute("SELECT * FROM matches ORDER BY id DESC").fetchall()
    games = db().execute("SELECT * FROM games ORDER BY id").fetchall()
    by_match = {}
    for gm in games:
        by_match.setdefault(gm["match_id"], []).append(gm)
    result = []
    for m in rows:
        s = summarize(m, by_match.get(m["id"], []), locked=bool(m["pin_hash"]))
        s.pop("games")
        result.append(s)
    return jsonify(result)


@app.post("/api/matches")
def create_match():
    data = request.get_json(silent=True) or {}
    p1 = clean_name(data.get("player1"), "Player 1")
    p2 = clean_name(data.get("player2"), "Player 2")
    name = (data.get("name") or "").strip() if isinstance(data.get("name"), str) else ""
    name = name[:MAX_NAME] or f"{p1} vs. {p2}"
    pin = clean_pin(data.get("pin"))
    target = data.get("target", TARGET)
    if target not in MATCH_LENGTHS or isinstance(target, bool):
        bad_request("Match length must be 31, 61 or 121")
    cur = db().execute(
        "INSERT INTO matches (name, player1, player2, created_at, target) VALUES (?, ?, ?, ?, ?)",
        (name, p1, p2, now_iso(), target),
    )
    db().commit()
    sync_pins(db(), {cur.lastrowid: pin})
    changed()
    return jsonify(load_match(cur.lastrowid)), 201


@app.get("/api/matches/<int:match_id>")
def get_match(match_id):
    return jsonify(load_match(match_id))


@app.patch("/api/matches/<int:match_id>")
def update_match(match_id):
    m = get_match_row(match_id)
    require_pin(match_id)
    data = request.get_json(silent=True) or {}
    pin_change = {match_id: clean_pin(data["pin"])} if "pin" in data else None
    name = clean_name(data.get("name", m["name"]), "Match name")
    p1 = clean_name(data.get("player1", m["player1"]), "Player 1")
    p2 = clean_name(data.get("player2", m["player2"]), "Player 2")
    db().execute(
        "UPDATE matches SET name = ?, player1 = ?, player2 = ? WHERE id = ?",
        (name, p1, p2, match_id),
    )
    db().commit()
    sync_pins(db(), pin_change)
    changed()
    return jsonify(load_match(match_id))


@app.delete("/api/matches/<int:match_id>")
def delete_match(match_id):
    get_match_row(match_id)
    require_pin(match_id)
    db().execute("DELETE FROM matches WHERE id = ?", (match_id,))
    db().commit()
    sync_pins(db(), {match_id: None})
    changed()
    return "", 204


@app.post("/api/matches/<int:match_id>/games")
def add_game(match_id):
    current = load_match(match_id)
    require_pin(match_id)
    if current["winner"]:
        bad_request("This match is already over", 409)

    data = request.get_json(silent=True) or {}
    winner = data.get("winner")
    if winner not in (1, 2):
        bad_request("winner must be 1 or 2")

    loser_score = data.get("loser_score")
    if loser_score in ("", None):
        loser_score = None
    else:
        try:
            loser_score = int(loser_score)
        except (TypeError, ValueError):
            bad_request("Loser's score must be a number")
        if not 0 <= loser_score <= 120:
            bad_request("Loser's score must be between 0 and 120")

    skunk = data.get("skunk")
    if skunk is None:
        skunk = auto_skunk(loser_score)
    elif isinstance(skunk, bool):
        skunk = int(skunk)
    if skunk not in (0, 1, 2):
        bad_request("skunk must be 0 (none), 1 (skunk) or 2 (double skunk)")

    played_on = data.get("played_on") or date.today().isoformat()
    try:
        played_on = date.fromisoformat(played_on).isoformat()
    except (TypeError, ValueError):
        bad_request("played_on must be a YYYY-MM-DD date")

    notes = data.get("notes") or ""
    if not isinstance(notes, str):
        bad_request("notes must be text")
    notes = notes.strip()[:MAX_NOTES]

    db().execute(
        "INSERT INTO games (match_id, winner, skunk, loser_score, played_on, notes, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (match_id, winner, skunk, loser_score, played_on, notes, now_iso()),
    )
    db().commit()
    changed()
    return jsonify(load_match(match_id)), 201


@app.delete("/api/matches/<int:match_id>/games/<int:game_id>")
def delete_game(match_id, game_id):
    get_match_row(match_id)
    require_pin(match_id)
    cur = db().execute(
        "DELETE FROM games WHERE id = ? AND match_id = ?", (game_id, match_id)
    )
    db().commit()
    if cur.rowcount == 0:
        bad_request("Game not found", 404)
    changed()
    return jsonify(load_match(match_id))


@app.post("/api/matches/<int:match_id>/unlock")
def unlock_match(match_id):
    """Check a PIN without changing anything. Body: {"pin": "1234"}."""
    get_match_row(match_id)
    data = request.get_json(silent=True) or {}
    if not pin_store.check(db(), match_id, data.get("pin")):
        bad_request("That PIN isn't right", 403)
    return {"ok": True}


# ---------------------------------------------------------------- TRMNL API

def trmnl_status():
    conn = db()
    return {
        **pusher.status(),
        "pinned_match_id": trmnl_pinned_id(conn),
        "showing_match_id": trmnl_match_id(conn),
    }


@app.get("/api/trmnl")
def get_trmnl():
    return jsonify(trmnl_status())


@app.put("/api/trmnl")
def put_trmnl():
    """Body: {"match_id": <id>} to pin a match, {"match_id": null} for automatic."""
    data = request.get_json(silent=True) or {}
    match_id = data.get("match_id")
    if match_id is not None:
        if not isinstance(match_id, int):
            bad_request("match_id must be a number or null")
        get_match_row(match_id)
    set_setting(db(), "trmnl_match_id", match_id)
    db().commit()
    changed()
    return jsonify(trmnl_status())


@app.get("/api/trmnl/payload")
def trmnl_payload_json():
    """The merge variables, also usable with TRMNL's Polling strategy."""
    return jsonify(trmnl_payload(db()))


@app.get("/trmnl/markup/<layout>")
def trmnl_markup(layout):
    if layout not in TRMNL_LAYOUTS:
        abort(404)
    return send_from_directory(TRMNL_DIR, f"{layout}.liquid", mimetype="text/plain")


@app.get("/trmnl/preview")
def trmnl_preview():
    """Approximate local render of the TRMNL screen (black and white, 800x480)."""
    from liquid import Template

    data = trmnl_payload(db())
    frames = []
    for layout, height in (("full", 480), ("half_horizontal", 240)):
        with open(os.path.join(TRMNL_DIR, f"{layout}.liquid"), encoding="utf-8") as fh:
            body = Template(fh.read()).render(**data)
        frames.append(
            f'<h2>{layout}</h2><div class="screen" style="height:{height}px">'
            f'<div class="view view--{layout}">{body}</div></div>'
        )
    with open(os.path.join(TRMNL_DIR, "preview.html"), encoding="utf-8") as fh:
        page = fh.read()
    return Response(page.replace("<!--FRAMES-->", "".join(frames)), mimetype="text/html")


init_db()

if __name__ == "__main__":
    pusher.start()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)), debug=True, use_reloader=False)
