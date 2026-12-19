"""Server-side address geocoding via OpenStreetMap Nominatim.

Nominatim usage policy requires a descriptive User-Agent and at most 1 request
per second. Results are cached in memory so repeated lookups avoid extra traffic.
"""

import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DEFAULT_URL = "https://nominatim.openstreetmap.org/search"
DEFAULT_USER_AGENT = "Onersene/1.0 (+https://github.com/azraefzagur/onersene)"
MIN_INTERVAL_SECONDS = 1.05
TIMEOUT_SECONDS = 5.0
CACHE_TTL_SECONDS = 3600
MAX_CACHE_ENTRIES = 256

_lock = threading.Lock()
_last_request = 0.0
_cache = {}


class GeocodeError(Exception):
    """Raised when the external geocoding service cannot be reached or fails."""


def clear_cache():
    with _lock:
        _cache.clear()


def _cache_key(query):
    return " ".join(query.casefold().split())


def _cached(key):
    now = time.monotonic()
    with _lock:
        entry = _cache.get(key)
        if not entry:
            return False, None
        expires, value = entry
        if expires <= now:
            _cache.pop(key, None)
            return False, None
        return True, value


def _store(key, value):
    now = time.monotonic()
    with _lock:
        if len(_cache) >= MAX_CACHE_ENTRIES:
            oldest = min(_cache, key=lambda item: _cache[item][0])
            _cache.pop(oldest, None)
        _cache[key] = (now + CACHE_TTL_SECONDS, value)


def _respect_rate_limit():
    global _last_request
    with _lock:
        now = time.monotonic()
        wait = MIN_INTERVAL_SECONDS - (now - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def _fetch(url, user_agent):
    request = Request(url, headers={"User-Agent": user_agent, "Accept": "application/json"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read()


def geocode_address(query):
    """Resolve a free-text address to {'latitude', 'longitude', 'displayName'} or None."""
    key = _cache_key(query)
    hit, cached = _cached(key)
    if hit:
        return cached

    base_url = os.environ.get("ONERSENE_GEOCODE_URL") or DEFAULT_URL
    user_agent = os.environ.get("ONERSENE_GEOCODE_USER_AGENT") or DEFAULT_USER_AGENT
    params = urlencode({
        "q": query,
        "format": "jsonv2",
        "limit": "1",
        "countrycodes": "tr",
        "accept-language": "tr",
    })
    separator = "&" if "?" in base_url else "?"
    url = f"{base_url}{separator}{params}"

    _respect_rate_limit()
    try:
        raw = _fetch(url, user_agent)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise GeocodeError("Adres arama servisi şu an yanıt vermiyor.") from error

    try:
        items = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise GeocodeError("Adres arama servisinden geçersiz yanıt alındı.") from error

    if not isinstance(items, list) or not items:
        _store(key, None)
        return None

    first = items[0]
    try:
        latitude = float(first["lat"])
        longitude = float(first["lon"])
    except (KeyError, TypeError, ValueError) as error:
        raise GeocodeError("Adres koordinatları okunamadı.") from error

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise GeocodeError("Adres koordinatları geçersiz.")

    result = {
        "latitude": round(latitude, 6),
        "longitude": round(longitude, 6),
        "displayName": str(first.get("display_name") or query),
    }
    _store(key, result)
    return result
