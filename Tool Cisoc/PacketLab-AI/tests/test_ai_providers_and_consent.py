"""Tests for AI provider consent enforcement, credential store, and database persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.document_parser import DocumentParser
from core.exercise_analyzer import ExerciseAnalyzer
from core.pipeline import PacketLabPipeline
from database import CredentialStore, ProjectDatabase
from integrations.ai_providers import AIProvider, AIProviderRegistry, ConsentRequiredError
from integrations.ai_providers.base import ProviderConfig, format_http_error
from models.exercise import ExerciseDocument, ExerciseProject


def test_cloud_ai_blocks_without_explicit_consent() -> None:
    reg = AIProviderRegistry()
    analyzer = ExerciseAnalyzer()
    doc = ExerciseDocument(raw_text="Devices: R1 (2911), PC1 192.168.1.10/24")

    for cloud_id in ("openai", "claude", "gemini", "openrouter"):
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


def test_credential_store_and_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    store = CredentialStore(service_name="PacketLabAI_UnitTest")
    store.set_api_key("openai", "sk-test-1234567890abcd")
    assert store.has_api_key("openai")
    assert store.get_api_key("openai") == "sk-test-1234567890abcd"
    assert store.masked_key("openai") == "sk-t...abcd"
    assert store.key_source("openai") in ("keyring", "memory")
    store.delete_api_key("openai")
    assert not store.has_api_key("openai")
    assert store.key_source("openai") == "none"

    # Environment variable fallback works cleanly when vault has no key
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestEnvKey98765")
    assert store.has_api_key("gemini")
    assert store.key_source("gemini") == "env"
    assert store.masked_key("gemini") == "AIza...8765"

    db = ProjectDatabase(tmp_path / "test.db")
    proj = ExerciseProject(name="SQLite Roundtrip Lab")
    db.save_project(proj)
    loaded = db.load_project(proj.id)
    assert loaded is not None
    assert loaded.name == "SQLite Roundtrip Lab"
    assert db.stats()["total_projects"] == 1
    db.set_setting("theme", "dark")
    assert db.get_setting("theme") == "dark"


def test_pdf_to_mocked_ai_answer_and_native_pkt(tmp_path: Path) -> None:
    class _MockGeminiProvider(AIProvider):
        provider_id = "gemini"
        display_name = "Mock Gemini"
        is_cloud = True

        def analyze_json(
            self,
            system_prompt: str,
            user_prompt: str,
            image_paths: list[str] | None = None,
            *,
            pdf_paths: list[str] | None = None,
            consent_granted: bool = False,
        ) -> dict:
            self.ensure_consent(consent_granted)
            assert pdf_paths and len(pdf_paths) == 1
            return {
                "name": "PDF OSPF AI Lab",
                "objectives": ["Configure OSPF area 0 across R1 and R2"],
                "devices": [
                    {
                        "hostname": "R1",
                        "device_type": "router",
                        "model": "2911",
                        "interfaces": [
                            {"name": "GigabitEthernet0/0", "ip_address": "10.1.1.1", "subnet_mask": "255.255.255.252"}
                        ],
                    },
                    {
                        "hostname": "PC1",
                        "device_type": "pc",
                        "model": "PC-PT",
                        "default_gateway": "10.1.1.1",
                        "interfaces": [
                            {"name": "FastEthernet0", "ip_address": "10.1.1.2", "subnet_mask": "255.255.255.252"}
                        ],
                    },
                ],
                "links": [
                    {
                        "source_device": "R1",
                        "source_port": "GigabitEthernet0/0",
                        "target_device": "PC1",
                        "target_port": "FastEthernet0",
                        "cable_type": "crossover",
                    }
                ],
                "solution_answer": {
                    "summary_en": "Configured point-to-point OSPF lab from PDF.",
                    "summary_km": "បានកំណត់រចនាសម្ព័ន្ធ OSPF ពីឯកសារ PDF រួចរាល់។",
                    "explanation_markdown_en": "## OSPF Answer\nConfigured **R1** and **PC1**.",
                    "explanation_markdown_km": "## ចម្លើយ OSPF\nកំណត់ **R1** និង **PC1**។",
                    "qa_answers": [
                        {
                            "question": "What is the wildcard mask for /30?",
                            "answer_en": "0.0.0.3",
                            "answer_km": "0.0.0.3 (សម្រាប់ /30)",
                        }
                    ],
                    "verification_commands": ["R1: show ip ospf neighbor", "PC1: ping 10.1.1.1"],
                },
            }

        def test_connection(self) -> tuple[bool, str]:
            return True, "OK"

    sample_pdf = Path(__file__).resolve().parents[1] / "templates" / "samples" / "sample_ospf_lab.pdf"
    doc = DocumentParser(scratch_dir=tmp_path / "scratch").parse_inputs([sample_pdf])
    mock_ai = _MockGeminiProvider(ProviderConfig(provider_id="gemini", model="gemini-2.5-flash", api_key="test"))
    proj = ExerciseAnalyzer().analyze(doc, provider=mock_ai, consent_granted=True)

    assert proj.ai_provider_used == "gemini:gemini-2.5-flash"
    assert "point-to-point OSPF" in proj.ai_answer_summary_en
    assert "PDF" in proj.ai_answer_summary_km
    assert len(proj.qa_answers) == 1
    assert proj.qa_answers[0].answer_en == "0.0.0.3"
    assert "R1: show ip ospf neighbor" in proj.verification_commands

    pipeline = PacketLabPipeline(db_path=tmp_path / "ai_pdf.sqlite")
    pipeline.build_topology(proj)
    pipeline.generate_configurations(proj)
    exp = pipeline.export_project(proj, tmp_path / "exports", selected={"pkt"})
    assert exp.pkt_success is True
    assert Path(exp.files["pkt"]).exists()


def test_format_http_error_extracts_api_message() -> None:
    class _FakeResp:
        status_code = 401
        text = '{"error": {"message": "API key not valid"}}'

        def json(self):
            return {"error": {"message": "API key not valid"}}

    msg = format_http_error(_FakeResp(), "Google Gemini API")
    assert "HTTP 401" in msg
    assert "API key not valid" in msg


def test_gemini4_neon_defaults_and_presets() -> None:
    from integrations.ai_providers.registry import DEFAULT_MODELS, MODEL_PRESETS

    assert DEFAULT_MODELS["gemini"] == "gemini-4-neon"
    assert DEFAULT_MODELS["openrouter"] == "google/gemini-4-neon"
    assert MODEL_PRESETS["gemini"][:3] == [
        "gemini-4-neon",
        "gemini-4-carbon",
        "gemini-4-hydrogen",
    ]

    reg = AIProviderRegistry()
    provider = reg.create("gemini", thinking_level="xhigh")
    assert provider is not None
    assert provider.config.model == "gemini-4-neon"
    assert provider.config.extra.get("thinking_level") == "xhigh"


def test_gemini4_neon_payload_thinking_and_thought_filter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from integrations.ai_providers.gemini_provider import GeminiProvider

    captured: dict = {}

    class _FakePostResp:
        status_code = 200
        text = "{}"

        def json(self) -> dict:
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": "Thinking about subnetting... {invalid_json", "thought": True},
                                {"text": '{"name": "Gemini 4 Neon Lab", "devices": []}'},
                            ]
                        }
                    }
                ]
            }

    class _FakeGetResp:
        status_code = 200
        text = "{}"

        def json(self) -> dict:
            return {
                "models": [
                    {"name": "models/gemini-2.5-flash", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-4-hydrogen", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/gemini-4-neon", "supportedGenerationMethods": ["generateContent"]},
                    {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
                ]
            }

    class _FakeClient:
        def __init__(self, timeout: float = 90.0) -> None:
            captured["timeout"] = timeout

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url: str, *, params: dict, json: dict) -> _FakePostResp:
            captured["url"] = url
            captured["params"] = params
            captured["json"] = json
            return _FakePostResp()

        def get(self, url: str, *, params: dict) -> _FakeGetResp:
            return _FakeGetResp()

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    provider = GeminiProvider(
        ProviderConfig(
            provider_id="gemini",
            model="gemini-4-neon",
            api_key="AIzaTestKey123",
            extra={"thinking_level": "xhigh"},
        )
    )
    out = provider.analyze_json("system", "user prompt", consent_granted=True)

    assert out == {"name": "Gemini 4 Neon Lab", "devices": []}
    assert captured["url"].endswith("/models/gemini-4-neon:generateContent")
    assert captured["timeout"] >= 150.0
    gen_cfg = captured["json"]["generationConfig"]
    assert gen_cfg["thinkingConfig"] == {"thinkingLevel": "xhigh"}
    assert gen_cfg["maxOutputTokens"] == 16384
    assert "temperature" not in gen_cfg

    models = provider.list_models()
    assert models == ["gemini-4-neon", "gemini-4-hydrogen", "gemini-2.5-flash"]
