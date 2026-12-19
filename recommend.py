"""Three nearby recommendations for a visitor's question.

Rules pick and rank the candidates (category, distance, active campaigns,
physical conditions, rating). Claude then chooses three of those candidates and
explains why. Without Claude the rule ranking is returned with template reasons,
so the feature always answers and never suggests a business outside the list.
"""

import importlib.util
import json
import logging
import math
import os
import unicodedata

import catalog
import hours

log = logging.getLogger("onersene.ai")

# Konum yoksa Ankara Bilim Üniversitesi (Maltepe) esas alınır.
ANKARA_CENTER = (39.924, 32.8458)
MAX_CANDIDATES = 8
RECOMMENDATION_COUNT = 3
UNRATED_NEUTRAL_RATING = 3.5
MAX_HISTORY_TURNS = 6
MAX_HISTORY_MESSAGE = 300
MODEL = "claude-opus-5-5"

# Words that point at a category. Matched on folded text (no accents, lower case).
CATEGORY_WORDS = {
    "cart": ["market", "bakkal", "supermarket", "manav", "alisveris", "ekmek", "sut", "yumurta", "deterjan", "su al", "erzak"],
    "coffee": ["kafe", "cafe", "kahve", "cay", "tatli", "pasta", "latte", "espresso", "calisacak", "ders calis", "kitap okuy"],
    "restaurant": ["restoran", "lokanta", "yemek", "aksam yemegi", "ogle", "kahvalti", "aciktim", "kebap", "meze", "sofra", "pide", "balik"],
    "medical": ["eczane", "ilac", "recete", "agri", "ates", "nobetci", "vitamin", "maske", "saglik"],
}

AMENITY_WORDS = {
    "wifi": ["wifi", "wi-fi", "internet"],
    "outlets": ["priz", "sarj", "laptop", "bilgisayar"],
    "quiet": ["sessiz", "sakin", "huzurlu", "ders calis", "calisacak", "kitap okuy"],
    "outdoor": ["bahce", "acik hava", "acik alan", "teras", "disarida", "disari"],
    "sea_view": ["manzara", "teras", "seyir", "deniz", "bogaz", "sahil"],
    "parking": ["otopark", "arabayla", "araba", "park yeri"],
    "accessible": ["engelli", "tekerlekli", "rampa", "asansor"],
    "pets": ["kopek", "kedi", "evcil"],
    "kids": ["cocuk", "bebek", "aile"],
    "open_24h": ["gece", "7/24", "24 saat", "nobetci", "gec saat"],
    "delivery": ["teslimat", "eve getir", "siparis", "paket"],
    "card": ["kart", "kredi karti", "temassiz"],
    "vegan_options": ["vegan", "bitkisel"],
    "vegetarian_options": ["vejetaryen", "etsiz"],
    "gluten_free_options": ["glutensiz", "gluten", "colyak"],
}

CAMPAIGN_WORDS = ["kampanya", "indirim", "ucuz", "firsat", "hediye", "uygun fiyat"]
CLOSER_WORDS = ["daha yakin", "en yakin", "yakin olani", "yakini", "yurume mesafesi"]
ALTERNATIVE_WORDS = ["baska", "diger", "alternatif", "haricinde", "bunlar disinda", "farkli"]
RATING_WORDS = ["en iyi", "en yuksek puan", "yuksek puan", "en begenilen"]
BUDGET_OVERRIDE_WORDS = {
    "high": ["luks", "sik", "ozel aksam", "pahali", "fine dining", "ust segment"],
    "low": ["ucuz", "ekonomik", "uygun fiyat", "butce dostu", "hesapli"],
}
LIVELY_WORDS = ["canli", "hareketli", "kalabalik", "muzikli", "eglenceli"]
DIET_AMENITIES = {
    "vegan": ("vegan_options", "vegan seçenek"),
    "vegetarian": ("vegetarian_options", "vejetaryen seçenek"),
    "gluten_free": ("gluten_free_options", "glutensiz seçenek"),
}
FOOD_CATEGORY_ICONS = {"coffee", "restaurant"}
BUDGET_ORDER = {"low": 0, "mid": 1, "high": 2}
BUDGET_LABELS = {"low": "düşük", "mid": "orta", "high": "yüksek"}
AMBIENCE_LABELS = {"quiet": "sessiz ortam", "lively": "canlı ortam"}
DIET_LABELS = {"vegan": "vegan", "vegetarian": "vejetaryen", "gluten_free": "glutensiz"}

# Testable history ranking weights for feedback & hidden places (#44).
LIKE_BONUS = 0.08
DISLIKE_PENALTY = 0.28
REASON_SIMILARITY_BONUS = 0.06
EXPENSIVE_PRICE_PENALTY = 0.08
NON_TASTE_DISLIKE_REASONS = frozenset({"closed", "wrong_info"})
POSITIVE_REASON_AMENITIES = {
    "quiet": (frozenset({"quiet"}), "daha önce beğendiğin sessiz mekânlara benziyor"),
    "work_friendly": (frozenset({"wifi", "outlets"}), "daha önce beğendiğin çalışmaya uygun mekânlara benziyor"),
    "view": (frozenset({"sea_view"}), "daha önce beğendiğin manzaralı mekânlara benziyor"),
}


def fold(text):
    folded = unicodedata.normalize("NFKD", str(text).casefold().replace("ı", "i"))
    return "".join(char for char in folded if not unicodedata.combining(char))


def detect_category(message, categories):
    text = fold(message)
    for category in categories:
        if fold(category["name"]) in text:
            return category
    for category in categories:
        if any(word in text for word in CATEGORY_WORDS.get(category["mapIcon"], [])):
            return category
    return None


def detect_amenities(message):
    text = fold(message)
    return [key for key, words in AMENITY_WORDS.items() if any(word in text for word in words)]


def wants_campaign(message):
    text = fold(message)
    return any(word in text for word in CAMPAIGN_WORDS)


def wants_closer(message):
    text = fold(message)
    return any(word in text for word in CLOSER_WORDS)


def wants_alternative(message):
    text = fold(message)
    return any(word in text for word in ALTERNATIVE_WORDS)


def wants_high_rating(message):
    text = fold(message)
    return any(word in text for word in RATING_WORDS)


def detect_budget_override(message):
    text = fold(message)
    for level, words in BUDGET_OVERRIDE_WORDS.items():
        if any(word in text for word in words):
            return level
    return None


def detect_ambience_override(message):
    text = fold(message)
    if any(word in text for word in LIVELY_WORDS):
        return "lively"
    if any(word in text for word in AMENITY_WORDS["quiet"]):
        return "quiet"
    return None


def format_preferences_line(preferences):
    if not preferences:
        return ""
    parts = []
    budget = preferences.get("budget")
    if budget in BUDGET_LABELS:
        parts.append(f"bütçe {BUDGET_LABELS[budget]}")
    ambience = preferences.get("ambience")
    if ambience in AMBIENCE_LABELS:
        parts.append(AMBIENCE_LABELS[ambience])
    for diet in preferences.get("diet") or []:
        if diet in DIET_LABELS:
            parts.append(DIET_LABELS[diet])
    if not parts:
        return ""
    return "Kullanıcı tercihleri: " + ", ".join(parts) + "."


def preference_adjustment(business, preferences, price_level, budget_override, ambience_override):
    """Soft ranking nudge from user preferences. Explicit message intents always take precedence."""
    delta = 0.0
    reasons = []
    amenities = set(business.get("amenities") or [])
    category = catalog.category(business.get("categoryId"))
    is_food = bool(category and category.get("mapIcon") in FOOD_CATEGORY_ICONS)

    # Explicit budget intent in the user's message overrides profile budget preference.
    if budget_override:
        if price_level is not None:
            if price_level == budget_override:
                delta += 0.12
            elif abs(BUDGET_ORDER[price_level] - BUDGET_ORDER[budget_override]) == 2:
                delta -= 0.08
    elif preferences and preferences.get("budget") in BUDGET_ORDER and price_level is not None:
        pref_budget = preferences["budget"]
        diff = abs(BUDGET_ORDER[price_level] - BUDGET_ORDER[pref_budget])
        if diff == 0:
            delta += 0.06
            reasons.append("bütçe tercihine uygun")
        elif diff == 2:
            delta -= 0.03

    # Ambience: only apply profile preference if the message didn't specify ambience explicitly.
    if ambience_override == "lively":
        if "quiet" not in amenities:
            delta += 0.08
    elif not ambience_override and preferences:
        pref_ambience = preferences.get("ambience")
        if pref_ambience == "quiet" and "quiet" in amenities:
            delta += 0.06
            reasons.append("sessiz ortam tercihine uygun")
        elif pref_ambience == "lively" and "quiet" not in amenities:
            delta += 0.03
            reasons.append("canlı ortam tercihine uygun")

    # Diet preferences: soft boost on cafes and restaurants.
    if preferences and is_food:
        diets = [d for d in (preferences.get("diet") or []) if d in DIET_AMENITIES]
        if diets:
            matched_diets = [label for d in diets for key, label in [DIET_AMENITIES[d]] if key in amenities]
            if matched_diets:
                delta += 0.06 * (len(matched_diets) / len(diets))
                reasons.append(", ".join(matched_diets) + " tercihine uygun")

    return delta, reasons


def sanitize_history(history):
    """Trim conversation history to a safe, compact list without ever raising."""
    if not isinstance(history, list):
        return []
    cleaned = []
    for entry in history[-MAX_HISTORY_TURNS:]:
        if not isinstance(entry, dict):
            continue
        msg = entry.get("message")
        msg = str(msg).strip()[:MAX_HISTORY_MESSAGE] if isinstance(msg, str) else ""
        if not msg:
            continue
        cat_id = entry.get("categoryId")
        if isinstance(cat_id, bool) or not isinstance(cat_id, int):
            cat_id = None
        amenities = entry.get("amenities")
        if isinstance(amenities, list):
            amenities = [k for k in amenities if isinstance(k, str) and k in catalog.AMENITIES][:len(catalog.AMENITIES)]
        else:
            amenities = []
        recs = []
        raw_recs = entry.get("recommendations")
        if isinstance(raw_recs, list):
            for rec in raw_recs[:RECOMMENDATION_COUNT]:
                if not isinstance(rec, dict):
                    continue
                bid = rec.get("businessId")
                name = rec.get("name")
                if not isinstance(bid, bool) and isinstance(bid, int) and isinstance(name, str) and name.strip():
                    recs.append({"businessId": bid, "name": name.strip()[:80]})
        cleaned.append({
            "message": msg,
            "categoryId": cat_id,
            "amenities": amenities,
            "recommendations": recs,
        })
    return cleaned


def resolve_context(message, history, categories):
    """Carry category & amenity context across follow-up turns; reset on new category."""
    current_category = detect_category(message, categories)
    current_amenities = detect_amenities(message)
    if current_category is not None:
        return current_category, current_amenities, False

    inherited_category = None
    inherited_amenities = []
    for turn in reversed(history):
        turn_cat = None
        if turn.get("categoryId") is not None:
            turn_cat = next((c for c in categories if c["id"] == turn["categoryId"]), None)
        if turn_cat is None:
            turn_cat = detect_category(turn["message"], categories)
        for key in turn.get("amenities") or detect_amenities(turn["message"]):
            if key in catalog.AMENITIES and key not in inherited_amenities:
                inherited_amenities.append(key)
        if turn_cat is not None:
            inherited_category = turn_cat
            break

    combined_amenities = list(dict.fromkeys([*inherited_amenities, *current_amenities]))
    return inherited_category, combined_amenities, bool(history)


def distance_km(lat1, lng1, lat2, lng2):
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def history_adjustment(business, user_history, price_level=None):
    """Compute ranking delta and reason hints from a user's feedback history."""
    if not user_history:
        return 0.0, []
    delta = 0.0
    reasons = []
    bid = business["id"]
    feedback_map = user_history.get("feedback") or {}
    entry = feedback_map.get(bid)
    if entry:
        value = entry.get("value")
        entry_reasons = set(entry.get("reasons") or [])
        if value == 1:
            delta += LIKE_BONUS
            reasons.append("daha önce beğendiğin bir mekân")
        elif value == -1:
            # Factual issues ('closed', 'wrong_info') do not reflect taste; skip extra penalty.
            if not (entry_reasons and entry_reasons <= NON_TASTE_DISLIKE_REASONS):
                delta -= DISLIKE_PENALTY

    # Reflect positive feedback reasons onto similar businesses.
    pos_reasons = set(user_history.get("positiveReasons") or [])
    biz_amenities = set(business.get("amenities") or [])
    for code, (matching_amenities, label) in POSITIVE_REASON_AMENITIES.items():
        if code in pos_reasons and (biz_amenities & matching_amenities):
            delta += REASON_SIMILARITY_BONUS
            if not (entry and entry.get("value") == -1):
                reasons.append(label)

    # Penalize expensive venues slightly if user previously complained about high prices.
    neg_reasons = set(user_history.get("negativeReasons") or [])
    if "expensive" in neg_reasons and price_level == "high":
        delta -= EXPENSIVE_PRICE_PENALTY

    return delta, reasons


def rank(businesses, campaigns_by_business, origin, amenities, campaign_bias,
         closer_bias=False, rating_bias=False, previous_ids=None, avoid_previous=False,
         preferences=None, price_levels=None, budget_override=None, ambience_override=None,
         user_history=None):
    ranked = []
    proximity_weight = 0.65 if closer_bias else 0.4
    campaign_weight = 0.45 if campaign_bias else 0.2
    rating_weight = 0.35 if rating_bias else 0.1
    previous = set(previous_ids or ())
    levels = price_levels or {}
    for business in businesses:
        km = distance_km(origin[0], origin[1], business["latitude"], business["longitude"])
        proximity = 1 / (1 + km)
        matched = [key for key in amenities if key in business.get("amenities", [])]
        amenity_score = len(matched) / len(amenities) if amenities else 0.5
        campaigns = campaigns_by_business.get(business["id"], [])
        is_unrated = business.get("rating") is None
        rating = (UNRATED_NEUTRAL_RATING if is_unrated else business["rating"]) / 5
        score = proximity_weight * proximity + 0.3 * amenity_score + campaign_weight * (1 if campaigns else 0) + rating_weight * rating
        if avoid_previous and business["id"] in previous:
            score -= 0.35
        pref_delta, pref_reasons = preference_adjustment(
            business, preferences, levels.get(business["id"]), budget_override, ambience_override
        )
        score += pref_delta
        hist_delta, hist_reasons = history_adjustment(business, user_history, levels.get(business["id"]))
        score += hist_delta
        ranked.append({
            "business": business,
            "distanceKm": round(km, 2),
            "matchedAmenities": matched,
            "campaigns": campaigns,
            "preferenceReasons": pref_reasons,
            "historyReasons": hist_reasons,
            "isNew": is_unrated,
            "score": round(score, 4),
        })
    ranked.sort(key=lambda item: (-item["score"], item["distanceKm"], item["business"]["id"]))
    return ranked


def format_distance(km):
    return f"{int(round(km * 1000, -1))} m" if km < 1 else f"{km:.1f} km".replace(".", ",")


OPEN_NOW_WORDS = ("simdi", "su an", "gece", "gec saat", "acik")


def wants_open_now(message):
    text = fold(message)
    return any(word in text for word in OPEN_NOW_WORDS)


def rule_reason(candidate):
    parts = []
    if candidate["matchedAmenities"]:
        parts.append(", ".join(catalog.AMENITIES[key] for key in candidate["matchedAmenities"]).lower() + " var")
    if candidate["campaigns"]:
        campaign = candidate["campaigns"][0]
        discount = campaign.get("discountText")
        parts.append(f"aktif kampanya ({discount})" if discount else "aktif kampanyası var")
    status = candidate.get("openStatus")
    if status and status.get("state") == "closing_soon" and status.get("minutesUntilClose") is not None:
        parts.append(f"kapanmasına {status['minutesUntilClose']} dk kaldı")
    if candidate.get("preferenceReasons"):
        parts.extend(candidate["preferenceReasons"])
    if candidate.get("historyReasons"):
        parts.append(candidate["historyReasons"][0])
    if candidate["business"].get("rating") is None:
        parts.append("yeni işletme (henüz puanlanmadı)")
    if not parts:
        description = (candidate["business"].get("description") or "").strip()
        if description:
            return description if description.endswith((".", "!", "?")) else description + "."
        return "Aramana uygun öne çıkan seçeneklerden biri."
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


SYSTEM_PROMPT = """Sen Önersene uygulamasının mekân öneri asistanısın. Kullanıcı yakınındaki bir işletme için öneri istiyor.
Sana yalnızca uygun aday işletmeler JSON olarak veriliyor. Kurallar:
- Yalnızca aday listesindeki işletmeleri öner; listede olmayan bir işletme, kampanya veya özellik uydurma.
- Tam olarak 3 farklı işletme seç (aday 3'ten azsa hepsini). Sıralama en iyi öneriden başlasın.
- Seçerken kullanıcının isteğine uygunluğu, yakınlığı (distanceKm), aktif kampanyaları ve fiziki şartları (amenities) birlikte değerlendir.
- "yeniIsletme": true olan işletmelerin henüz puanı yoktur; bunları düşük puanlı gibi cezalandırma, yakınlık ve kampanya/olanaklara göre adil değerlendir.
- Her öneri için 1-2 cümlelik, somut bir Türkçe gerekçe yaz: varsa kampanyayı ve isteğe uyan fiziki şartları an; kart üstünde zaten gösterilen mesafe ve puan sayılarını tekrarlama.
- "konusmaGecmisi" verildiyse önceki soru ve önerileri dikkate alarak takip sorusunu tutarlı biçimde yanıtla.
- Kullanıcı tercihleri verilmişse yumuşak bir yönlendirme olarak değerlendir; kullanıcının mesajındaki açık isteği her zaman öncelikli tut ve tercihine uyan yerlerde gerekçede bunu kısaca belirt.
- "intro" alanına kullanıcıya hitap eden tek cümlelik kısa bir giriş yaz."""

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "intro": {"type": "string"},
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "businessId": {"type": "integer"},
                    "reason": {"type": "string"},
                },
                "required": ["businessId", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["intro", "recommendations"],
    "additionalProperties": False,
}


class ClaudeRecommender:
    """Asks Claude to choose among candidates. Returns None when it cannot answer."""

    supports_history = True
    supports_preferences = True

    def __init__(self, client=None):
        self._client = client
        self._disabled = os.environ.get("ONERSENE_AI", "").lower() == "off"

    @property
    def enabled(self):
        if self._disabled:
            return False
        if self._client is not None:
            return True
        # Paketi import etmeden varlığını kontrol et: anthropic import'u bazı
        # makinelerde saniyeler sürüyor ve /api/config'i bekletiyordu.
        return importlib.util.find_spec("anthropic") is not None

    def _get_client(self):
        if self._client is None:
            import anthropic
            self._client = anthropic.Anthropic(timeout=30.0, max_retries=1)
        return self._client

    def choose(self, message, candidates, location_known, history=None, preferences=None):
        if not self.enabled:
            return None
        pref_line = format_preferences_line(preferences)
        system = f"{SYSTEM_PROMPT}\n{pref_line}" if pref_line else SYSTEM_PROMPT
        payload = {
            "kullaniciIstegi": message,
            "konumPaylasildi": location_known,
            "adaylar": [
                {
                    "businessId": c["business"]["id"],
                    "ad": c["business"]["name"],
                    "kategori": c["business"]["categoryName"],
                    "aciklama": c["business"]["description"],
                    "adres": c["business"]["address"],
                    "puan": c["business"]["rating"],
                    "yeniIsletme": c["business"]["rating"] is None,
                    "distanceKm": c["distanceKm"],
                    "amenities": [catalog.AMENITIES[key] for key in c["business"].get("amenities", []) if key in catalog.AMENITIES],
                    "istekleUyanOzellikler": [catalog.AMENITIES[key] for key in c["matchedAmenities"]],
                    "aktifKampanyalar": [
                        {"baslik": k["title"], "aciklama": k["description"], "indirim": k["discountText"], "bitis": k["endsOn"]}
                        for k in c["campaigns"]
                    ],
                    **({"gecmisUyumu": c["historyReasons"]} if c.get("historyReasons") else {}),
                }
                for c in candidates
            ],
        }
        if history:
            payload["konusmaGecmisi"] = [
                {
                    "soru": turn["message"],
                    "oneriler": [{"businessId": r["businessId"], "ad": r["name"]} for r in turn.get("recommendations", [])],
                }
                for turn in history
            ]
        try:
            import anthropic
        except ImportError:
            anthropic = None
        try:
            response = self._get_client().beta.messages.create(
                model=MODEL,
                max_tokens=2000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=system,
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
                messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            )
        except Exception as error:  # network, auth, rate limit: fall back to rules
            if anthropic is not None and isinstance(error, anthropic.AuthenticationError):
                log.warning("Claude kimlik bilgisi yok veya geçersiz; AI önerileri kurallarla sürecek")
                self._disabled = True
            else:
                log.warning("Claude isteği başarısız: %s", type(error).__name__)
            return None
        if response.stop_reason != "end_turn":
            log.warning("Claude yanıtı kullanılamadı: %s", response.stop_reason)
            return None
        text = next((block.text for block in response.content if block.type == "text"), "")
        try:
            return json.loads(text)
        except ValueError:
            return None


def recommend(message, latitude=None, longitude=None, claude=None, history=None, preferences=None, user_history=None, now=None):
    if user_history is None and isinstance(history, dict):
        user_history, history = history, None
    clean_history = sanitize_history(history)
    category, amenities, is_followup = resolve_context(message, clean_history, catalog.CATEGORIES)
    campaign_bias = wants_campaign(message)
    open_now_requested = wants_open_now(message)
    budget_override = detect_budget_override(message)
    ambience_override = detect_ambience_override(message)
    closer_bias = is_followup and wants_closer(message)
    rating_bias = is_followup and wants_high_rating(message)
    avoid_previous = is_followup and wants_alternative(message)
    previous_ids = [
        rec["businessId"]
        for rec in (clean_history[-1].get("recommendations", []) if clean_history else [])
    ]
    location_known = latitude is not None and longitude is not None
    origin = (latitude, longitude) if location_known else ANKARA_CENTER

    businesses = catalog.all_businesses()
    if category:
        businesses = [b for b in businesses if b["categoryId"] == category["id"]]
    hidden_ids = set(user_history.get("hidden") or ()) if user_history else set()
    if hidden_ids:
        businesses = [b for b in businesses if b["id"] not in hidden_ids]
    status_by_id = {b["id"]: hours.open_status(b, now=now) for b in businesses}
    if open_now_requested:
        businesses = [b for b in businesses if status_by_id[b["id"]]["isOpen"] is not False]
    campaigns_by_business = {}
    for campaign in catalog.active_campaigns():
        campaigns_by_business.setdefault(campaign["businessId"], []).append(campaign)

    needs_prices = bool(
        (preferences and preferences.get("budget"))
        or budget_override
        or (user_history and "expensive" in (user_history.get("negativeReasons") or ()))
    )
    price_levels = catalog.price_levels_for([b["id"] for b in businesses]) if needs_prices else {}

    candidates = rank(
        businesses, campaigns_by_business, origin, amenities, campaign_bias,
        closer_bias=closer_bias, rating_bias=rating_bias,
        previous_ids=previous_ids, avoid_previous=avoid_previous,
        preferences=preferences, price_levels=price_levels,
        budget_override=budget_override, ambience_override=ambience_override,
        user_history=user_history,
    )[:MAX_CANDIDATES]
    for candidate in candidates:
        candidate["openStatus"] = status_by_id.get(candidate["business"]["id"])
    by_id = {c["business"]["id"]: c for c in candidates}

    chosen, intro, source = [], None, "rules"
    if claude and candidates:
        kwargs = {}
        if clean_history and getattr(claude, "supports_history", False):
            kwargs["history"] = clean_history
        if preferences and getattr(claude, "supports_preferences", False):
            kwargs["preferences"] = preferences
        ai_result = claude.choose(message, candidates, location_known, **kwargs)
    else:
        ai_result = None
    if isinstance(ai_result, dict):
        for item in ai_result.get("recommendations") or []:
            business_id = item.get("businessId") if isinstance(item, dict) else None
            reason = str(item.get("reason") or "").strip() if isinstance(item, dict) else ""
            if business_id in by_id and business_id not in [c["id"] for c, _ in chosen] and reason:
                chosen.append((by_id[business_id]["business"], reason[:400]))
            if len(chosen) == RECOMMENDATION_COUNT:
                break
        if chosen:
            source = "ai"
            intro = str(ai_result.get("intro") or "").strip()[:300] or None

    # Fill from the rule ranking if Claude was unavailable or returned fewer than three.
    for candidate in candidates:
        if len(chosen) >= RECOMMENDATION_COUNT:
            break
        if candidate["business"]["id"] not in [b["id"] for b, _ in chosen]:
            chosen.append((candidate["business"], rule_reason(candidate)))

    if not candidates:
        intro = "Bu isteğe uygun işletme bulamadım. Başka bir kategori veya ifade deneyebilirsin."
    elif not intro:
        what = category["name"].lower() if category else "mekân"
        where = "konumuna" if location_known else "Ankara Bilim Üniversitesi çevresine (konum paylaşılmadı)"
        intro = f"{where.capitalize()} göre yakınlık, kampanya ve fiziki şartlara bakarak seçtiğim {what} önerileri:"

    return {
        "source": source,
        "intro": intro,
        "category": {key: category[key] for key in ("id", "name", "mapIcon")} if category else None,
        "detectedAmenities": [{"key": key, "label": catalog.AMENITIES[key]} for key in amenities],
        "locationUsed": location_known,
        "recommendations": [
            {
                "business": business,
                "reason": reason,
                "distanceKm": by_id[business["id"]]["distanceKm"],
                "campaigns": by_id[business["id"]]["campaigns"],
                "openStatus": by_id[business["id"]].get("openStatus"),
                "matchedAmenities": [catalog.AMENITIES[key] for key in by_id[business["id"]]["matchedAmenities"]],
            }
            for business, reason in chosen
        ],
    }
