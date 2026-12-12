"""Anthropic Claude API provider (Messages API with Vision)."""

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
    format_http_error,
)


class ClaudeProvider(AIProvider):
    provider_id = "claude"
    display_name = "Anthropic Claude API"
    is_cloud = True
    supports_vision = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or "https://api.anthropic.com/v1").rstrip("/")

    def analyze_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[str] | None = None,
        *,
        pdf_paths: list[str] | None = None,
        consent_granted: bool = False,
    ) -> dict[str, Any]:
        self.ensure_consent(consent_granted)
        if not self.config.api_key:
            raise AIProviderError("Anthropic Claude API key is not configured.")

        content: list[dict[str, Any]] = []
        for img in (image_paths or [])[:6]:
            if Path(img).exists():
                mime, b64 = encode_image_base64(img)
                if mime in ("image/jpeg", "image/png", "image/gif", "image/webp"):
                    content.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime,
                                "data": b64,
                            },
                        }
                    )
        content.append({"type": "text", "text": user_prompt})

        payload = {
            "model": self.config.model or "claude-sonnet-4-20250514",
            "max_tokens": 8192,
            "temperature": 0.1,
            "system": system_prompt,
            "messages": [{"role": "user", "content": content}],
        }
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.post(f"{self.base_url}/messages", headers=headers, json=payload)
                if resp.status_code >= 400:
                    raise AIProviderError(format_http_error(resp, self.display_name))
                data = resp.json()
        except AIProviderError:
            raise
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Claude request failed: {exc}") from exc

        blocks = data.get("content", [])
        text = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        return extract_json_object(text)

    def test_connection(self) -> tuple[bool, str]:
        if not self.config.api_key:
            return False, "Anthropic API key missing."
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    headers={
                        "x-api-key": self.config.api_key,
                        "anthropic-version": "2023-06-01",
                    },
                )
                if resp.status_code == 200:
                    return True, "Connected to Anthropic Claude API successfully."
                return False, format_http_error(resp, self.display_name)
        except Exception as exc:
            return False, f"Claude connection failed: {exc}"
