"""Campaign discount parsing, eligibility filtering, and budget calculations."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from zoneinfo import ZoneInfo

_ISTANBUL_TZ = ZoneInfo("Europe/Istanbul")

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_CENT = Decimal("0.01")

_PERCENT_PREFIX = re.compile(r"(?<!-)%\s*(\d+(?:[.,]\d{1,2})?)")
_PERCENT_SUFFIX = re.compile(r"(?<![\d-])(\d+(?:[.,]\d{1,2})?)\s*%")
_NON_MONETARY = re.compile(
    r"\b\d+\s*\+\s*\d+\b|\b\d+\s*al\s*\d+\s*[oö]de\b|ücretsiz|ucretsiz|bedava|hediye",
    re.IGNORECASE,
)
_FIXED_DISCOUNT = re.compile(
    r"(?<![\d.,-])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s*(?:tl|₺|lira)\s*(?:indirim|iskonto)",
    re.IGNORECASE,
)
_FIXED_SIMPLE = re.compile(
    r"(?:₺\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?|(?<![\d.,-])(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s*(?:tl|₺|lira))(?!(?:\s*(?:üzeri|uzeri|üstü|ustu|altı|alti|ve\s+üzeri|ve\s+uzeri)))",
    re.IGNORECASE,
)
_DOT_DECIMAL = re.compile(r"^\d+\.\d{1,2}$")
_NEGATIVE_PREFIX = re.compile(r"-\s*(?:₺\s*)?\d")


def _to_decimal(text):
    raw = str(text).strip()
    if "," in raw and "." in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif "," in raw:
        raw = raw.replace(",", ".")
    elif not _DOT_DECIMAL.match(raw):
        raw = raw.replace(".", "")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def _fmt_number(value):
    return format(value, ".2f").rstrip("0").rstrip(".").replace(".", ",")


def _parse_single_text(text):
    if not text or not isinstance(text, str):
        return None
    cleaned = text.strip()
    if not cleaned:
        return None

    m = _PERCENT_PREFIX.search(cleaned) or _PERCENT_SUFFIX.search(cleaned)
    if m:
        pct = _to_decimal(m.group(1))
        if pct is not None and _ZERO < pct <= _HUNDRED:
            return {"type": "percent", "value": pct, "label": f"%{_fmt_number(pct)}"}
        return None

    if _NON_MONETARY.search(cleaned):
        return None

    if _NEGATIVE_PREFIX.search(cleaned):
        return None

    m = _FIXED_DISCOUNT.search(cleaned)
    if m:
        whole, frac = m.group(1).replace(".", ""), m.group(2)
        val = _to_decimal(f"{whole}.{frac}" if frac else whole)
        if val is not None and val > _ZERO:
            return {"type": "fixed", "value": val, "label": f"{_fmt_number(val)} TL"}
        return None

    m = _FIXED_SIMPLE.search(cleaned)
    if m:
        if m.group(1) is not None:
            whole, frac = m.group(1).replace(".", ""), m.group(2)
        else:
            whole, frac = m.group(3).replace(".", ""), m.group(4)
        val = _to_decimal(f"{whole}.{frac}" if frac else whole)
        if val is not None and val > _ZERO:
            return {"type": "fixed", "value": val, "label": f"{_fmt_number(val)} TL"}

    return None


def parse_discount(discount_text, title=""):
    """Parse percentage or fixed TL discount from campaign text.

    Returns a dict with keys ``type`` ("percent"|"fixed"), ``value`` (Decimal),
    and ``label`` (str), or ``None`` for non-monetary/invalid offers.
    """
    parsed = _parse_single_text(discount_text)
    if parsed is not None:
        return parsed
    return _parse_single_text(title)


def istanbul_today(now=None):
    """Return current calendar date in Europe/Istanbul timezone."""
    if isinstance(now, date) and not isinstance(now, datetime):
        return now
    if isinstance(now, datetime):
        if now.tzinfo is None:
            return now.replace(tzinfo=_ISTANBUL_TZ).date()
        return now.astimezone(_ISTANBUL_TZ).date()
    return datetime.now(_ISTANBUL_TZ).date()


def _parse_iso_date(value):
    if not value:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str):
        raw = value.strip()[:10]
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None
    return None


def is_campaign_eligible(campaign, today=None):
    """Return True if a campaign is active, in-date, not sold-out/removed, and monetary."""
    if not isinstance(campaign, dict):
        return False
    if campaign.get("isActive") is False:
        return False
    if campaign.get("soldOut") is True:
        return False
    if campaign.get("removedAt"):
        return False
    day = today if isinstance(today, date) else istanbul_today(today)
    starts = _parse_iso_date(campaign.get("startsOn"))
    if campaign.get("startsOn") and (starts is None or starts > day):
        return False
    ends = _parse_iso_date(campaign.get("endsOn"))
    if campaign.get("endsOn") and (ends is None or ends < day):
        return False
    return parse_discount(campaign.get("discountText"), campaign.get("title", "")) is not None


def eligible_campaigns(campaigns, today=None):
    """Return list of (campaign, parsed_discount) tuples eligible on ``today``."""
    day = today if isinstance(today, date) else istanbul_today(today)
    result = []
    for campaign in campaigns or ():
        if not is_campaign_eligible(campaign, today=day):
            continue
        parsed = parse_discount(campaign.get("discountText"), campaign.get("title", ""))
        if parsed is not None:
            result.append((campaign, parsed))
    return result


def _campaign_key(campaign):
    if campaign.get("id") is not None:
        return ("id", campaign["id"])
    return (
        "meta",
        campaign.get("businessId"),
        str(campaign.get("title") or "").strip().casefold(),
        str(campaign.get("discountText") or "").strip().casefold(),
    )


def format_tl(amount):
    """Format a Decimal TL amount in Turkish style (e.g. '125,5 TL', '310 TL')."""
    return _fmt_number(Decimal(str(amount)).quantize(_CENT, rounding=ROUND_HALF_UP)) + " TL"


def calculate_savings(subtotal, parsed):
    """Compute monetary savings clamped to [0, subtotal] and rounded to kurus."""
    total = Decimal(str(subtotal))
    if total <= _ZERO or not isinstance(parsed, dict):
        return _ZERO
    kind = parsed.get("type")
    value = parsed.get("value")
    if value is None:
        return _ZERO
    value = Decimal(str(value))
    if kind == "percent":
        if not (_ZERO < value <= _HUNDRED):
            return _ZERO
        raw = total * value / _HUNDRED
    elif kind == "fixed":
        if value <= _ZERO:
            return _ZERO
        raw = value
    else:
        return _ZERO
    savings = raw.quantize(_CENT, rounding=ROUND_HALF_UP)
    if savings < _ZERO:
        return _ZERO
    return min(savings, total.quantize(_CENT, rounding=ROUND_HALF_UP))


def apply_order_discount(subtotal, campaigns, preferred=None, applied_ids=None, today=None):
    """Apply at most one best eligible campaign discount to an order subtotal.

    Prevents duplicate or stacked discounts by skipping campaigns whose key or
    id is already present in ``applied_ids``.
    """
    total = Decimal(str(subtotal))
    if total <= _ZERO:
        return {
            "originalTotal": _ZERO,
            "savings": _ZERO,
            "finalTotal": _ZERO,
            "campaign": None,
            "parsed": None,
            "appliedKey": None,
        }
    total_q = total.quantize(_CENT, rounding=ROUND_HALF_UP)
    day = today if isinstance(today, date) else istanbul_today(today)
    used = set(applied_ids or ())

    def _is_used(campaign):
        cid = campaign.get("id")
        if cid is not None and cid in used:
            return True
        return _campaign_key(campaign) in used

    def _candidate(campaign, parsed):
        if _is_used(campaign):
            return None
        savings = calculate_savings(total_q, parsed)
        if savings <= _ZERO:
            return None
        return (savings, campaign, parsed)

    best = None
    if isinstance(preferred, dict) and is_campaign_eligible(preferred, today=day):
        parsed_pref = parse_discount(preferred.get("discountText"), preferred.get("title", ""))
        if parsed_pref is not None:
            best = _candidate(preferred, parsed_pref)

    if best is None:
        for campaign, parsed in eligible_campaigns(campaigns, today=day):
            cand = _candidate(campaign, parsed)
            if cand is None:
                continue
            if best is None or cand[0] > best[0]:
                best = cand

    if best is None:
        return {
            "originalTotal": total_q,
            "savings": _ZERO,
            "finalTotal": total_q,
            "campaign": None,
            "parsed": None,
            "appliedKey": None,
        }

    savings, campaign, parsed = best
    return {
        "originalTotal": total_q,
        "savings": savings,
        "finalTotal": (total_q - savings).quantize(_CENT, rounding=ROUND_HALF_UP),
        "campaign": campaign,
        "parsed": parsed,
        "appliedKey": campaign.get("id") if campaign.get("id") is not None else _campaign_key(campaign),
    }
