"""Campaign discount parsing, eligibility filtering, and budget calculations."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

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
