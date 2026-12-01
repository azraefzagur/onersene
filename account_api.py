"""HTTP routes for demo accounts and their private data."""

import json
import re
import sqlite3

import auth
from storage import connect, timestamp, utc_now

MAX_BODY = 64 * 1024
NO_SESSION = "Oturum açılmadı"
EMAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", re.ASCII)
AUTH_ROUTES = {
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/me"),
}


class ApiError(Exception):
    def __init__(self, status, message, field=None):
        self.status = status
        self.body = {"message": message}
        if field is not None:
            self.body["field"] = field


def reject_constant(value):
    raise ValueError(value)


def read_body(handler, required):
    length_text = handler.headers.get("Content-Length", "0")
    if not re.fullmatch(r"[0-9]+", length_text):
        raise ApiError(400, "Geçersiz istek uzunluğu")
    length_text = length_text.lstrip("0") or "0"
    if len(length_text) > 5 or int(length_text) > MAX_BODY:
        raise ApiError(413, "İstek gövdesi en fazla 64 KB olabilir")
    length = int(length_text)
    if not required and length == 0:
        return {}
    if handler.headers.get_content_type() != "application/json":
        raise ApiError(415, "İstek gövdesi application/json olmalıdır")
    try:
        value = json.loads(handler.rfile.read(length).decode("utf-8"), parse_constant=reject_constant)
    except (ValueError, RecursionError):
        raise ApiError(400, "Geçersiz JSON gövdesi") from None
    if not isinstance(value, dict):
        raise ApiError(400, "JSON gövdesi bir nesne olmalıdır")
    return value


def text_field(body, name, message):
    value = body.get(name)
    if not isinstance(value, str) or "\x00" in value:
        raise ApiError(400, message, name)
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ApiError(400, message, name) from None
    return value


def credentials(body):
    email_error = "Geçerli bir e-posta adresi gir"
    email = text_field(body, "email", email_error).strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        raise ApiError(400, email_error, "email")
    password_error = "Şifre 8–128 karakter olmalı ve en az bir harf ve bir rakam içermeli"
    password = text_field(body, "password", password_error)
    if not 8 <= len(password) <= 128 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ApiError(400, password_error, "password")
    return email, password


def public_user(user):
    return {"id": user["id"], "email": user["email"], "displayName": user["display_name"]}


def send(handler, status, body=None, cookie=None):
    if body is not None and cookie is None:
        handler.send_json(status, body)
        return
    handler.send_response(status)
    if cookie is not None:
        handler.send_header("Set-Cookie", cookie)
    if body is not None:
        encoded = json.dumps(body, ensure_ascii=False).encode("utf-8")
        handler.send_header("Content-Type", "application/json; charset=utf-8")
        handler.send_header("Content-Length", str(len(encoded)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if body is not None:
        handler.wfile.write(encoded)


def register(db, body):
    email, password = credentials(body)
    name_error = "Görünen ad 1–50 karakter olmalıdır"
    name = text_field(body, "displayName", name_error).strip()
    if not 1 <= len(name) <= 50:
        raise ApiError(400, name_error, "displayName")
    password_hash = auth.hash_password(password)
    try:
        user_id = db.execute(
            "INSERT INTO users (email, password_hash, display_name, created_at) VALUES (?, ?, ?, ?)",
            (email, password_hash, name, timestamp(utc_now())),
        ).lastrowid
    except sqlite3.IntegrityError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise ApiError(409, "Bu e-posta adresi zaten kayıtlı", "email") from None
    return {"id": user_id, "email": email, "displayName": name}, auth.create_session(db, user_id)


def login(db, body, ip):
    email, password = credentials(body)
    user = db.execute(
        "SELECT id, email, display_name, password_hash FROM users WHERE email = ?", (email,)
    ).fetchone()
    allowed = auth.logins.check_login(
        (email, ip), lambda: auth.verify_password(password, user["password_hash"] if user else None)
    )
    if allowed is None:
        raise ApiError(429, "Çok fazla giriş denemesi. Daha sonra tekrar dene.")
    if not allowed:
        raise ApiError(401, "E-posta veya şifre hatalı")
    return public_user(user), auth.create_session(db, user["id"])


def handle_auth(handler, path):
    method = handler.command
    token = auth.read_token(handler.headers)
    if method == "GET":
        if token:
            with connect() as db:
                user = auth.session_user(db, token)
            if user:
                return send(handler, 200, public_user(user))
        raise ApiError(401, NO_SESSION)
    if path == "/api/auth/logout":
        read_body(handler, required=False)
        if token:
            with connect() as db:
                db.execute("DELETE FROM sessions WHERE token_hash = ?", (auth.token_hash(token),))
        return send(handler, 204, cookie=auth.session_cookie())
    ip = handler.client_address[0]
    if path == "/api/auth/register" and not auth.registrations.accept_request(ip):
        raise ApiError(429, "Çok fazla kayıt denemesi. Daha sonra tekrar dene.")
    body = read_body(handler, required=True)
    with connect() as db:
        if path == "/api/auth/register":
            user, token = register(db, body)
            status = 201
        else:
            user, token = login(db, body, ip)
            status = 200
    return send(handler, status, user, auth.session_cookie(token))


def dispatch(handler, path, businesses):
    if (handler.command, path) not in AUTH_ROUTES:
        return False
    try:
        if handler.command != "GET" and handler.headers.get("X-Onersene-Request") != "1":
            raise ApiError(403, "İstek doğrulanamadı")
        handle_auth(handler, path)
    except ApiError as error:
        send(handler, error.status, error.body)
    return True
