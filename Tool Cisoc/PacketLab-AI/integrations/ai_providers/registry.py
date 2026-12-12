"""Factory & registry for pluggable AI providers."""

from __future__ import annotations

from database.credentials import CredentialStore
from integrations.ai_providers.base import AIProvider, ProviderConfig
from integrations.ai_providers.claude_provider import ClaudeProvider
from integrations.ai_providers.gemini_provider import GeminiProvider
from integrations.ai_providers.ollama_provider import OllamaProvider
from integrations.ai_providers.openai_provider import OpenAIProvider


PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    "gemini": GeminiProvider,
    "openai": OpenAIProvider,
    "claude": ClaudeProvider,
    "openrouter": OpenAIProvider,
    "ollama": OllamaProvider,
}

DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-4-neon",
    "openai": "gpt-4o",
    "claude": "claude-sonnet-4-20250514",
    "openrouter": "google/gemini-4-neon",
    "ollama": "llama3.1",
}

DEFAULT_BASE_URLS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://127.0.0.1:11434",
}

MODEL_PRESETS: dict[str, list[str]] = {
    "gemini": [
        "gemini-4-neon",
        "gemini-4-carbon",
        "gemini-4-hydrogen",
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash",
        "gemini-2.5-pro",
    ],
    "openai": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini"],
    "claude": ["claude-sonnet-4-20250514", "claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"],
    "openrouter": [
        "google/gemini-4-neon",
        "google/gemini-4-carbon",
        "google/gemini-4-hydrogen",
        "openai/gpt-4o-mini",
        "anthropic/claude-sonnet-4",
        "deepseek/deepseek-chat-v3-0324",
    ],
    "ollama": ["llama3.1", "qwen2.5:14b", "mistral", "llava"],
}

GEMINI_THINKING_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh")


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
                "requires_key": False,
                "default_model": "builtin-ccnp-parser-v1",
            },
            {
                "id": "gemini",
                "name": "Google Gemini API",
                "is_cloud": True,
                "requires_key": True,
                "default_model": DEFAULT_MODELS["gemini"],
            },
            {
                "id": "openai",
                "name": "OpenAI API",
                "is_cloud": True,
                "requires_key": True,
                "default_model": DEFAULT_MODELS["openai"],
            },
            {
                "id": "claude",
                "name": "Anthropic Claude API",
                "is_cloud": True,
                "requires_key": True,
                "default_model": DEFAULT_MODELS["claude"],
            },
            {
                "id": "openrouter",
                "name": "OpenRouter / Custom OpenAI-Compatible API",
                "is_cloud": True,
                "requires_key": True,
                "default_model": DEFAULT_MODELS["openrouter"],
            },
            {
                "id": "ollama",
                "name": "Local Ollama (Private)",
                "is_cloud": False,
                "requires_key": False,
                "default_model": DEFAULT_MODELS["ollama"],
            },
        ]

    @staticmethod
    def requires_api_key(provider_id: str) -> bool:
        pid = provider_id.lower().strip()
        return pid in ("gemini", "openai", "claude", "openrouter")

    @staticmethod
    def model_presets(provider_id: str) -> list[str]:
        return list(MODEL_PRESETS.get(provider_id.lower().strip(), []))

    def create(
        self,
        provider_id: str,
        model: str | None = None,
        base_url: str | None = None,
        api_key_override: str | None = None,
        thinking_level: str | None = None,
    ) -> AIProvider | None:
        pid = provider_id.lower().strip()
        if pid in ("offline", "offline_deterministic", "none", ""):
            return None
        cls = PROVIDER_CLASSES.get(pid)
        if cls is None:
            raise ValueError(f"Unsupported AI provider: {provider_id}")
        api_key = (
            api_key_override.strip()
            if api_key_override and api_key_override.strip()
            else (self.credentials.get_api_key(pid) if cls.is_cloud else None)
        )
        resolved_base = (base_url or "").strip() or DEFAULT_BASE_URLS.get(pid)
        extra: dict[str, object] = {}
        if thinking_level and thinking_level.lower().strip() in GEMINI_THINKING_LEVELS:
            extra["thinking_level"] = thinking_level.lower().strip()
        cfg = ProviderConfig(
            provider_id=pid,
            model=(model or "").strip() or DEFAULT_MODELS.get(pid, ""),
            api_key=api_key,
            base_url=resolved_base,
            extra=extra,
        )
        return cls(cfg)
