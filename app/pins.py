"""Optional per-match PINs.

The PIN itself is never stored. The database keeps a salted, slow hash of it
(matches.pin_hash), and the app checks what people type against that hash.

pins.csv, next to the database, is the admin's switch. It lists every match;
the pin column shows "locked" or is blank, never the PIN:

    match_id,pin,player1,player2,match_name
    3,locked,Scott,Kelly,Winter 2027 series
    4,,Scott,Dad,Thanksgiving

The admin can edit the pin column, and the change applies on the next request:
  - blank it            -> the match is unlocked (its hash is deleted)
  - type 4 digits       -> that becomes the match's PIN (lock or reset); the
                           app hashes it and changes the cell back to "locked"

This is a convenience lock to stop casual mistakes, not real security: a
4-digit PIN has only 10,000 possibilities, so anyone with the database file
and a script can find it.
"""
import csv
import hashlib
import hmac
import logging
import os
import re
import secrets
import tempfile
import threading

log = logging.getLogger("cribbage.pins")

FIELDS = ["match_id", "pin", "player1", "player2", "match_name"]
PIN_RE = re.compile(r"^\d{4}$")
LOCKED = "locked"
ITERATIONS = 200_000

_lock = threading.RLock()


def valid_pin(value):
    return isinstance(value, str) and bool(PIN_RE.match(value))


def hash_pin(pin):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_pin(pin, stored):
    try:
        algo, iterations, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        test = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), int(iterations))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(test.hex(), digest)


def _digits(raw):
    """A PIN typed into the CSV, or None. Spreadsheets turn 0042 into 42, so pad it back."""
    if raw.isdigit() and len(raw) < 4:
        raw = raw.zfill(4)
    return raw if valid_pin(raw) else None


class PinStore:
    def __init__(self, path):
        self.path = path

    # ------------------------------------------------------------ database side

    def check(self, conn, match_id, attempt):
        """True if the match has no PIN or the attempt matches it."""
        row = conn.execute("SELECT pin_hash FROM matches WHERE id = ?", (match_id,)).fetchone()
        if row is None or not row["pin_hash"]:
            return True
        return isinstance(attempt, str) and verify_pin(attempt.strip(), row["pin_hash"])

    def apply(self, conn, changes=None):
        """Pick up admin edits to the CSV, apply the app's own changes
        ({match_id: pin or None}), then rewrite the CSV from the database."""
        with _lock:
            self.reconcile(conn, rewrite=False)
            for match_id, pin in (changes or {}).items():
                conn.execute("UPDATE matches SET pin_hash = ? WHERE id = ?",
                             (hash_pin(pin) if pin else None, match_id))
            conn.commit()
            self.write(conn)

    # ------------------------------------------------------------ CSV side

    def _read_csv(self):
        try:
            with open(self.path, newline="", encoding="utf-8-sig") as fh:
                return list(csv.DictReader(fh))
        except FileNotFoundError:
            return None

    def reconcile(self, conn, rewrite=True):
        """Apply admin edits in pins.csv to the database.

        A blank cell unlocks, 4 digits set a new PIN, "locked" leaves it as is.
        The file is rewritten when it doesn't match the database, so typed
        PINs are replaced with "locked" right away. A missing file or a
        missing row changes nothing; the file is simply recreated.
        """
        with _lock:
            rows = self._read_csv()
            current = {r["id"]: bool(r["pin_hash"])
                       for r in conn.execute("SELECT id, pin_hash FROM matches")}
            if rows is None:
                if rewrite:
                    self.write(conn)
                return
            stale = False
            seen = set()
            for row in rows:
                try:
                    match_id = int((row.get("match_id") or "").strip())
                except ValueError:
                    stale = True
                    continue
                if match_id not in current or match_id in seen:
                    stale = True
                    continue
                seen.add(match_id)
                raw = (row.get("pin") or "").strip()
                if not raw:
                    if current[match_id]:
                        conn.execute("UPDATE matches SET pin_hash = NULL WHERE id = ?", (match_id,))
                        log.info("pins.csv: match %s unlocked", match_id)
                        current[match_id] = False
                elif raw.lower() == LOCKED:
                    if not current[match_id]:
                        log.warning("pins.csv: match %s says locked but has no PIN;"
                                    " type 4 digits to set one", match_id)
                        stale = True
                    elif raw != LOCKED:
                        stale = True
                else:
                    pin = _digits(raw)
                    if pin:
                        conn.execute("UPDATE matches SET pin_hash = ? WHERE id = ?",
                                     (hash_pin(pin), match_id))
                        log.info("pins.csv: new PIN set for match %s", match_id)
                        current[match_id] = True
                    else:
                        log.warning("pins.csv: ignoring the value for match %s; use 4 digits,"
                                    " 'locked', or blank", match_id)
                    stale = True
            if set(current) - seen:
                stale = True
            conn.commit()
            if stale and rewrite:
                self.write(conn)

    def write(self, conn):
        """Rewrite the CSV so it lists every match, with "locked" or blank."""
        with _lock:
            matches = conn.execute(
                "SELECT id, name, player1, player2, pin_hash FROM matches ORDER BY id").fetchall()
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".pins-", suffix=".csv", dir=folder)
            try:
                with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
                    writer = csv.writer(fh)
                    writer.writerow(FIELDS)
                    for m in matches:
                        writer.writerow([m["id"], LOCKED if m["pin_hash"] else "",
                                         m["player1"], m["player2"], m["name"]])
                os.chmod(tmp, 0o664)
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except FileNotFoundError:
                    pass
                raise
