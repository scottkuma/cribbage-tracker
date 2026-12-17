"""Optional per-match PINs, stored in a plain CSV file the admin can open and edit.

The CSV is the only place PINs live (they are not in the database), so editing
it takes effect on the next request, with no restart. It lists every match;
a blank PIN means the match is not locked.

    match_id,pin,player1,player2,match_name
    3,4821,Scott,Kelly,Winter 2027 series
    4,,Scott,Dad,Thanksgiving

This is a convenience lock to stop casual mistakes, not real security.
"""
import csv
import hmac
import logging
import os
import re
import tempfile
import threading

log = logging.getLogger("cribbage.pins")

FIELDS = ["match_id", "pin", "player1", "player2", "match_name"]
PIN_RE = re.compile(r"^\d{4}$")

_lock = threading.RLock()


def valid_pin(value):
    return isinstance(value, str) and bool(PIN_RE.match(value))


def _normalise(raw, match_id):
    """Tidy a PIN typed into the CSV. Spreadsheets turn 0042 into 42, so pad it back."""
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw.isdigit() and len(raw) < 4:
        raw = raw.zfill(4)
    if not valid_pin(raw):
        log.warning("pins.csv: ignoring PIN for match %s, it must be 4 digits", match_id)
        return None
    return raw


class PinStore:
    def __init__(self, path):
        self.path = path

    def read(self):
        """{match_id: pin} for every match that has a PIN."""
        with _lock:
            try:
                with open(self.path, newline="", encoding="utf-8-sig") as fh:
                    rows = list(csv.DictReader(fh))
            except FileNotFoundError:
                return {}
        pins = {}
        for row in rows:
            try:
                match_id = int((row.get("match_id") or "").strip())
            except ValueError:
                continue
            pin = _normalise(row.get("pin"), match_id)
            if pin:
                pins[match_id] = pin
        return pins

    def get(self, match_id):
        return self.read().get(match_id)

    def check(self, match_id, attempt):
        """True if the match has no PIN or the attempt matches it."""
        pin = self.get(match_id)
        if pin is None:
            return True
        return isinstance(attempt, str) and hmac.compare_digest(pin, attempt.strip())

    def sync(self, matches, changes=None):
        """Rewrite the CSV so it lists exactly these matches.

        matches: rows with id, player1, player2, name.
        changes: {match_id: pin or None} to set or clear; other PINs are kept
        as they are in the file (including any the admin just edited).
        """
        with _lock:
            pins = self.read()
            for match_id, pin in (changes or {}).items():
                if pin:
                    pins[match_id] = pin
                else:
                    pins.pop(match_id, None)
            folder = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(folder, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".pins-", suffix=".csv", dir=folder)
            try:
                with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
                    writer = csv.writer(fh)
                    writer.writerow(FIELDS)
                    for m in sorted(matches, key=lambda m: m["id"]):
                        writer.writerow([m["id"], pins.get(m["id"], ""),
                                         m["player1"], m["player2"], m["name"]])
                os.chmod(tmp, 0o664)
                os.replace(tmp, self.path)
            except BaseException:
                try:
                    os.unlink(tmp)
                except FileNotFoundError:
                    pass
                raise
