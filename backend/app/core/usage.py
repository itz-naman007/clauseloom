"""Persistent chat quota: N assistant messages per user, then a cooldown, enforced on the server.

A "user" is counted under two keys at once, and a message is refused if either key is exhausted:

- a device key from a signed, HttpOnly identity cookie the server issues (survives IP changes);
- a network key derived from the visitor's address (survives clearing cookies or scripting new identities).

Keys are stored as HMACs, never as raw addresses or cookie values. State lives in SQLite so it survives restarts,
and every check-and-increment runs in one write transaction, so concurrent requests cannot exceed the limit.
Any storage failure raises UsageUnavailable and the chat endpoint refuses the request (fail closed).
"""

import hashlib
import hmac
import ipaddress
import secrets
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

COOKIE = "cl_uid"


class UsageUnavailable(Exception):
    """The quota store could not be read or written."""


@dataclass
class Usage:
    limit: int
    remaining: int
    reset_at: float  # epoch seconds when the cooldown ends; 0 when not cooling down

    def reset_in(self, now=None):
        return max(0, round(self.reset_at - (now or time.time()))) if self.reset_at else 0

    def as_dict(self):
        return {"limit": self.limit, "remaining": self.remaining, "reset_in": self.reset_in()}


class LimitReached(Exception):
    def __init__(self, usage: Usage):
        super().__init__("chat limit reached")
        self.usage = usage


class ChatUsage:
    def __init__(self, path, limit, cooldown_seconds, network_limit=None, secret=""):
        self.path = str(path)
        self.limit = limit
        self.network_limit = network_limit or limit
        self.cooldown = cooldown_seconds
        self._lock = threading.Lock()
        self._secret = secret.encode() if secret else b""
        self._ready = False

    # ---------- storage ----------
    def _connect(self):
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.execute("PRAGMA busy_timeout = 5000")
        return db

    def _setup(self, db):
        if self._ready:
            return
        db.execute("PRAGMA journal_mode = WAL")
        db.execute(
            "CREATE TABLE IF NOT EXISTS chat_usage (key TEXT PRIMARY KEY, count INTEGER NOT NULL, "
            "cooldown_until REAL NOT NULL DEFAULT 0, updated REAL NOT NULL)"
        )
        db.execute("CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
        if not self._secret:
            # Generated once and kept with the counters, so identities stay valid across restarts.
            db.execute("INSERT OR IGNORE INTO meta VALUES ('identity_secret', ?)", (secrets.token_hex(32),))
            self._secret = db.execute("SELECT value FROM meta WHERE name = 'identity_secret'").fetchone()[0].encode()
        self._ready = True

    def _run(self, work):
        with self._lock:
            try:
                db = self._connect()
                try:
                    self._setup(db)
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        result = work(db, time.time())
                    except BaseException:
                        db.execute("ROLLBACK")
                        raise
                    db.execute("COMMIT")
                    return result
                finally:
                    db.close()
            except LimitReached:
                raise
            except Exception as exc:
                raise UsageUnavailable() from exc

    def check(self):
        """Open the store now so a broken path is reported at startup rather than on first use."""
        self._run(lambda db, now: None)

    # ---------- identity ----------
    def _sign(self, value):
        if not self._secret:
            self.check()
        return hmac.new(self._secret, value.encode(), hashlib.sha256).hexdigest()

    def identity(self, cookie_value):
        """Return (device_id, cookie_to_set). A missing or forged cookie gets a fresh signed identity."""
        if cookie_value and cookie_value.count(".") == 1:
            device, signature = cookie_value.split(".")
            if len(device) == 32 and hmac.compare_digest(signature, self._sign("device:" + device)):
                return device, None
        device = secrets.token_hex(16)
        return device, f"{device}.{self._sign('device:' + device)}"

    def keys(self, device, address):
        """Storage keys for a device and a network. IPv6 addresses count per /64, the usual per-customer block."""
        try:
            ip = ipaddress.ip_address(address)
            network = str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)
        except ValueError:
            network = address or "unknown"
        return [
            ("device:" + self._sign("device-key:" + device)[:40], self.limit),
            ("network:" + self._sign("network:" + network)[:40], self.network_limit),
        ]

    # ---------- quota ----------
    def _rows(self, db, keys, now):
        rows = {}
        for key, _ in keys:
            row = db.execute("SELECT count, cooldown_until FROM chat_usage WHERE key = ?", (key,)).fetchone()
            count, until = row if row else (0, 0.0)
            if until and now >= until:
                count, until = 0, 0.0  # cooldown over: the counter starts again
            rows[key] = [count, until]
        return rows

    def _usage(self, keys, rows):
        remaining = min(limit - rows[key][0] for key, limit in keys)
        reset_at = max((rows[key][1] for key, _ in keys if rows[key][1]), default=0.0)
        return Usage(self.limit, max(0, min(remaining, self.limit)), reset_at if remaining <= 0 else 0.0)

    def status(self, keys):
        return self._run(lambda db, now: self._usage(keys, self._rows(db, keys, now)))

    def reserve(self, keys):
        """Count one message against every key, atomically, or raise LimitReached without counting anything."""

        def work(db, now):
            rows = self._rows(db, keys, now)
            usage = self._usage(keys, rows)
            if usage.remaining <= 0:
                raise LimitReached(usage)
            for key, limit in keys:
                count = rows[key][0] + 1
                until = now + self.cooldown if count >= limit else 0.0
                rows[key] = [count, until]
                db.execute(
                    "INSERT INTO chat_usage (key, count, cooldown_until, updated) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET count = excluded.count, "
                    "cooldown_until = excluded.cooldown_until, updated = excluded.updated",
                    (key, count, until, now),
                )
            return self._usage(keys, rows)

        return self._run(work)

    def refund(self, keys):
        """Give a message back when the provider failed before answering, ending a cooldown it started."""

        def work(db, now):
            rows = self._rows(db, keys, now)
            for key, limit in keys:
                count = max(0, rows[key][0] - 1)
                until = rows[key][1] if count >= limit else 0.0
                db.execute(
                    "UPDATE chat_usage SET count = ?, cooldown_until = ?, updated = ? WHERE key = ?",
                    (count, until, now, key),
                )
            return self._usage(keys, self._rows(db, keys, now))

        return self._run(work)

    def prune(self, max_age_seconds=30 * 86400):
        """Drop counters nobody has used for a long time and that are not cooling down."""
        self._run(
            lambda db, now: db.execute(
                "DELETE FROM chat_usage WHERE updated < ? AND cooldown_until < ?", (now - max_age_seconds, now)
            )
        )

    def reset(self):
        """Tests only: forget all counters."""
        self._run(lambda db, now: db.execute("DELETE FROM chat_usage"))
