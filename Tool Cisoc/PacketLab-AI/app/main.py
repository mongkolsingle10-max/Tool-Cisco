"""PacketLab AI — Desktop Application Entry Point."""

from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

# Ensure project root is on sys.path both in source execution and PyInstaller bundles
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication

from app.ui.main_window import PacketLabMainWindow


def _resolve_app_icon() -> Path | None:
    base = Path(getattr(sys, "_MEIPASS", ROOT))
    for candidate in (
        base / "app" / "assets" / "packetlab.ico",
        ROOT / "app" / "assets" / "packetlab.ico",
        base / "app" / "assets" / "packetlab.png",
        ROOT / "app" / "assets" / "packetlab.png",
    ):
        if candidate.exists():
            return candidate
    return None


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def main() -> int:
    configure_logging()
    # Yield the GIL more frequently so background workers never starve GUI painting
    try:
        sys.setswitchinterval(0.002)
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "PacketLabAI.Workstation.1"
            )
        except Exception:
            pass
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("PacketLab AI")
    app.setOrganizationName("PacketLabAI")
    base_font = QFont("Segoe UI", 10)
    base_font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(base_font)

    icon_path = _resolve_app_icon()
    app_icon = QIcon(str(icon_path)) if icon_path else None
    if app_icon is not None:
        app.setWindowIcon(app_icon)

    window = PacketLabMainWindow()
    if app_icon is not None:
        window.setWindowIcon(app_icon)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
