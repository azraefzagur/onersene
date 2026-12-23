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

from storage import timestamp, utc_now

COOKIE_NAME = "onersene_session"
SESSION_SECONDS = 2592000
PASSWORD_RESET_SECONDS = 3600
SCRYPT_COST = (2**14, 8, 1)
PBKDF2_ITERATIONS = 600000
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
NO_PASSWORD = "!google"
DUMMY_SALT = bytes(16)


class ScryptUnavailable(Exception):
    pass


def digest_scrypt(password, salt):
    scrypt = getattr(hashlib, "scrypt", None)
    if scrypt is None:
        raise ScryptUnavailable
    n, r, p = SCRYPT_COST
    return scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64)


def digest_pbkdf2(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations=PBKDF2_ITERATIONS, dklen=32
    )


def hash_password(password):
    salt = secrets.token_bytes(16)
    if hasattr(hashlib, "scrypt"):
        n, r, p = SCRYPT_COST
        return f"scrypt${n}${r}${p}${salt.hex()}${digest_scrypt(password, salt).hex()}"
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest_pbkdf2(password, salt).hex()}"


def has_usable_password(encoded):
    return isinstance(encoded, str) and "$" in encoded


def verify_password(password, encoded):
    # Accounts created with Google sign-in have no usable password ("!google").
    if not has_usable_password(encoded):
        digest = digest_scrypt if hasattr(hashlib, "scrypt") else digest_pbkdf2
        dummy = digest(password, DUMMY_SALT)
        hmac.compare_digest(dummy, bytes(len(dummy)))
        return False
    algorithm, *parameters, salt, digest = encoded.split("$")
    if algorithm == "scrypt" and tuple(map(int, parameters)) == SCRYPT_COST:
        actual = digest_scrypt(password, bytes.fromhex(salt))
    elif algorithm == "pbkdf2_sha256" and parameters == [str(PBKDF2_ITERATIONS)]:
        actual = digest_pbkdf2(password, bytes.fromhex(salt))
    else:
        return False
    return hmac.compare_digest(actual, bytes.fromhex(digest))


def token_hash(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def read_token(headers):
    # JSON-valued cookies such as g_state can break whole-header parsing.
    # Only accept one unambiguous session value in the format we issue.
    if hasattr(headers, "getlist"):
        fields = headers.getlist("Cookie")
    elif hasattr(headers, "get_all"):
        fields = headers.get_all("Cookie") or []
    else:
        fields = [headers.get("Cookie", "")]
    token = None
    for field in fields:
        for pair in field.split(";"):
            name, separator, value = pair.strip().partition("=")
            if name.strip() != COOKIE_NAME:
                continue
            if token is not None or not separator or not TOKEN_PATTERN.fullmatch(value):
                return None
            token = value
    return token


def session_cookie(token=None):
    age = SESSION_SECONDS if token else 0
    secure = "; Secure" if os.environ.get("ONERSENE_SECURE_COOKIE") == "1" else ""
    return f"{COOKIE_NAME}={token or ''}; HttpOnly; SameSite=Lax; Path=/; Max-Age={age}{secure}"


def set_session_cookie(response, token=None):
    """Attach or clear the session cookie on a Flask response."""
    response.set_cookie(
        COOKIE_NAME,
        token or "",
        max_age=SESSION_SECONDS if token else 0,
        httponly=True,
        samesite="Lax",
        path="/",
        secure=os.environ.get("ONERSENE_SECURE_COOKIE") == "1",
    )
    return response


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
        """SELECT users.id, users.email, users.display_name, COALESCE(account.role, 'user') AS role
           FROM sessions JOIN users ON users.id = sessions.user_id
           LEFT JOIN user_accounts AS account ON account.user_id = users.id
           WHERE sessions.token_hash = ? AND sessions.expires_at > ? AND account.suspended_at IS NULL""",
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
password_resets = RateLimit(5, 900)


def reset_rate_limits():
    registrations.clear()
    logins.clear()
    password_resets.clear()
