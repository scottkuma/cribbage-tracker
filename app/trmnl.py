"""Push the current match to a TRMNL e-ink display via a Private Plugin webhook.

TRMNL webhook rules (docs.trmnl.com/go/private-plugins/webhooks):
  POST {"merge_variables": {...}} to https://trmnl.com/api/custom_plugins/<uuid>
  max 5 KB per payload, 12 requests/hour (30 on TRMNL+), 429 when too fast.

Pushes are debounced: changes mark the state dirty, and a background thread
sends the newest data no more often than TRMNL_MIN_INTERVAL seconds.
"""
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

log = logging.getLogger("trmnl")

DEFAULT_BASE = "https://trmnl.com/api/custom_plugins/"
MAX_BYTES = 5000
MAX_RETRIES = 5


def webhook_url_from_env():
    raw = (os.environ.get("TRMNL_WEBHOOK_URL") or "").strip()
    if not raw:
        return None
    if "/" not in raw:          # just the plugin UUID
        return DEFAULT_BASE + raw
    if not raw.startswith(("https://", "http://")):
        log.warning("TRMNL_WEBHOOK_URL must be a URL or a plugin UUID - TRMNL disabled")
        return None
    return raw


def min_interval_from_env():
    try:
        value = int(os.environ.get("TRMNL_MIN_INTERVAL", "300"))
    except ValueError:
        value = 300
    return max(120, value)      # 30/hour is the most TRMNL allows anyone


class TrmnlPusher:
    def __init__(self, url, min_interval, build_payload):
        self.url = url
        self.min_interval = min_interval
        self.build_payload = build_payload
        self._wake = threading.Event()
        self._started = False
        self._lock = threading.Lock()
        self.last_push = 0.0            # monotonic time of last attempt
        self.last_success_at = None     # ISO time, for display
        self.last_error = None
        self.failures = 0

    @property
    def enabled(self):
        return self.url is not None

    def start(self):
        with self._lock:
            if not self.enabled:
                log.info("TRMNL_WEBHOOK_URL is not set - TRMNL pushes are off")
                return
            if self._started:
                return
            self._started = True
        threading.Thread(target=self._run, name="trmnl-pusher", daemon=True).start()
        self.notify()   # send current state at startup
        log.info("TRMNL pushes enabled (every %ss at most)", self.min_interval)

    def notify(self):
        if self.enabled:
            self._wake.set()

    def status(self):
        pending = self._wake.is_set()
        next_in = max(0, int(self.last_push + self.min_interval - time.monotonic())) if self.last_push else 0
        return {
            "configured": self.enabled,
            "pending": pending,
            "next_push_in": next_in if pending else None,
            "last_success_at": self.last_success_at,
            "last_error": self.last_error,
        }

    # -------------------------------------------------------------- worker

    def _run(self):
        while True:
            self._wake.wait()
            wait = self.last_push + self.min_interval - time.monotonic()
            if self.last_push and wait > 0:
                time.sleep(wait)
            # Clear before building so changes made during the send re-trigger.
            self._wake.clear()
            try:
                self._send(self.build_payload())
            except Exception as exc:  # never let the thread die
                log.exception("TRMNL push failed")
                self.last_error = str(exc)

    def _send(self, merge_variables):
        body = json.dumps({"merge_variables": merge_variables}, separators=(",", ":")).encode()
        if len(body) > MAX_BYTES:
            self.last_error = f"Payload too large ({len(body)} bytes)"
            log.error(self.last_error)
            return
        req = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "cribbage-of-cribbage"},
        )
        self.last_push = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                resp.read()
            self.last_success_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.last_error = None
            self.failures = 0
            log.info("TRMNL updated (%d bytes)", len(body))
            return
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            self.last_error = f"HTTP {exc.code}: {detail}"
            retry = exc.code == 429 or exc.code >= 500
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            self.last_error = f"Network error: {exc}"
            retry = True
        log.warning("TRMNL push failed: %s", self.last_error)
        self.failures += 1
        if retry and self.failures <= MAX_RETRIES:
            self._wake.set()    # try again after the interval
