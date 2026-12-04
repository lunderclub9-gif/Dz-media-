from __future__ import annotations

import json
import re
from typing import Any, Callable

import httpx


class AIProviderError(Exception):
    def __init__(self, http_status: int, code: str):
        super().__init__(code)
        self.http_status = http_status
        self.code = code


MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._-]{2,100}$")


def generate_json(prompt: str, settings: Any, *, client_factory: Callable[..., Any] | None = None) -> dict[str, Any]:
    if not settings.ai_enabled:
        raise AIProviderError(503, "ai_disabled")
    if not settings.gemini_api_key:
        raise AIProviderError(503, "gemini_api_key_missing")
    if not settings.ai_free_tier_data_consent:
        raise AIProviderError(403, "free_tier_data_consent_required")
    if not MODEL_PATTERN.fullmatch(settings.gemini_model):
        raise AIProviderError(503, "invalid_gemini_model_setting")

    factory = client_factory or httpx.Client
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + settings.gemini_model
        + ":generateContent"
    )
    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "You are a careful editorial assistant for an Algerian news desk. "
                    "Use only the supplied public article metadata and excerpts. Never invent facts, "
                    "quotes, dates, names, or context. Clearly mark uncertainty. Every factual point "
                    "must cite one or more supplied integer source_ids. Do not copy long passages. "
                    "Do not claim a source confirms anything beyond its supplied title and summary. "
                    "Return valid JSON only."
                )
            }]
        },
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
            "maxOutputTokens": 2200,
        },
    }

    try:
        with factory(
            timeout=settings.ai_timeout,
            follow_redirects=False,
            headers={
                "x-goog-api-key": settings.gemini_api_key,
                "Content-Type": "application/json",
                "User-Agent": "DZ-MEDIA-Editorial-Assistant/0.1",
            },
        ) as client:
            response = client.post(url, json=payload)
        if response.status_code != 200:
            if response.status_code in {429, 503}:
                mapped = response.status_code
            else:
                mapped = 502
            raise AIProviderError(mapped, "gemini_http_" + str(response.status_code))
        data = response.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        if not isinstance(text, str) or len(text) > 20000:
            raise AIProviderError(502, "invalid_model_output_size")
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise AIProviderError(502, "invalid_model_json_shape")
        return parsed
    except AIProviderError:
        raise
    except httpx.TimeoutException as exc:
        raise AIProviderError(504, "gemini_timeout") from exc
    except httpx.HTTPError as exc:
        raise AIProviderError(502, "gemini_network_error") from exc
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise AIProviderError(502, "invalid_model_response") from exc
    except Exception as exc:
        raise AIProviderError(502, "unexpected_ai_error") from exc
