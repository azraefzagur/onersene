"""Flask Blueprint for list operations, collaborative lists and public sharing."""

import math
import re
import secrets
from datetime import timedelta

from flask import Blueprint, request

import auth
import catalog
from account_api import ApiError, NO_SESSION, empty_response, json_response, read_body, text_field
from storage import connect, timestamp, utc_now

bp = Blueprint("lists", __name__, url_prefix="/api")

ID = r"([1-9][0-9]{0,17})"
TOKEN = re.compile(r"[A-Za-z0-9_-]{22}")
PUBLIC_ERROR = "Bu liste bulunamadı veya paylaşımı kapatıldı."


def not_found():
    return ApiError(404, "Liste bulunamadı")


def items_for(db, list_id):
    return db.execute(
        "SELECT * FROM list_items WHERE list_id = ? ORDER BY position, business_id",
        (list_id,),
    ).fetchall()


def item_payload(row, businesses):
    business = businesses.get(row["business_id"])
    keys = ("name", "categoryName", "address", "rating", "latitude", "longitude")
    return {
        "businessId": row["business_id"],
        "note": row["note"],
        "position": row["position"],
        "addedAt": row["added_at"],
        "available": business is not None,
        "business": {key: business[key] for key in keys} if business else None,
    }


def summary(row, item_count, role="owner"):
    return {
        "id": row["id"], "name": row["name"], "visibility": row["visibility"],
        "isCollaborative": bool(row["is_collaborative"]), "itemCount": item_count,
        "role": role, "updatedAt": row["updated_at"],
    }


def list_all(db, user_id):
    rows = db.execute(
        """SELECT lists.*, (SELECT COUNT(*) FROM list_items WHERE list_id = lists.id) AS item_count
           FROM lists LEFT JOIN list_members AS member ON member.list_id = lists.id AND member.user_id = ?
           WHERE owner_id = ? OR (is_collaborative = 1 AND member.user_id IS NOT NULL)
           ORDER BY updated_at DESC, id DESC""",
        (user_id, user_id),
    )
    return [summary(row, row["item_count"], "owner" if row["owner_id"] == user_id else "editor")
            for row in rows]


def accessible_list(db, list_id, user_id):
    row = db.execute(
        """SELECT lists.* FROM lists
           LEFT JOIN list_members AS member ON member.list_id = lists.id AND member.user_id = ?
           WHERE lists.id = ? AND
                 (owner_id = ? OR (is_collaborative = 1 AND member.user_id IS NOT NULL))""",
        (user_id, list_id, user_id),
    ).fetchone()
    if not row:
        raise not_found()
    return row, "owner" if row["owner_id"] == user_id else "editor"


def member_rows(db, row):
    return db.execute(
        """SELECT id, display_name, 'owner' AS role FROM users WHERE id = ?
           UNION ALL
           SELECT users.id, users.display_name, member.role FROM list_members AS member
           JOIN users ON users.id = member.user_id WHERE member.list_id = ?""",
        (row["owner_id"], row["id"]),
    )


def detail(db, row, role, user_id, businesses):
    rows = db.execute(
        """SELECT item.*, adder.display_name AS added_by_name,
                  COUNT(vote.user_id) AS votes,
                  MAX(CASE WHEN vote.user_id = ? THEN 1 ELSE 0 END) AS voted_by_me
           FROM list_items AS item
           LEFT JOIN users AS adder ON adder.id = item.added_by
           LEFT JOIN list_votes AS vote ON vote.list_id = item.list_id AND vote.business_id = item.business_id
           WHERE item.list_id = ? GROUP BY item.list_id, item.business_id
           ORDER BY votes DESC, item.position, item.business_id""",
        (user_id, row["id"]),
    )
    items = []
    for item in rows:
        payload = item_payload(item, businesses)
        payload.update(votes=item["votes"], votedByMe=bool(item["voted_by_me"]),
                       addedByName=item["added_by_name"],
                       canEdit=role == "owner" or item["added_by"] == user_id)
        items.append(payload)
    result = summary(row, len(items), role)
    result["items"] = items
    result["members"] = [
        {"userId": member["id"], "displayName": member["display_name"], "role": member["role"]}
        for member in member_rows(db, row)
    ]
    if role == "owner":
        result.update(viewToken=row["view_token"], editToken=row["edit_token"])
    return result


def shared(db, token, businesses):
    row = db.execute(
        """SELECT lists.id, lists.name, users.display_name,
                  (is_collaborative = 1 AND edit_token = ?) AS joinable
           FROM lists JOIN users ON users.id = lists.owner_id
           WHERE (view_token = ? AND visibility = 'link') OR (edit_token = ? AND is_collaborative = 1)""",
        (token, token, token),
    ).fetchone()
    if not row:
        raise ApiError(404, PUBLIC_ERROR)
    result = {
        "name": row["name"], "ownerName": row["display_name"],
        "items": [item_payload(item, businesses) for item in items_for(db, row["id"])],
    }
    if row["joinable"]:
        result["joinable"] = True
    return result


def join(db, token, user_id):
    row = db.execute(
        "SELECT id, owner_id FROM lists WHERE edit_token = ? AND is_collaborative = 1", (token,)
    ).fetchone()
    if not row:
        raise ApiError(404, PUBLIC_ERROR)
    if row["owner_id"] == user_id:
        raise ApiError(409, "Zaten bu listenin sahibisin")
    db.execute(
        """INSERT INTO list_members (list_id, user_id, role, joined_at) VALUES (?, ?, 'editor', ?)
           ON CONFLICT (list_id, user_id) DO NOTHING""",
        (row["id"], user_id, timestamp(utc_now())),
    )
    return {"listId": row["id"]}


def valid_name(body):
    message = "Liste adı 1–60 karakter olmalıdır"
    value = text_field(body, "name", message).strip()
    if not 1 <= len(value) <= 60:
        raise ApiError(400, message, "name")
    return value


def valid_visibility(body):
    value = body.get("visibility")
    if value not in ("private", "link"):
        raise ApiError(400, "Geçersiz gizlilik ayarı", "visibility")
    return value


def valid_note(body):
    message = "Not en fazla 500 karakter olabilir"
    note = text_field(body, "note", message)
    if len(note.encode("utf-16-le")) > 1000:
        raise ApiError(400, message, "note")
    return note


def tokens():
    return secrets.token_urlsafe(16), secrets.token_urlsafe(16)


def create(db, user_id, body):
    name, visibility = valid_name(body), valid_visibility(body)
    count = db.execute("SELECT COUNT(*) FROM lists WHERE owner_id = ?", (user_id,)).fetchone()[0]
    if count >= 50:
        raise ApiError(409, "En fazla 50 liste oluşturabilirsin")
    now = timestamp(utc_now())
    list_id = db.execute(
        """INSERT INTO lists (owner_id, name, visibility, view_token, edit_token, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (user_id, name, visibility, *tokens(), now, now),
    ).lastrowid
    return summary(db.execute("SELECT * FROM lists WHERE id = ?", (list_id,)).fetchone(), 0)


def update_list(db, row, body):
    name = valid_name(body) if "name" in body else row["name"]
    visibility = valid_visibility(body) if "visibility" in body else row["visibility"]
    collaborative = body.get("isCollaborative", bool(row["is_collaborative"]))
    if type(collaborative) is not bool:
        raise ApiError(400, "Geçersiz ortak liste ayarı", "isCollaborative")
    db.execute(
        "UPDATE lists SET name = ?, visibility = ?, is_collaborative = ?, updated_at = ? WHERE id = ?",
        (name, visibility, int(collaborative), timestamp(utc_now()), row["id"]),
    )
    return updated_summary(db, row["id"])


def updated_summary(db, list_id):
    row = db.execute("SELECT * FROM lists WHERE id = ?", (list_id,)).fetchone()
    count = db.execute("SELECT COUNT(*) FROM list_items WHERE list_id = ?", (list_id,)).fetchone()[0]
    return summary(row, count)


def touch(db, list_id):
    db.execute("UPDATE lists SET updated_at = ? WHERE id = ?", (timestamp(utc_now()), list_id))


def find_item(db, list_id, business_id):
    row = db.execute(
        "SELECT * FROM list_items WHERE list_id = ? AND business_id = ?", (list_id, business_id)
    ).fetchone()
    if not row:
        raise ApiError(404, "Liste öğesi bulunamadı")
    return row


def add_item(db, list_id, user_id, body, businesses):
    business_id = body.get("businessId")
    if type(business_id) is not int or business_id <= 0:
        raise ApiError(400, "Geçerli bir işletme kimliği gir", "businessId")
    if business_id not in businesses:
        raise ApiError(404, "İşletme bulunamadı")
    note = valid_note(body) if "note" in body else ""
    ids = [item["business_id"] for item in items_for(db, list_id)]
    if business_id in ids:
        raise ApiError(409, "Bu işletme zaten listede")
    if len(ids) >= 200:
        raise ApiError(409, "Bir listede en fazla 200 işletme olabilir")
    db.execute(
        "INSERT INTO list_items (list_id, business_id, added_by, position, note, added_at) VALUES (?, ?, ?, ?, ?, ?)",
        (list_id, business_id, user_id, len(ids), note, timestamp(utc_now())),
    )
    touch(db, list_id)
    return item_payload(find_item(db, list_id, business_id), businesses)


def renumber(db, list_id, ids):
    db.executemany(
        "UPDATE list_items SET position = ? WHERE list_id = ? AND business_id = ?",
        ((position, list_id, business_id) for position, business_id in enumerate(ids)),
    )


def update_item(db, row, body, businesses):
    list_id, business_id = row["list_id"], row["business_id"]
    if "note" in body:
        db.execute("UPDATE list_items SET note = ? WHERE list_id = ? AND business_id = ?",
                   (valid_note(body), list_id, business_id))
    if "position" in body:
        position = body["position"]
        if type(position) is not int or position < 0:
            raise ApiError(400, "Sıra 0 veya pozitif bir tam sayı olmalıdır", "position")
        ids = [item["business_id"] for item in items_for(db, list_id) if item["business_id"] != business_id]
        ids.insert(min(position, len(ids)), business_id)
        renumber(db, list_id, ids)
    touch(db, list_id)
    return item_payload(find_item(db, list_id, business_id), businesses)


def delete_item(db, list_id, business_id):
    db.execute("DELETE FROM list_items WHERE list_id = ? AND business_id = ?", (list_id, business_id))
    renumber(db, list_id, [row["business_id"] for row in items_for(db, list_id)])
    touch(db, list_id)


def rotate(db, list_id):
    view, edit = tokens()
    db.execute("UPDATE lists SET view_token = ?, edit_token = ?, updated_at = ? WHERE id = ?",
               (view, edit, timestamp(utc_now()), list_id))
    return {"viewToken": view, "editToken": edit}


def coordinates(args):
    try:
        lat = float(args.get("lat", ""))
        lng = float(args.get("lng", ""))
    except ValueError:
        return None
    return (lat, lng) if -90 <= lat <= 90 and -180 <= lng <= 180 else None


def distance_to(origin, business):
    lat, lng = map(math.radians, origin)
    business_lat, business_lng = map(math.radians, (business["latitude"], business["longitude"]))
    a = math.sin((business_lat - lat) / 2)**2
    a += math.cos(lat) * math.cos(business_lat) * math.sin((business_lng - lng) / 2)**2
    return 6371000 * 2 * math.asin(math.sqrt(min(1, a)))


def suggest(db, list_id, user_id, args, businesses):
    excluded = args.get("exclude", "").split(",")
    if len(excluded) > 50:
        raise ApiError(400, "En fazla 50 işletme hariç tutulabilir", "exclude")
    blocked = {int(value) for value in excluded if re.fullmatch(ID, value)}
    recent = db.execute(
        """SELECT business_id FROM saved_places
           WHERE user_id = ? AND status IN ('visited', 'favorite') AND updated_at >= ?""",
        (user_id, timestamp(utc_now() - timedelta(days=7))),
    )
    blocked.update(item["business_id"] for item in recent)
    visits = db.execute(
        "SELECT business_id FROM visits WHERE user_id = ? AND created_at >= ?",
        (user_id, timestamp(utc_now() - timedelta(days=7))),
    )
    blocked.update(row["business_id"] for row in visits)
    candidates = [
        businesses[item["business_id"]] for item in items_for(db, list_id)
        if item["business_id"] in businesses and item["business_id"] not in blocked
    ]
    if not candidates:
        return {"business": None, "reason": "Bu listede şu an önerebileceğimiz bir yer yok."}
    origin = coordinates(args)
    if origin is None:
        business = max(candidates, key=lambda item: item["rating"])
        return {"business": business, "reason": "Listendeki en yüksek puanlı yer"}
    distance, _, business = min(
        (distance_to(origin, item), index, item) for index, item in enumerate(candidates)
    )
    label = f"{round(distance)} m" if distance < 1000 else f"{distance / 1000:.1f} km".replace(".", ",")
    return {"business": business, "reason": f"Listende sana en yakın yer ({label})"}


def update_vote(db, list_id, business_id, user_id, add):
    if add:
        cursor = db.execute(
            """INSERT INTO list_votes (list_id, business_id, user_id, created_at) VALUES (?, ?, ?, ?)
               ON CONFLICT (list_id, business_id, user_id) DO NOTHING""",
            (list_id, business_id, user_id, timestamp(utc_now())),
        )
        if cursor.rowcount == 0:
            raise ApiError(409, "Bu işletmeye zaten oy verdin")
        touch(db, list_id)
        return 201, {"votedByMe": True}
    cursor = db.execute(
        "DELETE FROM list_votes WHERE list_id = ? AND business_id = ? AND user_id = ?",
        (list_id, business_id, user_id),
    )
    if cursor.rowcount:
        touch(db, list_id)
    return 204, None


def remove_membership(db, list_id, user_id):
    args = (list_id, user_id)
    removed = db.execute("DELETE FROM list_members WHERE list_id = ? AND user_id = ?", args)
    if removed.rowcount:
        db.execute("DELETE FROM list_votes WHERE list_id = ? AND user_id = ?", args)
        touch(db, list_id)


def _authenticated(action, *, body_required=False, write=False):
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    businesses = {b["id"]: b for b in catalog.all_businesses()}
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = {}
        if write:
            body = read_body(required=body_required)
            db.execute("BEGIN IMMEDIATE")
        status, result = action(db, user["id"], body, businesses)
    return empty_response(status) if result is None else json_response(result, status)


# ---------- public & collaborative sharing routes ----------

@bp.get("/shared/<token>")
def get_shared_list(token):
    if not TOKEN.fullmatch(token):
        raise ApiError(404, PUBLIC_ERROR)
    businesses = {b["id"]: b for b in catalog.all_businesses()}
    with connect() as db:
        result = shared(db, token, businesses)
    return json_response(result)


@bp.post("/shared/<token>/join")
def join_shared_list(token):
    if not auth.read_token(request.headers):
        raise ApiError(401, NO_SESSION)
    if not TOKEN.fullmatch(token):
        raise ApiError(404, PUBLIC_ERROR)
    return _authenticated(lambda db, uid, _body, _biz: (200, join(db, token, uid)), write=True)


# ---------- authenticated list routes ----------

@bp.get("/lists")
def get_lists():
    return _authenticated(lambda db, uid, _body, _biz: (200, list_all(db, uid)))


@bp.post("/lists")
def create_list():
    return _authenticated(lambda db, uid, body, _biz: (201, create(db, uid, body)), body_required=True, write=True)


@bp.get("/lists/<pos_int:list_id>")
def get_list_detail(list_id):
    def action(db, uid, _body, businesses):
        row, role = accessible_list(db, list_id, uid)
        return 200, detail(db, row, role, uid, businesses)
    return _authenticated(action)


@bp.put("/lists/<pos_int:list_id>")
def put_list(list_id):
    def action(db, uid, body, _biz):
        row, role = accessible_list(db, list_id, uid)
        if role != "owner":
            raise not_found()
        return 200, update_list(db, row, body)
    return _authenticated(action, body_required=True, write=True)


@bp.delete("/lists/<pos_int:list_id>")
def delete_list(list_id):
    def action(db, uid, _body, _biz):
        _, role = accessible_list(db, list_id, uid)
        if role != "owner":
            raise not_found()
        db.execute("DELETE FROM lists WHERE id = ?", (list_id,))
        return 204, None
    return _authenticated(action, write=True)


@bp.post("/lists/<pos_int:list_id>/items")
def post_list_item(list_id):
    def action(db, uid, body, businesses):
        accessible_list(db, list_id, uid)
        return 201, add_item(db, list_id, uid, body, businesses)
    return _authenticated(action, body_required=True, write=True)


@bp.put("/lists/<pos_int:list_id>/items/<pos_int:business_id>")
def put_list_item(list_id, business_id):
    def action(db, uid, body, businesses):
        _, role = accessible_list(db, list_id, uid)
        item = find_item(db, list_id, business_id)
        if role != "owner" and (item["added_by"] != uid or "position" in body):
            raise not_found()
        return 200, update_item(db, item, body, businesses)
    return _authenticated(action, body_required=True, write=True)


@bp.delete("/lists/<pos_int:list_id>/items/<pos_int:business_id>")
def remove_list_item(list_id, business_id):
    def action(db, uid, body, _biz):
        _, role = accessible_list(db, list_id, uid)
        item = find_item(db, list_id, business_id)
        if role != "owner" and (item["added_by"] != uid or "position" in body):
            raise not_found()
        delete_item(db, list_id, business_id)
        return 204, None
    return _authenticated(action, write=True)


@bp.post("/lists/<pos_int:list_id>/share/rotate")
def rotate_list_tokens(list_id):
    def action(db, uid, _body, _biz):
        _, role = accessible_list(db, list_id, uid)
        if role != "owner":
            raise not_found()
        return 200, rotate(db, list_id)
    return _authenticated(action, write=True)


@bp.get("/lists/<pos_int:list_id>/suggest")
def suggest_from_list(list_id):
    def action(db, uid, _body, businesses):
        accessible_list(db, list_id, uid)
        return 200, suggest(db, list_id, uid, request.args, businesses)
    return _authenticated(action)


@bp.delete("/lists/<pos_int:list_id>/members/me")
def leave_list(list_id):
    def action(db, uid, _body, _biz):
        _, role = accessible_list(db, list_id, uid)
        if role == "owner":
            raise ApiError(409, "Liste sahibi listeden ayrılamaz")
        remove_membership(db, list_id, uid)
        return 204, None
    return _authenticated(action, write=True)


@bp.delete("/lists/<pos_int:list_id>/members/<pos_int:member_id>")
def kick_list_member(list_id, member_id):
    def action(db, uid, _body, _biz):
        _, role = accessible_list(db, list_id, uid)
        if role != "owner":
            raise not_found()
        remove_membership(db, list_id, member_id)
        return 204, None
    return _authenticated(action, write=True)


@bp.post("/lists/<pos_int:list_id>/items/<pos_int:business_id>/vote")
def vote_list_item(list_id, business_id):
    def action(db, uid, _body, _biz):
        accessible_list(db, list_id, uid)
        find_item(db, list_id, business_id)
        return update_vote(db, list_id, business_id, uid, True)
    return _authenticated(action, write=True)


@bp.delete("/lists/<pos_int:list_id>/items/<pos_int:business_id>/vote")
def unvote_list_item(list_id, business_id):
    def action(db, uid, _body, _biz):
        accessible_list(db, list_id, uid)
        find_item(db, list_id, business_id)
        return update_vote(db, list_id, business_id, uid, False)
    return _authenticated(action, write=True)
