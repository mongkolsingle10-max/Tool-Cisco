"""End-to-end PacketLab AI orchestration pipeline.

Upload Exercise -> Analyze -> Build Network -> Configure -> Validate -> Export Real .pkt File.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Sequence

from core.config_engine import CiscoConfigEngine
from core.document_parser import DocumentParser
from core.exercise_analyzer import ExerciseAnalyzer
from core.exercise_analyzer.analyzer import synthesize_project_answer
from core.export_engine import ExportBundleResult, ProjectExporter
from core.topology_engine import TopologyEngine
from core.validation_engine import NetworkValidator
from database import CredentialStore, ProjectDatabase
from integrations.ai_providers import AIProviderRegistry
from integrations.packet_tracer import PacketTracerManager
from models.exercise import ExerciseProject, GenerationMode
from models.validation import ValidationReport


ProgressCallback = Callable[[int, str], None]


class PacketLabPipeline:
    """Facade coordinating all PacketLab AI engines without UI dependencies."""

    def __init__(
        self,
        db_path: str | Path | None = None,
        custom_pt_dir: str | None = None,
    ) -> None:
        self.db = ProjectDatabase(db_path)
        self.credentials = CredentialStore()
        self.ai_registry = AIProviderRegistry(self.credentials)
        self.pt_manager = PacketTracerManager(custom_pt_dir or self.db.get_setting("pt_install_dir"))
        self.parser = DocumentParser()
        self.analyzer = ExerciseAnalyzer()
        self.topology_engine = TopologyEngine()
        self.config_engine = CiscoConfigEngine()
        self.validator = NetworkValidator()
        self.exporter = ProjectExporter(self.pt_manager)

    def analyze_exercise(
        self,
        file_paths: Sequence[str | Path] | None = None,
        prompt_text: str = "",
        *,
        mode: GenerationMode = GenerationMode.AUTO_SOLVE,
        language: str = "en",
        provider_id: str = "offline",
        ai_model: str | None = None,
        ollama_url: str | None = None,
        custom_base_url: str | None = None,
        thinking_level: str | None = None,
        consent_granted: bool = False,
        project_name: str = "",
        progress: ProgressCallback | None = None,
    ) -> ExerciseProject:
        if progress:
            progress(10, "Parsing uploaded documents, tables, OCR images, and PKT topologies...")
        doc = self.parser.parse_inputs(file_paths=file_paths, prompt_text=prompt_text)

        if progress:
            progress(35, f"Analyzing exercise requirements via '{provider_id}'...")
        resolved_url = ollama_url if provider_id == "ollama" else (custom_base_url if provider_id == "openrouter" else None)
        provider = self.ai_registry.create(
            provider_id=provider_id,
            model=ai_model,
            base_url=resolved_url,
            thinking_level=thinking_level if provider_id == "gemini" else None,
        )
        project = self.analyzer.analyze(
            doc,
            provider=provider,
            consent_granted=consent_granted,
            project_name=project_name,
            language=language,
        )
        project.mode = mode
        project.language = language
        project.detected_pt_version = self.pt_manager.pt_info.version or "offline"
        self.db.save_project(project)
        self.db.add_log(
            f"Analyzed exercise '{project.name}': {len(project.devices)} device(s), {len(project.links)} link(s).",
            project_id=project.id,
        )
        if progress:
            progress(100, "Exercise analysis complete.")
        return project

    def build_topology(
        self,
        project: ExerciseProject,
        *,
        preserve_positions: bool = False,
        progress: ProgressCallback | None = None,
    ) -> ExerciseProject:
        if progress:
            progress(30, "Building conflict-free topology, allocating ports, and placing devices...")
        self.topology_engine.build(project, preserve_existing_positions=preserve_positions)
        self.db.save_project(project)
        self.db.add_log(
            f"Built topology: {len(project.devices)} devices, {len(project.links)} links.",
            project_id=project.id,
        )
        if progress:
            progress(100, "Topology built.")
        return project

    def generate_configurations(
        self,
        project: ExerciseProject,
        *,
        progress: ProgressCallback | None = None,
    ) -> ExerciseProject:
        if progress:
            progress(40, f"Generating device-specific Cisco IOS configurations ({project.mode.value})...")
        self.config_engine.generate_all(project)
        synthesize_project_answer(project)
        self.db.save_project(project)
        self.db.add_log(
            f"Generated configurations for {len(project.device_configs)} devices ({project.mode.value}).",
            project_id=project.id,
        )
        if progress:
            progress(100, "Device configurations generated.")
        return project

    def validate_network(
        self,
        project: ExerciseProject,
        *,
        auto_fix: bool = True,
        pkt_path: str | Path | None = None,
        try_live_ipc: bool = True,
        progress: ProgressCallback | None = None,
    ) -> ValidationReport:
        if progress:
            progress(30, "Running static validation, auto-correction, and interface/command audits...")
        sim_adapter = self.pt_manager.ipc_adapter if try_live_ipc else None
        report = self.validator.validate(
            project,
            auto_fix=auto_fix,
            pkt_path=pkt_path,
            simulator_adapter=sim_adapter,
        )
        self.db.save_project(project)
        self.db.add_log(report.summary_en, level="INFO" if report.static_passed else "WARNING", project_id=project.id)
        if progress:
            progress(100, report.summary_en)
        return report

    def export_project(
        self,
        project: ExerciseProject,
        output_dir: str | Path,
        *,
        selected: set[str] | None = None,
        progress: ProgressCallback | None = None,
    ) -> ExportBundleResult:
        if progress:
            progress(20, "Compiling native Cisco Packet Tracer (.pkt) binary and deliverables...")
        res = self.exporter.export_all(project, output_dir, selected=selected)
        if res.pkt_success and "pkt" in res.files:
            if progress:
                progress(80, "Running cryptographic PKT container audit...")
            self.validator.validate(
                project,
                auto_fix=False,
                pkt_path=res.files["pkt"],
                simulator_adapter=None,
            )
            # Re-export validation report PDF so it includes the PKT audit pass!
            if "validation_pdf" in res.files:
                self.exporter.export_validation_pdf(project, res.files["validation_pdf"])
        self.db.save_project(project)
        self.db.add_log(
            f"Exported deliverables to {output_dir} (PKT={'OK' if res.pkt_success else 'FAILED'}).",
            level="INFO" if res.pkt_success else "ERROR",
            project_id=project.id,
        )
        if progress:
            progress(100, "Export finished.")
        return res
