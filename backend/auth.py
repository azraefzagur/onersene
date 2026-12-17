"""Passwords, sessions and Google Sign-In verification."""

import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

SESSION_COOKIE = "onersene_session"
SESSION_DAYS = 30
PBKDF2_ITERATIONS = 310_000


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
    except (AttributeError, ValueError):
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
    return hmac.compare_digest(digest.hex(), digest_hex)


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(conn, user_id):
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (datetime.now(timezone.utc).isoformat(),))
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
        (_token_hash(token), user_id, expires.isoformat()),
    )
    return token


def session_user(conn, token):
    if not token:
        return None
    row = conn.execute(
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ?""",
        (_token_hash(token), datetime.now(timezone.utc).isoformat()),
    ).fetchone()
    return row


def delete_session(conn, token):
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def user_dict(row, business_id=None):
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "role": row["role"],
        "hasPassword": bool(row["password_hash"]),
        "hasGoogle": bool(row["google_sub"]),
        "businessId": business_id,
    }


class GoogleTokenError(Exception):
    pass


def make_google_verifier(client_id):
    """Return a function that checks a Google ID token and returns its claims.

    Google's tokeninfo endpoint checks the signature and expiry; this function
    then checks that the token was issued for this app and that the e-mail is verified.
    """

    def verify(credential):
        if not client_id:
            raise GoogleTokenError("Google ile giriş bu sunucuda ayarlanmadı")
        url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode({"id_token": credential})
        try:
            with urlopen(url, timeout=8) as response:
                claims = json.load(response)
        except (URLError, ValueError, TimeoutError) as error:
            raise GoogleTokenError("Google oturumu doğrulanamadı") from error
        return check_google_claims(claims, client_id)

    return verify


def check_google_claims(claims, client_id):
    if claims.get("aud") != client_id:
        raise GoogleTokenError("Google oturumu bu uygulama için verilmemiş")
    if claims.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
        raise GoogleTokenError("Google oturumu geçersiz")
    if str(claims.get("email_verified")).lower() != "true":
        raise GoogleTokenError("Google hesabının e-posta adresi doğrulanmamış")
    try:
        if int(claims.get("exp", 0)) < time.time():
            raise GoogleTokenError("Google oturumunun süresi dolmuş")
    except (TypeError, ValueError) as error:
        raise GoogleTokenError("Google oturumu geçersiz") from error
    if not claims.get("sub") or not claims.get("email"):
        raise GoogleTokenError("Google oturumu eksik bilgi içeriyor")
    return {"sub": claims["sub"], "email": claims["email"], "name": claims.get("name") or claims["email"].split("@")[0]}
