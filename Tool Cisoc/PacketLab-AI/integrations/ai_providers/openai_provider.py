"""OpenAI & OpenAI-Compatible (OpenRouter, etc.) API provider with Vision & JSON mode."""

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


class OpenAIProvider(AIProvider):
    provider_id = "openai"
    display_name = "OpenAI API"
    is_cloud = True
    supports_vision = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or "https://api.openai.com/v1").rstrip("/")
        if config.provider_id == "openrouter" or "openrouter.ai" in self.base_url:
            self.provider_id = "openrouter"
            self.display_name = "OpenRouter / Custom API"

    def _headers(self) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        if "openrouter.ai" in self.base_url:
            headers["HTTP-Referer"] = "https://github.com/mongkolsingle10-max/Tool-Cisco"
            headers["X-Title"] = "PacketLab AI"
        return headers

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
            raise AIProviderError(f"{self.display_name} key is not configured.")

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

        payload: dict[str, Any] = {
            "model": self.config.model or "gpt-4o",
            "temperature": 0.1,
            "max_tokens": 8192,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if "openrouter.ai" not in self.base_url:
            payload["response_format"] = {"type": "json_object"}

        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
                if resp.status_code >= 400:
                    raise AIProviderError(format_http_error(resp, self.display_name))
                data = resp.json()
        except AIProviderError:
            raise
        except httpx.HTTPError as exc:
            raise AIProviderError(f"{self.display_name} request failed: {exc}") from exc

        choices = data.get("choices") or []
        if not choices:
            raise AIProviderError(f"{self.display_name} returned no choices.")
        text = choices[0].get("message", {}).get("content", "")
        return extract_json_object(text)

    def test_connection(self) -> tuple[bool, str]:
        if not self.config.api_key:
            return False, f"{self.display_name} key missing."
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    headers=self._headers(),
                )
                if resp.status_code == 200:
                    return True, f"Connected to {self.display_name} successfully."
                return False, format_http_error(resp, self.display_name)
        except Exception as exc:
            return False, f"{self.display_name} connection failed: {exc}"
