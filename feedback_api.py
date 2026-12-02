"""Visits, feedback prompts, and user-specific discovery controls."""

import os
import re
from collections import Counter
from datetime import datetime, timedelta

import auth
from account_api import ApiError, NO_SESSION, get_preferences, read_body, send
from storage import connect, timestamp, utc_now

ID = r"([1-9][0-9]{0,17})"
SOURCES = ("directions", "manual")
REASONS = {
    1: {"quiet": "Sessizdi", "fast_service": "Hızlı servis", "good_price": "Uygun fiyat",
        "view": "Manzara", "work_friendly": "Çalışmaya uygun", "tasty": "Lezzetliydi"},
    -1: {"crowded": "Kalabalıktı", "expensive": "Pahalı", "closed": "Kapalıydı",
         "wrong_info": "Bilgi yanlıştı", "slow_service": "Servis yavaş"},
}
ROUTES = {
    ("POST", "/api/visits"): "visit",
    ("GET", "/api/me/visits"): "visits",
    ("GET", "/api/me/feedback-prompts"): "prompts",
    ("POST", "/api/feedback"): "add_feedback",
    ("GET", "/api/me/feedback"): "feedback",
    ("GET", "/api/me/hidden"): "hidden",
    ("GET", "/api/me/insights"): "insights",
    ("DELETE", "/api/me/feedback"): "reset_history",
}
ITEM_ROUTES = (
    ("POST", re.compile(rf"/api/me/feedback-prompts/{ID}/dismiss"), "dismiss"),
    ("DELETE", re.compile(rf"/api/me/feedback/{ID}"), "delete_feedback"),
    ("PUT", re.compile(rf"/api/me/hidden/{ID}"), "hide"),
    ("DELETE", re.compile(rf"/api/me/hidden/{ID}"), "unhide"),
    ("DELETE", re.compile(r"/api/me/insights/reasons/([^/]+)"), "forget_reason"),
)


def match_route(method, path):
    operation = ROUTES.get((method, path))
    if operation:
        return operation, None
    for verb, pattern, operation in ITEM_ROUTES:
        match = pattern.fullmatch(path) if method == verb else None
        if match:
            return operation, match[1] if operation == "forget_reason" else int(match[1])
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


def feedback_values(body):
    value = body.get("value")
    if type(value) is not int or value not in REASONS:
        raise ApiError(400, "Geçersiz geri bildirim değeri", "value")
    reasons = body.get("reasons", [])
    if not isinstance(reasons, list) or any(type(code) is not str or code not in REASONS[value] for code in reasons):
        raise ApiError(400, "Geçersiz geri bildirim sebebi", "reasons")
    reasons = sorted(set(reasons))
    if len(reasons) > 5:
        raise ApiError(400, "En fazla 5 sebep seçilebilir", "reasons")
    return value, reasons


def insert_feedback(db, user, place, visit, value, reasons, created):
    feedback_id = db.execute(
        "INSERT INTO place_feedback (user_id, business_id, visit_id, value, created_at) VALUES (?, ?, ?, ?, ?)",
        (user, place, visit, value, created),
    ).lastrowid
    db.executemany(
        "INSERT INTO feedback_reasons (feedback_id, reason_code) VALUES (?, ?)",
        ((feedback_id, code) for code in reasons),
    )
    return feedback_id


def feedback_payload(identifier, place, visit, value, reasons, created, businesses):
    return {"id": identifier, "businessId": place, "businessName": business_name(businesses, place),
            "visitId": visit, "value": value, "reasons": reasons, "createdAt": created}


def add_feedback(db, user, body, businesses):
    place = business_id(body.get("businessId"), businesses)
    value, reasons = feedback_values(body)
    visit = body.get("visitId")
    if visit is not None:
        if type(visit) is not int or not 0 < visit <= 2**63 - 1:
            raise ApiError(404, "Ziyaret bulunamadı")
        if owned_visit(db, user, visit)["business_id"] != place:
            raise ApiError(404, "Ziyaret bulunamadı")
        if db.execute("SELECT 1 FROM place_feedback WHERE visit_id = ?", (visit,)).fetchone():
            raise ApiError(409, "Bu ziyaret daha önce değerlendirildi")
    created = timestamp(utc_now())
    identifier = insert_feedback(db, user, place, visit, value, reasons, created)
    return feedback_payload(identifier, place, visit, value, reasons, created, businesses)


def feedback_history(db, user, businesses):
    rows = db.execute(
        """SELECT f.*, r.reason_code FROM place_feedback AS f
           LEFT JOIN feedback_reasons AS r ON r.feedback_id = f.id WHERE f.user_id = ?
           ORDER BY f.created_at DESC, f.id DESC, r.reason_code""", (user,),
    )
    records = {}
    for row in rows:
        identifier = row["id"]
        if identifier not in records:
            records[identifier] = feedback_payload(identifier, row["business_id"], row["visit_id"],
                                                  row["value"], [], row["created_at"], businesses)
        if row["reason_code"] is not None:
            records[identifier]["reasons"].append(row["reason_code"])
    return list(records.values())


def hidden_record(place, created, businesses):
    return {"businessId": place, "createdAt": created, "available": place in businesses}


def insights(db, user, businesses):
    history = feedback_history(db, user, businesses)
    latest = {}
    for entry in history:
        latest.setdefault(entry["businessId"], entry)
    counters = {1: Counter(), -1: Counter()}
    for entry in latest.values():
        polarity = entry["value"]
        counters[polarity].update(code for code in entry["reasons"] if code in REASONS[polarity])

    def reasons_for(value):
        ranked = sorted(counters[value].items(), key=lambda entry: (-entry[1], entry[0]))
        return [{"code": code, "label": REASONS[value][code], "count": count}
                for code, count in ranked[:5] if count >= 2]

    saved = db.execute("SELECT business_id, status FROM saved_places WHERE user_id = ?", (user,)).fetchall()
    categories = Counter()
    names = {}
    for entry in saved:
        business = businesses.get(entry["business_id"])
        if business and entry["status"] == "favorite":
            category = business["categoryId"]
            categories[category] += 1
            names[category] = business["categoryName"]
    ranked_categories = sorted(categories.items(), key=lambda entry: (-entry[1], entry[0]))
    visits = db.execute("SELECT COUNT(*) FROM visits WHERE user_id = ?", (user,)).fetchone()[0]
    return {
        "likes": reasons_for(1),
        "dislikes": reasons_for(-1),
        "favoriteCategories": [{"categoryId": category, "name": names[category], "count": count}
                               for category, count in ranked_categories[:5]],
        "preferences": get_preferences(db, user),
        "totals": {"saved": len(saved), "visits": visits, "feedback": len(history)},
    }


def forget_reason(db, user, code):
    if not any(code in labels for labels in REASONS.values()):
        raise ApiError(400, "Geçersiz geri bildirim sebebi", "code")
    db.execute(
        """DELETE FROM feedback_reasons WHERE reason_code = ?
           AND feedback_id IN (SELECT id FROM place_feedback WHERE user_id = ?)""", (code, user),
    )


def reset_history(db, user, body):
    if body.get("confirm") is not True:
        raise ApiError(400, "Geçmişi sıfırlamak için onay gerekli", "confirm")
    db.execute("DELETE FROM place_feedback WHERE user_id = ?", (user,))
    db.execute("DELETE FROM dismissed_prompts WHERE user_id = ?", (user,))
    db.execute("DELETE FROM visits WHERE user_id = ?", (user,))


def respond(db, operation, identifier, user, body, businesses):
    if operation == "insights":
        return 200, insights(db, user, businesses)
    if operation == "forget_reason":
        forget_reason(db, user, identifier)
        return 204, None
    if operation == "reset_history":
        reset_history(db, user, body)
        return 204, None
    if operation == "visit":
        return create_visit(db, user, body, businesses)
    if operation == "visits":
        rows = db.execute("SELECT * FROM visits WHERE user_id = ? ORDER BY created_at DESC, id DESC LIMIT 100", (user,))
        return 200, [visit_payload(row, businesses) for row in rows]
    if operation == "prompts":
        return 200, prompts(db, user, businesses)
    if operation == "dismiss":
        owned_visit(db, user, identifier)
        db.execute("INSERT OR IGNORE INTO dismissed_prompts (user_id, visit_id) VALUES (?, ?)", (user, identifier))
        return 204, None
    if operation == "add_feedback":
        return 201, add_feedback(db, user, body, businesses)
    if operation == "feedback":
        return 200, feedback_history(db, user, businesses)
    if operation == "delete_feedback":
        deleted = db.execute("DELETE FROM place_feedback WHERE user_id = ? AND id = ?", (user, identifier))
        if not deleted.rowcount:
            raise ApiError(404, "Geri bildirim bulunamadı")
        return 204, None
    if operation == "hidden":
        rows = db.execute("SELECT * FROM hidden_businesses WHERE user_id = ? ORDER BY created_at DESC, business_id", (user,))
        return 200, [hidden_record(row["business_id"], row["created_at"], businesses) for row in rows]
    if operation == "hide":
        place = business_id(identifier, businesses)
        db.execute("INSERT OR IGNORE INTO hidden_businesses (user_id, business_id, created_at) VALUES (?, ?, ?)",
                   (user, place, timestamp(utc_now())))
        row = db.execute("SELECT created_at FROM hidden_businesses WHERE user_id = ? AND business_id = ?", (user, place)).fetchone()
        return 200, hidden_record(place, row["created_at"], businesses)
    db.execute("DELETE FROM hidden_businesses WHERE user_id = ? AND business_id = ?", (user, identifier))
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
            body = read_body(handler, required=operation in ("visit", "add_feedback"))
            db.execute("BEGIN IMMEDIATE")
        if operation == "insights":
            db.execute("BEGIN")
        businesses = {place["id"]: place for place in demo_businesses}
        status, result = respond(db, operation, identifier, user["id"], body, businesses)
    send(handler, status, result)



def import_time(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        return timestamp(parsed) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def local_id(value):
    if type(value) is int and value > 0:
        return str(value)
    return value if isinstance(value, str) and 0 < len(value) <= 100 else None


def import_history(db, user, body, businesses):
    fields = ("visits", "feedback", "hidden", "dismissedPrompts")
    if not any(field in body for field in fields):
        return {}
    for field in fields:
        entries = body.get(field, [])
        if not isinstance(entries, list) or len(entries) > 500:
            raise ApiError(400, "Tek seferde en fazla 500 kayıt aktarılabilir", field)

    counts = {"importedVisits": 0, "importedFeedback": 0, "importedHidden": 0, "importedDismissedPrompts": 0}
    visits = {}
    for record in body.get("visits", []):
        if not isinstance(record, dict):
            continue
        identifier = local_id(record.get("id"))
        place, source = record.get("businessId"), record.get("source")
        created = import_time(record.get("createdAt"))
        if not identifier or identifier in visits or type(place) is not int or place not in businesses or source not in SOURCES or not created:
            continue
        values = (user, place, source, created)
        existing = db.execute(
            "SELECT id FROM visits WHERE user_id = ? AND business_id = ? AND source = ? AND created_at = ? ORDER BY id LIMIT 1",
            values,
        ).fetchone()
        if existing:
            server_id = existing["id"]
        else:
            server_id = db.execute(
                "INSERT INTO visits (user_id, business_id, source, created_at) VALUES (?, ?, ?, ?)", values
            ).lastrowid
            counts["importedVisits"] += 1
        visits[identifier] = (server_id, place)

    for record in body.get("feedback", []):
        if not isinstance(record, dict):
            continue
        place = record.get("businessId")
        created = import_time(record.get("createdAt"))
        if type(place) is not int or place not in businesses or not created:
            continue
        try:
            value, reasons = feedback_values(record)
        except ApiError:
            continue
        visit = None
        if record.get("visitId") is not None:
            mapped = visits.get(local_id(record["visitId"]))
            if not mapped or mapped[1] != place:
                continue
            visit = mapped[0]
            exists = db.execute("SELECT 1 FROM place_feedback WHERE visit_id = ?", (visit,)).fetchone()
        else:
            exists = db.execute(
                """SELECT 1 FROM place_feedback WHERE user_id = ? AND business_id = ?
                   AND value = ? AND created_at = ? AND visit_id IS NULL""",
                (user, place, value, created),
            ).fetchone()
        if not exists:
            insert_feedback(db, user, place, visit, value, reasons, created)
            counts["importedFeedback"] += 1

    for record in body.get("hidden", []):
        if not isinstance(record, dict):
            continue
        place = record.get("businessId")
        created = import_time(record.get("createdAt"))
        if type(place) is int and place in businesses and created:
            counts["importedHidden"] += db.execute(
                "INSERT OR IGNORE INTO hidden_businesses VALUES (?, ?, ?)", (user, place, created)
            ).rowcount

    for identifier in body.get("dismissedPrompts", []):
        mapped = visits.get(local_id(identifier))
        if mapped:
            counts["importedDismissedPrompts"] += db.execute(
                "INSERT OR IGNORE INTO dismissed_prompts VALUES (?, ?)", (user, mapped[0])
            ).rowcount
    return counts
