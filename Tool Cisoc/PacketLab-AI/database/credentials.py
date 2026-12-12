"""Secure API key storage backed by Windows Credential Manager (keyring) with optional env fallback."""

from __future__ import annotations

import logging
import os
from typing import Final

logger = logging.getLogger(__name__)

SERVICE_NAME: Final[str] = "PacketLabAI"

PROVIDER_ENV_VARS: Final[dict[str, tuple[str, ...]]] = {
    "openai": ("OPENAI_API_KEY",),
    "claude": ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY"),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "openrouter": ("OPENROUTER_API_KEY",),
}


class CredentialStore:
    """Stores AI provider API keys securely in the OS credential vault."""

    def __init__(
        self,
        service_name: str = SERVICE_NAME,
        *,
        allow_env_fallback: bool = True,
    ) -> None:
        self.service_name = service_name
        self.allow_env_fallback = allow_env_fallback
        self._memory_fallback: dict[str, str] = {}

    def _keyring(self):
        try:
            import keyring

            return keyring
        except Exception as exc:
            logger.warning("keyring unavailable, using session-only memory store: %s", exc)
            return None

    def _env_key(self, provider: str) -> str | None:
        if not self.allow_env_fallback:
            return None
        for env_name in PROVIDER_ENV_VARS.get(provider.lower().strip(), ()):
            val = (os.environ.get(env_name) or "").strip()
            if val:
                return val
        return None

    def set_api_key(self, provider: str, api_key: str) -> bool:
        key_name = f"api_key_{provider.lower().strip()}"
        cleaned = api_key.strip()
        if not cleaned:
            return self.delete_api_key(provider)
        kr = self._keyring()
        if kr is not None:
            try:
                kr.set_password(self.service_name, key_name, cleaned)
                self._memory_fallback.pop(key_name, None)
                return True
            except Exception as exc:
                logger.warning("OS credential store write failed (%s); falling back to session memory.", exc)
        self._memory_fallback[key_name] = cleaned
        return True

    def get_api_key(self, provider: str) -> str | None:
        pid = provider.lower().strip()
        key_name = f"api_key_{pid}"
        if key_name in self._memory_fallback:
            return self._memory_fallback[key_name]
        kr = self._keyring()
        if kr is not None:
            try:
                val = kr.get_password(self.service_name, key_name)
                if val:
                    return val
            except Exception as exc:
                logger.warning("OS credential store read failed: %s", exc)
        return self._env_key(pid)

    def key_source(self, provider: str) -> str:
        """Return where the active API key comes from: 'memory', 'keyring', 'env', or 'none'."""
        pid = provider.lower().strip()
        key_name = f"api_key_{pid}"
        if key_name in self._memory_fallback:
            return "memory"
        kr = self._keyring()
        if kr is not None:
            try:
                if kr.get_password(self.service_name, key_name):
                    return "keyring"
            except Exception:
                pass
        if self._env_key(pid):
            return "env"
        return "none"

    def delete_api_key(self, provider: str) -> bool:
        key_name = f"api_key_{provider.lower().strip()}"
        self._memory_fallback.pop(key_name, None)
        kr = self._keyring()
        if kr is not None:
            try:
                kr.delete_password(self.service_name, key_name)
            except Exception:
                pass
        return True

    def has_api_key(self, provider: str) -> bool:
        return bool(self.get_api_key(provider))

    def masked_key(self, provider: str) -> str:
        val = self.get_api_key(provider)
        if not val:
            return ""
        if len(val) <= 8:
            return "*" * len(val)
        return f"{val[:4]}...{val[-4:]}"
