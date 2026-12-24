"""Flask Blueprint for administrator moderation, suspension, and audit logs (#48)."""

import math
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Blueprint, request

import auth
import backup
import catalog
import storage
from account_api import ApiError, NO_SESSION, json_response, read_body, text_field
from storage import connect, timestamp, utc_now

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def make_admin(email):
    """Promote an existing user to the admin role via server CLI."""
    normalized = str(email or "").strip().lower()
    if not normalized:
        raise ValueError("Geçerli bir e-posta adresi girin")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id, email FROM users WHERE email = ?", (normalized,)).fetchone()
        if not row:
            raise LookupError(f"Kullanıcı bulunamadı: {normalized}")
        db.execute(
            """INSERT INTO user_accounts (user_id, role) VALUES (?, 'admin')
               ON CONFLICT (user_id) DO UPDATE SET role = 'admin'""",
            (row["id"],),
        )
    return row["id"]


def require_admin():
    token = auth.read_token(request.headers)
    if not token:
        raise ApiError(401, NO_SESSION)
    with connect() as db:
        user = auth.session_user(db, token)
    if not user:
        raise ApiError(401, NO_SESSION)
    if user["role"] != "admin":
        raise ApiError(403, "Bu işlem yalnızca yöneticiler içindir")
    return user


def require_reason(body):
    reason = text_field(body, "reason", "Gerekçe gerekli").strip()
    if not 1 <= len(reason) <= 300:
        raise ApiError(400, "Gerekçe 1–300 karakter olmalıdır", "reason")
    return reason


def log_action(db, admin_id, action, target_type, target_id, reason=""):
    db.execute(
        """INSERT INTO admin_actions (admin_id, action, target_type, target_id, reason, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (admin_id, action, target_type, target_id, reason, timestamp(utc_now())),
    )


@bp.get("/summary")
def admin_summary():
    require_admin()
    today = catalog.campaign_day().isoformat()
    week_ago = timestamp(utc_now() - timedelta(days=7))
    with connect() as db:
        total_users, = db.execute("SELECT COUNT(*) FROM users").fetchone()
        suspended_users, = db.execute("SELECT COUNT(*) FROM user_accounts WHERE suspended_at IS NOT NULL").fetchone()
        recent_users, = db.execute("SELECT COUNT(*) FROM users WHERE created_at >= ?", (week_ago,)).fetchone()
        total_businesses, = db.execute("SELECT COUNT(*) FROM businesses").fetchone()
        pending_applications, = db.execute("SELECT COUNT(*) FROM businesses WHERE status = 'pending'").fetchone()
        removed_businesses, = db.execute("SELECT COUNT(*) FROM businesses WHERE removed_at IS NOT NULL").fetchone()
        live_campaigns, = db.execute(
            """SELECT COUNT(*) FROM campaigns AS c
               JOIN businesses AS b ON b.id = c.business_id
               WHERE c.is_active = 1 AND c.removed_at IS NULL AND b.removed_at IS NULL AND b.status = 'approved'
                 AND c.starts_on <= ? AND (c.ends_on IS NULL OR c.ends_on >= ?)""",
            (today, today),
        ).fetchone()
    return json_response({
        "totalUsers": total_users,
        "suspendedUsers": suspended_users,
        "recentUsers7d": recent_users,
        "totalBusinesses": total_businesses,
        "pendingApplications": pending_applications,
        "removedBusinesses": removed_businesses,
        "liveCampaigns": live_campaigns,
    })


def _distance_meters(lat1, lng1, lat2, lng2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


@bp.get("/applications")
def admin_applications():
    require_admin()
    with connect() as db:
        rows = db.execute(
            """SELECT b.*, u.email AS owner_email, u.display_name AS owner_name
               FROM businesses AS b JOIN users AS u ON u.id = b.owner_id
               WHERE b.status = 'pending'
               ORDER BY b.submitted_at ASC, b.id ASC"""
        ).fetchall()
        all_rows = db.execute("SELECT id, name, latitude, longitude, status FROM businesses").fetchall()
    existing = [
        {"id": r["id"], "name": r["name"], "latitude": r["latitude"], "longitude": r["longitude"]}
        for r in all_rows
    ] + [
        {"id": b["id"], "name": b["name"], "latitude": b["latitude"], "longitude": b["longitude"]}
        for b in catalog.DEMO_BUSINESSES
    ]
    items = []
    with connect() as db:
        covers = {
            row["id"]: catalog.cover_photo_for(db, row["id"])
            for row in rows
        }
    for row in rows:
        item = catalog.business_from_row(row, covers.get(row["id"]))
        item["ownerEmail"] = row["owner_email"]
        item["ownerName"] = row["owner_name"]
        name_norm = row["name"].strip().casefold()
        duplicates = [
            other["name"]
            for other in existing
            if other["id"] != row["id"]
            and (
                name_norm in other["name"].strip().casefold()
                or other["name"].strip().casefold() in name_norm
            )
            and _distance_meters(row["latitude"], row["longitude"], other["latitude"], other["longitude"]) <= 150
        ]
        item["duplicateWarning"] = bool(duplicates)
        item["duplicateMatches"] = duplicates
        items.append(item)
    return json_response(items)


@bp.post("/businesses/<pos_int:business_id>/approve")
def admin_approve_business(business_id):
    admin = require_admin()
    body = read_body(required=False)
    reason = str(body.get("reason") or "").strip()[:300]
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not row:
            raise ApiError(404, "İşletme bulunamadı")
        db.execute(
            """UPDATE businesses
               SET status = 'approved', status_note = '', reviewed_at = ?, reviewed_by = ?
               WHERE id = ?""",
            (now_ts, admin["id"], business_id),
        )
        log_action(db, admin["id"], "approve_business", "business", business_id, reason)
    return json_response({"id": business_id, "status": "approved", "reviewedAt": now_ts})


@bp.post("/businesses/<pos_int:business_id>/reject")
def admin_reject_business(business_id):
    admin = require_admin()
    reason = require_reason(read_body(required=True))
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not row:
            raise ApiError(404, "İşletme bulunamadı")
        db.execute(
            """UPDATE businesses
               SET status = 'rejected', status_note = ?, reviewed_at = ?, reviewed_by = ?
               WHERE id = ?""",
            (reason, now_ts, admin["id"], business_id),
        )
        log_action(db, admin["id"], "reject_business", "business", business_id, reason)
    return json_response({"id": business_id, "status": "rejected", "statusNote": reason, "reviewedAt": now_ts})


@bp.get("/businesses")
def admin_businesses():
    require_admin()
    q = (request.args.get("q") or "").strip().lower()
    status = (request.args.get("status") or "all").strip().lower()
    with connect() as db:
        rows = db.execute(
            """SELECT b.*, u.email AS owner_email, u.display_name AS owner_name
               FROM businesses AS b JOIN users AS u ON u.id = b.owner_id
               ORDER BY b.id DESC"""
        ).fetchall()
    items = []
    for row in rows:
        is_removed = row["removed_at"] is not None
        if status == "active" and is_removed:
            continue
        if status == "removed" and not is_removed:
            continue
        if q and q not in f"{row['name']} {row['address']} {row['owner_email']}".lower():
            continue
        item = catalog.business_from_row(row)
        item["ownerEmail"] = row["owner_email"]
        item["ownerName"] = row["owner_name"]
        item["removedAt"] = row["removed_at"]
        item["removalReason"] = row["removal_reason"] or ""
        items.append(item)
    return json_response(items)


@bp.post("/businesses/<pos_int:business_id>/remove")
def admin_remove_business(business_id):
    admin = require_admin()
    reason = require_reason(read_body(required=True))
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not row:
            raise ApiError(404, "İşletme bulunamadı")
        db.execute(
            "UPDATE businesses SET removed_at = ?, removal_reason = ? WHERE id = ?",
            (now_ts, reason, business_id),
        )
        log_action(db, admin["id"], "remove_business", "business", business_id, reason)
    return json_response({"id": business_id, "removedAt": now_ts, "removalReason": reason})


@bp.post("/businesses/<pos_int:business_id>/restore")
def admin_restore_business(business_id):
    admin = require_admin()
    body = read_body(required=False)
    reason = str(body.get("reason") or "").strip()[:300]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM businesses WHERE id = ?", (business_id,)).fetchone()
        if not row:
            raise ApiError(404, "İşletme bulunamadı")
        db.execute("UPDATE businesses SET removed_at = NULL, removal_reason = NULL WHERE id = ?", (business_id,))
        log_action(db, admin["id"], "restore_business", "business", business_id, reason)
    return json_response({"id": business_id, "removedAt": None, "removalReason": ""})


@bp.get("/campaigns")
def admin_campaigns():
    require_admin()
    with connect() as db:
        rows = db.execute(
            """SELECT c.*, b.name AS business_name, u.email AS owner_email
               FROM campaigns AS c
               JOIN businesses AS b ON b.id = c.business_id
               JOIN users AS u ON u.id = b.owner_id
               ORDER BY c.id DESC"""
        ).fetchall()
    items = []
    for row in rows:
        item = catalog.campaign_from_row(row)
        item["businessName"] = row["business_name"]
        item["ownerEmail"] = row["owner_email"]
        item["removedAt"] = row["removed_at"]
        item["removalReason"] = row["removal_reason"] or ""
        items.append(item)
    return json_response(items)


@bp.post("/campaigns/<pos_int:campaign_id>/remove")
def admin_remove_campaign(campaign_id):
    admin = require_admin()
    reason = require_reason(read_body(required=True))
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
        if not row:
            raise ApiError(404, "Kampanya bulunamadı")
        db.execute(
            "UPDATE campaigns SET removed_at = ?, removal_reason = ? WHERE id = ?",
            (now_ts, reason, campaign_id),
        )
        log_action(db, admin["id"], "remove_campaign", "campaign", campaign_id, reason)
    return json_response({"id": campaign_id, "removedAt": now_ts, "removalReason": reason})


@bp.post("/campaigns/<pos_int:campaign_id>/restore")
def admin_restore_campaign(campaign_id):
    admin = require_admin()
    body = read_body(required=False)
    reason = str(body.get("reason") or "").strip()[:300]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
        if not row:
            raise ApiError(404, "Kampanya bulunamadı")
        db.execute("UPDATE campaigns SET removed_at = NULL, removal_reason = NULL WHERE id = ?", (campaign_id,))
        log_action(db, admin["id"], "restore_campaign", "campaign", campaign_id, reason)
    return json_response({"id": campaign_id, "removedAt": None, "removalReason": ""})


@bp.get("/users")
def admin_users():
    require_admin()
    q = (request.args.get("q") or "").strip().lower()
    with connect() as db:
        rows = db.execute(
            """SELECT users.id, users.email, users.display_name, users.created_at, account.suspended_at,
                      COALESCE(account.role, 'user') AS role
               FROM users LEFT JOIN user_accounts AS account ON account.user_id = users.id
               ORDER BY users.id DESC"""
        ).fetchall()
    items = []
    for row in rows:
        if q and q not in f"{row['email']} {row['display_name']}".lower():
            continue
        items.append({
            "id": row["id"],
            "email": row["email"],
            "displayName": row["display_name"],
            "role": row["role"],
            "createdAt": row["created_at"],
            "suspendedAt": row["suspended_at"],
        })
    return json_response(items)


@bp.post("/users/<pos_int:user_id>/suspend")
def admin_suspend_user(user_id):
    admin = require_admin()
    if user_id == admin["id"]:
        raise ApiError(400, "Kendi hesabını askıya alamazsın")
    reason = require_reason(read_body(required=True))
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise ApiError(404, "Kullanıcı bulunamadı")
        db.execute(
            """INSERT INTO user_accounts (user_id, role, suspended_at) VALUES (?, 'user', ?)
               ON CONFLICT (user_id) DO UPDATE SET suspended_at = excluded.suspended_at""",
            (user_id, now_ts),
        )
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        log_action(db, admin["id"], "suspend_user", "user", user_id, reason)
    return json_response({"id": user_id, "suspendedAt": now_ts})


@bp.post("/users/<pos_int:user_id>/unsuspend")
def admin_unsuspend_user(user_id):
    admin = require_admin()
    body = read_body(required=False)
    reason = str(body.get("reason") or "").strip()[:300]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise ApiError(404, "Kullanıcı bulunamadı")
        db.execute("UPDATE user_accounts SET suspended_at = NULL WHERE user_id = ?", (user_id,))
        log_action(db, admin["id"], "unsuspend_user", "user", user_id, reason)
    return json_response({"id": user_id, "suspendedAt": None})


@bp.get("/actions")
def admin_actions():
    require_admin()
    with connect() as db:
        rows = db.execute(
            """SELECT a.id, a.action, a.target_type, a.target_id, a.reason, a.created_at,
                      u.email AS admin_email
               FROM admin_actions AS a JOIN users AS u ON u.id = a.admin_id
               ORDER BY a.created_at DESC, a.id DESC LIMIT 200"""
        ).fetchall()
    return json_response([
        {
            "id": row["id"],
            "adminEmail": row["admin_email"],
            "action": row["action"],
            "targetType": row["target_type"],
            "targetId": row["target_id"],
            "reason": row["reason"],
            "createdAt": row["created_at"],
        }
        for row in rows
    ])


@bp.get("/system")
def admin_system():
    require_admin()
    db_path = storage.database_path()
    db_size = 0
    schema_ver = 0
    if db_path.is_file():
        db_size = db_path.stat().st_size
        conn = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            schema_ver = storage.schema_version(conn)
        finally:
            conn.close()

    up_dir = storage.uploads_dir()
    uploads_count = 0
    uploads_size = 0
    if up_dir.is_dir():
        for entry in up_dir.iterdir():
            if entry.is_file():
                uploads_count += 1
                uploads_size += entry.stat().st_size

    backups = backup.list_backups()
    latest = None
    if backups:
        latest_path = backups[0]
        stat = latest_path.stat()
        latest = {
            "name": latest_path.name,
            "sizeBytes": stat.st_size,
            "modifiedAt": timestamp(datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)),
        }
    return json_response({
        "schemaVersion": schema_ver,
        "dbSizeBytes": db_size,
        "uploadsCount": uploads_count,
        "uploadsSizeBytes": uploads_size,
        "backupCount": len(backups),
        "latestBackup": latest,
    })


@bp.post("/backup")
def admin_create_backup():
    admin = require_admin()
    try:
        result = backup.create_backup()
    except (FileNotFoundError, OSError, RuntimeError) as exc:
        raise ApiError(500, f"Yedekleme başarısız oldu: {exc}")
    backup_path = result["backup"]
    stat = backup_path.stat()
    created_at = timestamp(datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc))
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        log_action(db, admin["id"], "create_backup", "system", 0, backup_path.name)
    return json_response({
        "name": backup_path.name,
        "sizeBytes": stat.st_size,
        "createdAt": created_at,
        "prunedCount": len(result["pruned"]),
    }, 201)
