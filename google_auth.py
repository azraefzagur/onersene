"""Sign-in with a Google ID token from Google Identity Services."""

import json
import os
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import auth
from account_api import ApiError, account_role, json_response, session_profile, read_body
from storage import connect, timestamp, utc_now

ISSUERS = {"accounts.google.com", "https://accounts.google.com"}
attempts = auth.RateLimit(20, 900)


class GoogleTokenError(Exception):
    pass


def client_id():
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip()


def check_claims(claims, expected_client_id):
    if claims.get("aud") != expected_client_id:
        raise GoogleTokenError("Google oturumu bu uygulama için verilmemiş")
    if claims.get("iss") not in ISSUERS:
        raise GoogleTokenError("Google oturumu geçersiz")
    if str(claims.get("email_verified")).lower() != "true":
        raise GoogleTokenError("Google hesabının e-posta adresi doğrulanmamış")
    try:
        expired = int(claims.get("exp", 0)) < time.time()
    except (TypeError, ValueError):
        raise GoogleTokenError("Google oturumu geçersiz") from None
    if expired:
        raise GoogleTokenError("Google oturumunun süresi dolmuş")
    email = claims.get("email")
    if not claims.get("sub") or not isinstance(email, str) or "@" not in email:
        raise GoogleTokenError("Google oturumu eksik bilgi içeriyor")
    name = str(claims.get("name") or email.split("@")[0]).strip()[:50] or "Google kullanıcısı"
    return {"sub": str(claims["sub"]), "email": email.strip().lower(), "name": name}


def verify_token(credential):
    """Google's tokeninfo endpoint checks the signature and expiry; we check the audience."""
    expected = client_id()
    if not expected:
        raise GoogleTokenError("Google ile giriş bu sunucuda ayarlanmadı")
    url = "https://oauth2.googleapis.com/tokeninfo?" + urlencode({"id_token": credential})
    try:
        with urlopen(url, timeout=8) as response:
            claims = json.load(response)
    except (URLError, ValueError, TimeoutError):
        raise GoogleTokenError("Google oturumu doğrulanamadı") from None
    return check_claims(claims, expected)


def find_or_create(db, claims, role):
    select = """SELECT users.id, email, display_name, COALESCE(account.role, 'user') AS role,
                       account.google_sub, account.suspended_at
                FROM users LEFT JOIN user_accounts AS account ON account.user_id = users.id"""
    user = db.execute(select + " WHERE account.google_sub = ?", (claims["sub"],)).fetchone()
    if user:
        if user["suspended_at"] is not None:
            raise ApiError(403, "Hesabın askıya alındı.")
        db.execute(
            "DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?",
            (user["id"], timestamp(utc_now())),
        )
        return user, 200
    user = db.execute(select + " WHERE email = ?", (claims["email"],)).fetchone()
    if user and user["suspended_at"] is not None:
        raise ApiError(403, "Hesabın askıya alındı.")
    if user and user["google_sub"]:
        raise ApiError(409, "Bu e-posta başka bir Google hesabına bağlı")
    if user:
        # Google has verified the address, so the existing account is linked to it.
        db.execute(
            """INSERT INTO user_accounts (user_id, role, google_sub) VALUES (?, 'user', ?)
               ON CONFLICT (user_id) DO UPDATE SET google_sub = excluded.google_sub""",
            (user["id"], claims["sub"]),
        )
        db.execute(
            "DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?",
            (user["id"], timestamp(utc_now())),
        )
        return user, 200
    user_id = db.execute(
        "INSERT INTO users (email, password_hash, display_name, created_at) VALUES (?, ?, ?, ?)",
        (claims["email"], auth.NO_PASSWORD, claims["name"], timestamp(utc_now())),
    ).lastrowid
    db.execute("INSERT INTO user_accounts (user_id, role, google_sub) VALUES (?, ?, ?)",
               (user_id, role, claims["sub"]))
    return {"id": user_id, "email": claims["email"], "display_name": claims["name"], "role": role}, 201


def handle(ip):
    if not attempts.accept_request(ip):
        raise ApiError(429, "Çok fazla giriş denemesi. Daha sonra tekrar dene.")
    body = read_body(required=True)
    credential = body.get("credential")
    if not isinstance(credential, str) or not 1 <= len(credential) <= 4096:
        raise ApiError(400, "Google oturumu eksik", "credential")
    admin_login = body.get("role") == "admin"
    role = "user" if admin_login else account_role(body)
    try:
        claims = verify_token(credential)
    except GoogleTokenError as error:
        raise ApiError(401, str(error)) from None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if admin_login:
            user = db.execute("""SELECT users.id, users.email, users.display_name, account.role
                                 FROM users JOIN user_accounts AS account ON users.id = account.user_id
                                 WHERE account.google_sub = ? AND account.role = 'admin'
                                 AND account.suspended_at IS NULL""", (claims["sub"],)).fetchone()
            if not user:
                raise ApiError(403, "Bu Google hesabı etkin bir yönetici hesabına bağlı değil. E-posta ile giriş yapmayı deneyebilirsin.")
            status = 200
        else:
            user, status = find_or_create(db, claims, role)
        profile = session_profile(db, user)
        if not admin_login and profile.get("adminOnly"):
            raise ApiError(403, "Bu hesap için Yönetici sekmesinden giriş yap.")
        token = auth.create_session(db, user["id"])
    return auth.set_session_cookie(json_response(profile, status), token)
