"""Password hashing, session cookies, and account rate limits."""

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from collections import deque
from datetime import timedelta
from http.cookies import CookieError, SimpleCookie

from storage import timestamp, utc_now

COOKIE_NAME = "onersene_session"
SESSION_SECONDS = 2592000
SCRYPT_COST = (2**14, 8, 1)
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
DUMMY_SALT = bytes(16)


def digest_password(password, salt):
    n, r, p = SCRYPT_COST
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64)


def hash_password(password):
    salt = secrets.token_bytes(16)
    n, r, p = SCRYPT_COST
    return f"scrypt${n}${r}${p}${salt.hex()}${digest_password(password, salt).hex()}"


def verify_password(password, encoded):
    if encoded is None:
        hmac.compare_digest(digest_password(password, DUMMY_SALT), bytes(64))
        return False
    algorithm, n, r, p, salt, digest = encoded.split("$")
    if algorithm != "scrypt" or (int(n), int(r), int(p)) != SCRYPT_COST:
        return False
    return hmac.compare_digest(digest_password(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def token_hash(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def read_token(headers):
    cookie = SimpleCookie()
    try:
        cookie.load(headers.get("Cookie", ""))
    except CookieError:
        return None
    token = cookie[COOKIE_NAME].value if COOKIE_NAME in cookie else ""
    return token if TOKEN_PATTERN.fullmatch(token) else None


def session_cookie(token=None):
    age = SESSION_SECONDS if token else 0
    secure = "; Secure" if os.environ.get("ONERSENE_SECURE_COOKIE") == "1" else ""
    return f"{COOKIE_NAME}={token or ''}; HttpOnly; SameSite=Lax; Path=/; Max-Age={age}{secure}"


def create_session(db, user_id):
    token = secrets.token_urlsafe(32)
    now = utc_now()
    db.execute(
        "INSERT INTO sessions (user_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (user_id, token_hash(token), timestamp(now), timestamp(now + timedelta(seconds=SESSION_SECONDS))),
    )
    return token


def session_user(db, token):
    return db.execute(
        """SELECT users.id, users.email, users.display_name FROM sessions
           JOIN users ON users.id = sessions.user_id
           WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
        (token_hash(token), timestamp(utc_now())),
    ).fetchone()


class RateLimit:
    def __init__(self, count, period):
        self.count = count
        self.period = period
        self.attempts = {}
        self.lock = threading.Lock()
        self.next_cleanup = 0

    def _recent(self, key):
        now = time.monotonic()
        cutoff = now - self.period
        if now >= self.next_cleanup:
            self.attempts = {
                identity: times for identity, times in self.attempts.items()
                if times and times[-1] > cutoff
            }
            self.next_cleanup = now + self.period
        times = self.attempts.setdefault(key, deque())
        while times and times[0] <= cutoff:
            times.popleft()
        return now, times

    def accept_request(self, key):
        with self.lock:
            now, times = self._recent(key)
            if len(times) >= self.count:
                return False
            times.append(now)
            return True

    def check_login(self, key, verify):
        # Account for a failed attempt before the next verification can start.
        with self.lock:
            now, times = self._recent(key)
            if len(times) >= self.count:
                return None
            if verify():
                return True
            times.append(now)
            return False

    def clear(self):
        with self.lock:
            self.attempts.clear()
            self.next_cleanup = 0


registrations = RateLimit(10, 3600)
logins = RateLimit(5, 900)


def reset_rate_limits():
    registrations.clear()
    logins.clear()
