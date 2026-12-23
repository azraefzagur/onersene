"""AI provider selection; EVREN uses its OpenAI-compatible JSON endpoint."""

import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from recommend import GeminiRecommender


class EvrenRecommender(GeminiRecommender):
    @property
    def enabled(self):
        return os.getenv("ONERSENE_AI", "").lower() != "off" and bool(
            os.getenv("EVREN_API_KEY", "").strip()
        )

    def _json(self, system, payload, schema):
        if not self.enabled:
            return None
        body = {
            "model": os.getenv("EVREN_MODEL", "deepseek-v4.1-flash"),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            "response_format": {"type": "json_schema", "json_schema": {
                "name": "onersene_response", "strict": True, "schema": schema,
            }},
            "thinking": False,
            "max_tokens": 2048,
        }
        request = Request(
            os.getenv("EVREN_BASE_URL", "https://evren-llmapi.ssyz.org.tr/v1").rstrip("/") + "/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": "Bearer " + os.environ["EVREN_API_KEY"].strip(),
                     "Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=45) as response:
                choice = json.load(response)["choices"][0]
            if choice.get("finish_reason") != "stop":
                raise ValueError("Incomplete response")
            result = json.loads(choice["message"]["content"])
            if not isinstance(result, dict):
                raise ValueError("Expected JSON object")
            return result
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as error:
            if getattr(self, "require_ai", False):
                from account_api import ApiError
                detail = {
                    401: "API anahtarı kabul edilmedi.",
                    403: "Modele erişim izni yok veya kullanım koşulları onayı gerekiyor.",
                    404: "Model bulunamadı. EVREN_MODEL ayarını kontrol et.",
                    429: "Kota veya hız sınırına ulaşıldı. Biraz sonra tekrar dene.",
                }.get(getattr(error, "code", None), "Yanıt alınamadı. Tekrar dene.")
                # Never expose upstream response bodies, headers or credentials.
                raise ApiError(502, "EVREN: " + detail) from None
            return None


def create_recommender():
    provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    if provider == "evren":
        return EvrenRecommender()
    if provider == "gemini":
        return GeminiRecommender()
    raise ValueError("AI_PROVIDER must be gemini or evren")


def provider_info():
    if os.getenv("AI_PROVIDER", "gemini").strip().lower() == "evren":
        return {"name": "EVREN", "recipient": "EVREN"}
    return {"name": "Gemini", "recipient": "Google"}
