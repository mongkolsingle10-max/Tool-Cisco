"""OpenAI API provider (Chat Completions with Vision & JSON mode)."""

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


class OpenAIProvider(AIProvider):
    provider_id = "openai"
    display_name = "OpenAI API"
    is_cloud = True
    supports_vision = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or "https://api.openai.com/v1").rstrip("/")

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
            raise AIProviderError("OpenAI API key is not configured.")

        user_content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
        for img in (image_paths or [])[:6]:
            if Path(img).exists():
                mime, b64 = encode_image_base64(img)
                user_content.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    }
                )

        payload = {
            "model": self.config.model or "gpt-4o",
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise AIProviderError(f"OpenAI request failed: {exc}") from exc

        text = data["choices"][0]["message"]["content"]
        return extract_json_object(text)

    def test_connection(self) -> tuple[bool, str]:
        if not self.config.api_key:
            return False, "OpenAI API key missing."
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.config.api_key}"},
                )
                if resp.status_code == 200:
                    return True, "Connected to OpenAI API successfully."
                return False, f"OpenAI HTTP {resp.status_code}: {resp.text[:160]}"
        except Exception as exc:
            return False, f"OpenAI connection failed: {exc}"
