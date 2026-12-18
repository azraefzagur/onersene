"""Account-specific, in-app campaign reminders. No external notification provider."""
from datetime import datetime, timedelta, timezone
import catalog
from account_api import ApiError, read_body
from storage import connect


def today_tr():
    return datetime.now(timezone(timedelta(hours=3))).date()


def enabled(db, uid):
    return not db.execute("SELECT 1 FROM muted_campaign_reminders WHERE user_id=?", (uid,)).fetchone()


def pending(db, uid, today):
    # An end date is inclusive. Undated campaigns have no countdown.
    demo = {c["id"]: c for c in catalog.demo_campaigns(today)}
    names = {b["id"]: b["name"] for b in catalog.all_businesses()}
    rows = db.execute("""
        SELECT s.campaign_id AS cid, c.*, d.day
        FROM saved_campaigns s LEFT JOIN campaigns c ON c.id=s.campaign_id
        LEFT JOIN dismissed_campaign_reminders d
          ON d.user_id=s.user_id AND d.campaign_id=s.campaign_id
        WHERE s.user_id=?""", (uid,))
    result = []
    for row in rows:
        cid = row["cid"]
        item = demo.get(cid) if cid < 0 else catalog.campaign_from_row(row) if row["id"] else None
        if not item:
            continue
        end = item["endsOn"]
        days = (datetime.fromisoformat(end).date() - today).days if end else None
        ended = not item["isActive"] or (days is not None and days < 0)
        if ended:
            if row["day"] == "ended":
                continue
        else:
            if row["day"] == today.isoformat() or item["startsOn"] > today.isoformat():
                continue
            if days is None or days > 3:
                continue
        result.append(dict(id=cid, business=names.get(item["businessId"], ""), title=item["title"],
                           daysLeft=days, ended=ended))
    return sorted(result, key=lambda r: (r["ended"], r["daysLeft"] or 0, r["id"]))


def handle(handler, method, uid):
    body = read_body(handler, required=True) if method == "PUT" else {}
    with connect() as db:
        if method == "PUT":
            db.execute("BEGIN IMMEDIATE")
            if set(body) == {"enabled"} and type(body["enabled"]) is bool:
                sql = ("DELETE FROM muted_campaign_reminders WHERE user_id=?" if body["enabled"]
                       else "INSERT OR IGNORE INTO muted_campaign_reminders(user_id) VALUES (?)")
                db.execute(sql, (uid,))
            elif set(body) == {"dismiss"} and isinstance(body["dismiss"], list) and all(
                    type(n) is int for n in body["dismiss"]):
                today = today_tr()
                ids = set(body["dismiss"])
                for item in pending(db, uid, today) if enabled(db, uid) else []:
                    if item["id"] in ids:
                        db.execute("INSERT OR REPLACE INTO dismissed_campaign_reminders VALUES (?, ?, ?)",
                                   (uid, item["id"], "ended" if item["ended"] else today.isoformat()))
            else:
                raise ApiError(400, "Geçersiz hatırlatma tercihi")
        active = enabled(db, uid)
        return 200, {"enabled": active, "items": pending(db, uid, today_tr()) if active else []}
