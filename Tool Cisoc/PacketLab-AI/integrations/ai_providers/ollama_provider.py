"""Local Ollama AI provider (100% private on-device LLM inference)."""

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


class OllamaProvider(AIProvider):
    provider_id = "ollama"
    display_name = "Local Ollama"
    is_cloud = False
    supports_vision = True

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(config)
        self.base_url = (config.base_url or "http://127.0.0.1:11434").rstrip("/")

    def analyze_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[str] | None = None,
        *,
        pdf_paths: list[str] | None = None,
        consent_granted: bool = False,
    ) -> dict[str, Any]:
        # Local model: no cloud consent required
        user_msg: dict[str, Any] = {"role": "user", "content": user_prompt}
        images_b64: list[str] = []
        for img in (image_paths or [])[:4]:
            if Path(img).exists():
                _, b64 = encode_image_base64(img)
                images_b64.append(b64)
        if images_b64 and any(v in (self.config.model or "").lower() for v in ("llava", "vision", "minicpm", "gemma3", "qwen2.5vl")):
            user_msg["images"] = images_b64

        payload = {
            "model": self.config.model or "llama3.1",
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1},
            "messages": [
                {"role": "system", "content": system_prompt},
                user_msg,
            ],
        }
        try:
            with httpx.Client(timeout=max(self.config.timeout_seconds, 120.0)) as client:
                resp = client.post(f"{self.base_url}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Ollama request failed ({self.base_url}): {exc}") from exc

        text = data.get("message", {}).get("content", "")
        return extract_json_object(text)

    def list_local_models(self) -> list[str]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                models = resp.json().get("models", [])
                return [m.get("name", "") for m in models if m.get("name")]
        except Exception:
            return []

    def test_connection(self) -> tuple[bool, str]:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                if resp.status_code == 200:
                    models = [m.get("name") for m in resp.json().get("models", [])]
                    return True, f"Ollama running ({len(models)} local model(s): {', '.join(models[:5])})."
                return False, f"Ollama HTTP {resp.status_code}"
        except Exception as exc:
            return False, f"Ollama not reachable at {self.base_url}: {exc}"
