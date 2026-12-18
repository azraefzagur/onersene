"""Single-use coupons. All quota decisions run under a SQLite write lock."""
import secrets
from catalog import campaign_day
from datetime import timedelta

from flask import Blueprint, request
from account_api import ApiError, json_response, read_body
from business_api import current_user, owner, owned_business
from storage import connect, timestamp, utc_now

bp = Blueprint("coupons", __name__, url_prefix="/api")
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def available(db, cid, uid, now):
    c = db.execute("SELECT * FROM campaigns WHERE id=?", (cid,)).fetchone()
    today = campaign_day(now).isoformat()
    if not c or not c["is_active"] or c["starts_on"] > today or (c["ends_on"] and c["ends_on"] < today):
        raise ApiError(404, "Kampanya geçerli değil")
    total, personal = db.execute("""
        SELECT COUNT(*), COUNT(CASE WHEN user_id=? THEN 1 END)
        FROM campaign_redemptions WHERE campaign_id=? AND redeemed_at IS NOT NULL
    """, (uid, cid)).fetchone()
    if c["total_limit"] and total >= c["total_limit"]:
        raise ApiError(409, "Tükendi")
    if personal >= c["per_user_limit"]:
        raise ApiError(409, "Kişisel kullanım sınırına ulaştın")
    return c


@bp.post("/campaigns/<pos_int:cid>/redeem")
def issue(cid):
    uid = current_user()["id"]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = utc_now()
        c = available(db, cid, uid, now)
        row = db.execute("""SELECT * FROM campaign_redemptions WHERE campaign_id=? AND user_id=?
            AND redeemed_at IS NULL AND expires_at>?""", (cid, uid, timestamp(now))).fetchone()
        if not row:
            for _ in range(8):
                code = "ONR-" + "".join(secrets.choice(ALPHABET) for _ in range(7))
                cursor = db.execute("""INSERT INTO campaign_redemptions
                    (campaign_id,user_id,title,discount,code,issued_at,expires_at)
                    VALUES (?,?,?,?,?,?,?) ON CONFLICT(code) DO NOTHING""",
                    (cid, uid, c["title"], c["discount_text"], code, timestamp(now),
                     timestamp(now + timedelta(minutes=15))))
                if cursor.rowcount:
                    break
            else:
                raise ApiError(503, "Tekrar dene")
            row = db.execute("SELECT * FROM campaign_redemptions WHERE code=?", (code,)).fetchone()
        return json_response(dict(id=row["id"], title=row["title"], discount=row["discount"],
                                  code=row["code"], expiresAt=row["expires_at"], now=timestamp(now)))


@bp.route("/me/coupons/<pos_int:rid>", methods=["GET", "POST"])
def approval(rid):
    uid = current_user()["id"]
    with connect() as db:
        if request.method == "POST":
            db.execute("BEGIN IMMEDIATE")
        r = db.execute("SELECT * FROM campaign_redemptions WHERE id=? AND user_id=?", (rid, uid)).fetchone()
        if not r:
            raise ApiError(404, "Kupon bulunamadı")
        if request.method == "POST":
            if not r["challenge"] or read_body().get("challenge") != r["challenge"] or r["redeemed_at"] or r["expires_at"] <= timestamp(utc_now()):
                raise ApiError(409, "Onay isteği geçersiz")
            db.execute("UPDATE campaign_redemptions SET approved=1 WHERE id=?", (rid,))
        return json_response(dict(challenge=r["challenge"], approved=bool(r["approved"]) or request.method == "POST",
                                  used=bool(r["redeemed_at"])))


def check(code, use=False):
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        owned_business(db, user)
        now = utc_now()
        db.execute("DELETE FROM coupon_attempts WHERE attempted<=?", (timestamp(now-timedelta(minutes=1)),))
        action = "use" if use else "verify"
        if db.execute("SELECT COUNT(*) FROM coupon_attempts WHERE owner=? AND action=?",
                      (user["id"], action)).fetchone()[0] >= 20:
            raise ApiError(429, "Deneme sınırına ulaştın. Bir dakika bekle.")
        db.execute("INSERT INTO coupon_attempts VALUES (?,?,?)", (user["id"], action, timestamp(now)))
        db.commit()  # Failed attempts must survive validation errors.
        db.execute("BEGIN IMMEDIATE")
        now = utc_now()
        r = db.execute("""SELECT r.*, c.business_id FROM campaign_redemptions r
            JOIN campaigns c ON c.id=r.campaign_id WHERE r.code=?""",
            (code.strip().upper() if isinstance(code, str) else "",)).fetchone()
        if not r or not r["user_id"]:
            raise ApiError(404, "Kod geçersiz")
        if r["business_id"] != owned_business(db, user)["id"]:
            raise ApiError(403, "Başka bir işletmeye ait")
        if r["redeemed_at"]:
            raise ApiError(409, "Daha önce kullanılmış")
        if r["expires_at"] <= timestamp(now):
            raise ApiError(410, "Süresi dolmuş")
        available(db, r["campaign_id"], r["user_id"], now)
        if use:
            if not r["approved"]:
                raise ApiError(409, "Kupon sahibinin ekranından onay bekleniyor")
            db.execute("UPDATE campaign_redemptions SET redeemed_at=? WHERE id=?", (timestamp(now), r["id"]))
        elif not r["challenge"]:
            db.execute("UPDATE campaign_redemptions SET challenge=? WHERE id=?", (secrets.token_urlsafe(16), r["id"]))
        return json_response(dict(title=r["title"], discount=r["discount"], used=use))


@bp.post("/my/redemptions/verify")
def verify():
    return check(read_body().get("code"))


@bp.post("/my/redemptions/<code>/use")
def redeem(code):
    return check(code, True)


@bp.get("/me/redemptions")
def history():
    uid = current_user()["id"]
    with connect() as db:
        return json_response([dict(r) for r in db.execute("""SELECT title,discount,redeemed_at AS redeemedAt
            FROM campaign_redemptions WHERE user_id=? AND redeemed_at IS NOT NULL
            ORDER BY redeemed_at DESC""", (uid,))])


@bp.post("/campaigns/<pos_int:cid>/view")
def view(cid):
    with connect() as db:
        db.execute("UPDATE campaigns SET views=views+1 WHERE id=? AND is_active=1", (cid,))
    return json_response({})


@bp.get("/my/redemptions/stats")
def stats():
    user = owner()
    with connect() as db:
        bid = owned_business(db, user)["id"]
        return json_response([dict(r) for r in db.execute("""
            SELECT c.id,c.title,c.views,
            (SELECT COUNT(*) FROM saved_campaigns WHERE campaign_id=c.id) AS saves,
            COUNT(r.id) AS issued,COUNT(r.redeemed_at) AS used
            FROM campaigns c LEFT JOIN campaign_redemptions r ON r.campaign_id=c.id
            WHERE c.business_id=? GROUP BY c.id ORDER BY c.id DESC""", (bid,))])
