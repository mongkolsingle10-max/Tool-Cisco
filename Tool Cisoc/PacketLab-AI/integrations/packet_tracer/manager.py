"""Adapter-based Packet Tracer manager coordinating Native PKT, IPC, and Desktop UIA."""

from __future__ import annotations

from pathlib import Path

from adapters.desktop_adapter import DesktopAdapter, DesktopLaunchResult
from adapters.ipc_adapter import IpcAdapter
from adapters.native_pkt_adapter import NativePktAdapter, PktGenerationResult
from integrations.packet_tracer.detector import PacketTracerInfo, detect_packet_tracer
from models.exercise import ExerciseProject


class PacketTracerManager:
    """High-level coordinator selecting the best verified adapter for PKT generation & testing."""

    def __init__(self, custom_pt_dir: str | None = None) -> None:
        self.pt_info: PacketTracerInfo = detect_packet_tracer(custom_pt_dir)
        self.native_adapter = NativePktAdapter(target_pt_xml_version=self.pt_info.pkt_xml_version)
        self.ipc_adapter = IpcAdapter(pt_version=self.pt_info.version)
        self.desktop_adapter = DesktopAdapter(pt_info=self.pt_info)

    def refresh_detection(self, custom_pt_dir: str | None = None) -> PacketTracerInfo:
        self.pt_info = detect_packet_tracer(custom_pt_dir)
        self.native_adapter = NativePktAdapter(target_pt_xml_version=self.pt_info.pkt_xml_version)
        self.ipc_adapter = IpcAdapter(pt_version=self.pt_info.version)
        self.desktop_adapter = DesktopAdapter(pt_info=self.pt_info)
        return self.pt_info

    def adapter_statuses(self, *, probe_ipc: bool = True) -> list[dict[str, object]]:
        if probe_ipc:
            ipc_ok = self.ipc_adapter.is_available(use_cache=True)
        else:
            ipc_ok = bool(self.ipc_adapter.is_available_cached(max_age=60.0))
        return [
            {
                "name": "Native PKT Engine (packet-tracer-pkt-format)",
                "available": self.native_adapter.is_available(),
                "role": "Primary offline binary .pkt container generator (PT 4.1–9.0.1)",
            },
            {
                "name": "Cisco Packet Tracer IPC (PTMP)",
                "available": ipc_ok,
                "role": "Live simulator CLI inspection when PT IPC listener is active",
            },
            {
                "name": "Windows UI Automation Desktop Adapter",
                "available": self.desktop_adapter.is_available(),
                "role": f"Open/verify .pkt in installed Packet Tracer ({self.pt_info.version or 'not found'})",
            },
        ]

    def generate_pkt(
        self, project: ExerciseProject, output_path: str | Path
    ) -> PktGenerationResult:
        project.detected_pt_version = self.pt_info.version or "offline"
        result = self.native_adapter.generate(project, output_path)
        if result.success:
            project.pkt_adapter_used = result.adapter_name
            project.export_paths["pkt"] = result.pkt_path
        return result

    def open_in_packet_tracer(
        self,
        pkt_path: str | Path,
        *,
        wait_seconds: float = 0.0,
        close_after_check: bool = False,
    ) -> DesktopLaunchResult:
        return self.desktop_adapter.open_in_packet_tracer(
            pkt_path,
            wait_seconds=wait_seconds,
            close_after_check=close_after_check,
        )
