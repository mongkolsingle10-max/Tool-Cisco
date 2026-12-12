"""Factory & registry for pluggable AI providers."""

from __future__ import annotations

from database.credentials import CredentialStore
from integrations.ai_providers.base import AIProvider, ProviderConfig
from integrations.ai_providers.claude_provider import ClaudeProvider
from integrations.ai_providers.gemini_provider import GeminiProvider
from integrations.ai_providers.ollama_provider import OllamaProvider
from integrations.ai_providers.openai_provider import OpenAIProvider


PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    "openai": OpenAIProvider,
    "claude": ClaudeProvider,
    "gemini": GeminiProvider,
    "ollama": OllamaProvider,
}

DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o",
    "claude": "claude-3-5-sonnet-latest",
    "gemini": "gemini-2.5-flash",
    "ollama": "llama3.1",
}


class AIProviderRegistry:
    """Instantiates configured AI providers with keys pulled from Windows Credential Manager."""

    def __init__(self, credential_store: CredentialStore | None = None) -> None:
        self.credentials = credential_store or CredentialStore()

    @staticmethod
    def available_providers() -> list[dict[str, object]]:
        return [
            {
                "id": "offline",
                "name": "Offline Deterministic Cisco Analyzer (No API Key)",
                "is_cloud": False,
                "default_model": "builtin-ccnp-parser-v1",
            },
            {
                "id": "openai",
                "name": "OpenAI API",
                "is_cloud": True,
                "default_model": DEFAULT_MODELS["openai"],
            },
            {
                "id": "claude",
                "name": "Anthropic Claude API",
                "is_cloud": True,
                "default_model": DEFAULT_MODELS["claude"],
            },
            {
                "id": "gemini",
                "name": "Google Gemini API",
                "is_cloud": True,
                "default_model": DEFAULT_MODELS["gemini"],
            },
            {
                "id": "ollama",
                "name": "Local Ollama (Private)",
                "is_cloud": False,
                "default_model": DEFAULT_MODELS["ollama"],
            },
        ]

    def create(
        self,
        provider_id: str,
        model: str | None = None,
        base_url: str | None = None,
    ) -> AIProvider | None:
        pid = provider_id.lower().strip()
        if pid in ("offline", "offline_deterministic", "none", ""):
            return None
        cls = PROVIDER_CLASSES.get(pid)
        if cls is None:
            raise ValueError(f"Unsupported AI provider: {provider_id}")
        api_key = self.credentials.get_api_key(pid) if cls.is_cloud else None
        cfg = ProviderConfig(
            provider_id=pid,
            model=model or DEFAULT_MODELS.get(pid, ""),
            api_key=api_key,
            base_url=base_url,
        )
        return cls(cfg)
