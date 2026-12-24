"""Structured weekly opening hours and Europe/Istanbul open-now status calculation."""

import json
import re
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
except ImportError:  # pragma: no cover
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_LABELS = {
    "mon": "Pazartesi",
    "tue": "Salı",
    "wed": "Çarşamba",
    "thu": "Perşembe",
    "fri": "Cuma",
    "sat": "Cumartesi",
    "sun": "Pazar",
}
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
CLOSING_SOON_MINUTES = 30
ISTANBUL_FALLBACK = timezone(timedelta(hours=3))


def istanbul_tz():
    if ZoneInfo is not None:
        try:
            return ZoneInfo("Europe/Istanbul")
        except ZoneInfoNotFoundError:
            pass
    return ISTANBUL_FALLBACK


def now_istanbul(now=None):
    tz = istanbul_tz()
    if now is None:
        return datetime.now(tz)
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now.astimezone(tz)


def _day_entry(spec):
    if isinstance(spec, dict):
        return dict(spec)
    if spec in ("closed", "24h"):
        return {"mode": spec}
    if isinstance(spec, (tuple, list)) and len(spec) == 2:
        return {"mode": "hours", "open": str(spec[0]).strip(), "close": str(spec[1]).strip()}
    raise ValueError(f"Geçersiz gün programı: {spec!r}")


def uniform_schedule(open_time, close_time, *, closed_days=()):
    return {
        day: {"mode": "closed"} if day in closed_days else {"mode": "hours", "open": open_time, "close": close_time}
        for day in DAYS
    }


def weekly_schedule(weekdays, *, sat=None, sun=None, overrides=None):
    """Build a 7-day schedule with distinct weekday, Saturday, and Sunday hours."""
    sat_spec = weekdays if sat is None else sat
    sun_spec = sat_spec if sun is None else sun
    schedule = {}
    for day in ("mon", "tue", "wed", "thu", "fri"):
        schedule[day] = _day_entry(weekdays)
    schedule["sat"] = _day_entry(sat_spec)
    schedule["sun"] = _day_entry(sun_spec)
    for day, spec in (overrides or {}).items():
        if day in DAYS:
            schedule[day] = _day_entry(spec)
    return schedule


def always_open_schedule():
    return {day: {"mode": "24h"} for day in DAYS}


# Structured default schedules for demo businesses (keeps data/demo.json unchanged).
DEMO_SCHEDULES = {
    1: uniform_schedule("08:00", "23:00"),
    2: uniform_schedule("11:00", "23:30"),
    3: uniform_schedule("08:00", "22:00"),
    4: uniform_schedule("08:30", "19:00", closed_days=("sun",)),
    5: uniform_schedule("09:00", "01:00"),
    6: uniform_schedule("11:30", "23:00"),
    7: uniform_schedule("08:30", "23:00"),
    8: uniform_schedule("12:00", "23:30"),
    9: uniform_schedule("07:30", "22:30"),
    10: always_open_schedule(),
    11: uniform_schedule("08:30", "02:00"),
    12: uniform_schedule("08:30", "20:00", closed_days=("sun",)),
    13: always_open_schedule(),
}


def parse_minutes(hhmm):
    match = TIME_RE.fullmatch(str(hhmm or "").strip())
    if not match:
        return None
    return int(match[1]) * 60 + int(match[2])


def validate_schedule(raw):
    """Validate and normalize a 7-day structured schedule dict. Returns None if invalid."""
    if not isinstance(raw, dict):
        return None
    normalized = {}
    for day in DAYS:
        entry = raw.get(day)
        if not isinstance(entry, dict):
            return None
        mode = entry.get("mode")
        if mode in ("closed", "24h"):
            normalized[day] = {"mode": mode}
        elif mode == "hours":
            open_raw = str(entry.get("open") or "").strip()
            close_raw = str(entry.get("close") or "").strip()
            if close_raw == "24:00":
                close_raw = "00:00"
            start = parse_minutes(open_raw)
            end = parse_minutes(close_raw)
            if start is None or end is None or start == end:
                return None
            normalized[day] = {"mode": "hours", "open": open_raw, "close": close_raw}
        else:
            return None
    return normalized


def schedule_for(business):
    """Extract a validated weekly schedule from a business dict, or None for legacy/missing hours."""
    if not isinstance(business, dict):
        return None
    if "schedule" in business:
        return validate_schedule(business["schedule"])
    opening = business.get("openingHours")
    if isinstance(opening, dict):
        return validate_schedule(opening)
    if isinstance(opening, str) and opening.strip().startswith("{"):
        try:
            return validate_schedule(json.loads(opening))
        except ValueError:
            return None
    if opening is None and business.get("id") in DEMO_SCHEDULES:
        return DEMO_SCHEDULES[business["id"]]
    return None


def _turkish_at_suffix(hhmm):
    """Return natural Turkish locative suffix for HH:MM ('23:00'te', '08:00'de', '22:45'te')."""
    minute = int(hhmm.split(":")[1])
    hour = int(hhmm.split(":")[0])
    target = hour if minute == 0 else minute
    if target in (0, 6, 9, 10, 16, 19, 30, 40, 60):
        return "da" if target in (0, 6, 9, 10, 16, 19, 30, 40) else "ta"
    if target % 10 in (3, 4, 5):
        return "te" if target % 10 in (3, 4, 5) else "de"
    return "de"


def _close_label(hhmm):
    return f"{hhmm}'{_turkish_at_suffix(hhmm)} kapanır"


def _open_label(hhmm):
    return f"{hhmm}'{_turkish_at_suffix(hhmm)} açılır"


def open_status(business, now=None):
    """Compute current open/closing_soon/closed/unknown status in Europe/Istanbul time."""
    schedule = validate_schedule(business) if isinstance(business, dict) and set(DAYS).issubset(business.keys()) else schedule_for(business)
    if schedule is None:
        return {
            "state": "unknown",
            "isOpen": None,
            "label": "Saat bilgisi yok",
            "minutesUntilClose": None,
        }

    current = now_istanbul(now)
    day_index = current.weekday()  # 0=Mon .. 6=Sun
    minute_now = current.hour * 60 + current.minute

    today_entry = schedule[DAYS[day_index]]

    # 1. Check whether yesterday's overnight interval (open > close) is still active now.
    # If today is 24h, the venue does not close at yesterday's overnight cutoff.
    prev_entry = schedule[DAYS[(day_index - 1) % 7]]
    if prev_entry["mode"] == "hours" and today_entry["mode"] != "24h":
        prev_open = parse_minutes(prev_entry["open"])
        prev_close = parse_minutes(prev_entry["close"])
        if prev_open > prev_close and minute_now < prev_close:
            remaining = prev_close - minute_now
            if remaining < CLOSING_SOON_MINUTES:
                return {
                    "state": "closing_soon",
                    "isOpen": True,
                    "label": f"Kapanmak üzere · {prev_entry['close']}",
                    "minutesUntilClose": remaining,
                }
            return {
                "state": "open",
                "isOpen": True,
                "label": f"Açık · {_close_label(prev_entry['close'])}",
                "minutesUntilClose": remaining,
            }

    # 2. Check today's schedule.
    if today_entry["mode"] == "24h":
        return {
            "state": "open",
            "isOpen": True,
            "label": "24 saat açık",
            "minutesUntilClose": None,
        }
    if today_entry["mode"] == "hours":
        start = parse_minutes(today_entry["open"])
        end = parse_minutes(today_entry["close"])
        overnight = start > end
        if (not overnight and start <= minute_now < end) or (overnight and minute_now >= start):
            remaining = (end - minute_now) if not overnight else (1440 - minute_now + end)
            if remaining < CLOSING_SOON_MINUTES:
                return {
                    "state": "closing_soon",
                    "isOpen": True,
                    "label": f"Kapanmak üzere · {today_entry['close']}",
                    "minutesUntilClose": remaining,
                }
            return {
                "state": "open",
                "isOpen": True,
                "label": f"Açık · {_close_label(today_entry['close'])}",
                "minutesUntilClose": remaining,
            }
        if minute_now < start:
            return {
                "state": "closed",
                "isOpen": False,
                "label": f"Kapalı · {_open_label(today_entry['open'])}",
                "minutesUntilClose": None,
            }

    # 3. Closed for the rest of today: find the next opening day within 7 days.
    for offset in range(1, 8):
        next_day = DAYS[(day_index + offset) % 7]
        nxt = schedule[next_day]
        day_prefix = f"{DAY_LABELS[next_day]} " if offset > 1 else ""
        if nxt["mode"] == "24h":
            return {
                "state": "closed",
                "isOpen": False,
                "label": f"Kapalı · {day_prefix}{_open_label('00:00')}",
                "minutesUntilClose": None,
            }
        if nxt["mode"] == "hours":
            return {
                "state": "closed",
                "isOpen": False,
                "label": f"Kapalı · {day_prefix}{_open_label(nxt['open'])}",
                "minutesUntilClose": None,
            }

    return {
        "state": "closed",
        "isOpen": False,
        "label": "Kapalı",
        "minutesUntilClose": None,
    }


def format_schedule_rows(schedule):
    """Return 7 formatted Turkish day rows for display in the UI."""
    valid = validate_schedule(schedule)
    if not valid:
        return []
    rows = []
    for day in DAYS:
        entry = valid[day]
        if entry["mode"] == "24h":
            text = "24 saat açık"
        elif entry["mode"] == "closed":
            text = "Kapalı"
        else:
            text = f"{entry['open']}–{entry['close']}"
        rows.append({"day": day, "label": DAY_LABELS[day], "text": text, **entry})
    return rows
