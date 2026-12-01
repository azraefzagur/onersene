"""List operations and public sharing for the discovery demo."""

import re
import secrets

import auth
from account_api import ApiError, NO_SESSION, read_body, send, text_field
from storage import connect, timestamp, utc_now

ID = r"([1-9][0-9]{0,17})"
TOKEN = re.compile(r"[A-Za-z0-9_-]{22}")
PUBLIC_ERROR = "Bu liste bulunamadı veya paylaşımı kapatıldı."
ROUTES = (
    (r"/api/lists", {"GET": "list_all", "POST": "create"}),
    (rf"/api/lists/{ID}", {"GET": "detail", "PUT": "update", "DELETE": "delete"}),
    (rf"/api/lists/{ID}/items", {"POST": "add_item"}),
    (rf"/api/lists/{ID}/items/{ID}", {"PUT": "update_item", "DELETE": "delete_item"}),
    (rf"/api/lists/{ID}/share/rotate", {"POST": "rotate"}),
)
ROUTES = tuple((re.compile(pattern), methods) for pattern, methods in ROUTES)


def match_route(method, path):
    if method == "GET" and path.startswith("/api/shared/") and "/" not in path[len("/api/shared/"):]:
        return "shared", (path[len("/api/shared/"):],)
    for pattern, methods in ROUTES:
        operation = methods.get(method)
        match = pattern.fullmatch(path) if operation else None
        if match:
            return operation, tuple(map(int, match.groups()))
    return None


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
           FROM lists WHERE owner_id = ? ORDER BY updated_at DESC, id DESC""",
        (user_id,),
    )
    return [summary(row, row["item_count"]) for row in rows]


def accessible_list(db, list_id, user_id):
    row = db.execute("SELECT * FROM lists WHERE id = ? AND owner_id = ?", (list_id, user_id)).fetchone()
    if not row:
        raise not_found()
    return row, "owner"


def detail(db, row, role, user_id, businesses):
    items = [item_payload(item, businesses) for item in items_for(db, row["id"])]
    result = summary(row, len(items), role)
    result.update(items=items, viewToken=row["view_token"], editToken=row["edit_token"])
    return result


def shared(db, token, businesses):
    row = db.execute(
        """SELECT lists.id, lists.name, users.display_name FROM lists JOIN users ON users.id = lists.owner_id
           WHERE view_token = ? AND visibility = 'link'""",
        (token,),
    ).fetchone()
    if not row:
        raise ApiError(404, PUBLIC_ERROR)
    return {
        "name": row["name"], "ownerName": row["display_name"],
        "items": [item_payload(item, businesses) for item in items_for(db, row["id"])],
    }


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
    db.execute("UPDATE lists SET name = ?, visibility = ?, updated_at = ? WHERE id = ?",
               (name, visibility, timestamp(utc_now()), row["id"]))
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


def list_response(db, operation, args, user_id, body, businesses):
    if operation == "list_all":
        return 200, list_all(db, user_id)
    if operation == "create":
        return 201, create(db, user_id, body)
    list_id = args[0]
    row, role = accessible_list(db, list_id, user_id)
    if operation == "detail":
        return 200, detail(db, row, role, user_id, businesses)
    if operation == "update":
        return 200, update_list(db, row, body)
    if operation == "delete":
        db.execute("DELETE FROM lists WHERE id = ?", (list_id,))
        return 204, None
    if operation == "rotate":
        return 200, rotate(db, list_id)
    if operation == "add_item":
        return 201, add_item(db, list_id, user_id, body, businesses)
    business_id = args[1]
    item = find_item(db, list_id, business_id)
    if operation == "update_item":
        return 200, update_item(db, item, body, businesses)
    delete_item(db, list_id, business_id)
    return 204, None


def handle(handler, route, demo_businesses):
    operation, args = route
    businesses = {business["id"]: business for business in demo_businesses}
    if operation == "shared":
        token = args[0]
        if not TOKEN.fullmatch(token):
            raise ApiError(404, PUBLIC_ERROR)
        with connect() as db:
            result = shared(db, token, businesses)
        return send(handler, 200, result)
    token = auth.read_token(handler.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    with connect() as db:
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        body = {}
        if handler.command != "GET":
            body = read_body(handler, required=operation in ("create", "update", "add_item", "update_item"))
            db.execute("BEGIN IMMEDIATE")
        status, result = list_response(db, operation, args, user["id"], body, businesses)
    send(handler, status, result)
