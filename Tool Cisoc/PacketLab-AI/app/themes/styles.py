"""Modern Light and Dark PySide6 QSS themes for PacketLab AI.

Design system preserving the official PacketLab AI engineering palette
(Deep Navy #0F1B2D, Royal Blue #2563EB / #2878D0, Emerald #10B981, Amber #E9A23B)
with clean surface elevation, crisp typography (English & Khmer), slim scrollbars,
and full Dark Mode contrast coverage.
"""

from __future__ import annotations

import sys
from pathlib import Path

_FONT_STACK = '"Segoe UI", "Khmer OS Siemreap", "Khmer UI", "Leelawadee UI", sans-serif'
_MONO_STACK = '"Cascadia Code", "Consolas", "Courier New", monospace'


def _asset_url(filename: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    for cand in (base / "app" / "assets" / filename, Path(__file__).resolve().parents[1] / "assets" / filename):
        if cand.exists():
            return cand.as_posix()
    return ""


def _build_theme(p: dict[str, str]) -> str:
    chevron_path = _asset_url(p["chevron_asset"])
    check_path = _asset_url("check_white.png")
    chevron_rule = (
        f'QComboBox::down-arrow {{ image: url("{chevron_path}"); width: 11px; height: 11px; }}'
        if chevron_path
        else ""
    )
    check_rule = (
        f'QCheckBox::indicator:checked {{ background-color: {p["accent"]}; border-color: {p["accent"]}; image: url("{check_path}"); }}'
        if check_path
        else f'QCheckBox::indicator:checked {{ background-color: {p["accent"]}; border-color: {p["accent"]}; }}'
    )
    return f"""
/* ==================== Global Base ==================== */
QMainWindow, QDialog {{
    background-color: {p["bg_app"]};
    color: {p["text_primary"]};
    font-family: {_FONT_STACK};
    font-size: 13px;
}}

QLabel, QCheckBox, QRadioButton, QGroupBox, QPushButton, QLineEdit, QComboBox,
QTextEdit, QListWidget, QTableWidget, QHeaderView, QTabBar, QMenuBar, QMenu, QStatusBar {{
    color: {p["text_primary"]};
    font-family: {_FONT_STACK};
}}

QWidget#CentralRoot, QWidget#ScrollPage, QWidget#PageContainer {{
    background-color: {p["bg_app"]};
}}

QScrollArea {{
    background-color: {p["bg_app"]};
    border: none;
}}

QFrame#ToastBanner {{
    background-color: {p["toast_bg"]};
    color: #FFFFFF;
    border: 1px solid {p["toast_border"]};
    border-radius: 10px;
}}

QLabel#ToastText {{
    color: #FFFFFF;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}

QToolTip {{
    background-color: {p["tooltip_bg"]};
    color: {p["tooltip_fg"]};
    border: 1px solid {p["border"]};
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
}}

/* ==================== Menu Bar & Menus ==================== */
QMenuBar {{
    background-color: {p["header_bg"]};
    color: {p["text_secondary"]};
    border-bottom: 1px solid {p["border_subtle"]};
    padding: 2px 10px;
    font-size: 12px;
}}

QMenuBar::item {{
    background-color: transparent;
    padding: 5px 10px;
    border-radius: 5px;
    color: {p["text_secondary"]};
}}

QMenuBar::item:selected {{
    background-color: {p["hover_subtle"]};
    color: {p["text_primary"]};
}}

QMenu {{
    background-color: {p["bg_card"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 8px;
    padding: 6px;
}}

QMenu::item {{
    padding: 7px 24px 7px 14px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {p["accent"]};
    color: #FFFFFF;
}}

QMenu::separator {{
    height: 1px;
    background-color: {p["border_subtle"]};
    margin: 5px 8px;
}}

/* ==================== Top Header Toolbar ==================== */
QToolBar#MainToolbar {{
    background-color: {p["header_bg"]};
    border: none;
    border-bottom: 1px solid {p["border"]};
    spacing: 6px;
    padding: 8px 14px;
}}

QToolBar#MainToolbar::separator {{
    background-color: {p["border"]};
    width: 1px;
    margin: 6px 6px;
}}

QLabel#BrandTitle {{
    color: {p["text_primary"]};
    font-size: 15px;
    font-weight: 700;
    padding-left: 2px;
    padding-right: 4px;
}}

QLabel#BrandBadge {{
    background-color: {p["accent_soft"]};
    color: {p["accent_text"]};
    border: 1px solid {p["accent_border"]};
    border-radius: 10px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
}}

QToolBar#MainToolbar QPushButton {{
    background-color: {p["btn_subtle_bg"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 7px;
    padding: 6px 11px;
    font-size: 12px;
    font-weight: 600;
}}

QToolBar#MainToolbar QPushButton:hover {{
    background-color: {p["hover_subtle"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

QToolBar#MainToolbar QPushButton:pressed {{
    background-color: {p["accent_soft"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

QToolBar#MainToolbar QPushButton#PrimaryExportBtn {{
    background-color: {p["accent"]};
    color: #FFFFFF;
    border: 1px solid {p["accent"]};
    padding: 6px 13px;
}}

QToolBar#MainToolbar QPushButton#PrimaryExportBtn:hover {{
    background-color: {p["accent_hover"]};
    border-color: {p["accent_hover"]};
    color: #FFFFFF;
}}

QToolBar#MainToolbar QPushButton#PrimaryExportBtn:pressed {{
    background-color: {p["accent_pressed"]};
    border-color: {p["accent_pressed"]};
    color: #FFFFFF;
}}

QToolBar#MainToolbar QPushButton#PanelToggleBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    padding: 6px 8px;
    color: {p["text_secondary"]};
}}

QToolBar#MainToolbar QPushButton#PanelToggleBtn:hover {{
    background-color: {p["hover_subtle"]};
    border-color: {p["border"]};
    color: {p["text_primary"]};
}}

QToolBar#MainToolbar QPushButton#PanelToggleBtn:checked {{
    background-color: {p["accent_soft"]};
    border-color: {p["accent_border"]};
    color: {p["accent_text"]};
}}

QToolBar#MainToolbar QComboBox {{
    background-color: {p["bg_input"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 600;
    min-width: 96px;
}}

QToolBar#MainToolbar QComboBox:hover {{
    border-color: {p["accent"]};
}}

/* ==================== Left Navigation Sidebar ==================== */
QFrame#LeftSidebar {{
    background-color: {p["sidebar_bg"]};
    border-right: 1px solid {p["sidebar_border"]};
}}

QLabel#SidebarSection {{
    color: {p["sidebar_muted"]};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.8px;
    padding: 6px 8px 2px 8px;
}}

QLabel#SidebarCountBadge {{
    background-color: {p["sidebar_badge_bg"]};
    color: {p["sidebar_text"]};
    border-radius: 9px;
    padding: 1px 7px;
    font-size: 10px;
    font-weight: 700;
}}

QFrame#SidebarDivider {{
    background-color: {p["sidebar_border"]};
    max-height: 1px;
    margin: 4px 8px;
}}

QListWidget#NavList {{
    background-color: transparent;
    border: none;
    color: {p["sidebar_text"]};
    outline: none;
    padding: 0px;
}}

QListWidget#NavList::item {{
    padding: 9px 12px;
    border-radius: 8px;
    margin: 1px 2px;
    color: {p["sidebar_text"]};
    border-left: 3px solid transparent;
    font-size: 13px;
    font-weight: 500;
}}

QListWidget#NavList::item:selected {{
    background-color: {p["sidebar_active_bg"]};
    color: #FFFFFF;
    font-weight: 600;
    border-left: 3px solid #3B82F6;
}}

QListWidget#NavList::item:hover:!selected {{
    background-color: {p["sidebar_hover_bg"]};
    color: #FFFFFF;
}}

QListWidget#SidebarSubList {{
    background-color: {p["sidebar_sub_bg"]};
    border: 1px solid {p["sidebar_border"]};
    border-radius: 8px;
    color: {p["sidebar_text"]};
    padding: 4px;
    outline: none;
}}

QListWidget#SidebarSubList::item {{
    padding: 6px 8px;
    border-radius: 6px;
    color: {p["sidebar_text"]};
    font-size: 12px;
}}

QListWidget#SidebarSubList::item:hover:!selected {{
    background-color: {p["sidebar_hover_bg"]};
}}

QListWidget#SidebarSubList::item:selected {{
    background-color: {p["accent"]};
    color: #FFFFFF;
    font-weight: 600;
}}

/* ==================== Typography & Headers ==================== */
QLabel#PageTitle {{
    color: {p["text_primary"]};
    font-size: 20px;
    font-weight: 700;
}}

QLabel#PageSubtitle {{
    color: {p["text_secondary"]};
    font-size: 13px;
}}

QLabel#CardTitle {{
    color: {p["text_primary"]};
    font-size: 14px;
    font-weight: 700;
}}

QLabel#CardSubtitle, QLabel#MutedLabel {{
    color: {p["text_secondary"]};
    font-size: 12px;
}}

QLabel#KpiValue {{
    color: {p["text_primary"]};
    font-size: 26px;
    font-weight: 700;
}}

QLabel#KpiCaption {{
    color: {p["text_secondary"]};
    font-size: 12px;
    font-weight: 600;
}}

/* ==================== Hero Banner & Modern Cards ==================== */
QFrame#HeroBanner {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0F2342, stop:0.55 #1B3B6F, stop:1 #2563EB);
    border: 1px solid #2A4B7C;
    border-radius: 14px;
}}

QLabel#HeroTitle {{
    color: #FFFFFF;
    font-size: 21px;
    font-weight: 700;
    background: transparent;
}}

QLabel#HeroSubtitle {{
    color: #CFE0F7;
    font-size: 13px;
    background: transparent;
}}

QPushButton#HeroPrimaryBtn {{
    background-color: #FFFFFF;
    color: #0F2342;
    border: none;
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 700;
}}

QPushButton#HeroPrimaryBtn:hover {{
    background-color: #EFF6FF;
}}

QPushButton#HeroPrimaryBtn:pressed {{
    background-color: #DBEAFE;
    color: #0F2342;
}}

QPushButton#HeroSecondaryBtn {{
    background-color: rgba(255, 255, 255, 0.14);
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 0.30);
    border-radius: 8px;
    padding: 9px 16px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#HeroSecondaryBtn:hover {{
    background-color: rgba(255, 255, 255, 0.24);
}}

QPushButton#HeroSecondaryBtn:pressed {{
    background-color: rgba(255, 255, 255, 0.32);
    color: #FFFFFF;
}}

QFrame#Card, QFrame#KpiCard, QFrame#StatusCard, QFrame#ToolbarCard, QFrame#PktResultCard {{
    background-color: {p["bg_card"]};
    border: 1px solid {p["border"]};
    border-radius: 12px;
}}

QFrame#PktResultCard {{
    border-left: 4px solid #10B981;
}}

QTextBrowser#AnswerViewer {{
    background-color: {p["bg_card"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 12px;
    padding: 14px 18px;
    selection-background-color: {p["accent"]};
    selection-color: #FFFFFF;
}}

QFrame#ToolbarCard QPushButton {{
    padding: 6px 10px;
    font-size: 12px;
    border-radius: 7px;
}}

QFrame#DropZone {{
    background-color: {p["dropzone_bg"]};
    border: 1.5px dashed {p["accent_border"]};
    border-radius: 12px;
}}

QGroupBox {{
    background-color: {p["bg_card"]};
    border: 1px solid {p["border"]};
    border-radius: 12px;
    margin-top: 10px;
    padding: 16px 14px 14px 14px;
    font-weight: 700;
    color: {p["text_primary"]};
}}

QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: {p["text_primary"]};
    background-color: {p["bg_app"]};
}}

/* Status Pills */
QLabel#StatusPillOk {{
    background-color: {p["ok_soft"]};
    color: {p["ok_text"]};
    border: 1px solid {p["ok_border"]};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel#StatusPillWarn {{
    background-color: {p["warn_soft"]};
    color: {p["warn_text"]};
    border: 1px solid {p["warn_border"]};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

QLabel#StatusPillInfo {{
    background-color: {p["accent_soft"]};
    color: {p["accent_text"]};
    border: 1px solid {p["accent_border"]};
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}

/* ==================== Buttons ==================== */
QPushButton {{
    background-color: {p["btn_default_bg"]};
    color: {p["btn_default_fg"]};
    border: 1px solid {p["btn_default_border"]};
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {p["accent"]};
    border-color: {p["accent"]};
    color: #FFFFFF;
}}

QPushButton:pressed {{
    background-color: {p["accent_pressed"]};
    color: #FFFFFF;
}}

QPushButton:disabled {{
    background-color: {p["btn_disabled_bg"]};
    border-color: {p["btn_disabled_bg"]};
    color: {p["btn_disabled_fg"]};
}}

QPushButton#AccentBtn {{
    background-color: {p["accent"]};
    color: #FFFFFF;
    border: 1px solid {p["accent"]};
}}

QPushButton#AccentBtn:hover {{
    background-color: {p["accent_hover"]};
    border-color: {p["accent_hover"]};
}}

QPushButton#AccentBtn:pressed {{
    background-color: {p["accent_pressed"]};
    border-color: {p["accent_pressed"]};
    color: #FFFFFF;
}}

QPushButton#AmberBtn {{
    background-color: #E9A23B;
    color: #14263D;
    border: 1px solid #D9922B;
}}

QPushButton#AmberBtn:hover {{
    background-color: #D9922B;
    border-color: #C78220;
    color: #14263D;
}}

QPushButton#AmberBtn:pressed {{
    background-color: #C78220;
    border-color: #B47218;
    color: #14263D;
}}

QPushButton#GhostBtn {{
    background-color: {p["btn_subtle_bg"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
}}

QPushButton#GhostBtn:hover {{
    background-color: {p["hover_subtle"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

QPushButton#GhostBtn:pressed {{
    background-color: {p["accent_soft"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

QPushButton#DangerBtn {{
    background-color: {p["danger_soft"]};
    color: {p["danger_text"]};
    border: 1px solid {p["danger_border"]};
}}

QPushButton#DangerBtn:hover {{
    background-color: #DC2626;
    border-color: #DC2626;
    color: #FFFFFF;
}}

QPushButton#DangerBtn:pressed {{
    background-color: #B91C1C;
    border-color: #B91C1C;
    color: #FFFFFF;
}}

QPushButton#SampleLabBtn {{
    background-color: {p["bg_subtle"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 10px;
    padding: 11px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#SampleLabBtn:hover {{
    background-color: {p["accent_soft"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

QPushButton#SampleLabBtn:pressed {{
    background-color: {p["table_sel_bg"]};
    border-color: {p["accent"]};
    color: {p["accent_text"]};
}}

/* ==================== Inputs, Lists & Combos ==================== */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
    background-color: {p["bg_input"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 8px;
    padding: 7px 10px;
    selection-background-color: {p["accent"]};
    selection-color: #FFFFFF;
}}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 1.5px solid {p["accent"]};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    border: none;
    width: 24px;
}}

{chevron_rule}

QComboBox QAbstractItemView {{
    background-color: {p["bg_card"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {p["accent"]};
    selection-color: #FFFFFF;
    outline: none;
}}

QListWidget {{
    background-color: {p["bg_input"]};
    color: {p["text_primary"]};
    border: 1px solid {p["border"]};
    border-radius: 8px;
    padding: 4px;
    outline: none;
}}

QListWidget::item {{
    padding: 6px 8px;
    border-radius: 6px;
    color: {p["text_primary"]};
}}

QListWidget::item:hover:!selected {{
    background-color: {p["hover_subtle"]};
}}

QListWidget::item:selected {{
    background-color: {p["accent_soft"]};
    color: {p["accent_text"]};
    font-weight: 600;
}}

QCheckBox {{
    spacing: 8px;
    color: {p["text_primary"]};
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1.5px solid {p["border_strong"]};
    background-color: {p["bg_input"]};
}}

{check_rule}

QCheckBox::indicator:hover {{
    border-color: {p["accent"]};
}}

/* ==================== CLI & Log Editors ==================== */
QPlainTextEdit#CliEditor {{
    background-color: #0D1522;
    color: #E2EEFB;
    font-family: {_MONO_STACK};
    font-size: 13px;
    border: 1px solid {p["cli_border"]};
    border-radius: 10px;
    padding: 10px;
    selection-background-color: #2563EB;
    selection-color: #FFFFFF;
}}

QPlainTextEdit#LogConsole {{
    background-color: {p["bg_subtle"]};
    color: {p["text_primary"]};
    font-family: {_MONO_STACK};
    font-size: 12px;
    border: 1px solid {p["border"]};
    border-radius: 8px;
    padding: 8px;
}}

/* ==================== Modern Tables ==================== */
QTableWidget, QTableView {{
    background-color: {p["bg_card"]};
    alternate-background-color: {p["table_alt"]};
    color: {p["text_primary"]};
    gridline-color: {p["border_subtle"]};
    border: 1px solid {p["border"]};
    border-radius: 10px;
    selection-background-color: {p["table_sel_bg"]};
    selection-color: {p["table_sel_fg"]};
    outline: none;
}}

QTableWidget::item {{
    padding: 6px 10px;
    border-bottom: 1px solid {p["border_subtle"]};
}}

QHeaderView::section {{
    background-color: {p["table_header_bg"]};
    color: {p["table_header_fg"]};
    padding: 9px 10px;
    border: none;
    border-bottom: 1px solid {p["border"]};
    border-right: 1px solid {p["border_subtle"]};
    font-size: 12px;
    font-weight: 700;
}}

QHeaderView::section:last {{
    border-right: none;
}}

QTableCornerButton::section {{
    background-color: {p["table_header_bg"]};
    border: none;
    border-bottom: 1px solid {p["border"]};
}}

/* ==================== Tabs ==================== */
QTabWidget::pane {{
    border: 1px solid {p["border"]};
    background-color: {p["bg_card"]};
    border-radius: 10px;
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    color: {p["text_secondary"]};
    padding: 8px 14px;
    border: none;
    border-bottom: 2px solid transparent;
    font-size: 12px;
    font-weight: 600;
    margin-right: 2px;
}}

QTabBar::tab:hover:!selected {{
    color: {p["text_primary"]};
    background-color: {p["hover_subtle"]};
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}}

QTabBar::tab:selected {{
    color: {p["accent_text"]};
    border-bottom: 2.5px solid {p["accent"]};
    font-weight: 700;
}}

QTabWidget#RightInspector::pane {{
    border: none;
    border-left: 1px solid {p["border"]};
    border-radius: 0px;
    background-color: {p["bg_card"]};
}}

QTabWidget#BottomPanel::pane {{
    border: none;
    border-top: 1px solid {p["border"]};
    border-radius: 0px;
    background-color: {p["bg_card"]};
}}

/* ==================== Splitters ==================== */
QSplitter::handle {{
    background-color: {p["border_subtle"]};
}}

QSplitter::handle:horizontal {{
    width: 3px;
}}

QSplitter::handle:vertical {{
    height: 3px;
}}

QSplitter::handle:hover {{
    background-color: {p["accent"]};
}}

/* ==================== Progress Bar ==================== */
QProgressBar {{
    background-color: {p["progress_bg"]};
    border: none;
    border-radius: 5px;
    height: 8px;
    text-align: center;
    color: transparent;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563EB, stop:1 #38BDF8);
    border-radius: 5px;
}}

/* ==================== Slim Modern Scrollbars ==================== */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {p["scroll_handle"]};
    border-radius: 4px;
    min-height: 28px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p["scroll_hover"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {p["scroll_handle"]};
    border-radius: 4px;
    min-width: 28px;
}}

QScrollBar::handle:horizontal:hover {{
    background: {p["scroll_hover"]};
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}

/* ==================== Status Bar ==================== */
QStatusBar {{
    background-color: {p["status_bg"]};
    color: {p["status_fg"]};
    border-top: 1px solid {p["border"]};
    min-height: 28px;
}}

QStatusBar::item {{
    border: none;
}}

QStatusBar QLabel {{
    color: {p["status_fg"]};
    font-size: 12px;
    padding: 0 10px;
}}

QMessageBox {{
    background-color: {p["bg_card"]};
    color: {p["text_primary"]};
}}
"""


_LIGHT_PALETTE: dict[str, str] = {
    "bg_app": "#F3F6FA",
    "bg_card": "#FFFFFF",
    "bg_subtle": "#F8FAFC",
    "bg_input": "#FFFFFF",
    "header_bg": "#FFFFFF",
    "dropzone_bg": "#F8FBFF",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "border": "#DCE4EF",
    "border_subtle": "#EBF0F6",
    "border_strong": "#94A3B8",
    "hover_subtle": "#EEF4FC",
    "accent": "#2563EB",
    "accent_hover": "#1D4ED8",
    "accent_pressed": "#1E40AF",
    "accent_soft": "#EFF6FF",
    "accent_text": "#1D4ED8",
    "accent_border": "#BFDBFE",
    "ok_soft": "#ECFDF5",
    "ok_text": "#047857",
    "ok_border": "#A7F3D0",
    "warn_soft": "#FFFBEB",
    "warn_text": "#B45309",
    "warn_border": "#FDE68A",
    "danger_soft": "#FEF2F2",
    "danger_text": "#B91C1C",
    "danger_border": "#FECACA",
    "btn_default_bg": "#1E293B",
    "btn_default_fg": "#FFFFFF",
    "btn_default_border": "#1E293B",
    "btn_subtle_bg": "#F8FAFC",
    "btn_disabled_bg": "#CBD5E1",
    "btn_disabled_fg": "#64748B",
    "sidebar_bg": "#0F1B2D",
    "sidebar_border": "#1D2F4A",
    "sidebar_text": "#D8E4F2",
    "sidebar_muted": "#7C95B4",
    "sidebar_active_bg": "#1C3557",
    "sidebar_hover_bg": "#172943",
    "sidebar_sub_bg": "#14243B",
    "sidebar_badge_bg": "#21385A",
    "table_header_bg": "#F8FAFC",
    "table_header_fg": "#475569",
    "table_alt": "#FAFBFD",
    "table_sel_bg": "#DBEAFE",
    "table_sel_fg": "#1E3A8A",
    "cli_border": "#1E293B",
    "progress_bg": "#E2E8F0",
    "scroll_handle": "#CBD5E1",
    "scroll_hover": "#94A3B8",
    "status_bg": "#FFFFFF",
    "status_fg": "#475569",
    "tooltip_bg": "#0F172A",
    "tooltip_fg": "#F8FAFC",
    "toast_bg": "#0F172A",
    "toast_border": "#334155",
    "chevron_asset": "chevron_light.png",
}

_DARK_PALETTE: dict[str, str] = {
    "bg_app": "#0B1220",
    "bg_card": "#111C2E",
    "bg_subtle": "#0E1727",
    "bg_input": "#0C1524",
    "header_bg": "#0E1729",
    "dropzone_bg": "#101E35",
    "text_primary": "#F1F5F9",
    "text_secondary": "#94A3B8",
    "border": "#22344F",
    "border_subtle": "#1A2940",
    "border_strong": "#475569",
    "hover_subtle": "#1A2B45",
    "accent": "#3B82F6",
    "accent_hover": "#2563EB",
    "accent_pressed": "#1D4ED8",
    "accent_soft": "#172B4D",
    "accent_text": "#60A5FA",
    "accent_border": "#2B4C7E",
    "ok_soft": "#0B2920",
    "ok_text": "#34D399",
    "ok_border": "#165B45",
    "warn_soft": "#2B2110",
    "warn_text": "#FBBF24",
    "warn_border": "#5C4318",
    "danger_soft": "#2D1418",
    "danger_text": "#F87171",
    "danger_border": "#63242B",
    "btn_default_bg": "#1E3250",
    "btn_default_fg": "#F1F5F9",
    "btn_default_border": "#2C456B",
    "btn_subtle_bg": "#152338",
    "btn_disabled_bg": "#1B283C",
    "btn_disabled_fg": "#64748B",
    "sidebar_bg": "#09101D",
    "sidebar_border": "#18263C",
    "sidebar_text": "#CBD5E1",
    "sidebar_muted": "#64748B",
    "sidebar_active_bg": "#172E50",
    "sidebar_hover_bg": "#13223A",
    "sidebar_sub_bg": "#0D1728",
    "sidebar_badge_bg": "#1C2F4C",
    "table_header_bg": "#142238",
    "table_header_fg": "#94A3B8",
    "table_alt": "#142034",
    "table_sel_bg": "#1D3B66",
    "table_sel_fg": "#FFFFFF",
    "cli_border": "#22344F",
    "progress_bg": "#1D2C44",
    "scroll_handle": "#2A3F5F",
    "scroll_hover": "#3D5A85",
    "status_bg": "#0A111E",
    "status_fg": "#94A3B8",
    "tooltip_bg": "#1E293B",
    "tooltip_fg": "#F8FAFC",
    "toast_bg": "#1E293B",
    "toast_border": "#3B82F6",
    "chevron_asset": "chevron_dark.png",
}

LIGHT_THEME = _build_theme(_LIGHT_PALETTE)
DARK_THEME = _build_theme(_DARK_PALETTE)


def get_theme_stylesheet(theme: str = "light") -> str:
    return DARK_THEME if theme.lower() == "dark" else LIGHT_THEME
