"""HTTP routes for demo accounts and their private data."""

import json
import re
import sqlite3
import traceback
from datetime import datetime

import auth
from storage import connect, timestamp, utc_now

MAX_BODY = 64 * 1024
STATUSES = {"want", "visited", "favorite"}
BUDGETS = {"low", "mid", "high"}
AMBIENCES = {"quiet", "lively", "any"}
DIETS = {"vegan", "vegetarian", "gluten_free"}
SAVED_ITEM = re.compile(r"/api/me/saved/([1-9][0-9]{0,18})")
IMPORT_ID = re.compile(r"[1-9][0-9]{0,18}")
NO_SESSION = "Oturum açılmadı"
EMAIL = re.compile(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", re.ASCII)
AUTH_ROUTES = {
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("POST", "/api/auth/google"),
    ("GET", "/api/auth/me"),
}
ROLES = {"user", "business"}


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
    return {"id": user["id"], "email": user["email"], "displayName": user["display_name"], "role": user["role"]}


def account_role(body):
    role = body.get("role", "user")
    if not isinstance(role, str) or role not in ROLES:
        raise ApiError(400, "Geçersiz hesap türü", "role")
    return role


def send(handler, status, body=None, cookie=None, disposition=None):
    if body is not None and cookie is None and disposition is None:
        handler.send_json(status, body)
        return
    handler.send_response(status)
    if cookie is not None:
        handler.send_header("Set-Cookie", cookie)
    if disposition is not None:
        handler.send_header("Content-Disposition", disposition)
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
        """SELECT users.id, email, display_name, password_hash, COALESCE(account.role, 'user') AS role
           FROM users LEFT JOIN user_accounts AS account ON account.user_id = users.id WHERE email = ?""", (email,)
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
    db.execute("DELETE FROM sessions WHERE user_id = ? AND expires_at <= ?",
               (user["id"], timestamp(utc_now())))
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
    if path == "/api/auth/google":
        import google_auth

        return google_auth.handle(handler, ip)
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
    method = handler.command
    auth_route = (method, path) in AUTH_ROUTES
    saved_item = SAVED_ITEM.fullmatch(path) if method in ("PUT", "DELETE") else None
    private_route = saved_item or (method, path) in {
        ("GET", "/api/me/saved"),
        ("POST", "/api/me/import"),
        ("GET", "/api/me/preferences"),
        ("PUT", "/api/me/preferences"),
    }
    privacy_route = (method, path) in {("GET", "/api/me/export"), ("DELETE", "/api/me")}
    from feedback_api import handle as handle_feedback, match_route as match_feedback
    from lists_api import handle as handle_list, match_route as match_list

    list_route = match_list(method, path) if not auth_route and not private_route else None
    feedback_route = match_feedback(method, path) if not auth_route and not private_route and not list_route else None
    if not auth_route and not private_route and not list_route and not feedback_route and not privacy_route:
        return False
    try:
        if handler.command != "GET" and handler.headers.get("X-Onersene-Request") != "1":
            raise ApiError(403, "İstek doğrulanamadı")
        if auth_route:
            handle_auth(handler, path)
        elif privacy_route:
            from privacy_api import handle as handle_privacy

            handle_privacy(handler, businesses)
        elif list_route:
            handle_list(handler, list_route, businesses)
        elif feedback_route:
            handle_feedback(handler, feedback_route, businesses)
        else:
            handle_private(handler, path, saved_item, businesses)
    except ApiError as error:
        send(handler, error.status, error.body)
    except Exception:
        traceback.print_exc()
        send(handler, 500, {"message": "Beklenmeyen bir sunucu hatası oluştu"})
    return True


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


def private_response(handler, path, saved_item, business_ids, db, user_id):
    method = handler.command
    if method == "GET":
        if path == "/api/me/preferences":
            return 200, get_preferences(db, user_id)
        rows = db.execute(
            "SELECT business_id, status, note, updated_at FROM saved_places WHERE user_id = ? ORDER BY business_id",
            (user_id,),
        )
        return 200, [saved_record(row, business_ids) for row in rows]

    body = read_body(handler, required=method != "DELETE")
    if path == "/api/me/preferences":
        return 200, update_preferences(db, user_id, body)
    if path == "/api/me/import":
        from feedback_api import import_history

        db.execute("BEGIN IMMEDIATE")
        result = import_saved(db, user_id, body, business_ids) if "saved" in body else None
        history = import_history(db, user_id, body, business_ids)
        if result is None:
            if not history:
                return 200, import_saved(db, user_id, body, business_ids)
            result = {"imported": 0, "skipped": 0}
        return 200, {**result, **history}

    business_id = int(saved_item[1])
    if business_id not in business_ids:
        raise ApiError(404, "İşletme bulunamadı")
    if method == "PUT":
        return 200, update_saved(db, user_id, business_id, body, business_ids)
    db.execute("DELETE FROM saved_places WHERE user_id = ? AND business_id = ?", (user_id, business_id))
    return 204, None


def handle_private(handler, path, saved_item, businesses):
    token = auth.read_token(handler.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        business_ids = {business["id"] for business in businesses}
        status, body = private_response(handler, path, saved_item, business_ids, db, user["id"])
    send(handler, status, body)
