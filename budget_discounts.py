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
