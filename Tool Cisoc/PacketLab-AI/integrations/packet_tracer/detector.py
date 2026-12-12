"""Automatic detection of installed Cisco Packet Tracer version, paths, and IPC support."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PacketTracerInfo:
    installed: bool = False
    version: str = ""
    pkt_xml_version: str = "8.2.2.0400"
    install_dir: str = ""
    executable_path: str = ""
    saves_dir: str = ""
    ipc_docs_dir: str = ""
    ipc_supported: bool = False

    def summary(self) -> str:
        if not self.installed:
            return "Cisco Packet Tracer: Not detected (Offline Native PKT generation still available)"
        return f"Cisco Packet Tracer {self.version} ({self.install_dir})"


def _format_pkt_xml_version(display_version: str) -> str:
    """Convert installed DisplayVersion (e.g. '9.0.0.810') to PT XML <VERSION> ('9.0.0.0810')."""
    parts = re.findall(r"\d+", display_version or "")
    if len(parts) >= 4:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.{int(parts[3]):04d}"
    if len(parts) == 3:
        return f"{parts[0]}.{parts[1]}.{parts[2]}.0000"
    # Safe baseline accepted by PT 8.2.x and PT 9.0.x
    return "8.2.2.0400"


def detect_packet_tracer(custom_dir: str | None = None) -> PacketTracerInfo:
    """Locate installed Cisco Packet Tracer on Windows via Registry and standard directories."""
    candidates: list[tuple[str, Path]] = []

    if custom_dir:
        p = Path(custom_dir)
        if p.exists():
            candidates.append(("", p))

    # 1. Inspect Windows Uninstall Registry keys
    if sys.platform == "win32":
        try:
            import winreg

            reg_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            ]
            for hive, subkey_path in reg_paths:
                try:
                    with winreg.OpenKey(hive, subkey_path) as key:
                        count = winreg.QueryInfoKey(key)[0]
                        for i in range(count):
                            try:
                                name = winreg.EnumKey(key, i)
                                with winreg.OpenKey(key, name) as sub:
                                    dname, _ = winreg.QueryValueEx(sub, "DisplayName")
                                    if "packet tracer" in str(dname).lower():
                                        try:
                                            dver, _ = winreg.QueryValueEx(sub, "DisplayVersion")
                                        except OSError:
                                            dver = ""
                                        try:
                                            loc, _ = winreg.QueryValueEx(sub, "InstallLocation")
                                        except OSError:
                                            loc = ""
                                        if loc and Path(loc).exists():
                                            candidates.append((str(dver), Path(loc)))
                            except OSError:
                                continue
                except OSError:
                    continue
        except Exception:
            pass

    # 2. Scan standard install roots
    roots = [
        Path(r"C:\Program Files"),
        Path(r"C:\Program Files (x86)"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
    ]
    for root in roots:
        if not root.exists():
            continue
        for child in sorted(root.glob("Cisco Packet Tracer*"), reverse=True):
            if child.is_dir():
                m = re.search(r"(\d+\.\d+(?:\.\d+)*)", child.name)
                ver = m.group(1) if m else ""
                candidates.append((ver, child))

    for ver, install_path in candidates:
        exe = install_path / "bin" / "PacketTracer.exe"
        if not exe.exists():
            exe = install_path / "bin" / "PacketTracer7.exe"
        if not exe.exists():
            exe = install_path / "PacketTracer.exe"
        if exe.exists():
            if not ver:
                m = re.search(r"(\d+\.\d+(?:\.\d+)*)", install_path.name)
                ver = m.group(1) if m else "8.2.2"
            ipc_dir = install_path / "help" / "default" / "ipc"
            saves_dir = install_path / "saves"
            return PacketTracerInfo(
                installed=True,
                version=ver,
                pkt_xml_version=_format_pkt_xml_version(ver),
                install_dir=str(install_path),
                executable_path=str(exe),
                saves_dir=str(saves_dir) if saves_dir.exists() else "",
                ipc_docs_dir=str(ipc_dir) if ipc_dir.exists() else "",
                ipc_supported=(ipc_dir.exists() or (install_path / "extensions").exists()),
            )

    return PacketTracerInfo(installed=False)
