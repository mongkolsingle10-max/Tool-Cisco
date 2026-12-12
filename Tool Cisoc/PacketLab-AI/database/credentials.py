"""Secure API key storage backed by the Windows Credential Manager (via keyring)."""

from __future__ import annotations

import logging
from typing import Final

logger = logging.getLogger(__name__)

SERVICE_NAME: Final[str] = "PacketLabAI"


class CredentialStore:
    """Stores AI provider API keys securely in the OS credential vault."""

    def __init__(self, service_name: str = SERVICE_NAME) -> None:
        self.service_name = service_name
        self._memory_fallback: dict[str, str] = {}

    def _keyring(self):
        try:
            import keyring

            return keyring
        except Exception as exc:
            logger.warning("keyring unavailable, using session-only memory store: %s", exc)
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
        key_name = f"api_key_{provider.lower().strip()}"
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
        return None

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
