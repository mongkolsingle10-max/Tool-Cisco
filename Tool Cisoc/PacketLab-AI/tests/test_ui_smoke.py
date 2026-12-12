"""Headless PySide6 UI smoke test verifying MainWindow, themes, Khmer i18n, and canvas."""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.ui.dialogs import ApiKeySetupDialog
from app.ui.main_window import PAGE_AI_ANSWER, PacketLabMainWindow
from core.pipeline import PacketLabPipeline
from database.credentials import CredentialStore
from templates.sample_exercises import SAMPLE_EXERCISES


def test_mainwindow_renders_switches_theme_and_language(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    pipeline = PacketLabPipeline(db_path=tmp_path / "ui.sqlite")
    pipeline.credentials = CredentialStore(service_name="PacketLabAI_UISmoke", allow_env_fallback=False)
    win = PacketLabMainWindow(pipeline=pipeline)

    # Load a sample and build synchronously via pipeline
    proj = pipeline.analyze_exercise(prompt_text=SAMPLE_EXERCISES["inter_vlan"]["text"])
    pipeline.build_topology(proj)
    pipeline.generate_configurations(proj)
    pipeline.validate_network(proj, auto_fix=True, try_live_ipc=False)

    win.project = proj
    win._refresh_all_project_views()

    assert win.sidebar_devices_list.count() == len(proj.devices)
    assert win.ip_table.rowCount() >= len(proj.devices)
    assert win.val_findings_table.rowCount() >= 3

    # Verify AI Answer & .pkt view renders populated solution
    win.nav_list.setCurrentRow(PAGE_AI_ANSWER)
    app.processEvents()
    ans_text = win.answer_browser.toPlainText()
    assert "Solution Summary" in ans_text
    assert "IP Addressing Summary" in ans_text

    # Verify ApiKeySetupDialog saves key cleanly
    dlg = ApiKeySetupDialog(
        pipeline.credentials, pipeline.db, pipeline.ai_registry, initial_provider="gemini", parent=win
    )
    dlg.api_key_edit.setText("AIzaSySmokeTestKey123456")
    dlg._save_and_accept()
    assert pipeline.credentials.has_api_key("gemini")
    pipeline.credentials.delete_api_key("gemini")

    # Toggle Dark mode and Khmer language
    win.apply_theme("dark")
    assert win.current_theme == "dark"
    win.translator.set_language("km")
    win.apply_translations()
    assert "តូប៉ូឡូជីបណ្តាញ" in win.nav_list.item(2).text()
    assert "ចម្លើយ AI" in win.nav_list.item(PAGE_AI_ANSWER).text()

    win.close()
    app.processEvents()
