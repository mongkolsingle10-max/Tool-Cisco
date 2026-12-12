"""Google Gemini API provider (GenerateContent with Vision & JSON output)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from integrations.ai_providers.base import (
    AIProvider,
    AIProviderError,
    ProviderConfig,
    encode_image_base64,
    extract_json_object,
)


class GeminiProvider(AIProvider):
    provider_id = "gemini"
    display_name = "Google Gemini API"
    is_cloud = True
    supports_vision = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (
            config.base_url or "https://generativelanguage.googleapis.com/v1beta"
        ).rstrip("/")

    def analyze_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[str] | None = None,
        *,
        consent_granted: bool = False,
    ) -> dict[str, Any]:
        self.ensure_consent(consent_granted)
        if not self.config.api_key:
            raise AIProviderError("Google Gemini API key is not configured.")

        parts: list[dict[str, Any]] = [{"text": user_prompt}]
        for img in (image_paths or [])[:6]:
            if Path(img).exists():
                mime, b64 = encode_image_base64(img)
                parts.append({"inline_data": {"mime_type": mime, "data": b64}})

        model = self.config.model or "gemini-2.5-flash"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        url = f"{self.base_url}/models/{model}:generateContent"
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.post(url, params={"key": self.config.api_key}, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Gemini request failed: {exc}") from exc

        candidates = data.get("candidates", [])
        if not candidates:
            raise AIProviderError("Gemini returned no candidates.")
        out_parts = candidates[0].get("content", {}).get("parts", [])
        text = "\n".join(p.get("text", "") for p in out_parts if "text" in p)
        return extract_json_object(text)

    def test_connection(self) -> tuple[bool, str]:
        if not self.config.api_key:
            return False, "Gemini API key missing."
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    params={"key": self.config.api_key},
                )
                if resp.status_code == 200:
                    return True, "Connected to Google Gemini API successfully."
                return False, f"Gemini HTTP {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            return False, f"Gemini connection failed: {exc}"
