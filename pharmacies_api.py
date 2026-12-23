"""Ankara daily on-duty pharmacies (Nöbetçi Eczaneler) API backed by Ankara Eczacı Odası."""

from datetime import datetime, timedelta, timezone
from html import unescape
import json
import math
import re
import threading
import time
import unicodedata
from urllib.error import URLError
from urllib.request import Request, urlopen

from flask import Blueprint, request

from account_api import ApiError, json_response

bp = Blueprint("pharmacies_api", __name__)

AEO_SOURCE_NAME = "Ankara Eczacı Odası"
AEO_PAGE_URL = "https://www.aeo.org.tr/nobetci-eczaneler"
AEO_API_TEMPLATE = "https://www.aeo.org.tr/getPharmacies/{date}"
DEFAULT_ANKARA_LAT = 39.924
DEFAULT_ANKARA_LNG = 32.8458
CACHE_TTL_SECONDS = 900  # 15 minutes
REQUEST_TIMEOUT_SECONDS = 12
ISTANBUL_TZ = timezone(timedelta(hours=3))

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CARD_SPLIT = re.compile(r'(?=<div\b[^>]*class="[^"]*\binline-box\b[^"]*"[^>]*>)')
ATTR_DISTRICT = re.compile(r'data-district="([^"]*)"')
TAG_H4 = re.compile(r"<h4[^>]*>(.*?)</h4>", re.S | re.I)
TAG_P = re.compile(r"<p[^>]*>(.*?)</p>", re.S | re.I)
TAG_SPAN = re.compile(r"<span[^>]*>.*?</span>", re.S | re.I)
TAG_ANY = re.compile(r"<[^>]+>")
TAG_BR = re.compile(r"<br\s*/?>", re.I)
COORD_PATTERN = re.compile(r"query=(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
TEL_PATTERN = re.compile(r'href="tel:([^"]+)"', re.I)

# Ankara Eczacı Odası also publishes neighbouring Kırıkkale province districts.
KIRIKKALE_DISTRICTS = {
    "kirikkale",
    "yahsihan",
    "keskin",
    "delice",
    "karakecili",
    "baliseyh",
    "bahsili",
    "celebi",
    "sulakyurt",
}

ANKARA_DISTRICTS = (
    "Akyurt",
    "Altındağ",
    "Ayaş",
    "Bala",
    "Beypazarı",
    "Çamlıdere",
    "Çankaya",
    "Çubuk",
    "Elmadağ",
    "Etimesgut",
    "Evren",
    "Gölbaşı",
    "Güdül",
    "Haymana",
    "Kahramankazan",
    "Kalecik",
    "Keçiören",
    "Kızılcahamam",
    "Mamak",
    "Nallıhan",
    "Polatlı",
    "Pursaklar",
    "Sincan",
    "Şereflikoçhisar",
    "Yenimahalle",
)

DISTRICT_ALIASES = {
    "kazan": "Kahramankazan",
    "lalahan": "Mamak",
}

_cache_lock = threading.Lock()
_cache = {}  # date_str -> {"fetched_at": float, "items": list[dict]}


def normalize_tr(value):
    """Case- and accent-insensitive Turkish text normalization."""
    text = str(value or "").replace("İ", "i").replace("I", "ı").casefold().replace("ı", "i")
    folded = unicodedata.normalize("NFKD", text)
    return "".join(char for char in folded if not unicodedata.combining(char))


def istanbul_today(now=None):
    """Return today's YYYY-MM-DD date in Turkey (UTC+3)."""
    current = now if now is not None else datetime.now(ISTANBUL_TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=ISTANBUL_TZ)
    else:
        current = current.astimezone(ISTANBUL_TZ)
    return current.strftime("%Y-%m-%d")


def haversine_km(lat1, lng1, lat2, lng2):
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    radius = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _clean_text(raw):
    return re.sub(r"\s+", " ", unescape(TAG_ANY.sub("", raw or ""))).strip()


def _infer_ankara_district(raw_district, address):
    cleaned = _clean_text(raw_district)
    norm = normalize_tr(cleaned)
    if norm and "belirlenmemis" not in norm:
        if norm in DISTRICT_ALIASES:
            return DISTRICT_ALIASES[norm]
        return cleaned

    norm_addr = normalize_tr(address)
    for alias, target in DISTRICT_ALIASES.items():
        if alias in norm_addr:
            return target
    for district in ANKARA_DISTRICTS:
        if normalize_tr(district) in norm_addr:
            return district
    return "Ankara"


def _is_kirikkale_entry(raw_district, address, phone):
    if normalize_tr(raw_district) in KIRIKKALE_DISTRICTS:
        return True
    norm_addr = normalize_tr(address)
    if "kirikkale" in norm_addr:
        return True
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0318") or digits.startswith("90318"):
        return True
    return False


def parse_aeo_html(html):
    """Parse Ankara on-duty pharmacies from Ankara Eczacı Odası HTML fragment."""
    if not html:
        return []
    blocks = CARD_SPLIT.split(html)
    pharmacies = []
    seen = set()
    for block in blocks:
        if not block.lstrip().startswith("<div") or "inline-box" not in block[:120]:
            continue
        name_match = TAG_H4.search(block)
        if not name_match:
            continue
        name = _clean_text(name_match.group(1))
        if not name:
            continue

        dist_match = ATTR_DISTRICT.search(block)
        raw_district = dist_match.group(1) if dist_match else ""

        tel_match = TEL_PATTERN.search(block)
        phone = _clean_text(tel_match.group(1)) if tel_match else ""

        p_match = TAG_P.search(block)
        p_raw = p_match.group(1) if p_match else ""
        if not phone:
            span_m = TAG_SPAN.search(p_raw)
            if span_m:
                phone = _clean_text(span_m.group(0))
        p_without_span = TAG_SPAN.sub("", p_raw)
        parts = [_clean_text(part) for part in TAG_BR.split(p_without_span)]
        parts = [part for part in parts if part]
        address = parts[0] if parts else ""
        note = " · ".join(parts[1:]) if len(parts) > 1 else ""

        if _is_kirikkale_entry(raw_district, address, phone):
            continue

        district = _infer_ankara_district(raw_district, address)

        coord_match = COORD_PATTERN.search(block)
        latitude = None
        longitude = None
        if coord_match:
            try:
                lat_val = float(coord_match.group(1))
                lng_val = float(coord_match.group(2))
                if 38.5 <= lat_val <= 41.2 and 30.5 <= lng_val <= 34.5:
                    latitude = round(lat_val, 6)
                    longitude = round(lng_val, 6)
            except ValueError:
                latitude = None
                longitude = None

        dedup_key = (normalize_tr(name), normalize_tr(district), re.sub(r"\D", "", phone))
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        if latitude is not None and longitude is not None:
            maps_url = f"https://www.google.com/maps/dir/?api=1&destination={latitude},{longitude}"
        else:
            query = f"{name} {address} Ankara".strip()
            maps_url = "https://www.google.com/maps/search/?api=1&query=" + query.replace(" ", "+")

        pharmacies.append({
            "id": len(pharmacies) + 1,
            "name": name,
            "district": district,
            "address": address,
            "note": note,
            "phone": phone,
            "latitude": latitude,
            "longitude": longitude,
            "mapsUrl": maps_url,
        })
    return pharmacies


def fetch_aeo_pharmacies(date_str):
    """Fetch and parse Ankara on-duty pharmacies for YYYY-MM-DD from AEO."""
    url = AEO_API_TEMPLATE.format(date=date_str)
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Onersene/1.0)",
            "Accept": "application/json",
        },
    )
    with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        payload = json.loads(response.read().decode("utf-8", errors="replace"))
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise ValueError("AEO beklenmeyen yanıt döndürdü")
    return parse_aeo_html(payload.get("html") or "")


def get_on_duty_pharmacies(date_str, force_refresh=False):
    """Return cached Ankara on-duty pharmacies, refreshing from AEO when stale."""
    now = time.monotonic()
    with _cache_lock:
        entry = _cache.get(date_str)
        if entry and not force_refresh and (now - entry["fetched_at"]) < CACHE_TTL_SECONDS:
            return entry["items"], False

    try:
        items = fetch_aeo_pharmacies(date_str)
    except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        with _cache_lock:
            entry = _cache.get(date_str)
            if entry:
                return entry["items"], True
        raise ApiError(
            503,
            "Ankara nöbetçi eczane listesi şu anda alınamıyor. Lütfen biraz sonra tekrar deneyin.",
        ) from exc

    with _cache_lock:
        _cache[date_str] = {"fetched_at": now, "items": items}
    return items, False


def clear_cache():
    """Reset the in-memory pharmacy cache (used by tests)."""
    with _cache_lock:
        _cache.clear()


def _parse_coord(raw, name, minimum, maximum):
    if raw is None or raw == "":
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ApiError(400, f"{name} geçerli bir sayı olmalıdır.", field=name) from exc
    if not math.isfinite(value) or value < minimum or value > maximum:
        raise ApiError(400, f"{name} geçerli koordinat aralığında olmalıdır.", field=name)
    return value


def _validate_date(raw):
    if not raw:
        return istanbul_today()
    text = raw.strip()
    if not DATE_PATTERN.fullmatch(text):
        raise ApiError(400, "Tarih YYYY-AA-GG biçiminde olmalıdır.", field="date")
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError as exc:
        raise ApiError(400, "Geçersiz tarih değeri.", field="date") from exc
    return text


@bp.get("/api/pharmacies/on-duty")
def list_on_duty_pharmacies():
    date_str = _validate_date(request.args.get("date"))
    lat_raw = request.args.get("lat") if "lat" in request.args else request.args.get("latitude")
    lng_raw = request.args.get("lng") if "lng" in request.args else request.args.get("longitude")

    lat = _parse_coord(lat_raw, "lat", -90.0, 90.0)
    lng = _parse_coord(lng_raw, "lng", -180.0, 180.0)
    if (lat is None) != (lng is None):
        raise ApiError(400, "Konum sıralaması için lat ve lng birlikte gönderilmelidir.", field="lat")

    if lat is not None and lng is not None:
        ref_lat, ref_lng = lat, lng
        location_source = "user"
    else:
        ref_lat, ref_lng = DEFAULT_ANKARA_LAT, DEFAULT_ANKARA_LNG
        location_source = "default"

    district_filter = normalize_tr((request.args.get("district") or "").strip())
    search_term = normalize_tr((request.args.get("q") or "").strip())

    raw_items, stale = get_on_duty_pharmacies(date_str)
    all_districts = sorted({item["district"] for item in raw_items if item.get("district")}, key=normalize_tr)

    enriched = []
    for item in raw_items:
        if district_filter and normalize_tr(item["district"]) != district_filter:
            continue
        if search_term:
            haystack = normalize_tr(" ".join((item["name"], item["district"], item["address"], item["note"])))
            if search_term not in haystack:
                continue
        dist_km = None
        if item["latitude"] is not None and item["longitude"] is not None:
            dist_km = round(haversine_km(ref_lat, ref_lng, item["latitude"], item["longitude"]), 2)
        enriched.append({**item, "distanceKm": dist_km})

    enriched.sort(
        key=lambda entry: (
            entry["distanceKm"] is None,
            entry["distanceKm"] if entry["distanceKm"] is not None else 999999.0,
            normalize_tr(entry["district"]),
            normalize_tr(entry["name"]),
        )
    )

    return json_response({
        "date": date_str,
        "city": "Ankara",
        "source": AEO_SOURCE_NAME,
        "sourceUrl": AEO_PAGE_URL,
        "stale": stale,
        "locationSource": location_source,
        "reference": {"latitude": round(ref_lat, 6), "longitude": round(ref_lng, 6)},
        "districts": all_districts,
        "total": len(enriched),
        "items": enriched,
    })
