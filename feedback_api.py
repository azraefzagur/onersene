"""Visits, feedback prompts, and user-specific discovery controls."""

import os
import re
from datetime import timedelta

import auth
from account_api import ApiError, NO_SESSION, read_body, send
from storage import connect, timestamp, utc_now

ID = r"([1-9][0-9]{0,17})"
SOURCES = ("directions", "manual")
ROUTES = {
    ("POST", "/api/visits"): "visit",
    ("GET", "/api/me/visits"): "visits",
    ("GET", "/api/me/feedback-prompts"): "prompts",
}
ITEM_ROUTES = (
    ("POST", re.compile(rf"/api/me/feedback-prompts/{ID}/dismiss"), "dismiss"),
)


def match_route(method, path):
    operation = ROUTES.get((method, path))
    if operation:
        return operation, None
    for verb, pattern, operation in ITEM_ROUTES:
        match = pattern.fullmatch(path) if method == verb else None
        if match:
            return operation, int(match[1])
    return None


def business_id(value, businesses):
    if type(value) is not int or value <= 0:
        raise ApiError(400, "Geçerli bir işletme kimliği gir", "businessId")
    if value not in businesses:
        raise ApiError(404, "İşletme bulunamadı")
    return value


def business_name(businesses, place):
    return businesses.get(place, {}).get("name")


def visit_payload(row, businesses=None):
    result = {"id": row["id"], "businessId": row["business_id"], "source": row["source"],
              "createdAt": row["created_at"]}
    if businesses is not None:
        result["businessName"] = business_name(businesses, row["business_id"])
    return result


def create_visit(db, user, body, businesses):
    place = business_id(body.get("businessId"), businesses)
    source = body.get("source")
    if source not in SOURCES:
        raise ApiError(400, "Geçersiz ziyaret kaynağı", "source")
    now = utc_now()
    cutoff = now - timedelta(minutes=10) if source == "directions" else now.replace(
        hour=0, minute=0, second=0, microsecond=0)
    row = db.execute(
        """SELECT * FROM visits WHERE user_id = ? AND business_id = ? AND source = ?
           AND created_at >= ? AND created_at <= ? ORDER BY created_at DESC, id DESC LIMIT 1""",
        (user, place, source, timestamp(cutoff), timestamp(now)),
    ).fetchone()
    if row:
        return 200, visit_payload(row)
    created = timestamp(now)
    visit_id = db.execute(
        "INSERT INTO visits (user_id, business_id, source, created_at) VALUES (?, ?, ?, ?)",
        (user, place, source, created),
    ).lastrowid
    return 201, {"id": visit_id, "businessId": place, "source": source, "createdAt": created}


def delay_minutes():
    try:
        return min(1440 * 7, max(0, int(os.environ.get("ONERSENE_FEEDBACK_DELAY_MINUTES", "60"))))
    except ValueError:
        return 60


def prompts(db, user, businesses):
    now = utc_now()
    rows = db.execute(
        """SELECT v.* FROM visits AS v WHERE v.user_id = ? AND v.source = 'directions'
           AND v.created_at >= ? AND v.created_at <= ?
           AND NOT EXISTS (SELECT 1 FROM place_feedback WHERE visit_id = v.id)
           AND NOT EXISTS (SELECT 1 FROM dismissed_prompts WHERE user_id = ? AND visit_id = v.id)
           AND NOT EXISTS (SELECT 1 FROM hidden_businesses WHERE user_id = ? AND business_id = v.business_id)
           ORDER BY v.created_at, v.id""",
        (user, timestamp(now - timedelta(days=7)), timestamp(now - timedelta(minutes=delay_minutes())), user, user),
    )
    return next(([visit_payload(row, businesses)] for row in rows if row["business_id"] in businesses), [])


def owned_visit(db, user, visit_id):
    row = db.execute("SELECT * FROM visits WHERE user_id = ? AND id = ?", (user, visit_id)).fetchone()
    if row is None:
        raise ApiError(404, "Ziyaret bulunamadı")
    return row


def respond(db, operation, identifier, user, body, businesses):
    if operation == "visit":
        return create_visit(db, user, body, businesses)
    if operation == "visits":
        rows = db.execute("SELECT * FROM visits WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 100", (user,))
        return 200, [visit_payload(row, businesses) for row in rows]
    if operation == "prompts":
        return 200, prompts(db, user, businesses)
    owned_visit(db, user, identifier)
    db.execute("INSERT OR IGNORE INTO dismissed_prompts (user_id, visit_id) VALUES (?, ?)", (user, identifier))
    return 204, None


def handle(handler, route, demo_businesses):
    token = auth.read_token(handler.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    operation, identifier = route
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = {}
        if handler.command != "GET":
            body = read_body(handler, required=operation == "visit")
            db.execute("BEGIN IMMEDIATE")
        businesses = {place["id"]: place for place in demo_businesses}
        status, result = respond(db, operation, identifier, user["id"], body, businesses)
    send(handler, status, result)
