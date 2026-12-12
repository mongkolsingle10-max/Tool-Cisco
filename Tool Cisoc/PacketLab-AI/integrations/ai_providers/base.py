"""Base interface and strict consent enforcement for AI providers."""

from __future__ import annotations

import base64
import json
import mimetypes
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class AIProviderError(RuntimeError):
    """Raised when an AI provider call fails."""


class ConsentRequiredError(AIProviderError):
    """Raised when attempting to send exercise data to a cloud provider without user consent."""


@dataclass
class ProviderConfig:
    provider_id: str
    model: str
    api_key: str | None = None
    base_url: str | None = None
    timeout_seconds: float = 90.0
    extra: dict[str, Any] = field(default_factory=dict)


def encode_image_base64(path: str | Path) -> tuple[str, str]:
    p = Path(path)
    mime, _ = mimetypes.guess_type(str(p))
    if not mime:
        mime = "image/png"
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return mime, data


def format_http_error(resp: Any, provider_name: str) -> str:
    """Extract a concise, human-readable error message from an HTTP error response."""
    status = getattr(resp, "status_code", "?")
    detail = ""
    try:
        body = resp.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("status") or "")
            elif isinstance(err, str):
                detail = err
            elif body.get("message"):
                detail = str(body.get("message"))
    except Exception:
        pass
    if not detail:
        try:
            detail = (resp.text or "").strip()[:220]
        except Exception:
            detail = ""
    if status in (401, 403):
        hint = "Check that your API key is valid and active."
        return f"{provider_name} authentication failed (HTTP {status}): {detail or hint}"
    if status == 429:
        return f"{provider_name} rate limit or quota exceeded (HTTP 429): {detail}"
    return f"{provider_name} HTTP {status}: {detail or 'Request failed'}"


def extract_json_object(text: str) -> dict[str, Any]:
    """Robustly extract a JSON object from an LLM response (handles markdown code fences)."""
    raw = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.S)
    if fence:
        raw = fence.group(1).strip()
    else:
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            raw = raw[start : end + 1]
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError as exc:
        raise AIProviderError(f"AI returned invalid JSON: {exc}") from exc
    raise AIProviderError("AI response did not contain a JSON object.")


class AIProvider(ABC):
    """Abstract base class for replaceable AI backends."""

    provider_id: str = "base"
    display_name: str = "Base Provider"
    is_cloud: bool = True
    supports_vision: bool = True

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    def ensure_consent(self, consent_granted: bool) -> None:
        if self.is_cloud and not consent_granted:
            raise ConsentRequiredError(
                f"User consent is required before sending uploaded exercise data to cloud provider '{self.display_name}'."
            )

    @abstractmethod
    def analyze_json(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: list[str] | None = None,
        *,
        pdf_paths: list[str] | None = None,
        consent_granted: bool = False,
    ) -> dict[str, Any]:
        """Execute a structured JSON analysis request."""

    @abstractmethod
    def test_connection(self) -> tuple[bool, str]:
        """Verify credentials / endpoint reachability."""
