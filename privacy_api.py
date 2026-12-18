"""Authenticated account data export and deletion."""

from collections import defaultdict

import auth
from account_api import ApiError, NO_SESSION, get_preferences, public_user, read_body, saved_record, send
from feedback_api import feedback_history, hidden_record, visit_payload
from lists_api import item_payload
from storage import connect, timestamp, utc_now


def export_lists(db, user_id, businesses):
    by_list = defaultdict(list)
    contributions = []
    rows = db.execute(
        """SELECT item.*, lists.owner_id, lists.name AS list_name FROM list_items AS item
           JOIN lists ON lists.id = item.list_id
           WHERE lists.owner_id = ? OR item.added_by = ?
           ORDER BY item.list_id, item.position, item.business_id""",
        (user_id, user_id),
    )
    for row in rows:
        item = item_payload(row, businesses)
        if row["owner_id"] != user_id:
            contributions.append({"listName": row["list_name"], **item})
        elif row["added_by"] == user_id:
            by_list[row["list_id"]].append(item)
        else:
            by_list[row["list_id"]].append({
                key: item[key] for key in ("businessId", "available", "business")
            })
    owned_rows = db.execute(
        """SELECT id, name, visibility, is_collaborative, created_at, updated_at
           FROM lists WHERE owner_id = ? ORDER BY id""", (user_id,),
    )
    owned = [
        {"id": row["id"], "name": row["name"], "visibility": row["visibility"],
         "isCollaborative": bool(row["is_collaborative"]), "createdAt": row["created_at"],
         "updatedAt": row["updated_at"], "items": by_list[row["id"]]}
        for row in owned_rows
    ]
    member_rows = db.execute(
        """SELECT lists.name, member.role FROM list_members AS member
           JOIN lists ON lists.id = member.list_id WHERE member.user_id = ? ORDER BY lists.id""", (user_id,),
    )
    return owned, [dict(row) for row in member_rows], contributions


def export_data(db, user, demo_businesses):
    user_id = user["id"]
    businesses = {business["id"]: business for business in demo_businesses}
    owned, memberships, contributions = export_lists(db, user_id, businesses)
    saved = db.execute("SELECT * FROM saved_places WHERE user_id = ? ORDER BY business_id", (user_id,))
    votes = db.execute(
        """SELECT list_id AS listId, business_id AS businessId, created_at AS createdAt
           FROM list_votes WHERE user_id = ? ORDER BY list_id, business_id""", (user_id,),
    )
    visits = db.execute("SELECT * FROM visits WHERE user_id = ? ORDER BY created_at DESC, id DESC", (user_id,))
    hidden = db.execute("SELECT * FROM hidden_businesses WHERE user_id = ? ORDER BY business_id", (user_id,))
    dismissed = db.execute("SELECT visit_id FROM dismissed_prompts WHERE user_id = ? ORDER BY visit_id", (user_id,))
    created, = db.execute("SELECT created_at FROM users WHERE id = ?", (user_id,)).fetchone()
    return {
        "account": {**public_user(user), "createdAt": created},
        "preferences": get_preferences(db, user_id),
        "saved": [saved_record(row, businesses) for row in saved],
        "savedCampaigns": [dict(row) for row in db.execute(
            "SELECT campaign_id AS campaignId, saved_at AS savedAt FROM saved_campaigns "
            "WHERE user_id = ? ORDER BY saved_at DESC", (user_id,))],
        "ownedLists": owned,
        "memberships": memberships,
        "itemsAddedToOtherLists": contributions,
        "votes": [dict(row) for row in votes],
        "visits": [visit_payload(row, businesses) for row in visits],
        "feedback": feedback_history(db, user_id, businesses),
        "hidden": [hidden_record(row["business_id"], row["created_at"], businesses) for row in hidden],
        "dismissedPrompts": [row["visit_id"] for row in dismissed],
        "exportedAt": timestamp(utc_now()),
    }


def delete_account(db, user, password, ip):
    password_hash, = db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()

    def verify():
        if not isinstance(password, str) or not 1 <= len(password) <= 128:
            return False
        try:
            return auth.verify_password(password, password_hash)
        except UnicodeError:
            return False

    try:
        allowed = auth.logins.check_login((user["email"], ip), verify)
    except auth.ScryptUnavailable:
        raise ApiError(
            503, "Bu hesap bu Python sürümünde doğrulanamıyor. Python 3.11 veya üzerini kullanın."
        ) from None
    if allowed is None:
        raise ApiError(429, "Çok fazla giriş denemesi. Daha sonra tekrar dene.")
    if not allowed:
        raise ApiError(403, "Şifre doğrulanamadı", "password")
    db.execute("DELETE FROM users WHERE id = ?", (user["id"],))


def handle(handler, businesses):
    token = auth.read_token(handler.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    deleting = handler.command == "DELETE"
    body = read_body(handler, required=True) if deleting else None
    with connect() as db:
        db.execute("BEGIN IMMEDIATE" if deleting else "BEGIN")
        user = auth.session_user(db, token)
        if not user:
            raise ApiError(401, NO_SESSION)
        if deleting:
            delete_account(db, user, body.get("password"), handler.client_address[0])
        else:
            result = export_data(db, user, businesses)
    if deleting:
        return send(handler, 204, cookie=auth.session_cookie())
    send(handler, 200, result, disposition='attachment; filename="onersene-verilerim.json"')
