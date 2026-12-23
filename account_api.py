"""Flask Blueprint for demo accounts, sessions, saved places and preferences."""

import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta

from flask import Blueprint, Response, request

import auth
import catalog
import mailer
from storage import connect, timestamp, utc_now

bp = Blueprint("account", __name__, url_prefix="/api")

MAX_BODY = 64 * 1024
STATUSES = {"want", "visited", "favorite"}
BUDGETS = {"low", "mid", "high"}
AMBIENCES = {"quiet", "lively", "any"}
DIETS = {"vegan", "vegetarian", "gluten_free"}
IMPORT_ID = re.compile(r"[1-9][0-9]{0,18}")
NO_SESSION = "Oturum açılmadı"
EMAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", re.ASCII)
ROLES = {"user", "business"}


class ApiError(Exception):
    def __init__(self, status, message, field=None):
        self.status = status
        self.body = {"message": message}
        if field is not None:
            self.body["field"] = field


def json_response(value, status=200, *, headers=None):
    """Build a UTF-8 JSON Flask response with standard security headers."""
    body = json.dumps(value, ensure_ascii=False)
    response = Response(body, status=status, mimetype="application/json")
    response.headers["Content-Type"] = "application/json; charset=utf-8"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    if headers:
        for key, val in headers.items():
            response.headers[key] = val
    return response


def empty_response(status=204):
    """Build an empty Flask response with standard security headers."""
    response = Response("", status=status)
    response.headers.pop("Content-Type", None)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def reject_constant(value):
    raise ValueError(value)


def read_body(required=True):
    length_text = request.headers.get("Content-Length", "0")
    if not re.fullmatch(r"[0-9]+", length_text):
        raise ApiError(400, "Geçersiz istek uzunluğu")
    length_text = length_text.lstrip("0") or "0"
    if len(length_text) > 5 or int(length_text) > MAX_BODY:
        raise ApiError(413, "İstek gövdesi en fazla 64 KB olabilir")
    length = int(length_text)
    if not required and length == 0:
        return {}
    if request.mimetype != "application/json":
        raise ApiError(415, "İstek gövdesi application/json olmalıdır")
    try:
        raw = request.get_data(cache=False, as_text=True)
        value = json.loads(raw, parse_constant=reject_constant)
    except (ValueError, RecursionError, UnicodeError):
        raise ApiError(400, "Geçersiz JSON gövdesi") from None
    if not isinstance(value, dict):
        raise ApiError(400, "JSON gövdesi bir nesne olmalıdır")
    return value


def require_session(db):
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    user = auth.session_user(db, token)
    if not user:
        raise ApiError(401, NO_SESSION)
    return user


def text_field(body, name, message):
    value = body.get(name)
    if not isinstance(value, str) or "\x00" in value:
        raise ApiError(400, message, name)
    try:
        value.encode("utf-8")
    except UnicodeError:
        raise ApiError(400, message, name) from None
    return value


def validate_email(body):
    email_error = "Geçerli bir e-posta adresi gir"
    email = text_field(body, "email", email_error).strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        raise ApiError(400, email_error, "email")
    return email


def validate_password(body, field_name="password"):
    password_error = "Şifre 8–128 karakter olmalı ve en az bir harf ve bir rakam içermeli"
    password = text_field(body, field_name, password_error)
    if not 8 <= len(password) <= 128 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise ApiError(400, password_error, field_name)
    return password


def validate_display_name(body):
    name_error = "Görünen ad 1–50 karakter olmalıdır"
    name = text_field(body, "displayName", name_error).strip()
    if not 1 <= len(name) <= 50:
        raise ApiError(400, name_error, "displayName")
    return name


def credentials(body):
    return validate_email(body), validate_password(body)


def admin_only(db, user):
    if user["role"] != "admin":
        return False
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='admin_only_users'").fetchone():
        return False
    return bool(db.execute("SELECT 1 FROM admin_only_users WHERE user_id=?", (user["id"],)).fetchone())


@bp.before_app_request
def restrict_admin_workspace():
    if not request.path.startswith(("/api/me/", "/api/my/", "/api/ai/")):
        return
    token = auth.read_token(request.headers)
    if token:
        with connect() as db:
            user = auth.session_user(db, token)
            if user and admin_only(db, user):
                raise ApiError(403, "Bu hesap yalnızca yönetici panelini kullanabilir.")


def session_profile(db, user):
    profile = public_user(user)
    if admin_only(db, user):
        profile["adminOnly"] = True
    return profile


def public_user(user):
    return {"id": user["id"], "email": user["email"], "displayName": user["display_name"], "role": user["role"]}


def account_role(body):
    role = body.get("role", "user")
    if not isinstance(role, str) or role not in ROLES:
        raise ApiError(400, "Geçersiz hesap türü", "role")
    return role


def register(db, body):
    email, password = credentials(body)
    name = validate_display_name(body)
    role = account_role(body)
    password_hash = auth.hash_password(password)
    try:
        user_id = db.execute(
            "INSERT INTO users (email, password_hash, display_name, created_at) VALUES (?, ?, ?, ?)",
            (email, password_hash, name, timestamp(utc_now())),
        ).lastrowid
    except sqlite3.IntegrityError as error:
        message = str(error).lower()
        if "unique" not in message or "users.email" not in message:
            raise
        raise ApiError(409, "Bu e-posta adresi zaten kayıtlı", "email") from None
    db.execute("INSERT INTO user_accounts (user_id, role) VALUES (?, ?)", (user_id, role))
    return {"id": user_id, "email": email, "displayName": name, "role": role}, auth.create_session(db, user_id)


def login(db, body, ip):
    email, password = credentials(body)
    user = db.execute(
        """SELECT users.id, email, display_name, password_hash, account.suspended_at,
                  COALESCE(account.role, 'user') AS role
           FROM users LEFT JOIN user_accounts AS account ON account.user_id = users.id WHERE email = ?""",
        (email,),
    ).fetchone()
    try:
        allowed = auth.logins.check_login(
            (email, ip), lambda: auth.verify_password(password, user["password_hash"] if user else None)
        )
    except auth.ScryptUnavailable:
        raise ApiError(
            503, "Bu hesap bu Python sürümünde doğrulanamıyor. Python 3.11 veya üzerini kullanın."
        ) from None
    if allowed is None:
        raise ApiError(429, "Çok fazla giriş denemesi. Daha sonra tekrar dene.")
    if not allowed:
        raise ApiError(401, "E-posta veya şifre hatalı")
    if body.get("adminLogin") is not True and admin_only(db, user):
        raise ApiError(403, "Bu hesap için Yönetici sekmesinden giriş yap.")
    if body.get("adminLogin") is True and user["role"] != "admin":
        raise ApiError(403, "Bu hesapta yönetici yetkisi yok.")
    if user["suspended_at"] is not None:
        raise ApiError(403, "Hesabın askıya alındı.")
    db.execute(
        "DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?",
        (user["id"], timestamp(utc_now())),
    )
    return session_profile(db, user), auth.create_session(db, user["id"])


def saved_record(row, business_ids):
    return {
        "businessId": row["business_id"],
        "status": row["status"],
        "note": row["note"],
        "updatedAt": row["updated_at"],
        "available": row["business_id"] in business_ids,
    }


def validate_status(body):
    status = body.get("status")
    if not isinstance(status, str) or status not in STATUSES:
        raise ApiError(400, "Geçersiz kayıt durumu", "status")
    return status


def validate_note(body):
    message = "Not en fazla 500 karakter olabilir"
    note = text_field(body, "note", message)
    if len(note.encode("utf-16-le")) > 1000:
        raise ApiError(400, message, "note")
    return note


def update_saved(db, user_id, business_id, body, business_ids):
    status = validate_status(body)
    note = validate_note(body) if "note" in body else None
    db.execute(
        """INSERT INTO saved_places (user_id, business_id, status, note, updated_at)
           VALUES (?, ?, ?, COALESCE(?, ''), ?)
           ON CONFLICT (user_id, business_id) DO UPDATE SET
               status = excluded.status, note = COALESCE(?, saved_places.note),
               updated_at = excluded.updated_at""",
        (user_id, business_id, status, note, timestamp(utc_now()), note),
    )
    row = db.execute(
        """SELECT business_id, status, note, updated_at FROM saved_places
           WHERE user_id = ? AND business_id = ?""",
        (user_id, business_id),
    ).fetchone()
    return saved_record(row, business_ids)


def import_saved(db, user_id, body, business_ids):
    entries = body.get("saved")
    if not isinstance(entries, dict) or len(entries) > 500:
        raise ApiError(400, "Tek seferde en fazla 500 mekân kaydı aktarılabilir", "saved")
    imported = 0
    for key, record in entries.items():
        if not IMPORT_ID.fullmatch(key) or int(key) not in business_ids or not isinstance(record, dict):
            continue
        try:
            status = validate_status(record)
            note = validate_note(record)
            date = text_field(record, "updatedAt", "Geçersiz kayıt tarihi")
            when = datetime.fromisoformat(date[:-1] + "+00:00" if date.endswith("Z") else date)
            if when.tzinfo is None:
                continue
            updated_at = timestamp(when)
        except (ApiError, ValueError, OverflowError):
            continue
        result = db.execute(
            """INSERT INTO saved_places (user_id, business_id, status, note, updated_at)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (user_id, business_id) DO UPDATE SET
                   status = excluded.status, note = excluded.note, updated_at = excluded.updated_at
               WHERE excluded.updated_at > saved_places.updated_at""",
            (user_id, int(key), status, note, updated_at),
        )
        imported += result.rowcount
    return {"imported": imported, "skipped": len(entries) - imported}


def get_preferences(db, user_id):
    row = db.execute(
        "SELECT budget, ambience, diet FROM user_preferences WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return {"budget": None, "ambience": None, "diet": []}
    return {"budget": row["budget"], "ambience": row["ambience"], "diet": json.loads(row["diet"])}


def update_preferences(db, user_id, body):
    for field, allowed in (("budget", BUDGETS), ("ambience", AMBIENCES)):
        value = body.get(field)
        if value is not None and (not isinstance(value, str) or value not in allowed):
            raise ApiError(400, "Geçersiz tercih", field)
    if "diet" in body:
        diet = body["diet"]
        if not isinstance(diet, list) or any(not isinstance(item, str) or item not in DIETS for item in diet):
            raise ApiError(400, "Geçersiz beslenme tercihi", "diet")
        body["diet"] = list(dict.fromkeys(diet))
    db.execute("BEGIN IMMEDIATE")
    preferences = get_preferences(db, user_id)
    preferences.update((field, body[field]) for field in preferences if field in body)
    db.execute(
        """INSERT INTO user_preferences (user_id, budget, ambience, diet, updated_at)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT (user_id) DO UPDATE SET budget = excluded.budget,
               ambience = excluded.ambience, diet = excluded.diet, updated_at = excluded.updated_at""",
        (user_id, preferences["budget"], preferences["ambience"],
         json.dumps(preferences["diet"]), timestamp(utc_now())),
    )
    return preferences


# ---------- auth routes ----------

@bp.get("/auth/me")
def auth_me():
    token = auth.read_token(request.headers)
    if token:
        with connect() as db:
            user = auth.session_user(db, token)
            if user:
                return json_response(session_profile(db, user))
    raise ApiError(401, NO_SESSION)


@bp.get("/auth/me/<path:_rest>")
def auth_me_subpath(_rest):
    raise ApiError(401, NO_SESSION)


@bp.post("/auth/register")
def auth_register():
    ip = request.remote_addr or "127.0.0.1"
    if not auth.registrations.accept_request(ip):
        raise ApiError(429, "Çok fazla kayıt denemesi. Daha sonra tekrar dene.")
    body = read_body(required=True)
    with connect() as db:
        user, token = register(db, body)
    return auth.set_session_cookie(json_response(user, 201), token)


@bp.post("/auth/login")
def auth_login():
    ip = request.remote_addr or "127.0.0.1"
    body = read_body(required=True)
    with connect() as db:
        user, token = login(db, body, ip)
    return auth.set_session_cookie(json_response(user, 200), token)


@bp.post("/auth/logout")
def auth_logout():
    read_body(required=False)
    token = auth.read_token(request.headers)
    if token:
        with connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (auth.token_hash(token),))
    return auth.set_session_cookie(empty_response(204))


@bp.get("/auth/sessions")
def auth_sessions():
    with connect() as db:
        user = require_session(db)
        now = timestamp(utc_now())
        row = db.execute(
            "SELECT COUNT(*) AS cnt FROM sessions WHERE user_id = ? AND expires_at > ?",
            (user["id"], now),
        ).fetchone()
        acc = db.execute(
            """SELECT users.password_hash, account.google_sub
               FROM users LEFT JOIN user_accounts AS account ON account.user_id = users.id
               WHERE users.id = ?""",
            (user["id"],),
        ).fetchone()
    return json_response(
        {
            "activeSessions": int(row["cnt"]),
            "hasPassword": auth.has_usable_password(acc["password_hash"]) if acc else False,
            "googleLinked": bool(acc and acc["google_sub"]),
        },
        200,
    )


@bp.route("/me/profile", methods=["PUT", "PATCH"])
def update_my_profile():
    body = read_body(required=True)
    display_name = validate_display_name(body)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        user = require_session(db)
        db.execute("UPDATE users SET display_name = ? WHERE id = ?", (display_name, user["id"]))
        updated = {
            "id": user["id"],
            "email": user["email"],
            "displayName": display_name,
            "role": user["role"],
        }
    return json_response(updated, 200)


@bp.put("/me/password")
def update_my_password():
    ip = request.remote_addr or "127.0.0.1"
    body = read_body(required=True)
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    new_field = "newPassword" if "newPassword" in body or "password" not in body else "password"
    new_password = validate_password(body, new_field)

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        password_hash, = db.execute(
            "SELECT password_hash FROM users WHERE id = ?", (user["id"],)
        ).fetchone()

        if auth.has_usable_password(password_hash):
            current_password = body.get("currentPassword")

            def verify_current():
                if not isinstance(current_password, str) or not 1 <= len(current_password) <= 128:
                    return False
                try:
                    return auth.verify_password(current_password, password_hash)
                except UnicodeError:
                    return False

            try:
                allowed = auth.logins.check_login((user["email"], ip), verify_current)
            except auth.ScryptUnavailable:
                raise ApiError(
                    503, "Bu hesap bu Python sürümünde doğrulanamıyor. Python 3.11 veya üzerini kullanın."
                ) from None
            if allowed is None:
                raise ApiError(429, "Çok fazla giriş denemesi. Daha sonra tekrar dene.")
            if not allowed:
                raise ApiError(403, "Mevcut şifre doğrulanamadı", "currentPassword")

        now_ts = timestamp(utc_now())
        new_hash = auth.hash_password(new_password)
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user["id"]))
        db.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
            (now_ts, user["id"]),
        )
        revoked = db.execute(
            "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
            (user["id"], auth.token_hash(token)),
        ).rowcount
    return json_response(
        {"message": "Şifren güncellendi.", "hasPassword": True, "revokedOtherSessions": revoked},
        200,
    )


@bp.post("/auth/logout-all")
def auth_logout_all():
    body = read_body(required=False)
    keep_current = bool(body.get("keepCurrent")) if isinstance(body, dict) else False
    token = auth.read_token(request.headers)
    with connect() as db:
        user = require_session(db)
        if keep_current and token:
            cursor = db.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user["id"], auth.token_hash(token)),
            )
            return json_response({"revoked": cursor.rowcount, "activeSessions": 1}, 200)
        cursor = db.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    return auth.set_session_cookie(json_response({"revoked": cursor.rowcount, "activeSessions": 0}, 200))


@bp.post("/auth/google")
def auth_google():
    import google_auth

    ip = request.remote_addr or "127.0.0.1"
    return google_auth.handle(ip)


RESET_REQUEST_OK = {
    "message": "Eğer bu e-posta adresiyle kayıtlı bir hesap varsa şifre sıfırlama bağlantısı gönderildi."
}
RESET_INVALID_ERROR = "Şifre sıfırlama bağlantısı geçersiz veya süresi dolmuş."


@bp.post("/auth/forgot-password")
def auth_forgot_password():
    ip = request.remote_addr or "127.0.0.1"
    if not auth.password_resets.accept_request(("forgot-ip", ip)):
        raise ApiError(429, "Çok fazla şifre sıfırlama isteği. Daha sonra tekrar dene.")
    body = read_body(required=True)
    email = validate_email(body)
    if not auth.password_resets.accept_request(("forgot-email", email)):
        raise ApiError(429, "Çok fazla şifre sıfırlama isteği. Daha sonra tekrar dene.")

    token = None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        user = db.execute("SELECT id, email FROM users WHERE email = ?", (email,)).fetchone()
        if user:
            now = utc_now()
            now_ts = timestamp(now)
            expires_ts = timestamp(now + timedelta(seconds=auth.PASSWORD_RESET_SECONDS))
            token = secrets.token_urlsafe(32)
            db.execute(
                "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now_ts, user["id"]),
            )
            db.execute(
                """INSERT INTO password_reset_tokens (user_id, token_hash, created_at, expires_at)
                   VALUES (?, ?, ?, ?)""",
                (user["id"], auth.token_hash(token), now_ts, expires_ts),
            )
    if token:
        base_url = os.environ.get("ONERSENE_BASE_URL", "").strip().rstrip("/") or request.host_url.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={token}"
        mailer.send_password_reset(email, reset_url)
    return json_response(RESET_REQUEST_OK, 200)


@bp.post("/auth/reset-password")
def auth_reset_password():
    ip = request.remote_addr or "127.0.0.1"
    if not auth.password_resets.accept_request(("reset-ip", ip)):
        raise ApiError(429, "Çok fazla şifre sıfırlama denemesi. Daha sonra tekrar dene.")
    body = read_body(required=True)
    token = body.get("token")
    if not isinstance(token, str) or not auth.TOKEN_PATTERN.fullmatch(token):
        raise ApiError(400, RESET_INVALID_ERROR, "token")
    password = validate_password(body)
    password_hash = auth.hash_password(password)
    now_ts = timestamp(utc_now())
    hashed = auth.token_hash(token)

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """SELECT id, user_id, expires_at, used_at FROM password_reset_tokens
               WHERE token_hash = ?""",
            (hashed,),
        ).fetchone()
        if not row or row["used_at"] is not None or row["expires_at"] <= now_ts:
            raise ApiError(400, RESET_INVALID_ERROR, "token")
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, row["user_id"]))
        db.execute(
            "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
            (now_ts, row["user_id"]),
        )
        db.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
    return auth.set_session_cookie(
        json_response({"message": "Şifren güncellendi. Yeni şifrenle giriş yapabilirsin."}, 200)
    )


# ---------- private saved places & preferences routes ----------

@bp.get("/me/saved")
def list_saved_places():
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    business_ids = {b["id"] for b in catalog.all_businesses()}
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        rows = db.execute(
            "SELECT business_id, status, note, updated_at FROM saved_places WHERE user_id = ? ORDER BY business_id",
            (user["id"],),
        )
        items = [saved_record(row, business_ids) for row in rows]
    return json_response(items)


@bp.put("/me/saved/<pos_int:business_id>")
def save_place(business_id):
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    business_ids = {b["id"] for b in catalog.all_businesses()}
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = read_body(required=True)
        if business_id not in business_ids:
            raise ApiError(404, "İşletme bulunamadı")
        record = update_saved(db, user["id"], business_id, body, business_ids)
    return json_response(record)


@bp.delete("/me/saved/<pos_int:business_id>")
def delete_saved_place(business_id):
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    business_ids = {b["id"] for b in catalog.all_businesses()}
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        read_body(required=False)
        if business_id not in business_ids:
            raise ApiError(404, "İşletme bulunamadı")
        db.execute("DELETE FROM saved_places WHERE user_id = ? AND business_id = ?", (user["id"], business_id))
    return empty_response(204)


@bp.post("/me/import")
def import_user_data():
    from feedback_api import import_history

    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    business_ids = {b["id"] for b in catalog.all_businesses()}
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = read_body(required=True)
        db.execute("BEGIN IMMEDIATE")
        result = import_saved(db, user["id"], body, business_ids) if "saved" in body else None
        history = import_history(db, user["id"], body, business_ids)
        if result is None:
            if not history:
                payload = import_saved(db, user["id"], body, business_ids)
            else:
                payload = {"imported": 0, "skipped": 0, **history}
        else:
            payload = {**result, **history}
    return json_response(payload)


@bp.get("/me/preferences")
def read_preferences():
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        prefs = get_preferences(db, user["id"])
    return json_response(prefs)


@bp.put("/me/preferences")
def write_preferences():
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = read_body(required=True)
        prefs = update_preferences(db, user["id"], body)
    return json_response(prefs)
