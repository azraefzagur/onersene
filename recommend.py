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

log = logging.getLogger("onersene.ai")

# Konum yoksa Ankara Bilim Üniversitesi (Maltepe) esas alınır.
ANKARA_CENTER = (39.924, 32.8458)
MAX_CANDIDATES = 8
RECOMMENDATION_COUNT = 3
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
}

CAMPAIGN_WORDS = ["kampanya", "indirim", "ucuz", "firsat", "hediye", "uygun fiyat"]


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


def distance_km(lat1, lng1, lat2, lng2):
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def rank(businesses, campaigns_by_business, origin, amenities, campaign_bias):
    ranked = []
    campaign_weight = 0.35 if campaign_bias else 0.2
    for business in businesses:
        km = distance_km(origin[0], origin[1], business["latitude"], business["longitude"])
        proximity = 1 / (1 + km)
        matched = [key for key in amenities if key in business.get("amenities", [])]
        amenity_score = len(matched) / len(amenities) if amenities else 0.5
        campaigns = campaigns_by_business.get(business["id"], [])
        rating = (business["rating"] or 3.5) / 5
        score = 0.4 * proximity + 0.3 * amenity_score + campaign_weight * (1 if campaigns else 0) + 0.1 * rating
        ranked.append({
            "business": business,
            "distanceKm": round(km, 2),
            "matchedAmenities": matched,
            "campaigns": campaigns,
            "score": round(score, 4),
        })
    ranked.sort(key=lambda item: (-item["score"], item["distanceKm"], item["business"]["id"]))
    return ranked


def format_distance(km):
    return f"{int(round(km * 1000, -1))} m" if km < 1 else f"{km:.1f} km".replace(".", ",")


def rule_reason(candidate):
    parts = []
    if candidate["matchedAmenities"]:
        parts.append(", ".join(catalog.AMENITIES[key] for key in candidate["matchedAmenities"]).lower() + " var")
    if candidate["campaigns"]:
        campaign = candidate["campaigns"][0]
        discount = campaign.get("discountText")
        parts.append(f"aktif kampanya ({discount})" if discount else "aktif kampanyası var")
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
- Her öneri için 1-2 cümlelik, somut bir Türkçe gerekçe yaz: varsa kampanyayı ve isteğe uyan fiziki şartları an; kart üstünde zaten gösterilen mesafe ve puan sayılarını tekrarlama.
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

    def choose(self, message, candidates, location_known):
        if not self.enabled:
            return None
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
                    "distanceKm": c["distanceKm"],
                    "amenities": [catalog.AMENITIES[key] for key in c["business"].get("amenities", []) if key in catalog.AMENITIES],
                    "istekleUyanOzellikler": [catalog.AMENITIES[key] for key in c["matchedAmenities"]],
                    "aktifKampanyalar": [
                        {"baslik": k["title"], "aciklama": k["description"], "indirim": k["discountText"], "bitis": k["endsOn"]}
                        for k in c["campaigns"]
                    ],
                }
                for c in candidates
            ],
        }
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
                system=SYSTEM_PROMPT,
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


def recommend(message, latitude=None, longitude=None, claude=None):
    category = detect_category(message, catalog.CATEGORIES)
    amenities = detect_amenities(message)
    campaign_bias = wants_campaign(message)
    location_known = latitude is not None and longitude is not None
    origin = (latitude, longitude) if location_known else ANKARA_CENTER

    businesses = catalog.all_businesses()
    if category:
        businesses = [b for b in businesses if b["categoryId"] == category["id"]]
    campaigns_by_business = {}
    for campaign in catalog.active_campaigns():
        campaigns_by_business.setdefault(campaign["businessId"], []).append(campaign)

    candidates = rank(businesses, campaigns_by_business, origin, amenities, campaign_bias)[:MAX_CANDIDATES]
    by_id = {c["business"]["id"]: c for c in candidates}

    chosen, intro, source = [], None, "rules"
    ai_result = claude.choose(message, candidates, location_known) if (claude and candidates) else None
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
                "matchedAmenities": [catalog.AMENITIES[key] for key in by_id[business["id"]]["matchedAmenities"]],
            }
            for business, reason in chosen
        ],
    }
