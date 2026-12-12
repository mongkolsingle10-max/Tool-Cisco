"""Windows Desktop UI Automation adapter for launching and inspecting Cisco Packet Tracer."""

from __future__ import annotations

import logging
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from integrations.packet_tracer.detector import PacketTracerInfo, detect_packet_tracer

logger = logging.getLogger(__name__)


@dataclass
class DesktopLaunchResult:
    launched: bool
    opened_without_error: bool = False
    login_required: bool = False
    window_titles: list[str] = field(default_factory=list)
    error_dialogs: list[str] = field(default_factory=list)
    process_id: int | None = None
    message: str = ""


class DesktopAdapter:
    """Launches, inspects, and saves .pkt files in real Cisco Packet Tracer via Windows UIA."""

    adapter_name = "windows_desktop_uia_adapter"

    def __init__(self, pt_info: PacketTracerInfo | None = None) -> None:
        self.pt_info = pt_info or detect_packet_tracer()

    def is_available(self) -> bool:
        return sys.platform == "win32" and self.pt_info.installed and Path(self.pt_info.executable_path).exists()

    def open_in_packet_tracer(
        self,
        pkt_path: str | Path,
        *,
        wait_seconds: float = 0.0,
        close_after_check: bool = False,
    ) -> DesktopLaunchResult:
        """Open a .pkt file in the installed Cisco Packet Tracer and optionally verify UI state."""
        if not self.is_available():
            return DesktopLaunchResult(
                launched=False,
                message="Cisco Packet Tracer executable was not detected on this system.",
            )

        target = Path(pkt_path).resolve()
        if not target.exists():
            return DesktopLaunchResult(
                launched=False,
                message=f"PKT file does not exist: {target}",
            )

        try:
            proc = subprocess.Popen(
                [self.pt_info.executable_path, str(target)],
                cwd=str(Path(self.pt_info.executable_path).parent),
            )
        except Exception as exc:
            return DesktopLaunchResult(
                launched=False,
                message=f"Failed to launch Cisco Packet Tracer: {exc}",
            )

        if wait_seconds <= 0:
            return DesktopLaunchResult(
                launched=True,
                opened_without_error=True,
                process_id=proc.pid,
                message=f"Opened '{target.name}' in Cisco Packet Tracer {self.pt_info.version} (PID {proc.pid}).",
            )

        time.sleep(wait_seconds)
        titles, errors, login_gate = self._inspect_pt_windows(proc.pid)

        if close_after_check:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

        if errors:
            return DesktopLaunchResult(
                launched=True,
                opened_without_error=False,
                login_required=login_gate,
                window_titles=titles,
                error_dialogs=errors,
                process_id=proc.pid,
                message=f"Packet Tracer reported error dialog(s): {', '.join(errors)}",
            )

        if login_gate:
            return DesktopLaunchResult(
                launched=True,
                opened_without_error=True,
                login_required=True,
                window_titles=titles,
                process_id=proc.pid,
                message=(
                    f"Cisco Packet Tracer {self.pt_info.version} launched cleanly with '{target.name}', "
                    "but Cisco Networking Academy login is required before interactive workspace inspection."
                ),
            )

        return DesktopLaunchResult(
            launched=True,
            opened_without_error=bool(titles),
            login_required=False,
            window_titles=titles,
            process_id=proc.pid,
            message=f"Cisco Packet Tracer {self.pt_info.version} opened '{target.name}' with no error dialogs ({', '.join(titles)}).",
        )

    @staticmethod
    def _inspect_pt_windows(pid: int) -> tuple[list[str], list[str], bool]:
        """Inspect Packet Tracer top-level windows using Windows UIA with Win32 EnumWindows fallback."""
        titles: list[str] = []
        error_dialogs: list[str] = []
        login_required = False

        def classify(title: str, cls: str) -> None:
            nonlocal login_required
            if title and title not in titles:
                titles.append(title)
            low = title.lower()
            if "login" in low or cls == "CNetspaceLogin":
                login_required = True
            if any(k in low for k in ("error", "corrupt", "incompatible", "failed", "cannot open")):
                if title not in error_dialogs:
                    error_dialogs.append(title)

        try:
            from pywinauto import Desktop

            desk = Desktop(backend="uia")
            for win in desk.windows(process=pid):
                title = (win.window_text() or "").strip()
                cls = ""
                try:
                    cls = win.element_info.class_name or ""
                except Exception:
                    pass
                classify(title, cls)
        except Exception as exc:
            logger.debug("pywinauto UIA inspection fell back to Win32 EnumWindows: %s", exc)

        if not titles and sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes

                user32 = ctypes.windll.user32
                WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

                def _cb(hwnd, _lparam):
                    if not user32.IsWindowVisible(hwnd):
                        return True
                    wpid = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
                    if wpid.value != pid:
                        return True
                    tbuf = ctypes.create_unicode_buffer(512)
                    cbuf = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd, tbuf, 512)
                    user32.GetClassNameW(hwnd, cbuf, 256)
                    classify(tbuf.value.strip(), cbuf.value.strip())
                    return True

                user32.EnumWindows(WNDENUMPROC(_cb), 0)
            except Exception as exc:
                logger.warning("Win32 EnumWindows inspection failed: %s", exc)

        return titles, error_dialogs, login_required
