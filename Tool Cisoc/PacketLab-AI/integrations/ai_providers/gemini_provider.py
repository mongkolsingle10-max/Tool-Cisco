"""Google Gemini API provider (Gemini 4 Neon/Carbon/Hydrogen + Vision, PDF & JSON output)."""

from __future__ import annotations

import base64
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

MAX_INLINE_PDF_BYTES = 10 * 1024 * 1024  # 10 MB inline limit
VALID_THINKING_LEVELS = ("low", "medium", "high", "xhigh")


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

    @staticmethod
    def _is_gemini4(model: str) -> bool:
        return model.lower().startswith("gemini-4")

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
            raise AIProviderError("Google Gemini API key is not configured.")

        parts: list[dict[str, Any]] = [{"text": user_prompt}]

        attached_pdf = False
        for pdf_fp in (pdf_paths or [])[:2]:
            p = Path(pdf_fp)
            if p.exists() and p.stat().st_size <= MAX_INLINE_PDF_BYTES:
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                parts.append({"inline_data": {"mime_type": "application/pdf", "data": b64}})
                attached_pdf = True

        # Attach images (diagrams/screenshots, or rendered PDF pages if PDF wasn't attached directly)
        max_imgs = 3 if attached_pdf else 6
        for img in (image_paths or [])[:max_imgs]:
            if Path(img).exists():
                mime, b64 = encode_image_base64(img)
                parts.append({"inline_data": {"mime_type": mime, "data": b64}})

        model = (self.config.model or "gemini-4-neon").strip()
        is_g4 = self._is_gemini4(model)
        gen_cfg: dict[str, Any] = {
            "maxOutputTokens": 16384 if is_g4 else 8192,
            "responseMimeType": "application/json",
        }
        if is_g4:
            level = str(self.config.extra.get("thinking_level") or "high").lower().strip()
            if level not in VALID_THINKING_LEVELS:
                level = "high"
            gen_cfg["thinkingConfig"] = {"thinkingLevel": level}
        else:
            gen_cfg["temperature"] = 0.1

        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": gen_cfg,
        }
        url = f"{self.base_url}/models/{model}:generateContent"
        timeout = max(self.config.timeout_seconds, 150.0) if is_g4 else self.config.timeout_seconds
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(url, params={"key": self.config.api_key}, json=payload)
                if resp.status_code >= 400:
                    raise AIProviderError(format_http_error(resp, self.display_name))
                data = resp.json()
        except AIProviderError:
            raise
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Gemini request failed: {exc}") from exc

        candidates = data.get("candidates", [])
        if not candidates:
            raise AIProviderError("Gemini returned no candidates.")
        out_parts = candidates[0].get("content", {}).get("parts", [])
        # Exclude internal Gemini 4 thought blocks so only the final JSON output is parsed
        text_parts = [p.get("text", "") for p in out_parts if "text" in p and not p.get("thought")]
        if not text_parts:
            text_parts = [p.get("text", "") for p in out_parts if "text" in p]
        return extract_json_object("\n".join(text_parts))

    def list_models(self) -> list[str]:
        """Fetch live generateContent-capable Gemini model IDs available on the active API key."""
        if not self.config.api_key:
            return []
        try:
            with httpx.Client(timeout=15.0) as client:
                resp = client.get(
                    f"{self.base_url}/models",
                    params={"key": self.config.api_key, "pageSize": 100},
                )
                if resp.status_code != 200:
                    return []
                items = resp.json().get("models", [])
        except Exception:
            return []

        found: list[str] = []
        for item in items:
            methods = item.get("supportedGenerationMethods") or []
            if methods and "generateContent" not in methods:
                continue
            raw_name = str(item.get("name") or "")
            mid = raw_name.removeprefix("models/").strip()
            if mid and "gemini" in mid.lower() and "embedding" not in mid.lower():
                found.append(mid)

        # Prioritize gemini-4-neon / gemini-4-* at the top
        def _sort_key(m: str) -> tuple[int, str]:
            low = m.lower()
            if low == "gemini-4-neon":
                return (0, low)
            if low.startswith("gemini-4"):
                return (1, low)
            if low.startswith("gemini-3"):
                return (2, low)
            if low.startswith("gemini-2.5"):
                return (3, low)
            return (4, low)

        return sorted(dict.fromkeys(found), key=_sort_key)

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
                    models = self.list_models()
                    if models:
                        return True, f"Connected to Google Gemini API ({len(models)} models; top: {', '.join(models[:3])})."
                    return True, "Connected to Google Gemini API successfully."
                return False, format_http_error(resp, self.display_name)
        except Exception as exc:
            return False, f"Gemini connection failed: {exc}"
