"""Main PySide6 Network Engineering Workstation Window for PacketLab AI."""

from __future__ import annotations

import html
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from app.components.icons import make_icon
from app.components.syntax_highlighter import CiscoIOSHighlighter
from app.components.topology_canvas import DEVICE_COLORS, TopologyCanvas
from app.components.workers import PipelineWorker
from app.themes import get_theme_stylesheet
from app.translations import Translator
from app.ui.dialogs import AddDeviceDialog, AddLinkDialog, ApiKeySetupDialog, ExportDialog
from core.config_engine import CiscoConfigEngine
from core.document_parser.parser import SUPPORTED_EXTENSIONS
from core.pipeline import PacketLabPipeline
from integrations.ai_providers import AIProviderRegistry
from integrations.ai_providers.registry import DEFAULT_BASE_URLS

PAGE_DASHBOARD = 0
PAGE_NEW_EXERCISE = 1
PAGE_TOPOLOGY = 2
PAGE_AI_ANSWER = 3
PAGE_CONFIG = 4
PAGE_IP_TABLE = 5
PAGE_VALIDATION = 6
PAGE_HISTORY = 7
PAGE_SETTINGS = 8
from models.device_catalog import DEVICE_CATALOG
from models.exercise import ExerciseProject, GenerationMode
from models.validation import ValidationSeverity
from templates import SAMPLE_EXERCISES


def _resolve_exports_root() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        cand = exe_dir / "exports"
        try:
            cand.mkdir(parents=True, exist_ok=True)
            return cand
        except OSError:
            fallback = Path.home() / "Documents" / "PacketLabAI" / "exports"
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback
    return Path(__file__).resolve().parents[2] / "exports"


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPORTS_ROOT = _resolve_exports_root()


def _esc_amp(text: str) -> str:
    """Escape literal ampersands for Qt widgets that interpret '&' as a mnemonic."""
    return text.replace("&", "&&")


def _make_dot_icon(hex_color: str, size: int = 10) -> QIcon:
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(hex_color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


def _style_table(
    table: QTableWidget,
    *,
    row_height: int = 38,
    select_rows: bool = True,
) -> None:
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(row_height)
    table.setShowGrid(False)
    table.setAlternatingRowColors(True)
    table.setWordWrap(True)
    if select_rows:
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setDefaultAlignment(
        Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    )


def _make_card(
    title: str = "",
    subtitle: str = "",
) -> tuple[QFrame, QVBoxLayout, QLabel | None, QLabel | None]:
    card = QFrame()
    card.setObjectName("Card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(10)
    t_lbl = None
    s_lbl = None
    if title or subtitle:
        hdr = QVBoxLayout()
        hdr.setSpacing(2)
        if title:
            t_lbl = QLabel(title)
            t_lbl.setObjectName("CardTitle")
            hdr.addWidget(t_lbl)
        if subtitle:
            s_lbl = QLabel(subtitle)
            s_lbl.setObjectName("CardSubtitle")
            s_lbl.setWordWrap(True)
            hdr.addWidget(s_lbl)
        layout.addLayout(hdr)
    return card, layout, t_lbl, s_lbl


def _md_to_simple_html(md_text: str, code_bg: str, code_fg: str, border_col: str) -> str:
    """Convert lightweight Markdown (headings, bullets, bold, inline code) to safe HTML."""
    out: list[str] = []
    in_list = False

    def fmt_inline(s: str) -> str:
        esc = html.escape(s)
        esc = re.sub(
            r"`([^`]+)`",
            rf'<code style="background:{code_bg};color:{code_fg};padding:1px 5px;border-radius:4px;font-family:Cascadia Code,Consolas,monospace;font-size:12px;">\1</code>',
            esc,
        )
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", esc)
        return esc

    for raw_line in (md_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if line.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f'<h3 style="margin:12px 0 6px 0;font-size:14px;">{fmt_inline(line[4:])}</h3>')
        elif line.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(
                f'<h2 style="margin:14px 0 6px 0;font-size:16px;padding-bottom:4px;border-bottom:1px solid {border_col};">{fmt_inline(line[3:])}</h2>'
            )
        elif line.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f'<h2 style="margin:14px 0 6px 0;font-size:17px;">{fmt_inline(line[2:])}</h2>')
        elif line.startswith(("- ", "• ", "* ")):
            if not in_list:
                out.append('<ul style="margin:4px 0 8px 18px;padding:0;">')
                in_list = True
            out.append(f'<li style="margin:3px 0;">{fmt_inline(line[2:])}</li>')
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f'<p style="margin:5px 0;line-height:1.5;">{fmt_inline(line)}</p>')
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _render_project_answer_html(
    project: ExerciseProject | None,
    *,
    lang_mode: str = "bilingual",
    dark: bool = False,
) -> str:
    text_fg = "#F1F5F9" if dark else "#0F172A"
    muted = "#94A3B8" if dark else "#475569"
    border = "#22344F" if dark else "#DCE4EF"
    card_bg = "#152338" if dark else "#F8FAFC"
    th_bg = "#1A2B45" if dark else "#EEF2F7"
    code_bg = "#0D1522" if dark else "#0F172A"
    code_fg = "#E2EEFB"
    inline_bg = "#1E3250" if dark else "#EFF6FF"
    inline_fg = "#93C5FD" if dark else "#1D4ED8"
    accent = "#60A5FA" if dark else "#2563EB"

    if project is None:
        return (
            f'<div style="color:{muted};padding:30px;text-align:center;">'
            f'<h2 style="color:{text_fg};margin-bottom:8px;">No PDF or Exercise Solved Yet</h2>'
            f'<p>Go to <b>New Exercise</b>, upload a Cisco lab <b>.pdf</b> file, select your AI provider '
            f'(Gemini / OpenAI / Claude / OpenRouter / Ollama / Offline), and click '
            f'<b>Solve PDF with AI &amp; Generate .pkt</b>.</p>'
            f"</div>"
        )

    sections: list[str] = []

    # 1. Summary banner
    sum_en = project.ai_answer_summary_en.strip()
    sum_km = project.ai_answer_summary_km.strip()
    sum_parts: list[str] = []
    if lang_mode in ("en", "bilingual") and sum_en:
        sum_parts.append(f'<p style="margin:4px 0;line-height:1.55;">{html.escape(sum_en)}</p>')
    if lang_mode in ("km", "bilingual") and sum_km:
        sum_parts.append(f'<p style="margin:4px 0;line-height:1.65;">{html.escape(sum_km)}</p>')
    if sum_parts:
        sections.append(
            f'<div style="background:{card_bg};border:1px solid {border};border-left:4px solid {accent};'
            f'border-radius:8px;padding:12px 14px;margin-bottom:14px;">'
            f'<div style="font-weight:700;color:{accent};margin-bottom:4px;">Solution Summary / សង្ខេបដំណោះស្រាយ</div>'
            + "".join(sum_parts)
            + "</div>"
        )

    # 2. Direct PDF Q&A Answers (if any)
    if project.qa_answers:
        qa_html = [
            f'<h2 style="margin:14px 0 8px 0;font-size:16px;border-bottom:1px solid {border};padding-bottom:4px;">'
            f"PDF Questions &amp; AI Answers ({len(project.qa_answers)})</h2>"
        ]
        for idx, qa in enumerate(project.qa_answers, start=1):
            ans_bits = []
            if lang_mode in ("en", "bilingual") and qa.answer_en:
                ans_bits.append(f'<p style="margin:4px 0;">{html.escape(qa.answer_en)}</p>')
            if lang_mode in ("km", "bilingual") and qa.answer_km:
                ans_bits.append(f'<p style="margin:4px 0;color:{muted};">{html.escape(qa.answer_km)}</p>')
            qa_html.append(
                f'<div style="background:{card_bg};border:1px solid {border};border-radius:8px;'
                f'padding:10px 12px;margin-bottom:8px;">'
                f'<div style="font-weight:700;color:{text_fg};">Q{idx}: {html.escape(qa.question)}</div>'
                + "".join(ans_bits)
                + "</div>"
            )
        sections.append("\n".join(qa_html))

    # 3. Detailed Explanation Markdown (EN / KM)
    if lang_mode in ("en", "bilingual") and project.ai_answer_markdown_en:
        sections.append(_md_to_simple_html(project.ai_answer_markdown_en, inline_bg, inline_fg, border))
    if lang_mode in ("km", "bilingual") and project.ai_answer_markdown_km:
        sections.append(_md_to_simple_html(project.ai_answer_markdown_km, inline_bg, inline_fg, border))

    # 4. IP Addressing Table
    if project.devices:
        rows_html: list[str] = []
        for dev in project.devices:
            if not dev.interfaces:
                rows_html.append(
                    f"<tr><td><b>{html.escape(dev.hostname)}</b></td><td>{html.escape(dev.model)}</td>"
                    f"<td>-</td><td>{'DHCP' if dev.dhcp_enabled else '-'}</td><td>-</td>"
                    f"<td>{html.escape(dev.default_gateway or '-')}</td></tr>"
                )
            for ic in dev.interfaces:
                ip_txt = "DHCP" if (dev.dhcp_enabled or ic.dhcp_client) else (ic.ip_address or "-")
                rows_html.append(
                    f"<tr><td><b>{html.escape(dev.hostname)}</b></td><td>{html.escape(dev.model)}</td>"
                    f"<td>{html.escape(ic.name)}</td><td>{html.escape(ip_txt)}</td>"
                    f"<td>{html.escape(ic.subnet_mask or '-')}</td>"
                    f"<td>{html.escape(dev.default_gateway or '-')}</td></tr>"
                )
        sections.append(
            f'<h2 style="margin:16px 0 8px 0;font-size:16px;border-bottom:1px solid {border};padding-bottom:4px;">'
            f"IP Addressing Summary</h2>"
            f'<table width="100%" cellspacing="0" cellpadding="6" style="border-collapse:collapse;border:1px solid {border};">'
            f'<tr style="background:{th_bg};text-align:left;">'
            f"<th>Device</th><th>Model</th><th>Interface</th><th>IPv4</th><th>Mask</th><th>Gateway</th></tr>"
            + "".join(rows_html)
            + "</table>"
        )

    # 5. Per-device Cisco IOS Configuration Summary
    if project.device_configs:
        cfg_parts = [
            f'<h2 style="margin:16px 0 8px 0;font-size:16px;border-bottom:1px solid {border};padding-bottom:4px;">'
            f"Generated Cisco IOS Configurations</h2>"
        ]
        for host, lines in project.device_configs.items():
            if not lines:
                continue
            body = html.escape("\n".join(lines))
            cfg_parts.append(
                f'<div style="margin:8px 0 4px 0;font-weight:700;color:{accent};">{html.escape(host)}</div>'
                f'<pre style="background:{code_bg};color:{code_fg};padding:10px 12px;border-radius:8px;'
                f'font-family:Cascadia Code,Consolas,monospace;font-size:12px;white-space:pre-wrap;">{body}</pre>'
            )
        sections.append("\n".join(cfg_parts))

    # 6. Verification Commands
    if project.verification_commands:
        items = "".join(
            f'<li style="margin:3px 0;"><code style="background:{inline_bg};color:{inline_fg};'
            f'padding:2px 6px;border-radius:4px;font-family:Cascadia Code,Consolas,monospace;">'
            f"{html.escape(cmd)}</code></li>"
            for cmd in project.verification_commands
        )
        sections.append(
            f'<h2 style="margin:16px 0 8px 0;font-size:16px;border-bottom:1px solid {border};padding-bottom:4px;">'
            f"Verification Commands / ពាក្យបញ្ជាផ្ទៀងផ្ទាត់</h2>"
            f'<ul style="margin:4px 0 10px 18px;padding:0;">{items}</ul>'
        )

    return (
        f'<div style="color:{text_fg};font-family:Segoe UI,Khmer OS Siemreap,Khmer UI,sans-serif;font-size:13px;">'
        + "\n".join(sections)
        + "</div>"
    )


def _make_page_header(title: str, subtitle: str) -> tuple[QVBoxLayout, QLabel, QLabel]:
    box = QVBoxLayout()
    box.setSpacing(3)
    t_lbl = QLabel(title)
    t_lbl.setObjectName("PageTitle")
    s_lbl = QLabel(subtitle)
    s_lbl.setObjectName("PageSubtitle")
    s_lbl.setWordWrap(True)
    box.addWidget(t_lbl)
    box.addWidget(s_lbl)
    return box, t_lbl, s_lbl


class PacketLabMainWindow(QMainWindow):
    """Full-featured Cisco Packet Tracer Exercise-to-PKT Desktop Workstation."""

    def __init__(self, pipeline: PacketLabPipeline | None = None) -> None:
        super().__init__()
        self.pipeline = pipeline or PacketLabPipeline()
        self.project: ExerciseProject | None = None
        self.uploaded_files: list[str] = []
        self.selected_device_name: str | None = None
        self._active_worker: PipelineWorker | None = None
        self._ipc_probe_worker: PipelineWorker | None = None
        self._last_ipc_probe_ts: float = 0.0
        self._worker_busy: bool = False
        self._busy_ui_active: bool = False
        self._busy_pending_label: str = ""
        self._dashboard_dirty: bool = True
        self._history_dirty: bool = True
        self._cached_history_rows: list[dict] | None = None
        self._updating_tables = False
        self._theme_icon_buttons: list[tuple[QPushButton, str]] = []
        self._workflow_buttons: list[QPushButton] = []

        # Delayed busy UI timer: avoids gray-out flicker on fast (<260ms) actions
        self._busy_timer = QTimer(self)
        self._busy_timer.setSingleShot(True)
        self._busy_timer.setInterval(260)
        self._busy_timer.timeout.connect(self._activate_busy_ui)

        # Debounced auto-save timer (prevents rapid disk stalls on edits/drags)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(350)
        self._save_timer.timeout.connect(self._flush_pending_save)

        saved_lang = self.pipeline.db.get_setting("language", "en")
        saved_theme = self.pipeline.db.get_setting("theme", "light")
        self.translator = Translator(saved_lang)
        self.current_theme = saved_theme

        self.setAcceptDrops(True)
        self.resize(1460, 890)
        self.setMinimumSize(1120, 700)

        self._build_menubar()
        self._build_toolbar()
        self._build_layout()
        self._build_statusbar()
        self._build_toast_banner()

        for btn in self.findChildren(QPushButton):
            btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.apply_theme(self.current_theme)
        self.apply_translations()
        self.refresh_dashboard(async_probe=True)
        self.refresh_history()
        self.refresh_settings_ui()
        self.log(
            f"PacketLab AI initialized. {self.pipeline.pt_manager.pt_info.summary()}"
        )

    # ------------------------------------------------------------------ #
    # Window Chrome: Menubar, Modern Header Toolbar, Workspace Layout
    # ------------------------------------------------------------------ #
    def _build_menubar(self) -> None:
        mb = self.menuBar()
        file_menu = mb.addMenu("&File")

        act_open = file_menu.addAction("Add Exercise Files...")
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(self._browse_exercise_files)

        act_save_pkt = file_menu.addAction("Save Cisco Packet Tracer (.pkt) As...")
        act_save_pkt.setShortcut("Ctrl+S")
        act_save_pkt.triggered.connect(self.action_save_pkt_as)

        act_export_all = file_menu.addAction("Export All Deliverables (PKT, PNG, XLSX, PDF)...")
        act_export_all.setShortcut("Ctrl+Shift+E")
        act_export_all.triggered.connect(self.action_export_dialog)

        act_open_pt = file_menu.addAction("Open Generated .pkt in Cisco Packet Tracer")
        act_open_pt.triggered.connect(self.action_open_in_packet_tracer)

        file_menu.addSeparator()
        act_exit = file_menu.addAction("Exit")
        act_exit.triggered.connect(self.close)

        view_menu = mb.addMenu("&View")
        act_toggle_insp = view_menu.addAction("Toggle Right Inspector")
        act_toggle_insp.setShortcut("Ctrl+I")
        act_toggle_insp.triggered.connect(lambda: self.btn_toggle_inspector.toggle())
        act_toggle_cons = view_menu.addAction("Toggle Bottom Console")
        act_toggle_cons.setShortcut("Ctrl+J")
        act_toggle_cons.triggered.connect(lambda: self.btn_toggle_console.toggle())
        view_menu.addSeparator()
        act_theme = view_menu.addAction("Switch Light / Dark Theme")
        act_theme.setShortcut("Ctrl+Shift+T")
        act_theme.triggered.connect(self._toggle_theme)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main Toolbar")
        tb.setObjectName("MainToolbar")
        tb.setMovable(False)
        tb.setIconSize(QSize(15, 15))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)

        # Brand mark + title + version badge
        brand_wrap = QWidget()
        brand_wrap.setStyleSheet("background: transparent;")
        bl = QHBoxLayout(brand_wrap)
        bl.setContentsMargins(2, 0, 8, 0)
        bl.setSpacing(7)

        logo_lbl = QLabel()
        logo_lbl.setStyleSheet("background: transparent;")
        base = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
        for cand in (
            base / "app" / "assets" / "packetlab.png",
            PROJECT_ROOT / "app" / "assets" / "packetlab.png",
        ):
            if cand.exists():
                pm = QPixmap(str(cand)).scaled(
                    24, 24, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
                logo_lbl.setPixmap(pm)
                break
        if logo_lbl.pixmap() and not logo_lbl.pixmap().isNull():
            bl.addWidget(logo_lbl)

        brand = QLabel("PacketLab AI")
        brand.setObjectName("BrandTitle")
        badge = QLabel("PRO")
        badge.setObjectName("BrandBadge")
        bl.addWidget(brand)
        bl.addWidget(badge)
        tb.addWidget(brand_wrap)

        self.mode_combo = QComboBox()
        self.mode_combo.setToolTip("Solution generation mode")
        self.mode_combo.addItem("Auto Solve", GenerationMode.AUTO_SOLVE.value)
        self.mode_combo.addItem("Practice Mode", GenerationMode.PRACTICE.value)
        self.mode_combo.addItem("Step-by-Step", GenerationMode.STEP_BY_STEP.value)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        tb.addWidget(self.mode_combo)

        tb.addSeparator()

        self.btn_analyze = QPushButton("Analyze")
        self.btn_build = QPushButton("Build")
        self.btn_configure = QPushButton("Configure")
        self.btn_validate = QPushButton("Validate")
        self.btn_save_pkt = QPushButton("Save .pkt")
        self.btn_save_pkt.setObjectName("PrimaryExportBtn")
        self.btn_save_pkt.setIcon(make_icon("save", "#FFFFFF", 15))
        self.btn_save_pkt.setToolTip("Save directly to a native Cisco Packet Tracer (.pkt) file (Ctrl+S)")
        self.btn_export = QPushButton("Export")
        self.btn_open_pt = QPushButton("Open in PT")

        self.btn_analyze.clicked.connect(self.action_analyze)
        self.btn_build.clicked.connect(self.action_build_topology)
        self.btn_configure.clicked.connect(self.action_configure)
        self.btn_validate.clicked.connect(self.action_validate)
        self.btn_save_pkt.clicked.connect(self.action_save_pkt_as)
        self.btn_export.clicked.connect(self.action_export_dialog)
        self.btn_open_pt.clicked.connect(self.action_open_in_packet_tracer)

        self._theme_icon_buttons.extend(
            [
                (self.btn_analyze, "analyze"),
                (self.btn_build, "build"),
                (self.btn_configure, "config"),
                (self.btn_validate, "validation"),
                (self.btn_export, "export"),
                (self.btn_open_pt, "play"),
            ]
        )

        for b in (self.btn_analyze, self.btn_build, self.btn_configure, self.btn_validate):
            tb.addWidget(b)

        tb.addSeparator()

        for b in (self.btn_save_pkt, self.btn_export, self.btn_open_pt):
            tb.addWidget(b)

        self._workflow_buttons.extend(
            [
                self.btn_analyze,
                self.btn_build,
                self.btn_configure,
                self.btn_validate,
                self.btn_save_pkt,
                self.btn_export,
                self.btn_open_pt,
            ]
        )

        spacer = QWidget()
        spacer.setStyleSheet("background: transparent;")
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        tb.addWidget(spacer)

        # Panel visibility toggles
        self.btn_toggle_inspector = QPushButton()
        self.btn_toggle_inspector.setObjectName("PanelToggleBtn")
        self.btn_toggle_inspector.setCheckable(True)
        self.btn_toggle_inspector.setChecked(True)
        self.btn_toggle_inspector.setToolTip("Show / Hide Right Inspector (Ctrl+I)")
        self.btn_toggle_inspector.toggled.connect(self._on_toggle_inspector)
        self._theme_icon_buttons.append((self.btn_toggle_inspector, "panel_right"))
        tb.addWidget(self.btn_toggle_inspector)

        self.btn_toggle_console = QPushButton()
        self.btn_toggle_console.setObjectName("PanelToggleBtn")
        self.btn_toggle_console.setCheckable(True)
        self.btn_toggle_console.setChecked(True)
        self.btn_toggle_console.setToolTip("Show / Hide Bottom Console (Ctrl+J)")
        self.btn_toggle_console.toggled.connect(self._on_toggle_console)
        self._theme_icon_buttons.append((self.btn_toggle_console, "panel_bottom"))
        tb.addWidget(self.btn_toggle_console)

        tb.addSeparator()

        self.lang_combo = QComboBox()
        self.lang_combo.setToolTip("Interface Language")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("ភាសាខ្មែរ", "km")
        self.lang_combo.setMinimumWidth(86)
        idx = self.lang_combo.findData(self.translator.lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        tb.addWidget(self.lang_combo)

        self.theme_btn = QPushButton("Dark")
        self.theme_btn.clicked.connect(self._toggle_theme)
        tb.addWidget(self.theme_btn)

    def _build_layout(self) -> None:
        central = QWidget()
        central.setObjectName("CentralRoot")
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left Navigation Rail
        self.left_sidebar = self._build_left_sidebar()
        root_layout.addWidget(self.left_sidebar)

        # Vertical splitter: Top (Center Stack + Right Inspector) / Bottom (Console)
        self.v_split = QSplitter(Qt.Orientation.Vertical)
        self.h_split = QSplitter(Qt.Orientation.Horizontal)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_dashboard_page())     # 0 PAGE_DASHBOARD
        self.pages.addWidget(self._build_new_exercise_page())  # 1 PAGE_NEW_EXERCISE
        self.pages.addWidget(self._build_topology_page())      # 2 PAGE_TOPOLOGY
        self.pages.addWidget(self._build_ai_answer_page())     # 3 PAGE_AI_ANSWER
        self.pages.addWidget(self._build_config_page())        # 4 PAGE_CONFIG
        self.pages.addWidget(self._build_ip_table_page())      # 5 PAGE_IP_TABLE
        self.pages.addWidget(self._build_validation_page())    # 6 PAGE_VALIDATION
        self.pages.addWidget(self._build_history_page())       # 7 PAGE_HISTORY
        self.pages.addWidget(self._build_settings_page())      # 8 PAGE_SETTINGS

        self.right_sidebar = self._build_right_sidebar()

        self.h_split.addWidget(self.pages)
        self.h_split.addWidget(self.right_sidebar)
        self.h_split.setStretchFactor(0, 1)
        self.h_split.setStretchFactor(1, 0)
        self.h_split.setSizes([960, 295])

        self.bottom_panel = self._build_bottom_panel()
        self.v_split.addWidget(self.h_split)
        self.v_split.addWidget(self.bottom_panel)
        self.v_split.setStretchFactor(0, 1)
        self.v_split.setStretchFactor(1, 0)
        self.v_split.setSizes([640, 195])

        root_layout.addWidget(self.v_split, 1)

    def _build_left_sidebar(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("LeftSidebar")
        frame.setFixedWidth(242)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(6)

        self.lbl_sidebar_workspace = QLabel("WORKSPACE")
        self.lbl_sidebar_workspace.setObjectName("SidebarSection")
        layout.addWidget(self.lbl_sidebar_workspace)

        self.nav_list = QListWidget()
        self.nav_list.setObjectName("NavList")
        self.nav_list.setIconSize(QSize(16, 16))
        self.nav_list.setSpacing(1)
        self.nav_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_keys = [
            "nav_dashboard",
            "nav_new_exercise",
            "nav_topology",
            "nav_ai_answer",
            "nav_config",
            "nav_ip_table",
            "nav_validation",
            "nav_history",
            "nav_settings",
        ]
        self._nav_icon_names = [
            "dashboard",
            "new_exercise",
            "topology",
            "answer",
            "config",
            "ip_table",
            "validation",
            "history",
            "settings",
        ]
        for key, icon_name in zip(self.nav_keys, self._nav_icon_names):
            item = QListWidgetItem(make_icon(icon_name, "#94A3B8", 16), self.translator.t(key))
            item.setSizeHint(QSize(218, 36))
            self.nav_list.addItem(item)
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self._on_nav_changed)
        self.nav_list.setFixedHeight(len(self.nav_keys) * 38 + 8)
        self._update_nav_icons(0)
        layout.addWidget(self.nav_list)

        div1 = QFrame()
        div1.setObjectName("SidebarDivider")
        layout.addWidget(div1)

        # Uploaded files header + count pill
        files_hdr = QHBoxLayout()
        files_hdr.setContentsMargins(0, 0, 4, 0)
        self.lbl_sidebar_files = QLabel("EXERCISE FILES")
        self.lbl_sidebar_files.setObjectName("SidebarSection")
        self.lbl_files_count = QLabel("0")
        self.lbl_files_count.setObjectName("SidebarCountBadge")
        files_hdr.addWidget(self.lbl_sidebar_files)
        files_hdr.addStretch(1)
        files_hdr.addWidget(self.lbl_files_count)
        layout.addLayout(files_hdr)

        self.sidebar_files_list = QListWidget()
        self.sidebar_files_list.setObjectName("SidebarSubList")
        self.sidebar_files_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_files_list.setMaximumHeight(90)
        layout.addWidget(self.sidebar_files_list)

        # Network devices header + count pill
        devs_hdr = QHBoxLayout()
        devs_hdr.setContentsMargins(0, 4, 4, 0)
        self.lbl_sidebar_devices = QLabel("NETWORK DEVICES")
        self.lbl_sidebar_devices.setObjectName("SidebarSection")
        self.lbl_devices_count = QLabel("0")
        self.lbl_devices_count.setObjectName("SidebarCountBadge")
        devs_hdr.addWidget(self.lbl_sidebar_devices)
        devs_hdr.addStretch(1)
        devs_hdr.addWidget(self.lbl_devices_count)
        layout.addLayout(devs_hdr)

        self.sidebar_devices_list = QListWidget()
        self.sidebar_devices_list.setObjectName("SidebarSubList")
        self.sidebar_devices_list.setIconSize(QSize(10, 10))
        self.sidebar_devices_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sidebar_devices_list.itemClicked.connect(self._on_sidebar_device_clicked)
        layout.addWidget(self.sidebar_devices_list, 1)

        return frame

    def _update_nav_icons(self, active_row: int) -> None:
        for idx, icon_name in enumerate(self._nav_icon_names):
            item = self.nav_list.item(idx)
            if item is not None:
                col = "#60A5FA" if idx == active_row else "#8EA5C2"
                item.setIcon(make_icon(icon_name, col, 16))

    def _build_right_sidebar(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setObjectName("RightInspector")
        tabs.setDocumentMode(True)
        tabs.tabBar().setExpanding(True)
        tabs.setMinimumWidth(260)
        tabs.setMaximumWidth(400)

        # Tab 1: AI Analysis & Issues Review
        analysis_w = QWidget()
        analysis_w.setObjectName("ScrollPage")
        al = QVBoxLayout(analysis_w)
        al.setContentsMargins(12, 12, 12, 12)
        al.setSpacing(10)

        meta_card = QFrame()
        meta_card.setObjectName("Card")
        meta_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        ml = QVBoxLayout(meta_card)
        ml.setContentsMargins(12, 10, 12, 10)
        self.lbl_ai_meta = QLabel("No active exercise analyzed yet.")
        self.lbl_ai_meta.setWordWrap(True)
        self.lbl_ai_meta.setMinimumHeight(46)
        ml.addWidget(self.lbl_ai_meta)
        al.addWidget(meta_card)

        lbl_obj = QLabel("Extracted Objectives")
        lbl_obj.setObjectName("CardSubtitle")
        al.addWidget(lbl_obj)
        self.objectives_list = QListWidget()
        self.objectives_list.setWordWrap(True)
        self.objectives_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.objectives_list.setMaximumHeight(155)
        al.addWidget(self.objectives_list)

        lbl_iss = QLabel("Requirements & Checks")
        lbl_iss.setObjectName("CardSubtitle")
        al.addWidget(lbl_iss)
        self.issues_list = QListWidget()
        self.issues_list.setWordWrap(True)
        self.issues_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        al.addWidget(self.issues_list, 1)

        resolve_btn = QPushButton("Mark Selected Issue Reviewed")
        resolve_btn.setObjectName("GhostBtn")
        resolve_btn.clicked.connect(self._resolve_selected_issue)
        al.addWidget(resolve_btn)

        # Tab 2: Selected Device Properties
        props_scroll = QScrollArea()
        props_scroll.setWidgetResizable(True)
        props_scroll.setFrameShape(QFrame.Shape.NoFrame)
        props_w = QWidget()
        props_w.setObjectName("ScrollPage")
        pl = QVBoxLayout(props_w)
        pl.setContentsMargins(12, 12, 12, 12)
        pl.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(8)
        self.prop_hostname = QLineEdit()
        self.prop_type = QLabel("-")
        self.prop_type.setObjectName("StatusPillInfo")
        self.prop_model = QComboBox()
        for m, spec in DEVICE_CATALOG.items():
            self.prop_model.addItem(f"{m} ({spec.device_type})", m)
        self.prop_gw = QLineEdit()
        self.prop_dns = QLineEdit()
        self.prop_dhcp = QCheckBox("DHCP Client")
        self.prop_modules = QLabel("-")
        self.prop_modules.setWordWrap(True)
        self.prop_modules.setObjectName("MutedLabel")

        form.addRow("Hostname:", self.prop_hostname)
        form.addRow("Type:", self.prop_type)
        form.addRow("Model:", self.prop_model)
        form.addRow("Gateway:", self.prop_gw)
        form.addRow("DNS:", self.prop_dns)
        form.addRow("IP Mode:", self.prop_dhcp)
        form.addRow("Modules:", self.prop_modules)
        pl.addLayout(form)

        lbl_if = QLabel("Configured Interfaces")
        lbl_if.setObjectName("CardSubtitle")
        pl.addWidget(lbl_if)
        self.prop_ifaces_list = QListWidget()
        self.prop_ifaces_list.setWordWrap(True)
        self.prop_ifaces_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.prop_ifaces_list.setMinimumHeight(110)
        pl.addWidget(self.prop_ifaces_list, 1)

        apply_prop_btn = QPushButton("Apply Device Properties")
        apply_prop_btn.setObjectName("AccentBtn")
        apply_prop_btn.clicked.connect(self._apply_device_properties)
        pl.addWidget(apply_prop_btn)
        props_scroll.setWidget(props_w)

        tabs.addTab(analysis_w, "AI Analysis")
        tabs.addTab(props_scroll, "Properties")
        return tabs

    def _build_bottom_panel(self) -> QTabWidget:
        tabs = QTabWidget()
        tabs.setObjectName("BottomPanel")
        tabs.setDocumentMode(True)
        tabs.setMinimumHeight(135)

        # Tab 1: Cisco CLI
        cli_w = QWidget()
        cli_w.setObjectName("ScrollPage")
        cl = QVBoxLayout(cli_w)
        cl.setContentsMargins(12, 8, 12, 10)
        cl.setSpacing(6)
        cli_bar = QHBoxLayout()
        self.bottom_cli_label = QLabel("Select a device to inspect its generated Cisco IOS configuration.")
        self.bottom_cli_label.setObjectName("CardSubtitle")
        copy_cli_btn = QPushButton("Copy CLI Script")
        copy_cli_btn.setObjectName("GhostBtn")
        copy_cli_btn.clicked.connect(self._copy_current_cli)
        self._theme_icon_buttons.append((copy_cli_btn, "copy"))
        cli_bar.addWidget(self.bottom_cli_label, 1)
        cli_bar.addWidget(copy_cli_btn)
        cl.addLayout(cli_bar)

        self.bottom_cli_view = QPlainTextEdit()
        self.bottom_cli_view.setObjectName("CliEditor")
        self.bottom_cli_view.setReadOnly(True)
        self._bottom_hl = CiscoIOSHighlighter(self.bottom_cli_view.document())
        cl.addWidget(self.bottom_cli_view, 1)

        # Tab 2: Progress & Logs
        log_w = QWidget()
        log_w.setObjectName("ScrollPage")
        ll = QVBoxLayout(log_w)
        ll.setContentsMargins(12, 8, 12, 10)
        ll.setSpacing(8)
        prog_row = QHBoxLayout()
        prog_row.setSpacing(10)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label = QLabel("Ready")
        self.progress_label.setObjectName("StatusPillInfo")
        prog_row.addWidget(self.progress_bar, 1)
        prog_row.addWidget(self.progress_label)
        ll.addLayout(prog_row)

        self.log_console = QPlainTextEdit()
        self.log_console.setObjectName("LogConsole")
        self.log_console.setReadOnly(True)
        ll.addWidget(self.log_console, 1)

        # Tab 3: Step-by-Step Guide
        learn_w = QWidget()
        learn_w.setObjectName("ScrollPage")
        lrl = QVBoxLayout(learn_w)
        lrl.setContentsMargins(12, 8, 12, 10)
        self.bottom_learning_table = QTableWidget(0, 4)
        self.bottom_learning_table.setHorizontalHeaderLabels(["#", "Device", "Command", "Explanation (EN / KM)"])
        _style_table(self.bottom_learning_table, row_height=34)
        self.bottom_learning_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.bottom_learning_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.bottom_learning_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.bottom_learning_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        lrl.addWidget(self.bottom_learning_table)

        tabs.addTab(cli_w, "Cisco CLI")
        tabs.addTab(log_w, _esc_amp("Progress & Logs"))
        tabs.addTab(learn_w, "Step-by-Step Guide")
        return tabs

    def _build_statusbar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.status_pt_label = QLabel(self.pipeline.pt_manager.pt_info.summary())
        self.status_proj_label = QLabel("Active Project: None")
        sb.addWidget(self.status_proj_label, 1)
        sb.addPermanentWidget(self.status_pt_label)

    def _build_toast_banner(self) -> None:
        self._toast = QFrame(self)
        self._toast.setObjectName("ToastBanner")
        tl = QHBoxLayout(self._toast)
        tl.setContentsMargins(14, 9, 16, 9)
        tl.setSpacing(8)
        self._toast_dot = QLabel("●")
        self._toast_dot.setStyleSheet("color: #34D399; font-size: 11px; background: transparent;")
        self._toast_lbl = QLabel("")
        self._toast_lbl.setObjectName("ToastText")
        tl.addWidget(self._toast_dot)
        tl.addWidget(self._toast_lbl)
        self._toast.hide()

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._toast.hide)

    def _show_toast(self, message: str, *, kind: str = "success", duration_ms: int = 2600) -> None:
        colors = {"success": "#34D399", "info": "#60A5FA", "warning": "#FBBF24", "error": "#F87171"}
        self._toast_dot.setStyleSheet(
            f"color: {colors.get(kind, '#34D399')}; font-size: 11px; background: transparent;"
        )
        self._toast_lbl.setText(message)
        self._toast.adjustSize()
        self._position_toast()
        self._toast.show()
        self._toast.raise_()
        self._toast_timer.start(duration_ms)

    def _position_toast(self) -> None:
        if not hasattr(self, "_toast"):
            return
        w = self._toast.width()
        h = self._toast.height()
        x = max(16, self.width() - w - 24)
        y = max(60, self.height() - h - 44)
        self._toast.move(x, y)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_toast()

    def closeEvent(self, event) -> None:
        self._flush_pending_save()
        for worker in (self._active_worker, self._ipc_probe_worker):
            if worker is not None and worker.isRunning():
                worker.wait(1500)
        super().closeEvent(event)

    def _schedule_save(self) -> None:
        if self.project is not None:
            self._save_timer.start()

    def _flush_pending_save(self) -> None:
        if self._save_timer.isActive():
            self._save_timer.stop()
        if self.project is not None:
            try:
                self.pipeline.db.save_project(self.project)
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # 8 Modern Workspace Pages
    # ------------------------------------------------------------------ #
    def _build_dashboard_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        page.setObjectName("ScrollPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(16)

        # Hero Welcome Banner
        hero = QFrame()
        hero.setObjectName("HeroBanner")
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(24, 22, 24, 22)
        hl.setSpacing(8)

        self.lbl_dash_title = QLabel("PacketLab AI Engineering Workstation")
        self.lbl_dash_title.setObjectName("HeroTitle")
        self.lbl_dash_title.setWordWrap(True)

        self.lbl_dash_sub = QLabel(
            "Convert Cisco Packet Tracer exercises into verified native .pkt files with topology, IOS configs, and bilingual study guides."
        )
        self.lbl_dash_sub.setObjectName("HeroSubtitle")
        self.lbl_dash_sub.setWordWrap(True)

        hero_btns = QHBoxLayout()
        hero_btns.setContentsMargins(0, 6, 0, 0)
        hero_btns.setSpacing(10)
        self.btn_hero_new = QPushButton("New Exercise")
        self.btn_hero_new.setObjectName("HeroPrimaryBtn")
        self.btn_hero_new.setIcon(make_icon("plus", "#0F2342", 15))
        self.btn_hero_new.clicked.connect(lambda: self.nav_list.setCurrentRow(1))

        self.btn_hero_topo = QPushButton("Open Topology")
        self.btn_hero_topo.setObjectName("HeroSecondaryBtn")
        self.btn_hero_topo.setIcon(make_icon("topology", "#FFFFFF", 15))
        self.btn_hero_topo.clicked.connect(lambda: self.nav_list.setCurrentRow(2))

        hero_btns.addWidget(self.btn_hero_new)
        hero_btns.addWidget(self.btn_hero_topo)
        hero_btns.addStretch(1)

        hl.addWidget(self.lbl_dash_title)
        hl.addWidget(self.lbl_dash_sub)
        hl.addLayout(hero_btns)
        layout.addWidget(hero)

        # 4-Column KPI Row
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.kpi_labels: dict[str, QLabel] = {}
        self.kpi_captions: dict[str, QLabel] = {}
        kpi_defs = [
            ("total_projects", "dash_kpi_projects", "Total Projects", "#2563EB"),
            ("validated_projects", "dash_kpi_validated", "Validated Labs", "#10B981"),
            ("exported_pkts", "dash_kpi_pkts", "Exported .pkt Files", "#0EA5E9"),
            ("total_devices", "dash_kpi_devices", "Devices Generated", "#F59E0B"),
        ]
        for key, i18n_key, title, accent in kpi_defs:
            card = QFrame()
            card.setObjectName("KpiCard")
            card.setStyleSheet(f"QFrame#KpiCard {{ border-top: 3px solid {accent}; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(4)
            val_lbl = QLabel("0")
            val_lbl.setObjectName("KpiValue")
            cap_lbl = QLabel(title)
            cap_lbl.setObjectName("KpiCaption")
            cap_lbl.setWordWrap(True)
            cl.addWidget(val_lbl)
            cl.addWidget(cap_lbl)
            self.kpi_labels[key] = val_lbl
            self.kpi_captions[i18n_key] = cap_lbl
            kpi_row.addWidget(card, 1)
        layout.addLayout(kpi_row)

        # Built-in Sample CCNA/CCNP Labs Card
        tpl_card, tpl_l, self.lbl_templates_title, self.lbl_templates_sub = _make_card(
            "Built-in CCNA / CCNP Sample Labs",
            "Click any lab template to load instructions immediately and test the full workflow.",
        )
        tpl_grid = QGridLayout()
        tpl_grid.setSpacing(10)
        for idx, (key, info) in enumerate(SAMPLE_EXERCISES.items()):
            btn = QPushButton(_esc_amp(info["title"]))
            btn.setObjectName("SampleLabBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setToolTip(info["title"])
            btn.clicked.connect(lambda _=False, k=key: self._load_sample_exercise(k))
            tpl_grid.addWidget(btn, idx // 2, idx % 2)
        tpl_grid.setColumnStretch(0, 1)
        tpl_grid.setColumnStretch(1, 1)
        tpl_l.addLayout(tpl_grid)
        layout.addWidget(tpl_card)

        # Packet Tracer Environment & Adapters Card
        pt_card, pt_l, self.lbl_pt_env_title, _ = _make_card(
            "Cisco Packet Tracer Environment & Adapters"
        )
        pt_hdr_row = QHBoxLayout()
        pt_hdr_row.setSpacing(10)
        self.dash_pt_pill = QLabel("Detecting...")
        self.dash_pt_pill.setObjectName("StatusPillInfo")
        self.dash_pt_summary = QLabel()
        self.dash_pt_summary.setObjectName("MutedLabel")
        self.dash_pt_summary.setWordWrap(True)
        pt_hdr_row.addWidget(self.dash_pt_pill)
        pt_hdr_row.addWidget(self.dash_pt_summary, 1)
        pt_l.addLayout(pt_hdr_row)

        self.dash_adapters_table = QTableWidget(0, 3)
        self.dash_adapters_table.setHorizontalHeaderLabels(["Adapter", "Status", "Capability"])
        _style_table(self.dash_adapters_table, row_height=38)
        self.dash_adapters_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.dash_adapters_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.dash_adapters_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.dash_adapters_table.setFixedHeight(156)
        pt_l.addWidget(self.dash_adapters_table)
        layout.addWidget(pt_card)

        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _build_new_exercise_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)

        hdr, self.lbl_upload_title, self.lbl_upload_hint = _make_page_header(
            "Upload Cisco Networking Exercise",
            "Supported: PDF, DOCX, PNG/JPG screenshots (with OCR), TXT, existing .pkt topologies, or natural language prompt.",
        )
        layout.addLayout(hdr)

        # Dropzone Card
        drop_card = QFrame()
        drop_card.setObjectName("DropZone")
        fl = QVBoxLayout(drop_card)
        fl.setContentsMargins(18, 16, 18, 16)
        fl.setSpacing(10)

        drop_top = QHBoxLayout()
        drop_top.setSpacing(10)
        self.lbl_drop_hint = QLabel("Drag & drop exercise files anywhere on this window, or browse from your computer.")
        self.lbl_drop_hint.setObjectName("CardSubtitle")
        self.lbl_drop_hint.setWordWrap(True)
        drop_top.addWidget(self.lbl_drop_hint, 1)
        fl.addLayout(drop_top)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.btn_add_files = QPushButton("Add Exercise Files...")
        self.btn_add_files.setObjectName("AccentBtn")
        self.btn_add_files.setIcon(make_icon("upload", "#FFFFFF", 15))
        self.btn_add_files.clicked.connect(self._browse_exercise_files)
        self.btn_clear_files = QPushButton("Clear Files")
        self.btn_clear_files.setObjectName("GhostBtn")
        self.btn_clear_files.clicked.connect(self._clear_exercise_files)

        self.sample_combo = QComboBox()
        self.sample_combo.addItem("Load Built-in Sample Lab...", "")
        for key, info in SAMPLE_EXERCISES.items():
            self.sample_combo.addItem(info["title"], key)
        self.sample_combo.currentIndexChanged.connect(self._on_sample_combo_selected)

        btn_row.addWidget(self.btn_add_files)
        btn_row.addWidget(self.btn_clear_files)
        btn_row.addStretch(1)
        btn_row.addWidget(self.sample_combo)
        fl.addLayout(btn_row)

        self.upload_files_list = QListWidget()
        self.upload_files_list.setMaximumHeight(88)
        self.upload_files_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        fl.addWidget(self.upload_files_list)
        layout.addWidget(drop_card)

        # Prompt & Analyzer Card
        prompt_card, prl, _, _ = _make_card(
            "Natural Language Prompt / Exercise Instructions",
            "Paste instructions, IP addressing tables, VLAN assignments, or routing requirements below.",
        )
        top_meta = QHBoxLayout()
        top_meta.setSpacing(10)
        self.project_name_edit = QLineEdit()
        self.project_name_edit.setPlaceholderText("Project title (optional — auto-extracted if left blank)")
        self.provider_quick_combo = QComboBox()
        for p in AIProviderRegistry.available_providers():
            self.provider_quick_combo.addItem(str(p["name"]), str(p["id"]))
        saved_prov = self.pipeline.db.get_setting("ai_provider", "offline")
        p_idx = self.provider_quick_combo.findData(saved_prov)
        if p_idx >= 0:
            self.provider_quick_combo.setCurrentIndex(p_idx)
        self.provider_quick_combo.currentIndexChanged.connect(self._update_quick_key_badge)

        self.lbl_quick_key_status = QLabel("No Key Needed")
        self.lbl_quick_key_status.setObjectName("StatusPillInfo")

        self.btn_quick_api_key = QPushButton("API Key")
        self.btn_quick_api_key.setObjectName("GhostBtn")
        self.btn_quick_api_key.setToolTip("Add, view status, or test your Gemini / OpenAI / Claude / OpenRouter API key")
        self.btn_quick_api_key.clicked.connect(self._open_api_key_dialog)
        self._theme_icon_buttons.append((self.btn_quick_api_key, "key"))

        top_meta.addWidget(QLabel("Title:"))
        top_meta.addWidget(self.project_name_edit, 1)
        top_meta.addWidget(QLabel("AI:"))
        top_meta.addWidget(self.provider_quick_combo)
        top_meta.addWidget(self.lbl_quick_key_status)
        top_meta.addWidget(self.btn_quick_api_key)
        prl.addLayout(top_meta)
        self._update_quick_key_badge()

        self.prompt_edit = QTextEdit()
        self.prompt_edit.setPlaceholderText(self.translator.t("prompt_placeholder"))
        prl.addWidget(self.prompt_edit, 1)
        layout.addWidget(prompt_card, 1)

        # Bottom CTA Row
        act_row = QHBoxLayout()
        act_row.setSpacing(10)
        btn_only_analyze = QPushButton("Analyze Only")
        btn_only_analyze.setObjectName("GhostBtn")
        btn_only_analyze.setMinimumHeight(42)
        btn_only_analyze.clicked.connect(self.action_analyze)
        self._theme_icon_buttons.append((btn_only_analyze, "analyze"))

        self.btn_run_all = QPushButton("Run Full Pipeline (Analyze → Build → Configure → Validate → Export .pkt)")
        self.btn_run_all.setObjectName("AccentBtn")
        self.btn_run_all.setIcon(make_icon("sparkles", "#FFFFFF", 16))
        self.btn_run_all.setMinimumHeight(42)
        self.btn_run_all.clicked.connect(self.action_run_full_pipeline)
        self._workflow_buttons.extend([btn_only_analyze, self.btn_run_all])
        act_row.addWidget(btn_only_analyze)
        act_row.addWidget(self.btn_run_all, 1)
        layout.addLayout(act_row)
        return page

    def _build_topology_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Floating-style Topology Toolbar Card
        bar_card = QFrame()
        bar_card.setObjectName("ToolbarCard")
        bar = QHBoxLayout(bar_card)
        bar.setContentsMargins(10, 8, 10, 8)
        bar.setSpacing(6)

        topo_btns = [
            ("", "zoom_in", "Zoom In", lambda: self.canvas.zoom_in(), False),
            ("", "zoom_out", "Zoom Out", lambda: self.canvas.zoom_out(), False),
            ("Fit", "fit", "Fit Topology to View", lambda: self.canvas.fit_to_contents(), False),
            ("Layout", "refresh", "Auto-Arrange Topology", self._auto_layout_topology, False),
            ("Add Device", "plus", "Add Network Device", self._dialog_add_device, True),
            ("Add Link", "link", "Add Cable Connection", self._dialog_add_link, True),
            ("PNG", "export", "Export Topology PNG", self._quick_export_png, False),
        ]
        for label, icon_name, tip, handler, is_accent in topo_btns:
            b = QPushButton(label)
            b.setObjectName("AccentBtn" if is_accent else "GhostBtn")
            b.setToolTip(tip)
            b.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            if is_accent:
                b.setIcon(make_icon(icon_name, "#FFFFFF", 14))
            else:
                self._theme_icon_buttons.append((b, icon_name))
            b.clicked.connect(handler)
            bar.addWidget(b)

        bar.addStretch(1)

        # Compact cable legend
        for name, col in (("Copper", "#475569"), ("Cross", "#3B82F6"), ("Serial", "#EF4444"), ("Fiber", "#F59E0B")):
            dot = QLabel(f"● {name}")
            dot.setStyleSheet(f"color: {col}; font-size: 11px; font-weight: 700; padding: 0 4px;")
            bar.addWidget(dot)

        layout.addWidget(bar_card)

        canvas_card = QFrame()
        canvas_card.setObjectName("Card")
        cl = QVBoxLayout(canvas_card)
        cl.setContentsMargins(2, 2, 2, 2)
        self.canvas = TopologyCanvas()
        self.canvas.device_selected.connect(self._on_canvas_device_selected)
        self.canvas.device_moved.connect(self._on_device_moved)
        self.canvas.device_double_clicked.connect(self._on_canvas_device_double_clicked)
        cl.addWidget(self.canvas)
        layout.addWidget(canvas_card, 1)
        return page

    def _build_ai_answer_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        hdr, self.lbl_answer_title, self.lbl_answer_sub = _make_page_header(
            "AI Solution Answer & Native .pkt File",
            "Complete step-by-step Cisco solution, PDF Q&A answers, and verified Packet Tracer (.pkt) file ready to open.",
        )
        top_row.addLayout(hdr, 1)

        self.answer_lang_combo = QComboBox()
        self.answer_lang_combo.addItem("Bilingual (EN + ខ្មែរ)", "bilingual")
        self.answer_lang_combo.addItem("English", "en")
        self.answer_lang_combo.addItem("ភាសាខ្មែរ (Khmer)", "km")
        self.answer_lang_combo.currentIndexChanged.connect(self._refresh_ai_answer_view)

        btn_copy_ans = QPushButton("Copy Answer")
        btn_copy_ans.setObjectName("GhostBtn")
        btn_copy_ans.clicked.connect(self._copy_full_answer)
        self._theme_icon_buttons.append((btn_copy_ans, "copy"))

        top_row.addWidget(self.answer_lang_combo, 0, Qt.AlignmentFlag.AlignVCenter)
        top_row.addWidget(btn_copy_ans, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top_row)

        # Native .pkt Deliverable Card
        pkt_card = QFrame()
        pkt_card.setObjectName("PktResultCard")
        pl = QVBoxLayout(pkt_card)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(8)

        pkt_top = QHBoxLayout()
        pkt_top.setSpacing(8)
        self.ans_pkt_pill = QLabel("○ Pending .pkt")
        self.ans_pkt_pill.setObjectName("StatusPillWarn")
        self.ans_provider_pill = QLabel("Analyzer: offline")
        self.ans_provider_pill.setObjectName("StatusPillInfo")
        self.ans_pkt_title = QLabel("Native .pkt File Not Generated Yet")
        self.ans_pkt_title.setObjectName("CardTitle")
        pkt_top.addWidget(self.ans_pkt_pill)
        pkt_top.addWidget(self.ans_pkt_title, 1)
        pkt_top.addWidget(self.ans_provider_pill)
        pl.addLayout(pkt_top)

        self.ans_pkt_meta = QLabel("Upload a Cisco lab PDF in New Exercise and click 'Solve PDF with AI & Generate .pkt'.")
        self.ans_pkt_meta.setObjectName("CardSubtitle")
        self.ans_pkt_meta.setWordWrap(True)
        pl.addWidget(self.ans_pkt_meta)

        pkt_btns = QHBoxLayout()
        pkt_btns.setSpacing(8)
        btn_ans_open_pt = QPushButton("Open in Packet Tracer")
        btn_ans_open_pt.setObjectName("AmberBtn")
        btn_ans_open_pt.setIcon(make_icon("play", "#14263D", 14))
        btn_ans_open_pt.clicked.connect(self.action_open_in_packet_tracer)

        btn_ans_save_pkt = QPushButton("Save .pkt As...")
        btn_ans_save_pkt.setObjectName("AccentBtn")
        btn_ans_save_pkt.setIcon(make_icon("save", "#FFFFFF", 14))
        btn_ans_save_pkt.clicked.connect(self.action_save_pkt_as)

        btn_ans_folder = QPushButton("Open Folder")
        btn_ans_folder.setObjectName("GhostBtn")
        btn_ans_folder.clicked.connect(self._open_active_export_folder)
        self._theme_icon_buttons.append((btn_ans_folder, "folder"))

        btn_ans_topo = QPushButton("View Topology")
        btn_ans_topo.setObjectName("GhostBtn")
        btn_ans_topo.clicked.connect(lambda: self.nav_list.setCurrentRow(PAGE_TOPOLOGY))
        self._theme_icon_buttons.append((btn_ans_topo, "topology"))

        btn_ans_bundle = QPushButton("Export Bundle")
        btn_ans_bundle.setObjectName("GhostBtn")
        btn_ans_bundle.clicked.connect(self.action_export_dialog)
        self._theme_icon_buttons.append((btn_ans_bundle, "export"))

        for b in (btn_ans_open_pt, btn_ans_save_pkt, btn_ans_folder, btn_ans_topo, btn_ans_bundle):
            pkt_btns.addWidget(b)
        pkt_btns.addStretch(1)
        pl.addLayout(pkt_btns)
        layout.addWidget(pkt_card)

        # Rich AI Answer Browser
        self.answer_browser = QTextBrowser()
        self.answer_browser.setObjectName("AnswerViewer")
        self.answer_browser.setOpenExternalLinks(True)
        self.answer_browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.answer_browser.setHtml(_render_project_answer_html(None, dark=self.current_theme == "dark"))
        layout.addWidget(self.answer_browser, 1)
        return page

    def _build_config_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        hdr, _, _ = _make_page_header(
            "Device Configuration & CLI Editor",
            "Inspect, edit, and copy generated Cisco IOS/ASA commands alongside English and Khmer explanations.",
        )
        layout.addLayout(hdr)

        bar_card = QFrame()
        bar_card.setObjectName("ToolbarCard")
        top = QHBoxLayout(bar_card)
        top.setContentsMargins(12, 8, 12, 8)
        top.setSpacing(8)
        top.addWidget(QLabel("Device:"))
        self.cfg_device_combo = QComboBox()
        self.cfg_device_combo.setMinimumWidth(180)
        self.cfg_device_combo.currentTextChanged.connect(self._load_selected_device_config_editor)
        top.addWidget(self.cfg_device_combo, 1)

        btn_regen = QPushButton("Regenerate")
        btn_regen.setObjectName("GhostBtn")
        btn_regen.clicked.connect(self.action_configure)
        self._theme_icon_buttons.append((btn_regen, "refresh"))

        btn_apply = QPushButton("Save Manual Edits")
        btn_apply.setObjectName("AccentBtn")
        btn_apply.setIcon(make_icon("save", "#FFFFFF", 14))
        btn_apply.clicked.connect(self._save_manual_config_edits)

        btn_copy = QPushButton("Copy CLI")
        btn_copy.setObjectName("GhostBtn")
        btn_copy.clicked.connect(self._copy_current_cli)
        self._theme_icon_buttons.append((btn_copy, "copy"))

        top.addWidget(btn_regen)
        top.addWidget(btn_apply)
        top.addWidget(btn_copy)
        layout.addWidget(bar_card)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.cfg_editor = QPlainTextEdit()
        self.cfg_editor.setObjectName("CliEditor")
        self._cfg_hl = CiscoIOSHighlighter(self.cfg_editor.document())
        split.addWidget(self.cfg_editor)

        step_card, sl, _, _ = _make_card("Step-by-Step Learning Explanations (EN / ខ្មែរ)")
        self.cfg_steps_table = QTableWidget(0, 3)
        self.cfg_steps_table.setHorizontalHeaderLabels(["Command", "English", "ភាសាខ្មែរ"])
        _style_table(self.cfg_steps_table, row_height=42)
        self.cfg_steps_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.cfg_steps_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.cfg_steps_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        sl.addWidget(self.cfg_steps_table)
        split.addWidget(step_card)
        split.setSizes([500, 440])
        layout.addWidget(split, 1)
        return page

    def _build_ip_table_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        top_row = QHBoxLayout()
        hdr, _, _ = _make_page_header(
            "IP Addressing, VLANs & Cabling",
            "Click any IPv4, Subnet Mask, Default Gateway, or IPv6 cell to edit live and sync with the topology.",
        )
        top_row.addLayout(hdr, 1)
        btn_xlsx = QPushButton("Export Excel (.xlsx)")
        btn_xlsx.setObjectName("AccentBtn")
        btn_xlsx.setIcon(make_icon("export", "#FFFFFF", 14))
        btn_xlsx.clicked.connect(self._quick_export_xlsx)
        top_row.addWidget(btn_xlsx, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top_row)

        tabs = QTabWidget()

        self.ip_table = QTableWidget(0, 8)
        self.ip_table.setHorizontalHeaderLabels(
            ["Device", "Model", "Interface", "IPv4 Address", "Subnet Mask", "Default Gateway", "IPv6 Address", "VLAN / Mode"]
        )
        _style_table(self.ip_table, row_height=38, select_rows=False)
        self.ip_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.ip_table.itemChanged.connect(self._on_ip_table_edited)

        self.vlan_table = QTableWidget(0, 4)
        self.vlan_table.setHorizontalHeaderLabels(["VLAN ID", "VLAN Name", "Subnet", "Gateway"])
        _style_table(self.vlan_table, row_height=38)
        self.vlan_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        self.links_table = QTableWidget(0, 6)
        self.links_table.setHorizontalHeaderLabels(
            ["Source", "Source Port", "Target", "Target Port", "Cable Type", "Serial DCE"]
        )
        _style_table(self.links_table, row_height=38)
        self.links_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        tabs.addTab(self.ip_table, "IP Addressing Table")
        tabs.addTab(self.vlan_table, "VLANs")
        tabs.addTab(self.links_table, _esc_amp("Links & Cabling"))
        layout.addWidget(tabs, 1)
        return page

    def _build_validation_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        hdr, _, _ = _make_page_header(
            "Network Validation & PKT Container Audit",
            "Verify Cisco IOS syntax, subnet consistency, cryptographic .pkt integrity, and live Packet Tracer connectivity.",
        )
        layout.addLayout(hdr)

        # 3-Card Separation: Static vs PKT Audit vs Live Simulator
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.val_static_status = QLabel("Pending")
        self.val_pkt_status = QLabel("Not Exported")
        self.val_sim_status = QLabel("Not Connected")
        for title, lbl, accent in (
            ("Static Configuration Validation", self.val_static_status, "#2563EB"),
            ("Native PKT Container Audit", self.val_pkt_status, "#10B981"),
            ("Live Packet Tracer Simulator", self.val_sim_status, "#F59E0B"),
        ):
            card = QFrame()
            card.setObjectName("StatusCard")
            card.setStyleSheet(f"QFrame#StatusCard {{ border-left: 4px solid {accent}; }}")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(4)
            t_lbl = QLabel(title)
            t_lbl.setObjectName("CardSubtitle")
            lbl.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            lbl.setWordWrap(True)
            cl.addWidget(t_lbl)
            cl.addWidget(lbl)
            cards.addWidget(card, 1)
        layout.addLayout(cards)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_val = QPushButton(_esc_amp("Run Validation & Auto-Fix"))
        btn_val.setObjectName("AccentBtn")
        btn_val.setIcon(make_icon("validation", "#FFFFFF", 15))
        btn_val.clicked.connect(self.action_validate)

        btn_pt = QPushButton("Open Generated .pkt in Packet Tracer")
        btn_pt.setObjectName("AmberBtn")
        btn_pt.setIcon(make_icon("play", "#14263D", 14))
        btn_pt.clicked.connect(self.action_open_in_packet_tracer)

        btn_pdf = QPushButton("Export Validation PDF")
        btn_pdf.setObjectName("GhostBtn")
        btn_pdf.clicked.connect(self._quick_export_validation_pdf)
        self._theme_icon_buttons.append((btn_pdf, "export"))

        btn_row.addWidget(btn_val)
        btn_row.addWidget(btn_pt)
        btn_row.addWidget(btn_pdf)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self.val_findings_table = QTableWidget(0, 5)
        self.val_findings_table.setHorizontalHeaderLabels(["Severity", "Source", "Category", "Device", "Details"])
        _style_table(self.val_findings_table, row_height=38)
        self.val_findings_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.val_findings_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.val_findings_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.val_findings_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.val_findings_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.val_findings_table, 2)

        self.val_autofix_box = QPlainTextEdit()
        self.val_autofix_box.setReadOnly(True)
        self.val_autofix_box.setMaximumHeight(105)
        self.val_autofix_box.setPlaceholderText("Auto-corrections and live Packet Tracer simulator notes appear here...")
        layout.addWidget(self.val_autofix_box)
        return page

    def _build_history_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("PageContainer")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        hdr, _, _ = _make_page_header(
            "Project History",
            "Reopen saved Cisco lab solutions, browse exported deliverables, or remove old entries.",
        )
        layout.addLayout(hdr)

        bar_card = QFrame()
        bar_card.setObjectName("ToolbarCard")
        bar = QHBoxLayout(bar_card)
        bar.setContentsMargins(10, 8, 10, 8)
        bar.setSpacing(8)
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Search projects by name...")
        self.history_search.textChanged.connect(lambda: self.refresh_history(force_reload=False))

        btn_open = QPushButton("Open Selected")
        btn_open.setObjectName("AccentBtn")
        btn_open.clicked.connect(self._open_selected_history)

        btn_folder = QPushButton("Export Folder")
        btn_folder.setObjectName("GhostBtn")
        btn_folder.clicked.connect(self._open_selected_export_folder)
        self._theme_icon_buttons.append((btn_folder, "folder"))

        btn_del = QPushButton("Delete")
        btn_del.setObjectName("DangerBtn")
        btn_del.clicked.connect(self._delete_selected_history)

        bar.addWidget(self.history_search, 1)
        bar.addWidget(btn_open)
        bar.addWidget(btn_folder)
        bar.addWidget(btn_del)
        layout.addWidget(bar_card)

        self.history_table = QTableWidget(0, 7)
        self.history_table.setHorizontalHeaderLabels(
            ["ID", "Project Name", "Mode", "Devices", "Validation", "AI Provider", "Updated"]
        )
        _style_table(self.history_table, row_height=38)
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.doubleClicked.connect(self._open_selected_history)
        layout.addWidget(self.history_table, 1)
        return page

    def _build_settings_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        page.setObjectName("ScrollPage")
        outer = QVBoxLayout(page)
        outer.setContentsMargins(22, 18, 22, 22)
        outer.setSpacing(14)

        inner = QWidget()
        inner.setObjectName("ScrollPage")
        inner.setMaximumWidth(860)
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        hdr, _, _ = _make_page_header(
            "Settings & Integrations",
            "Configure theme, bilingual interface language, Cisco Packet Tracer path, and AI providers.",
        )
        layout.addLayout(hdr)

        # Appearance & Language Card
        app_card, app_l, _, _ = _make_card(
            "Appearance & Language",
            "Customize light or dark workspace mode and switch between English and Khmer.",
        )
        af = QFormLayout()
        af.setSpacing(10)
        self.set_theme_combo = QComboBox()
        self.set_theme_combo.addItem("Light Mode", "light")
        self.set_theme_combo.addItem("Dark Mode", "dark")
        self.set_lang_combo = QComboBox()
        self.set_lang_combo.addItem("English", "en")
        self.set_lang_combo.addItem("ភាសាខ្មែរ (Khmer)", "km")
        af.addRow("Theme:", self.set_theme_combo)
        af.addRow("Interface Language:", self.set_lang_combo)
        app_l.addLayout(af)
        layout.addWidget(app_card)

        # Packet Tracer Integration Card
        pt_card, pt_l, _, _ = _make_card(
            "Cisco Packet Tracer Installation",
            "Used to match target .pkt container versions and launch generated labs directly.",
        )
        pf = QFormLayout()
        pf.setSpacing(10)
        pt_row = QHBoxLayout()
        pt_row.setSpacing(8)
        self.set_pt_dir = QLineEdit()
        btn_pt_browse = QPushButton("Browse...")
        btn_pt_browse.setObjectName("GhostBtn")
        btn_pt_browse.clicked.connect(self._browse_pt_dir)
        btn_pt_detect = QPushButton("Auto-Detect")
        btn_pt_detect.setObjectName("AccentBtn")
        btn_pt_detect.clicked.connect(self._redetect_packet_tracer)
        pt_row.addWidget(self.set_pt_dir, 1)
        pt_row.addWidget(btn_pt_browse)
        pt_row.addWidget(btn_pt_detect)
        self.set_pt_status = QLabel()
        self.set_pt_status.setObjectName("StatusPillInfo")
        pf.addRow("Install Directory:", pt_row)
        pf.addRow("Detected Version:", self.set_pt_status)
        pt_l.addLayout(pf)
        layout.addWidget(pt_card)

        # AI Providers & OS Credential Manager Card
        ai_card, ai_l, _, _ = _make_card(
            "AI Providers & Secure Windows Credential Manager",
            "API keys are encrypted in Windows Credential Manager and never written to plain-text files.",
        )
        aif = QFormLayout()
        aif.setSpacing(10)
        self.set_provider_combo = QComboBox()
        for p in AIProviderRegistry.available_providers():
            self.set_provider_combo.addItem(str(p["name"]), str(p["id"]))
        self.set_ai_model = QLineEdit()
        self.set_ai_model.setPlaceholderText(
            "e.g. gemini-4-neon / gemini-4-carbon / gpt-4o / claude-sonnet-4-20250514 / llama3.1"
        )
        self.set_thinking_combo = QComboBox()
        self.set_thinking_combo.addItem("High (Recommended — Deep Reasoning)", "high")
        self.set_thinking_combo.addItem("XHigh (Maximum Reasoning — Complex Labs)", "xhigh")
        self.set_thinking_combo.addItem("Medium (Balanced Speed & Depth)", "medium")
        self.set_thinking_combo.addItem("Low (Fastest Response)", "low")
        self.set_openrouter_url = QLineEdit(DEFAULT_BASE_URLS["openrouter"])
        self.set_ollama_url = QLineEdit(DEFAULT_BASE_URLS["ollama"])

        self.key_edits: dict[str, QLineEdit] = {}
        for pid, label in (
            ("gemini", "Google Gemini API Key"),
            ("openai", "OpenAI API Key"),
            ("claude", "Anthropic Claude API Key"),
            ("openrouter", "OpenRouter / Custom API Key"),
        ):
            row_w = QWidget()
            row_w.setObjectName("KeyRow")
            row_w.setStyleSheet("QWidget#KeyRow { background: transparent; border: none; }")
            rl = QHBoxLayout(row_w)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(6)
            le = QLineEdit()
            le.setEchoMode(QLineEdit.EchoMode.Password)
            le.setPlaceholderText("Stored securely in Windows Credential Manager")
            btn_eye = QPushButton()
            btn_eye.setObjectName("GhostBtn")
            btn_eye.setCheckable(True)
            btn_eye.setToolTip("Show / Hide API key")
            btn_eye.setIcon(make_icon("eye", "#64748B", 14))
            btn_eye.toggled.connect(
                lambda checked, edit=le: edit.setEchoMode(
                    QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
                )
            )
            btn_clr = QPushButton("Clear")
            btn_clr.setObjectName("DangerBtn")
            btn_clr.clicked.connect(lambda _=False, p_id=pid: self._clear_saved_api_key(p_id))
            rl.addWidget(le, 1)
            rl.addWidget(btn_eye)
            rl.addWidget(btn_clr)
            self.key_edits[pid] = le
            aif.addRow(f"{label}:", row_w)

        aif.addRow("Default AI Provider:", self.set_provider_combo)
        aif.addRow("Model Override:", self.set_ai_model)
        aif.addRow("Gemini 4 Thinking Level:", self.set_thinking_combo)
        aif.addRow("OpenRouter / Custom URL:", self.set_openrouter_url)
        aif.addRow("Ollama Base URL:", self.set_ollama_url)

        ai_btns = QHBoxLayout()
        ai_btns.setSpacing(10)
        btn_quick_mgr = QPushButton("Quick API Key Manager...")
        btn_quick_mgr.setObjectName("GhostBtn")
        btn_quick_mgr.clicked.connect(self._open_api_key_dialog)
        self._theme_icon_buttons.append((btn_quick_mgr, "key"))
        btn_test_ai = QPushButton("Test AI Provider")
        btn_test_ai.setObjectName("GhostBtn")
        btn_test_ai.clicked.connect(self._test_ai_connection)
        btn_save_settings = QPushButton(_esc_amp("Save Settings & Credentials"))
        btn_save_settings.setObjectName("AccentBtn")
        btn_save_settings.setIcon(make_icon("save", "#FFFFFF", 14))
        btn_save_settings.clicked.connect(self._save_settings)
        ai_btns.addWidget(btn_quick_mgr)
        ai_btns.addWidget(btn_test_ai)
        ai_btns.addWidget(btn_save_settings)
        ai_btns.addStretch(1)
        aif.addRow("", ai_btns)
        ai_l.addLayout(aif)
        layout.addWidget(ai_card)

        outer.addWidget(inner)
        outer.addStretch(1)
        scroll.setWidget(page)
        return scroll

    # ------------------------------------------------------------------ #
    # Panel Visibility Toggles
    # ------------------------------------------------------------------ #
    def _on_toggle_inspector(self, checked: bool) -> None:
        self.right_sidebar.setVisible(checked)

    def _on_toggle_console(self, checked: bool) -> None:
        self.bottom_panel.setVisible(checked)

    # ------------------------------------------------------------------ #
    # Drag & Drop Files Directly onto the Window
    # ------------------------------------------------------------------ #
    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        added = 0
        for url in event.mimeData().urls():
            fp = url.toLocalFile()
            if fp and Path(fp).suffix.lower() in SUPPORTED_EXTENSIONS:
                if fp not in self.uploaded_files:
                    self.uploaded_files.append(fp)
                    added += 1
        if added:
            self._refresh_uploaded_files_lists()
            self.nav_list.setCurrentRow(1)
            self.log(f"Added {added} exercise file(s) via drag-and-drop.")

    # ------------------------------------------------------------------ #
    # Core Workflow Actions (Analyze, Build, Configure, Validate, Export)
    # ------------------------------------------------------------------ #
    def _update_quick_key_badge(self) -> None:
        if not hasattr(self, "lbl_quick_key_status"):
            return
        pid = str(self.provider_quick_combo.currentData() or "offline")
        t = self.translator.t
        if not AIProviderRegistry.requires_api_key(pid):
            text = f"● {t('api_key_local')}"
            obj = "StatusPillInfo"
        else:
            src = self.pipeline.credentials.key_source(pid)
            if src == "keyring":
                text = f"● {t('api_key_ready')}"
                obj = "StatusPillOk"
            elif src == "env":
                text = f"● {t('api_key_env')}"
                obj = "StatusPillOk"
            elif src == "memory":
                text = f"● {t('api_key_ready')}"
                obj = "StatusPillOk"
            else:
                text = f"○ {t('api_key_missing')}"
                obj = "StatusPillWarn"
        self.lbl_quick_key_status.setText(text)
        if self.lbl_quick_key_status.objectName() != obj:
            self.lbl_quick_key_status.setObjectName(obj)
            self.lbl_quick_key_status.style().unpolish(self.lbl_quick_key_status)
            self.lbl_quick_key_status.style().polish(self.lbl_quick_key_status)

    def _open_api_key_dialog(self, provider_id: str | None = None) -> bool:
        init_pid = (
            provider_id
            if isinstance(provider_id, str) and provider_id
            else str(self.provider_quick_combo.currentData() or "gemini")
        )
        dlg = ApiKeySetupDialog(
            self.pipeline.credentials,
            self.pipeline.db,
            self.pipeline.ai_registry,
            initial_provider=init_pid,
            parent=self,
        )
        if dlg.exec() == ApiKeySetupDialog.DialogCode.Accepted:
            chosen = dlg.selected_provider
            p_idx = self.provider_quick_combo.findData(chosen)
            if p_idx >= 0:
                self.provider_quick_combo.setCurrentIndex(p_idx)
            self._update_quick_key_badge()
            self.refresh_settings_ui()
            self._show_toast(f"AI provider '{chosen}' & API key configured", kind="success")
            return True
        self._update_quick_key_badge()
        self.refresh_settings_ui()
        return False

    def _clear_saved_api_key(self, pid: str) -> None:
        self.pipeline.credentials.delete_api_key(pid)
        if pid in self.key_edits:
            self.key_edits[pid].clear()
            self.key_edits[pid].setPlaceholderText("Stored securely in Windows Credential Manager")
        self._update_quick_key_badge()
        self._show_toast(f"Cleared saved API key for {pid}", kind="info")

    def _ensure_provider_ready(self, provider_id: str) -> tuple[str, bool]:
        """Ensure cloud provider has an API key and explicit user consent before running."""
        pid = provider_id
        if AIProviderRegistry.requires_api_key(pid) and not self.pipeline.credentials.has_api_key(pid):
            ok = self._open_api_key_dialog(pid)
            pid = str(self.provider_quick_combo.currentData() or pid)
            if not ok or (
                AIProviderRegistry.requires_api_key(pid)
                and not self.pipeline.credentials.has_api_key(pid)
            ):
                ans = QMessageBox.question(
                    self,
                    "API Key Missing",
                    f"No API key is configured for '{pid}'.\n\n"
                    "Would you like to continue with the built-in Offline Deterministic Cisco Analyzer instead?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if ans == QMessageBox.StandardButton.Yes:
                    return "offline", False
                return "", False
        consent = self._ensure_cloud_consent(pid)
        if pid not in ("offline", "ollama") and not consent:
            self.log(f"Cloud upload consent declined for '{pid}'. Switching to Offline analyzer.")
            return "offline", False
        return pid, consent

    def _resolve_provider_model_and_url(self, provider_id: str) -> tuple[str | None, str, str]:
        model_override = (
            self.pipeline.db.get_setting(f"ai_model_{provider_id}")
            or (
                self.pipeline.db.get_setting("ai_model")
                if self.pipeline.db.get_setting("ai_provider") == provider_id
                else None
            )
            or None
        )
        ollama_url = self.pipeline.db.get_setting("ollama_url") or DEFAULT_BASE_URLS["ollama"]
        openrouter_url = self.pipeline.db.get_setting("openrouter_url") or DEFAULT_BASE_URLS["openrouter"]
        return model_override, ollama_url, openrouter_url

    def _ensure_cloud_consent(self, provider_id: str) -> bool:
        if provider_id in ("offline", "ollama"):
            return False
        if bool(self.pipeline.db.get_setting(f"cloud_consent_{provider_id}", False)):
            return True
        name_map = {
            "openai": "OpenAI API",
            "claude": "Anthropic Claude API",
            "gemini": "Google Gemini API",
            "openrouter": "OpenRouter / Custom API",
        }
        pname = name_map.get(provider_id, provider_id)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self.translator.t("consent_title"))
        box.setText(self.translator.t("consent_body", provider=pname))
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.Yes)
        remember_cb = QCheckBox("Remember my consent for this provider")
        box.setCheckBox(remember_cb)
        ans = box.exec()
        approved = ans == QMessageBox.StandardButton.Yes
        if approved and remember_cb.isChecked():
            self.pipeline.db.set_setting(f"cloud_consent_{provider_id}", True)
        return approved

    def _activate_busy_ui(self) -> None:
        if not self._worker_busy or self._busy_ui_active:
            return
        self._busy_ui_active = True
        for btn in self._workflow_buttons:
            btn.setEnabled(False)
        self.progress_bar.setValue(12)
        if self._busy_pending_label:
            self.progress_label.setText(self._busy_pending_label)

    def _set_busy(self, busy: bool, status_text: str = "") -> None:
        self._worker_busy = busy
        if busy:
            self._busy_pending_label = status_text
            self._busy_timer.start()
        else:
            self._busy_timer.stop()
            if self._busy_ui_active:
                self._busy_ui_active = False
                for btn in self._workflow_buttons:
                    btn.setEnabled(True)
            if status_text:
                self.progress_label.setText(status_text)

    def _start_worker(
        self,
        fn,
        on_success,
        *args,
        show_logs: bool = False,
        busy_label: str = "Working...",
        **kwargs,
    ) -> None:
        if self._worker_busy or (self._active_worker is not None and self._active_worker.isRunning()):
            self._show_toast("A task is already running — please wait a moment.", kind="info")
            return
        self._flush_pending_save()
        self._set_busy(True, busy_label)
        if show_logs and self.bottom_panel.isVisible():
            self.bottom_panel.setCurrentIndex(1)

        worker = PipelineWorker(fn, *args, **kwargs)

        def _handle_ok(result) -> None:
            self._set_busy(False, self.translator.t("status_ready"))
            self.progress_bar.setValue(100)
            on_success(result)

        def _handle_err(err: str, tb: str) -> None:
            self._set_busy(False, "Error")
            self._on_worker_failed(err, tb)

        def _cleanup() -> None:
            if self._active_worker is worker:
                self._active_worker = None
            worker.deleteLater()

        worker.progress.connect(self._on_worker_progress)
        worker.succeeded.connect(_handle_ok)
        worker.failed.connect(_handle_err)
        worker.finished.connect(_cleanup)
        self._active_worker = worker
        worker.start()

    def _on_worker_progress(self, pct: int, msg: str) -> None:
        self.progress_bar.setValue(pct)
        self.progress_label.setText(msg)
        self.log(msg)

    def _on_worker_failed(self, err: str, tb: str) -> None:
        self.progress_bar.setValue(0)
        self.progress_label.setText("Error")
        self.log(f"ERROR: {err}\n{tb}")
        QMessageBox.critical(self, "Operation Failed", err)

    def action_analyze(self) -> None:
        prompt = self.prompt_edit.toPlainText().strip()
        if not self.uploaded_files and not prompt:
            QMessageBox.warning(
                self,
                "No Exercise Provided",
                "Upload at least one exercise file (PDF/DOCX/Image/TXT/PKT) or enter a prompt in New Exercise.",
            )
            self.nav_list.setCurrentRow(PAGE_NEW_EXERCISE)
            return

        selected_pid = str(self.provider_quick_combo.currentData() or "offline")
        provider_id, consent = self._ensure_provider_ready(selected_pid)
        if not provider_id:
            return

        mode = GenerationMode(self.mode_combo.currentData())
        model_override, ollama_url, openrouter_url = self._resolve_provider_model_and_url(provider_id)
        thinking_level = self.pipeline.db.get_setting("gemini_thinking_level", "high")
        title = self.project_name_edit.text().strip()

        def done(proj: ExerciseProject) -> None:
            self.project = proj
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=True)
            self.nav_list.setCurrentRow(PAGE_AI_ANSWER)
            self.log(f"Analysis finished: {len(proj.devices)} devices, {len(proj.links)} links.")
            self._show_toast("AI analysis complete — review answer or save .pkt", kind="success")

        self._start_worker(
            self.pipeline.analyze_exercise,
            done,
            list(self.uploaded_files),
            prompt,
            mode=mode,
            language=self.translator.lang,
            provider_id=provider_id,
            ai_model=model_override,
            ollama_url=ollama_url,
            custom_base_url=openrouter_url,
            thinking_level=thinking_level,
            consent_granted=consent,
            project_name=title,
            progress=True,
        )

    def action_build_topology(self) -> None:
        if not self.project:
            self.action_analyze()
            return

        def done(proj: ExerciseProject) -> None:
            self.project = proj
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=True)
            self.nav_list.setCurrentRow(PAGE_TOPOLOGY)

        self._start_worker(self.pipeline.build_topology, done, self.project, progress=True)

    def action_configure(self) -> None:
        if not self.project:
            QMessageBox.information(self, "No Active Project", "Analyze an exercise first.")
            return
        self.project.mode = GenerationMode(self.mode_combo.currentData())
        self.project.language = self.translator.lang

        def done(proj: ExerciseProject) -> None:
            self.project = proj
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=False)
            self.nav_list.setCurrentRow(PAGE_CONFIG)

        self._start_worker(self.pipeline.generate_configurations, done, self.project, progress=True)

    def action_validate(self) -> None:
        if not self.project:
            QMessageBox.information(self, "No Active Project", "Analyze an exercise first.")
            return

        def done(_report) -> None:
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=False)
            self.nav_list.setCurrentRow(PAGE_VALIDATION)

        pkt_existing = self.project.export_paths.get("pkt")
        self._start_worker(
            self.pipeline.validate_network,
            done,
            self.project,
            auto_fix=True,
            pkt_path=pkt_existing,
            try_live_ipc=True,
            progress=True,
        )

    def action_save_pkt_as(self) -> None:
        """Directly save the active exercise as a genuine native Cisco Packet Tracer (.pkt) file."""
        if not self.project:
            QMessageBox.information(
                self,
                "No Active Project",
                "Upload or analyze an exercise first (or load a sample lab) before saving a .pkt file.",
            )
            return

        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", self.project.name).strip("_")[:48] or "network_solution"
        EXPORTS_ROOT.mkdir(parents=True, exist_ok=True)
        default_file = str(EXPORTS_ROOT / f"{safe_name}.pkt")
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Cisco Packet Tracer File (.pkt)",
            default_file,
            "Cisco Packet Tracer (*.pkt)",
        )
        if not file_path:
            return
        if not file_path.lower().endswith(".pkt"):
            file_path += ".pkt"

        def save_job(progress=None):
            if progress:
                progress(20, "Ensuring topology and device configurations are up to date...")
            if not any(d.x > 0 or d.y > 0 for d in self.project.devices):
                self.pipeline.build_topology(self.project)
            if not self.project.device_configs:
                self.pipeline.generate_configurations(self.project)
            if progress:
                progress(55, f"Encoding native binary Packet Tracer file: {Path(file_path).name}...")
            res = self.pipeline.pt_manager.generate_pkt(self.project, file_path)
            if res.success:
                if progress:
                    progress(85, "Running cryptographic EAX container audit on saved .pkt...")
                self.pipeline.validate_network(
                    self.project,
                    auto_fix=False,
                    pkt_path=res.pkt_path,
                    try_live_ipc=False,
                )
            self.pipeline.db.save_project(self.project)
            if progress:
                progress(100, "Saved native .pkt file.")
            return res

        def done(res) -> None:
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=False)
            if res.success:
                self.log(
                    f"Saved real native .pkt file: {res.pkt_path} "
                    f"({res.file_size:,} bytes, {res.device_count} devices, {res.link_count} links, PT v{res.pkt_version})"
                )
                ans = QMessageBox.question(
                    self,
                    "Cisco Packet Tracer File Saved",
                    f"Genuine native Cisco Packet Tracer (.pkt) file saved and cryptographically verified!\n\n"
                    f"File: {res.pkt_path}\n"
                    f"Size: {res.file_size:,} bytes | Devices: {res.device_count} | Links: {res.link_count}\n\n"
                    "Would you like to open it in Cisco Packet Tracer now?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if ans == QMessageBox.StandardButton.Yes:
                    self.action_open_in_packet_tracer()
            else:
                QMessageBox.warning(
                    self,
                    "Native PKT Save Failed",
                    f"{res.error}\n\nFallback configuration file: {res.fallback_config_path}",
                )

        self._start_worker(save_job, done, progress=True)

    def action_export_dialog(self) -> None:
        if not self.project:
            QMessageBox.information(self, "No Active Project", "Analyze and build an exercise first.")
            return
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", self.project.name).strip("_")[:48] or "PacketLab_Exercise"
        default_dir = str(EXPORTS_ROOT / safe_name)
        dlg = ExportDialog(default_dir, self)
        if dlg.exec() != ExportDialog.DialogCode.Accepted:
            return
        out_dir = dlg.output_dir()
        selected = dlg.selected_formats()

        def done(res) -> None:
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=False)
            if res.pkt_success:
                QMessageBox.information(
                    self,
                    "Export Complete",
                    f"Real Cisco Packet Tracer file and deliverables exported successfully:\n\n"
                    f"Folder: {res.output_dir}\n"
                    f"Files: {', '.join(Path(p).name for p in res.files.values())}",
                )
            elif "pkt" in selected:
                QMessageBox.warning(
                    self,
                    "PKT Generation Failed",
                    f"{res.pkt_error}\n\nFallback configuration files were written instead.",
                )
            else:
                QMessageBox.information(self, "Export Complete", f"Exported deliverables to:\n{res.output_dir}")

        self._start_worker(
            self.pipeline.export_project,
            done,
            self.project,
            out_dir,
            selected=selected,
            progress=True,
        )

    def action_run_full_pipeline(self) -> None:
        prompt = self.prompt_edit.toPlainText().strip()
        if not self.uploaded_files and not prompt:
            QMessageBox.warning(self, "No Exercise Provided", "Upload a PDF / exercise file or enter a prompt first.")
            return

        selected_pid = str(self.provider_quick_combo.currentData() or "offline")
        provider_id, consent = self._ensure_provider_ready(selected_pid)
        if not provider_id:
            return

        mode = GenerationMode(self.mode_combo.currentData())
        model_override, ollama_url, openrouter_url = self._resolve_provider_model_and_url(provider_id)
        thinking_level = self.pipeline.db.get_setting("gemini_thinking_level", "high")
        title = self.project_name_edit.text().strip()
        files = list(self.uploaded_files)

        def full_job(progress=None):
            proj = self.pipeline.analyze_exercise(
                files,
                prompt,
                mode=mode,
                language=self.translator.lang,
                provider_id=provider_id,
                ai_model=model_override,
                ollama_url=ollama_url,
                custom_base_url=openrouter_url,
                thinking_level=thinking_level,
                consent_granted=consent,
                project_name=title,
                progress=lambda p, m: progress(int(p * 0.25), m) if progress else None,
            )
            self.pipeline.build_topology(
                proj, progress=lambda p, m: progress(25 + int(p * 0.20), m) if progress else None
            )
            self.pipeline.generate_configurations(
                proj, progress=lambda p, m: progress(45 + int(p * 0.15), m) if progress else None
            )
            self.pipeline.validate_network(
                proj,
                auto_fix=True,
                try_live_ipc=True,
                progress=lambda p, m: progress(60 + int(p * 0.15), m) if progress else None,
            )
            safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", proj.name).strip("_")[:48] or "PacketLab_Exercise"
            out_dir = EXPORTS_ROOT / safe_name
            exp = self.pipeline.export_project(
                proj,
                out_dir,
                progress=lambda p, m: progress(75 + int(p * 0.25), m) if progress else None,
            )
            return proj, exp

        def done(payload) -> None:
            proj, exp = payload
            self.project = proj
            self._dashboard_dirty = True
            self._history_dirty = True
            self._refresh_all_project_views(reload_canvas=True)
            self.nav_list.setCurrentRow(PAGE_AI_ANSWER)
            if exp.pkt_success:
                self._show_toast("AI Answer & verified .pkt file are ready!", kind="success", duration_ms=4000)
            else:
                QMessageBox.warning(
                    self,
                    "Native PKT Export Issue",
                    f"{exp.pkt_error}\nFallback configs saved to: {exp.files.get('fallback_txt', exp.output_dir)}",
                )

        self._start_worker(full_job, done, busy_label="Solving PDF with AI & building .pkt...", progress=True)

    def action_open_in_packet_tracer(self) -> None:
        if not self.project:
            self._show_toast("Load a sample lab or analyze an exercise first.", kind="warning")
            self.nav_list.setCurrentRow(1)
            return
        pkt = self.project.export_paths.get("pkt")
        if pkt and Path(pkt).exists():
            res = self.pipeline.pt_manager.open_in_packet_tracer(pkt)
            self.log(res.message)
            if res.launched:
                self._show_toast(f"Opened {Path(pkt).name} in Cisco Packet Tracer", kind="success")
            else:
                QMessageBox.warning(self, "Cisco Packet Tracer Launch", res.message)
            return

        # Smooth 1-click flow: automatically compile native .pkt and launch Packet Tracer
        safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", self.project.name).strip("_")[:48] or "network_solution"
        out_dir = EXPORTS_ROOT / safe_name
        out_dir.mkdir(parents=True, exist_ok=True)
        target_pkt = out_dir / "network_solution.pkt"

        def build_and_open(progress=None):
            if progress:
                progress(25, "Preparing topology and Cisco IOS configurations...")
            if not any(d.x > 0 or d.y > 0 for d in self.project.devices):
                self.pipeline.build_topology(self.project)
            if not self.project.device_configs:
                self.pipeline.generate_configurations(self.project)
            if progress:
                progress(65, "Compiling native .pkt file...")
            gen = self.pipeline.pt_manager.generate_pkt(self.project, target_pkt)
            if not gen.success:
                return gen, None
            self.pipeline.db.save_project(self.project)
            if progress:
                progress(90, "Launching Cisco Packet Tracer...")
            launch = self.pipeline.pt_manager.open_in_packet_tracer(gen.pkt_path)
            return gen, launch

        def done(payload) -> None:
            gen, launch = payload
            self._refresh_all_project_views()
            self.refresh_dashboard()
            if not gen.success:
                QMessageBox.warning(self, "Native PKT Generation Failed", gen.error or "Unable to create .pkt file.")
                return
            self.log(launch.message)
            if launch.launched:
                self._show_toast(f"Opened {Path(gen.pkt_path).name} in Cisco Packet Tracer", kind="success")
            else:
                QMessageBox.warning(self, "Cisco Packet Tracer Launch", launch.message)

        self._start_worker(build_and_open, done, busy_label="Opening in Packet Tracer...", progress=True)

    # ------------------------------------------------------------------ #
    # View Refresh & Interactive Editing Handlers
    # ------------------------------------------------------------------ #
    def _refresh_all_project_views(self, *, reload_canvas: bool = True) -> None:
        proj = self.project
        if proj is None:
            return
        self.status_proj_label.setText(
            f"Active Project: {proj.name}  •  {len(proj.devices)} devices, {len(proj.links)} links"
        )

        # Sidebar devices list with color dots
        self.sidebar_devices_list.setUpdatesEnabled(False)
        self.sidebar_devices_list.clear()
        self.cfg_device_combo.blockSignals(True)
        self.cfg_device_combo.clear()
        for dev in proj.devices:
            col = DEVICE_COLORS.get(dev.device_type, "#3B82F6")
            item = QListWidgetItem(_make_dot_icon(col, 10), f"{dev.hostname}  [{dev.model}]")
            self.sidebar_devices_list.addItem(item)
            self.cfg_device_combo.addItem(dev.hostname)
        self.cfg_device_combo.blockSignals(False)
        self.sidebar_devices_list.setUpdatesEnabled(True)
        self.lbl_devices_count.setText(str(len(proj.devices)))

        # Topology Canvas (skip expensive tear-down when topology did not change)
        if reload_canvas:
            self.canvas.load_project(proj)

        # Right sidebar AI Analysis & Issues
        self.lbl_ai_meta.setText(
            f"<b>{proj.name}</b><br><span style='color:#64748B;'>Analyzer: {proj.ai_provider_used} • Mode: {proj.mode.value}</span>"
        )
        self.objectives_list.setUpdatesEnabled(False)
        self.objectives_list.clear()
        for obj in proj.objectives:
            self.objectives_list.addItem(f"• {obj}")
        self.objectives_list.setUpdatesEnabled(True)

        self._refresh_issues_list()

        # Tables (IP, VLANs, Links)
        self._refresh_tables()

        # Configs & Learning Steps
        if proj.devices:
            target_dev = self.selected_device_name if proj.get_device(self.selected_device_name or "") else proj.devices[0].hostname
            self._on_device_selected(target_dev)
        self._refresh_learning_tables()

        # Validation Page & AI Answer Page
        self._refresh_validation_view()
        self._refresh_ai_answer_view()

    def _refresh_ai_answer_view(self) -> None:
        if not hasattr(self, "answer_browser"):
            return
        proj = self.project
        t = self.translator.t
        lang_mode = str(self.answer_lang_combo.currentData() or "bilingual")
        is_dark = self.current_theme == "dark"

        if proj is None:
            self.ans_pkt_pill.setText("○ Pending .pkt")
            self.ans_pkt_pill.setObjectName("StatusPillWarn")
            self.ans_pkt_title.setText(t("pkt_pending_title"))
            self.ans_pkt_meta.setText(
                "Upload a Cisco lab PDF in New Exercise and click 'Solve PDF with AI & Generate .pkt'."
            )
            self.ans_provider_pill.setText("Analyzer: —")
        else:
            self.ans_provider_pill.setText(f"AI: {proj.ai_provider_used}")
            pkt_path_str = proj.export_paths.get("pkt", "")
            pkt_file = Path(pkt_path_str) if pkt_path_str else None
            if pkt_file and pkt_file.exists():
                size_kb = pkt_file.stat().st_size / 1024.0
                verified = proj.validation_report and proj.validation_report.pkt_audit_passed is True
                self.ans_pkt_pill.setText("● VERIFIED .pkt" if verified else "● .pkt Ready")
                self.ans_pkt_pill.setObjectName("StatusPillOk")
                self.ans_pkt_title.setText(t("pkt_ready_title"))
                self.ans_pkt_meta.setText(
                    f"{pkt_file.name}  ({size_kb:.1f} KB)  •  {len(proj.devices)} devices, {len(proj.links)} links  •  {pkt_file}"
                )
            else:
                self.ans_pkt_pill.setText("○ Save or Open .pkt")
                self.ans_pkt_pill.setObjectName("StatusPillInfo")
                self.ans_pkt_title.setText(f"{proj.name} — Ready to compile .pkt")
                self.ans_pkt_meta.setText(
                    f"{len(proj.devices)} devices, {len(proj.links)} links analyzed. Click 'Save .pkt As...' or 'Open in Packet Tracer' to generate the native .pkt file."
                )
        self.ans_pkt_pill.style().unpolish(self.ans_pkt_pill)
        self.ans_pkt_pill.style().polish(self.ans_pkt_pill)
        self.answer_browser.setHtml(
            _render_project_answer_html(proj, lang_mode=lang_mode, dark=is_dark)
        )

    def _copy_full_answer(self) -> None:
        if not self.project:
            self._show_toast("No solved answer to copy yet.", kind="warning")
            return
        plain = self.answer_browser.toPlainText().strip()
        QApplication.clipboard().setText(plain)
        self._show_toast("Copied full AI answer to clipboard", kind="success")

    def _open_active_export_folder(self) -> None:
        if self.project and self.project.export_paths:
            any_path = next(iter(self.project.export_paths.values()))
            folder = Path(any_path).parent
            if folder.exists():
                os.startfile(str(folder))
                return
        EXPORTS_ROOT.mkdir(parents=True, exist_ok=True)
        os.startfile(str(EXPORTS_ROOT))

    def _refresh_issues_list(self) -> None:
        proj = self.project
        if not proj:
            return
        self.issues_list.setUpdatesEnabled(False)
        self.issues_list.clear()
        if not proj.analysis_issues:
            self.issues_list.addItem("✓ No missing or conflicting requirements detected.")
        for iss in proj.analysis_issues:
            prefix = "✓" if iss.resolved else ("✖" if iss.severity == "error" else "⚠")
            msg = iss.message_km if (self.translator.lang == "km" and iss.message_km) else iss.message_en
            self.issues_list.addItem(f"{prefix} [{iss.category}] {msg}")
        self.issues_list.setUpdatesEnabled(True)

    def _refresh_localized_project_views(self) -> None:
        """Fast refresh of text-only bilingual views on language switch (no canvas rebuild)."""
        if self.project is None:
            return
        self._refresh_issues_list()
        self._refresh_learning_tables()
        self._refresh_validation_view()
        self._refresh_ai_answer_view()

    def _refresh_tables(self) -> None:
        proj = self.project
        if not proj:
            return
        self._updating_tables = True
        for tbl in (self.ip_table, self.vlan_table, self.links_table):
            tbl.setUpdatesEnabled(False)
        try:
            rows = []
            for dev in proj.devices:
                if not dev.interfaces:
                    rows.append((dev, None))
                for ic in dev.interfaces:
                    rows.append((dev, ic))
            self.ip_table.setRowCount(len(rows))
            for r, (dev, ic) in enumerate(rows):
                ip_txt = "DHCP" if (dev.dhcp_enabled or (ic and ic.dhcp_client)) else (ic.ip_address if ic and ic.ip_address else "")
                vlan_txt = ""
                if ic:
                    if ic.switchport_mode == "access" and ic.access_vlan:
                        vlan_txt = f"Access VLAN {ic.access_vlan}"
                    elif ic.switchport_mode == "trunk":
                        vlan_txt = f"Trunk ({ic.allowed_vlans or 'all'})"
                    elif ic.encapsulation_dot1q:
                        vlan_txt = f"dot1Q {ic.encapsulation_dot1q}"
                vals = [
                    dev.hostname,
                    dev.model,
                    ic.name if ic else "-",
                    ip_txt,
                    (ic.subnet_mask or "") if ic else "",
                    dev.default_gateway or "",
                    (ic.ipv6_address or "") if ic else "",
                    vlan_txt,
                ]
                for c, val in enumerate(vals):
                    item = QTableWidgetItem(val)
                    if c in (0, 1, 2):
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.ip_table.setItem(r, c, item)

            self.vlan_table.setRowCount(len(proj.vlans))
            for r, v in enumerate(proj.vlans):
                for c, val in enumerate((str(v.vlan_id), v.name, v.subnet or "-", v.gateway or "-")):
                    self.vlan_table.setItem(r, c, QTableWidgetItem(val))

            self.links_table.setRowCount(len(proj.links))
            for r, lk in enumerate(proj.links):
                for c, val in enumerate(
                    (lk.source_device, lk.source_port, lk.target_device, lk.target_port, lk.cable_type.value, lk.dce_device or "-")
                ):
                    self.links_table.setItem(r, c, QTableWidgetItem(val))
        finally:
            self._updating_tables = False
            for tbl in (self.ip_table, self.vlan_table, self.links_table):
                tbl.setUpdatesEnabled(True)

    def _on_ip_table_edited(self, item: QTableWidgetItem) -> None:
        if self._updating_tables or not self.project:
            return
        r = item.row()
        c = item.column()
        host_item = self.ip_table.item(r, 0)
        iface_item = self.ip_table.item(r, 2)
        if not host_item or not iface_item:
            return
        dev = self.project.get_device(host_item.text())
        if not dev:
            return
        val = item.text().strip()
        ic = next((i for i in dev.interfaces if i.name == iface_item.text()), None)
        if c == 3 and ic:
            if val.upper() == "DHCP":
                ic.dhcp_client = True
                ic.ip_address = None
                dev.dhcp_enabled = True
            else:
                ic.dhcp_client = False
                ic.ip_address = val or None
        elif c == 4 and ic:
            ic.subnet_mask = val or None
        elif c == 5:
            dev.default_gateway = val or None
        elif c == 6 and ic:
            ic.ipv6_address = val or None
        self._schedule_save()
        self.canvas.refresh_device(dev.hostname)

    def _refresh_learning_tables(self) -> None:
        proj = self.project
        if not proj:
            return
        steps = proj.learning_steps
        self.bottom_learning_table.setUpdatesEnabled(False)
        self.cfg_steps_table.setUpdatesEnabled(False)
        try:
            self.bottom_learning_table.setRowCount(len(steps))
            self.cfg_steps_table.setRowCount(len(steps))
            for r, st in enumerate(steps):
                exp = st.explanation_km if self.translator.lang == "km" else st.explanation_en
                self.bottom_learning_table.setItem(r, 0, QTableWidgetItem(str(st.step_number)))
                self.bottom_learning_table.setItem(r, 1, QTableWidgetItem(st.device))
                self.bottom_learning_table.setItem(r, 2, QTableWidgetItem(st.command))
                self.bottom_learning_table.setItem(r, 3, QTableWidgetItem(exp))

                self.cfg_steps_table.setItem(r, 0, QTableWidgetItem(f"[{st.device}] {st.command}"))
                self.cfg_steps_table.setItem(r, 1, QTableWidgetItem(st.explanation_en))
                self.cfg_steps_table.setItem(r, 2, QTableWidgetItem(st.explanation_km))
            self.cfg_steps_table.resizeRowsToContents()
        finally:
            self.bottom_learning_table.setUpdatesEnabled(True)
            self.cfg_steps_table.setUpdatesEnabled(True)

    def _refresh_validation_view(self) -> None:
        proj = self.project
        rep = proj.validation_report if proj else None
        if rep is None:
            self.val_static_status.setText("Pending")
            self.val_pkt_status.setText("Not Exported")
            self.val_sim_status.setText("Not Executed")
            self.val_findings_table.setRowCount(0)
            self.val_autofix_box.clear()
            return

        self.val_static_status.setText(
            f"{'PASSED' if rep.static_passed else 'FAILED'} ({rep.pass_count} OK, {rep.warning_count} Warn, {rep.error_count} Err)"
        )
        self.val_pkt_status.setText(
            "VERIFIED (.pkt EAX OK)"
            if rep.pkt_audit_passed is True
            else ("FAILED" if rep.pkt_audit_passed is False else "Export .pkt to Audit")
        )
        self.val_sim_status.setText(
            "VERIFIED (Live PT)"
            if rep.simulator_passed is True
            else ("FAILED (Live PT)" if rep.simulator_passed is False else "Not Connected (Static Only)")
        )

        self.val_findings_table.setRowCount(len(rep.findings))
        sev_colors = {
            ValidationSeverity.PASS: QColor("#10B981"),
            ValidationSeverity.INFO: QColor("#3B82F6"),
            ValidationSeverity.WARNING: QColor("#F59E0B"),
            ValidationSeverity.ERROR: QColor("#EF4444"),
        }
        bold_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
        for r, f in enumerate(rep.findings):
            msg = f.message_km if (self.translator.lang == "km" and f.message_km) else f.message_en
            sev_item = QTableWidgetItem(f.severity.value.upper())
            sev_item.setForeground(sev_colors.get(f.severity, QColor("#14263D")))
            sev_item.setFont(bold_font)
            self.val_findings_table.setItem(r, 0, sev_item)
            self.val_findings_table.setItem(r, 1, QTableWidgetItem(f.source.value))
            self.val_findings_table.setItem(r, 2, QTableWidgetItem(f.category))
            self.val_findings_table.setItem(r, 3, QTableWidgetItem(f.device or "-"))
            self.val_findings_table.setItem(r, 4, QTableWidgetItem(msg))
        self.val_findings_table.resizeRowsToContents()

        notes = []
        if rep.auto_fixes_applied:
            notes.append("Auto-Fixes Applied:\n" + "\n".join(f"• {x}" for x in rep.auto_fixes_applied))
        if rep.simulator_note:
            notes.append(f"Simulator Note: {rep.simulator_note}")
        self.val_autofix_box.setPlainText("\n\n".join(notes))

    def _on_canvas_device_selected(self, hostname: str) -> None:
        self._on_device_selected(hostname, center=False)

    def _on_canvas_device_double_clicked(self, hostname: str) -> None:
        self._on_device_selected(hostname, center=False)
        self.nav_list.setCurrentRow(PAGE_CONFIG)

    def _on_device_selected(self, hostname: str, *, center: bool = False) -> None:
        if not self.project:
            return
        dev = self.project.get_device(hostname)
        if not dev:
            return
        self.selected_device_name = dev.hostname
        self.canvas.select_device(dev.hostname, center=center)

        self.prop_hostname.setText(dev.hostname)
        self.prop_type.setText(dev.device_type.value)
        idx = self.prop_model.findData(dev.model)
        if idx >= 0:
            self.prop_model.setCurrentIndex(idx)
        self.prop_gw.setText(dev.default_gateway or "")
        self.prop_dns.setText(dev.dns_server or "")
        self.prop_dhcp.setChecked(dev.dhcp_enabled)
        self.prop_modules.setText(", ".join(dev.modules) if dev.modules else "None")
        self.prop_ifaces_list.clear()
        for ic in dev.interfaces:
            extra = ic.ip_address or (f"VLAN {ic.access_vlan}" if ic.access_vlan else (ic.switchport_mode or "up"))
            self.prop_ifaces_list.addItem(f"{ic.name}: {extra}")

        lines = self.project.device_configs.get(dev.hostname, ["! No configuration generated yet. Click Configure."])
        text = "\n".join(lines)
        self.bottom_cli_label.setText(f"Cisco CLI — {dev.hostname} ({dev.model})")
        self.bottom_cli_view.setPlainText(text)
        c_idx = self.cfg_device_combo.findText(dev.hostname)
        if c_idx >= 0:
            self.cfg_device_combo.blockSignals(True)
            self.cfg_device_combo.setCurrentIndex(c_idx)
            self.cfg_device_combo.blockSignals(False)
            self.cfg_editor.setPlainText(text)

    def _on_sidebar_device_clicked(self, item: QListWidgetItem) -> None:
        hostname = item.text().split("  [", 1)[0].strip()
        self._on_device_selected(hostname, center=True)

    def _on_device_moved(self, hostname: str, x: float, y: float) -> None:
        if self.project:
            self._schedule_save()

    def _apply_device_properties(self) -> None:
        if not self.project or not self.selected_device_name:
            return
        dev = self.project.get_device(self.selected_device_name)
        if not dev:
            return
        old_name = dev.hostname
        new_name = self.prop_hostname.text().strip() or old_name
        dev.hostname = new_name
        dev.model = self.prop_model.currentData() or dev.model
        dev.default_gateway = self.prop_gw.text().strip() or None
        dev.dns_server = self.prop_dns.text().strip() or None
        dev.dhcp_enabled = self.prop_dhcp.isChecked()
        if new_name != old_name:
            for lk in self.project.links:
                if lk.source_device == old_name:
                    lk.source_device = new_name
                if lk.target_device == old_name:
                    lk.target_device = new_name
                if lk.dce_device == old_name:
                    lk.dce_device = new_name
            if old_name in self.project.device_configs:
                self.project.device_configs[new_name] = self.project.device_configs.pop(old_name)
        self.selected_device_name = new_name
        self.pipeline.generate_configurations(self.project)
        self._refresh_all_project_views()
        self.log(f"Updated properties for {new_name}.")
        self._show_toast(f"Updated properties for {new_name}", kind="success")

    def _load_selected_device_config_editor(self, hostname: str) -> None:
        if not self.project or not hostname:
            return
        lines = self.project.device_configs.get(hostname, [])
        self.cfg_editor.setPlainText("\n".join(lines))

    def _save_manual_config_edits(self) -> None:
        if not self.project:
            return
        hostname = self.cfg_device_combo.currentText()
        if not hostname:
            return
        lines = self.cfg_editor.toPlainText().splitlines()
        self.project.device_configs[hostname] = lines
        self._schedule_save()
        self.bottom_cli_view.setPlainText("\n".join(lines))
        self.log(f"Saved manual Cisco IOS configuration edits for {hostname}.")
        self._show_toast(f"Saved CLI edits for {hostname}", kind="success")

    def _copy_current_cli(self) -> None:
        if not self.project or not self.selected_device_name:
            self._show_toast("Select a device first to copy its CLI script.", kind="warning")
            return
        lines = self.project.device_configs.get(self.selected_device_name, [])
        script = CiscoConfigEngine.format_cli_script(lines)
        QApplication.clipboard().setText(script)
        self.log(f"Copied executable CLI script for {self.selected_device_name} to clipboard.")
        self._show_toast(f"Copied {self.selected_device_name} CLI to clipboard", kind="success")

    def _resolve_selected_issue(self) -> None:
        if not self.project:
            return
        row = self.issues_list.currentRow()
        if 0 <= row < len(self.project.analysis_issues):
            self.project.analysis_issues[row].resolved = True
            self.pipeline.db.save_project(self.project)
            self._refresh_all_project_views()

    # ------------------------------------------------------------------ #
    # Topology Canvas Helpers & Quick Exports
    # ------------------------------------------------------------------ #
    def _auto_layout_topology(self) -> None:
        if not self.project:
            return
        self.pipeline.build_topology(self.project, preserve_positions=False)
        self._refresh_all_project_views()

    def _dialog_add_device(self) -> None:
        if not self.project:
            self.project = ExerciseProject(name="Manual Topology")
        dlg = AddDeviceDialog(self)
        if dlg.exec() == AddDeviceDialog.DialogCode.Accepted:
            dev = dlg.build_device()
            self.project.devices.append(dev)
            self.pipeline.build_topology(self.project, preserve_positions=True)
            self.pipeline.generate_configurations(self.project)
            self._refresh_all_project_views()
            self.log(f"Added device {dev.hostname} ({dev.model}).")

    def _dialog_add_link(self) -> None:
        if not self.project or len(self.project.devices) < 2:
            QMessageBox.information(self, "Need Two Devices", "Add at least two devices before creating a link.")
            return
        dlg = AddLinkDialog(self.project, self)
        if dlg.exec() == AddLinkDialog.DialogCode.Accepted:
            lk = dlg.build_link()
            self.project.links.append(lk)
            self.pipeline.build_topology(self.project, preserve_positions=True)
            self.pipeline.generate_configurations(self.project)
            self._refresh_all_project_views()
            self.log(f"Connected {lk.source_device} <-> {lk.target_device}.")

    def _quick_export_png(self) -> None:
        if not self.project:
            self._show_toast("No active topology to export yet.", kind="warning")
            return
        fp, _ = QFileDialog.getSaveFileName(self, "Save Topology PNG", str(EXPORTS_ROOT / "network_topology.png"), "PNG (*.png)")
        if not fp:
            return

        def done(_res) -> None:
            self.log(f"Exported topology diagram: {fp}")
            self._show_toast(f"Saved {Path(fp).name}", kind="success")

        self._start_worker(
            self.pipeline.exporter.export_topology_png,
            done,
            self.project,
            fp,
            busy_label="Exporting topology PNG...",
        )

    def _quick_export_xlsx(self) -> None:
        if not self.project:
            self._show_toast("No active project to export yet.", kind="warning")
            return
        fp, _ = QFileDialog.getSaveFileName(self, "Save IP Address Table", str(EXPORTS_ROOT / "ip_address_table.xlsx"), "Excel (*.xlsx)")
        if not fp:
            return

        def done(_res) -> None:
            self.log(f"Exported IP address workbook: {fp}")
            self._show_toast(f"Saved {Path(fp).name}", kind="success")

        self._start_worker(
            self.pipeline.exporter.export_ip_table_xlsx,
            done,
            self.project,
            fp,
            busy_label="Exporting Excel workbook...",
        )

    def _quick_export_validation_pdf(self) -> None:
        if not self.project:
            self._show_toast("No active validation report to export yet.", kind="warning")
            return
        fp, _ = QFileDialog.getSaveFileName(self, "Save Validation Report PDF", str(EXPORTS_ROOT / "validation_report.pdf"), "PDF (*.pdf)")
        if not fp:
            return

        def done(_res) -> None:
            self.log(f"Exported validation report PDF: {fp}")
            self._show_toast(f"Saved {Path(fp).name}", kind="success")

        self._start_worker(
            self.pipeline.exporter.export_validation_pdf,
            done,
            self.project,
            fp,
            busy_label="Exporting validation PDF...",
        )

    # ------------------------------------------------------------------ #
    # Exercise File & Built-in Sample Handlers
    # ------------------------------------------------------------------ #
    def _browse_exercise_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Cisco Exercise Files",
            "",
            "Exercise Files (*.pdf *.docx *.png *.jpg *.jpeg *.txt *.md *.pkt);;All Files (*.*)",
        )
        for fp in files:
            if fp not in self.uploaded_files:
                self.uploaded_files.append(fp)
        self._refresh_uploaded_files_lists()

    def _clear_exercise_files(self) -> None:
        self.uploaded_files.clear()
        self._refresh_uploaded_files_lists()

    def _refresh_uploaded_files_lists(self) -> None:
        self.upload_files_list.clear()
        self.sidebar_files_list.clear()
        for fp in self.uploaded_files:
            p = Path(fp)
            name = p.name
            if p.suffix.lower() == ".pdf":
                pdf_icon = make_icon("file_pdf", "#EF4444", 15)
                self.upload_files_list.addItem(QListWidgetItem(pdf_icon, f"{name}  ({fp})"))
                self.sidebar_files_list.addItem(QListWidgetItem(pdf_icon, name))
            else:
                self.upload_files_list.addItem(f"{name}  ({fp})")
                self.sidebar_files_list.addItem(name)
        self.lbl_files_count.setText(str(len(self.uploaded_files)))

    def _load_sample_exercise(self, sample_key: str) -> None:
        info = SAMPLE_EXERCISES.get(sample_key)
        if not info:
            return
        self.project_name_edit.setText(info["title"])
        self.prompt_edit.setPlainText(info["text"])
        self.nav_list.setCurrentRow(1)
        self.log(f"Loaded sample exercise: {info['title']}")
        self._show_toast("Sample lab loaded — click 'Run Full Pipeline' to build", kind="info", duration_ms=3200)

    def _on_sample_combo_selected(self) -> None:
        key = self.sample_combo.currentData()
        if key:
            self._load_sample_exercise(key)

    # ------------------------------------------------------------------ #
    # Dashboard, History, Settings, Theme & Translations
    # ------------------------------------------------------------------ #
    def refresh_dashboard(self, *, async_probe: bool = False) -> None:
        self._dashboard_dirty = False
        stats = self.pipeline.db.stats()
        for k, lbl in self.kpi_labels.items():
            lbl.setText(str(stats.get(k, 0)))

        pt_info = self.pipeline.pt_manager.pt_info
        self.dash_pt_summary.setText(pt_info.summary())
        target_pill_name = (
            "StatusPillOk"
            if (getattr(pt_info, "installed", False) or pt_info.install_dir)
            else "StatusPillWarn"
        )
        self.dash_pt_pill.setText(
            f"PT {pt_info.version or 'Detected'}" if target_pill_name == "StatusPillOk" else "Offline PKT Mode"
        )
        if self.dash_pt_pill.objectName() != target_pill_name:
            self.dash_pt_pill.setObjectName(target_pill_name)
            self.dash_pt_pill.style().unpolish(self.dash_pt_pill)
            self.dash_pt_pill.style().polish(self.dash_pt_pill)

        # Render adapters immediately without blocking the GUI thread on TCP probe
        self._populate_adapters_table(self.pipeline.pt_manager.adapter_statuses(probe_ipc=False))
        if async_probe:
            self._probe_ipc_async()

    def _populate_adapters_table(self, adapters: list[dict[str, object]]) -> None:
        self.dash_adapters_table.setUpdatesEnabled(False)
        try:
            self.dash_adapters_table.setRowCount(len(adapters))
            bold_font = QFont("Segoe UI", 9, QFont.Weight.Bold)
            for r, ad in enumerate(adapters):
                self.dash_adapters_table.setItem(r, 0, QTableWidgetItem(str(ad["name"])))
                st_item = QTableWidgetItem("● Available" if ad["available"] else "○ Inactive")
                st_item.setForeground(QColor("#10B981") if ad["available"] else QColor("#F59E0B"))
                st_item.setFont(bold_font)
                self.dash_adapters_table.setItem(r, 1, st_item)
                self.dash_adapters_table.setItem(r, 2, QTableWidgetItem(str(ad["role"])))
        finally:
            self.dash_adapters_table.setUpdatesEnabled(True)

    def _probe_ipc_async(self) -> None:
        now = time.monotonic()
        if (now - self._last_ipc_probe_ts) < 10.0:
            return
        if self._ipc_probe_worker is not None and self._ipc_probe_worker.isRunning():
            return
        self._last_ipc_probe_ts = now
        worker = PipelineWorker(lambda: self.pipeline.pt_manager.adapter_statuses(probe_ipc=True))

        def _done(adapters) -> None:
            self._populate_adapters_table(adapters)

        def _cleanup() -> None:
            if self._ipc_probe_worker is worker:
                self._ipc_probe_worker = None
            worker.deleteLater()

        worker.succeeded.connect(_done)
        worker.finished.connect(_cleanup)
        self._ipc_probe_worker = worker
        worker.start()

    def refresh_history(self, *, force_reload: bool = True) -> None:
        if force_reload or self._history_dirty or self._cached_history_rows is None:
            self._cached_history_rows = self.pipeline.db.list_projects()
            self._history_dirty = False
        query = self.history_search.text().strip().lower() if hasattr(self, "history_search") else ""
        rows = self._cached_history_rows
        if query:
            rows = [r for r in rows if query in r["name"].lower()]
        self.history_table.setUpdatesEnabled(False)
        try:
            self.history_table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                vals = [
                    row["id"],
                    row["name"],
                    row["mode"],
                    str(row["device_count"]),
                    row["validation_status"].upper(),
                    row["ai_provider"],
                    row["updated_at"][:19].replace("T", " "),
                ]
                for c, v in enumerate(vals):
                    self.history_table.setItem(r, c, QTableWidgetItem(v))
        finally:
            self.history_table.setUpdatesEnabled(True)

    def _open_selected_history(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            return
        pid = self.history_table.item(row, 0).text()
        loaded = self.pipeline.db.load_project(pid)
        if loaded:
            self.project = loaded
            self._refresh_all_project_views()
            self.nav_list.setCurrentRow(2)
            self.log(f"Loaded project '{loaded.name}' from SQLite history.")

    def _open_selected_export_folder(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            return
        pid = self.history_table.item(row, 0).text()
        loaded = self.pipeline.db.load_project(pid)
        if loaded and loaded.export_paths:
            any_path = next(iter(loaded.export_paths.values()))
            folder = str(Path(any_path).parent)
            if Path(folder).exists():
                os.startfile(folder)
                return
        os.startfile(str(EXPORTS_ROOT))

    def _delete_selected_history(self) -> None:
        row = self.history_table.currentRow()
        if row < 0:
            return
        pid = self.history_table.item(row, 0).text()
        self.pipeline.db.delete_project(pid)
        self._history_dirty = True
        self._dashboard_dirty = True
        self.refresh_history(force_reload=True)
        self._show_toast("Project deleted from history", kind="info")

    def refresh_settings_ui(self) -> None:
        t_idx = self.set_theme_combo.findData(self.current_theme)
        if t_idx >= 0:
            self.set_theme_combo.setCurrentIndex(t_idx)
        l_idx = self.set_lang_combo.findData(self.translator.lang)
        if l_idx >= 0:
            self.set_lang_combo.setCurrentIndex(l_idx)
        self.set_pt_dir.setText(self.pipeline.pt_manager.pt_info.install_dir)
        self.set_pt_status.setText(self.pipeline.pt_manager.pt_info.summary())
        p_idx = self.set_provider_combo.findData(self.pipeline.db.get_setting("ai_provider", "offline"))
        if p_idx >= 0:
            self.set_provider_combo.setCurrentIndex(p_idx)
        self.set_ai_model.setText(self.pipeline.db.get_setting("ai_model", "") or "")
        th_idx = self.set_thinking_combo.findData(
            self.pipeline.db.get_setting("gemini_thinking_level", "high")
        )
        if th_idx >= 0:
            self.set_thinking_combo.setCurrentIndex(th_idx)
        self.set_openrouter_url.setText(
            self.pipeline.db.get_setting("openrouter_url", DEFAULT_BASE_URLS["openrouter"])
        )
        self.set_ollama_url.setText(
            self.pipeline.db.get_setting("ollama_url", DEFAULT_BASE_URLS["ollama"])
        )
        for pid, le in self.key_edits.items():
            masked = self.pipeline.credentials.masked_key(pid)
            src = self.pipeline.credentials.key_source(pid)
            le.clear()
            if masked:
                origin = "ENV" if src == "env" else "Windows Credential Manager"
                le.setPlaceholderText(f"Saved in {origin} ({masked}) — type to replace")
            else:
                le.setPlaceholderText("Stored securely in Windows Credential Manager")
        self._update_quick_key_badge()

    def _browse_pt_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Cisco Packet Tracer Install Folder")
        if chosen:
            self.set_pt_dir.setText(chosen)
            self._redetect_packet_tracer()

    def _redetect_packet_tracer(self) -> None:
        custom = self.set_pt_dir.text().strip() or None

        def done(info) -> None:
            self.set_pt_status.setText(info.summary())
            self.status_pt_label.setText(info.summary())
            self.refresh_dashboard(async_probe=True)
            self.log(f"Packet Tracer detection refreshed: {info.summary()}")
            self._show_toast("Packet Tracer detection updated", kind="success")

        self._start_worker(
            self.pipeline.pt_manager.refresh_detection,
            done,
            custom,
            busy_label="Detecting Cisco Packet Tracer...",
        )

    def _test_ai_connection(self) -> None:
        pid = self.set_provider_combo.currentData()
        if pid == "offline":
            self._show_toast("Offline Deterministic Cisco Analyzer is built-in and ready", kind="success")
            return
        if pid in self.key_edits and self.key_edits[pid].text().strip():
            self.pipeline.credentials.set_api_key(pid, self.key_edits[pid].text().strip())
        provider = self.pipeline.ai_registry.create(
            pid,
            model=self.set_ai_model.text().strip() or None,
            base_url=(
                self.set_ollama_url.text().strip()
                if pid == "ollama"
                else (self.set_openrouter_url.text().strip() if pid == "openrouter" else None)
            ),
            thinking_level=self.set_thinking_combo.currentData() if pid == "gemini" else None,
        )
        if provider is None:
            return

        def done(result) -> None:
            ok, msg = result
            if ok:
                self._show_toast(f"Connected: {msg}", kind="success", duration_ms=3500)
            else:
                QMessageBox.warning(self, "Connection Failed", msg)

        self._start_worker(provider.test_connection, done, busy_label=f"Testing {pid} connection...")

    def _save_settings(self) -> None:
        theme = self.set_theme_combo.currentData()
        lang = self.set_lang_combo.currentData()
        prov = self.set_provider_combo.currentData()
        self.pipeline.db.set_setting("theme", theme)
        self.pipeline.db.set_setting("language", lang)
        self.pipeline.db.set_setting("ai_provider", prov)
        self.pipeline.db.set_setting("ai_model", self.set_ai_model.text().strip())
        if prov and self.set_ai_model.text().strip():
            self.pipeline.db.set_setting(f"ai_model_{prov}", self.set_ai_model.text().strip())
        self.pipeline.db.set_setting(
            "gemini_thinking_level",
            str(self.set_thinking_combo.currentData() or "high"),
        )
        self.pipeline.db.set_setting("openrouter_url", self.set_openrouter_url.text().strip())
        self.pipeline.db.set_setting("ollama_url", self.set_ollama_url.text().strip())
        self.pipeline.db.set_setting("pt_install_dir", self.set_pt_dir.text().strip())

        for pid, le in self.key_edits.items():
            txt = le.text().strip()
            if txt:
                self.pipeline.credentials.set_api_key(pid, txt)

        self.apply_theme(theme)
        self.translator.set_language(lang)
        self.apply_translations()
        p_idx = self.provider_quick_combo.findData(prov)
        if p_idx >= 0:
            self.provider_quick_combo.setCurrentIndex(p_idx)
        self.refresh_settings_ui()
        self.log("Settings and OS credentials saved.")
        self._show_toast("Settings and credentials saved securely", kind="success")

    def _on_nav_changed(self, idx: int) -> None:
        if 0 <= idx < self.pages.count():
            self.pages.setCurrentIndex(idx)
            self._update_nav_icons(idx)
            if idx == PAGE_DASHBOARD and self._dashboard_dirty:
                self.refresh_dashboard(async_probe=True)
            elif idx == PAGE_HISTORY and self._history_dirty:
                self.refresh_history(force_reload=True)

    def _on_mode_changed(self) -> None:
        if self.project:
            self.project.mode = GenerationMode(self.mode_combo.currentData())

    def _on_lang_changed(self) -> None:
        lang = self.lang_combo.currentData()
        self.translator.set_language(lang)
        if self.project:
            self.project.language = lang
        self.setUpdatesEnabled(False)
        try:
            self.apply_translations()
            self._refresh_localized_project_views()
        finally:
            self.setUpdatesEnabled(True)
        QTimer.singleShot(50, lambda l=lang: self.pipeline.db.set_setting("language", l))

    def _toggle_theme(self) -> None:
        new_theme = "dark" if self.current_theme == "light" else "light"
        self.apply_theme(new_theme)
        QTimer.singleShot(50, lambda th=new_theme: self.pipeline.db.set_setting("theme", th))

    def apply_theme(self, theme: str) -> None:
        self.current_theme = theme
        is_dark = theme == "dark"
        self.setUpdatesEnabled(False)
        try:
            self.setStyleSheet(get_theme_stylesheet(theme))
            self.canvas.set_dark_mode(is_dark)

            # Refresh stroke colors on themed buttons (cached icons)
            icon_col = "#CBD5E1" if is_dark else "#334155"
            for btn, icon_name in self._theme_icon_buttons:
                btn.setIcon(make_icon(icon_name, icon_col, 15))

            self.theme_btn.setIcon(
                make_icon("sun" if is_dark else "moon", "#FBBF24" if is_dark else "#334155", 15)
            )
            self.theme_btn.setText(
                self.translator.t("theme_light") if is_dark else self.translator.t("theme_dark")
            )
            self._refresh_ai_answer_view()
        finally:
            self.setUpdatesEnabled(True)

    def apply_translations(self) -> None:
        t = self.translator.t
        self.setWindowTitle(t("app_title"))
        for idx, key in enumerate(self.nav_keys):
            self.nav_list.item(idx).setText(t(key))
        self.btn_analyze.setText(_esc_amp(t("btn_analyze")))
        self.btn_build.setText(_esc_amp(t("btn_build")))
        self.btn_configure.setText(_esc_amp(t("btn_configure")))
        self.btn_validate.setText(_esc_amp(t("btn_validate")))
        self.btn_save_pkt.setText(_esc_amp(t("btn_save_pkt")))
        self.btn_export.setText(_esc_amp(t("btn_export_pkt")))
        self.btn_open_pt.setText(_esc_amp(t("btn_open_pt")))

        self.mode_combo.setItemText(0, t("mode_auto_solve"))
        self.mode_combo.setItemText(1, t("mode_practice"))
        self.mode_combo.setItemText(2, t("mode_step_by_step"))

        self.lbl_sidebar_workspace.setText(t("sidebar_workspace"))
        self.lbl_sidebar_files.setText(t("sidebar_files"))
        self.lbl_sidebar_devices.setText(t("sidebar_devices"))

        self.right_sidebar.setTabText(0, _esc_amp(t("right_analysis")))
        self.right_sidebar.setTabText(1, _esc_amp(t("right_properties")))
        self.bottom_panel.setTabText(0, _esc_amp(t("bottom_cli")))
        self.bottom_panel.setTabText(1, _esc_amp(t("bottom_logs")))
        self.bottom_panel.setTabText(2, _esc_amp(t("bottom_learning")))

        self.lbl_dash_title.setText(t("dash_welcome"))
        self.lbl_dash_sub.setText(t("dash_subtitle"))
        self.btn_hero_new.setText(_esc_amp(t("dash_cta_new")))
        self.btn_hero_topo.setText(_esc_amp(t("dash_cta_topology")))
        for i18n_key, cap_lbl in self.kpi_captions.items():
            cap_lbl.setText(t(i18n_key))
        if self.lbl_templates_title:
            self.lbl_templates_title.setText(t("dash_templates"))
        if self.lbl_templates_sub:
            self.lbl_templates_sub.setText(t("dash_templates_sub"))
        if self.lbl_pt_env_title:
            self.lbl_pt_env_title.setText(t("dash_pt_env"))

        self.lbl_upload_title.setText(t("upload_title"))
        self.lbl_upload_hint.setText(t("upload_hint"))
        self.lbl_drop_hint.setText(t("upload_drop_hint"))
        self.btn_add_files.setText(_esc_amp(t("upload_add_files")))
        self.btn_clear_files.setText(_esc_amp(t("upload_clear_files")))
        self.btn_quick_api_key.setText(_esc_amp(t("btn_api_key")))
        self.btn_run_all.setText(_esc_amp(t("btn_run_all")))
        self.lbl_answer_title.setText(t("ai_answer_title"))
        self.lbl_answer_sub.setText(t("ai_answer_sub"))
        self._update_quick_key_badge()
        self.prompt_edit.setPlaceholderText(t("prompt_placeholder"))
        self.theme_btn.setText(
            _esc_amp(t("theme_light") if self.current_theme == "dark" else t("theme_dark"))
        )

    def log(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_console.appendPlainText(f"[{ts}] {message}")
