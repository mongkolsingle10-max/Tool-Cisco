"""Tests for AI provider consent enforcement, credential store, and database persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.exercise_analyzer import ExerciseAnalyzer
from database import CredentialStore, ProjectDatabase
from integrations.ai_providers import AIProviderRegistry, ConsentRequiredError
from models.exercise import ExerciseDocument, ExerciseProject


def test_cloud_ai_blocks_without_explicit_consent() -> None:
    reg = AIProviderRegistry()
    analyzer = ExerciseAnalyzer()
    doc = ExerciseDocument(raw_text="Devices: R1 (2911), PC1 192.168.1.10/24")

    for cloud_id in ("openai", "claude", "gemini"):
        provider = reg.create(cloud_id)
        assert provider is not None
        assert provider.is_cloud is True
        with pytest.raises(ConsentRequiredError):
            analyzer.analyze(doc, provider=provider, consent_granted=False)


def test_ollama_is_local_no_cloud_consent_required() -> None:
    reg = AIProviderRegistry()
    ollama = reg.create("ollama")
    assert ollama is not None
    assert ollama.is_cloud is False
    # ensure_consent must NOT raise for local Ollama
    ollama.ensure_consent(consent_granted=False)


def test_credential_store_and_database(tmp_path: Path) -> None:
    store = CredentialStore(service_name="PacketLabAI_UnitTest")
    store.set_api_key("openai", "sk-test-1234567890abcd")
    assert store.has_api_key("openai")
    assert store.get_api_key("openai") == "sk-test-1234567890abcd"
    assert store.masked_key("openai") == "sk-t...abcd"
    store.delete_api_key("openai")
    assert not store.has_api_key("openai")

    db = ProjectDatabase(tmp_path / "test.db")
    proj = ExerciseProject(name="SQLite Roundtrip Lab")
    db.save_project(proj)
    loaded = db.load_project(proj.id)
    assert loaded is not None
    assert loaded.name == "SQLite Roundtrip Lab"
    assert db.stats()["total_projects"] == 1
    db.set_setting("theme", "dark")
    assert db.get_setting("theme") == "dark"
