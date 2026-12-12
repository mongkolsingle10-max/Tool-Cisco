"""Modal dialogs for PacketLab AI (Add Device, Add Link, Export Deliverables)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.components.icons import make_icon
from app.components.workers import PipelineWorker
from database.credentials import CredentialStore
from database.storage import ProjectDatabase
from integrations.ai_providers.registry import AIProviderRegistry, DEFAULT_BASE_URLS
from models.device_catalog import DEVICE_CATALOG, get_default_model
from models.exercise import CableType, DeviceSpec, DeviceType, ExerciseProject, LinkSpec


def _build_dialog_header(title: str, subtitle: str) -> QVBoxLayout:
    box = QVBoxLayout()
    box.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("CardTitle")
    s = QLabel(subtitle)
    s.setObjectName("CardSubtitle")
    s.setWordWrap(True)
    box.addWidget(t)
    box.addWidget(s)
    return box


def _build_dialog_footer(dialog: QDialog, ok_label: str = "Confirm") -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(8)
    row.addStretch(1)
    cancel_btn = QPushButton("Cancel")
    cancel_btn.setObjectName("GhostBtn")
    cancel_btn.clicked.connect(dialog.reject)
    ok_btn = QPushButton(ok_label)
    ok_btn.setObjectName("AccentBtn")
    ok_btn.setDefault(True)
    ok_btn.clicked.connect(dialog.accept)
    row.addWidget(cancel_btn)
    row.addWidget(ok_btn)
    return row


class AddDeviceDialog(QDialog):
    """Dialog for manually adding a Cisco Packet Tracer device to the active topology."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Network Device")
        self.setMinimumWidth(430)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        layout.addLayout(
            _build_dialog_header(
                "Add Network Device",
                "Place a Cisco router, switch, firewall, server, or end host onto the canvas.",
            )
        )

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setSpacing(10)

        self.hostname_edit = QLineEdit("R_NEW")
        self.type_combo = QComboBox()
        for dt in DeviceType:
            self.type_combo.addItem(dt.value.replace("_", " ").title(), dt.value)
        self.model_combo = QComboBox()
        self._populate_models()
        self.type_combo.currentIndexChanged.connect(self._populate_models)

        self.ip_edit = QLineEdit()
        self.ip_edit.setPlaceholderText("Optional, e.g. 192.168.10.50")
        self.mask_edit = QLineEdit("255.255.255.0")
        self.gw_edit = QLineEdit()
        self.gw_edit.setPlaceholderText("Optional default gateway")

        form.addRow("Hostname:", self.hostname_edit)
        form.addRow("Device Type:", self.type_combo)
        form.addRow("Packet Tracer Model:", self.model_combo)
        form.addRow("Primary IPv4:", self.ip_edit)
        form.addRow("Subnet Mask:", self.mask_edit)
        form.addRow("Default Gateway:", self.gw_edit)
        layout.addWidget(card)
        layout.addLayout(_build_dialog_footer(self, "Add Device"))

    def _populate_models(self) -> None:
        dtype = self.type_combo.currentData()
        self.model_combo.clear()
        default = get_default_model(dtype)
        matching = [m for m, spec in DEVICE_CATALOG.items() if spec.device_type == dtype]
        if not matching:
            matching = list(DEVICE_CATALOG.keys())
        for m in matching:
            spec = DEVICE_CATALOG[m]
            self.model_combo.addItem(f"{m} — {spec.display_name}", m)
        idx = self.model_combo.findData(default)
        if idx >= 0:
            self.model_combo.setCurrentIndex(idx)

    def build_device(self) -> DeviceSpec:
        from models.exercise import InterfaceConfig

        dtype = DeviceType(self.type_combo.currentData())
        model = self.model_combo.currentData()
        spec = DEVICE_CATALOG[model]
        dev = DeviceSpec(
            hostname=self.hostname_edit.text().strip() or "Device1",
            device_type=dtype,
            model=model,
            x=260.0,
            y=260.0,
            default_gateway=self.gw_edit.text().strip() or None,
        )
        ip = self.ip_edit.text().strip()
        if ip:
            default_port = spec.ethernet_ports[0] if spec.ethernet_ports else "FastEthernet0"
            dev.interfaces.append(
                InterfaceConfig(
                    name=default_port,
                    ip_address=ip,
                    subnet_mask=self.mask_edit.text().strip() or "255.255.255.0",
                )
            )
        return dev


class AddLinkDialog(QDialog):
    """Dialog for adding a cable connection between two devices."""

    def __init__(self, project: ExerciseProject, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add Cable Connection")
        self.setMinimumWidth(440)
        self.project = project

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        layout.addLayout(
            _build_dialog_header(
                "Add Cable Connection",
                "Connect two devices with straight-through, crossover, serial, fiber, or wireless links.",
            )
        )

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setSpacing(10)

        self.src_combo = QComboBox()
        self.dst_combo = QComboBox()
        for dev in project.devices:
            self.src_combo.addItem(f"{dev.hostname} ({dev.model})", dev.hostname)
            self.dst_combo.addItem(f"{dev.hostname} ({dev.model})", dev.hostname)
        if len(project.devices) >= 2:
            self.dst_combo.setCurrentIndex(1)

        self.src_port = QLineEdit()
        self.src_port.setPlaceholderText("Leave blank to auto-select free port")
        self.dst_port = QLineEdit()
        self.dst_port.setPlaceholderText("Leave blank to auto-select free port")

        self.cable_combo = QComboBox()
        for ct in CableType:
            self.cable_combo.addItem(ct.value.replace("_", " ").title(), ct.value)

        form.addRow("Source Device:", self.src_combo)
        form.addRow("Source Port:", self.src_port)
        form.addRow("Target Device:", self.dst_combo)
        form.addRow("Target Port:", self.dst_port)
        form.addRow("Cable Type:", self.cable_combo)
        layout.addWidget(card)
        layout.addLayout(_build_dialog_footer(self, "Connect Cable"))

    def build_link(self) -> LinkSpec:
        src = self.src_combo.currentData()
        dst = self.dst_combo.currentData()
        ct = CableType(self.cable_combo.currentData())
        return LinkSpec(
            source_device=src,
            source_port=self.src_port.text().strip(),
            target_device=dst,
            target_port=self.dst_port.text().strip(),
            cable_type=ct,
            dce_device=src if ct == CableType.SERIAL_DCE else None,
        )


class ExportDialog(QDialog):
    """Select export destination folder and deliverable file types."""

    def __init__(self, default_dir: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export PacketLab AI Deliverables")
        self.setMinimumWidth(510)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        layout.addLayout(
            _build_dialog_header(
                "Export Lab Deliverables",
                "Choose the output directory and which files to generate for this Cisco lab.",
            )
        )

        dir_row = QHBoxLayout()
        dir_row.setSpacing(8)
        self.dir_edit = QLineEdit(default_dir)
        browse_btn = QPushButton("Browse...")
        browse_btn.setObjectName("GhostBtn")
        browse_btn.clicked.connect(self._browse)
        dir_row.addWidget(QLabel("Output Folder:"))
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(browse_btn)
        layout.addLayout(dir_row)

        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(9)

        self.checks: dict[str, QCheckBox] = {
            "pkt": QCheckBox("network_solution.pkt — Native Cisco Packet Tracer File"),
            "png": QCheckBox("network_topology.png — High-Resolution Topology Diagram"),
            "xlsx": QCheckBox("ip_address_table.xlsx — Excel Addressing && VLAN Workbook"),
            "txt": QCheckBox("device_configurations.txt — Cisco IOS/ASA CLI Scripts"),
            "validation_pdf": QCheckBox("validation_report.pdf — Network Validation Report"),
            "guide_pdf": QCheckBox("solution_guide.pdf — Complete Lab Solution Guide"),
            "json": QCheckBox("project.json — Structured Project Backup"),
        }
        for cb in self.checks.values():
            cb.setChecked(True)
            cl.addWidget(cb)
        layout.addWidget(card)
        layout.addLayout(_build_dialog_footer(self, "Export Selected"))

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Export Folder", self.dir_edit.text())
        if chosen:
            self.dir_edit.setText(chosen)

    def output_dir(self) -> Path:
        return Path(self.dir_edit.text().strip())

    def selected_formats(self) -> set[str]:
        return {k for k, cb in self.checks.items() if cb.isChecked()}


class ApiKeySetupDialog(QDialog):
    """Quick API key & AI provider configuration dialog with live connection test."""

    def __init__(
        self,
        credentials: CredentialStore,
        db: ProjectDatabase,
        registry: AIProviderRegistry,
        *,
        initial_provider: str = "gemini",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.credentials = credentials
        self.db = db
        self.registry = registry
        self._test_worker: PipelineWorker | None = None
        self.selected_provider: str = initial_provider if initial_provider != "offline" else "gemini"

        self.setWindowTitle("Configure AI Provider & API Key")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(14)
        layout.addLayout(
            _build_dialog_header(
                "AI Provider & API Key Setup",
                "API keys are encrypted in Windows Credential Manager and never written to plain-text files.",
            )
        )

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(16, 14, 16, 14)
        form.setSpacing(10)

        self.provider_combo = QComboBox()
        for p in AIProviderRegistry.available_providers():
            if p["id"] == "offline":
                continue
            self.provider_combo.addItem(str(p["name"]), str(p["id"]))
        idx = self.provider_combo.findData(self.selected_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)

        self.key_status_pill = QLabel("Checking...")
        self.key_status_pill.setObjectName("StatusPillInfo")

        # API Key row with Show/Hide & Clear
        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("Paste your API key here...")

        self.btn_toggle_eye = QPushButton()
        self.btn_toggle_eye.setObjectName("GhostBtn")
        self.btn_toggle_eye.setCheckable(True)
        self.btn_toggle_eye.setToolTip("Show / Hide API key")
        self.btn_toggle_eye.setIcon(make_icon("eye", "#64748B", 15))
        self.btn_toggle_eye.toggled.connect(self._toggle_key_visibility)

        self.btn_clear_key = QPushButton("Clear")
        self.btn_clear_key.setObjectName("DangerBtn")
        self.btn_clear_key.clicked.connect(self._clear_current_key)

        key_row.addWidget(self.api_key_edit, 1)
        key_row.addWidget(self.btn_toggle_eye)
        key_row.addWidget(self.btn_clear_key)
        self._key_row_widget = QFrame()
        self._key_row_widget.setObjectName("KeyRow")
        self._key_row_widget.setStyleSheet("QFrame#KeyRow { background: transparent; border: none; }")
        kr_l = QHBoxLayout(self._key_row_widget)
        kr_l.setContentsMargins(0, 0, 0, 0)
        kr_l.addLayout(key_row)

        # Model row with editable presets + Fetch Live Models button
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.btn_fetch_models = QPushButton("Fetch Models")
        self.btn_fetch_models.setObjectName("GhostBtn")
        self.btn_fetch_models.setIcon(make_icon("refresh", "#64748B", 14))
        self.btn_fetch_models.setToolTip("Fetch live models available on your Gemini / Ollama endpoint")
        self.btn_fetch_models.clicked.connect(self._fetch_live_models)

        model_row_w = QFrame()
        model_row_w.setObjectName("ModelRow")
        model_row_w.setStyleSheet("QFrame#ModelRow { background: transparent; border: none; }")
        mr_l = QHBoxLayout(model_row_w)
        mr_l.setContentsMargins(0, 0, 0, 0)
        mr_l.setSpacing(6)
        mr_l.addWidget(self.model_combo, 1)
        mr_l.addWidget(self.btn_fetch_models)

        # Gemini 4 Thinking Level selector
        self._thinking_lbl = QLabel("Thinking Level:")
        self.thinking_combo = QComboBox()
        self.thinking_combo.addItem("High (Recommended — Deep Reasoning)", "high")
        self.thinking_combo.addItem("XHigh (Maximum Reasoning — Complex Labs)", "xhigh")
        self.thinking_combo.addItem("Medium (Balanced Speed & Depth)", "medium")
        self.thinking_combo.addItem("Low (Fastest Response)", "low")

        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("e.g. https://openrouter.ai/api/v1")
        self._base_url_lbl = QLabel("Base URL:")

        self.chk_remember_consent = QCheckBox(
            "Remember my cloud AI upload consent for this provider"
        )

        form.addRow("AI Provider:", self.provider_combo)
        form.addRow("Key Status:", self.key_status_pill)
        self._key_lbl = QLabel("API Key:")
        form.addRow(self._key_lbl, self._key_row_widget)
        form.addRow("Model:", model_row_w)
        form.addRow(self._thinking_lbl, self.thinking_combo)
        form.addRow(self._base_url_lbl, self.base_url_edit)
        form.addRow("", self.chk_remember_consent)
        layout.addWidget(card)

        self.test_result_lbl = QLabel("")
        self.test_result_lbl.setWordWrap(True)
        self.test_result_lbl.setObjectName("CardSubtitle")
        layout.addWidget(self.test_result_lbl)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.btn_test = QPushButton("Test Connection")
        self.btn_test.setObjectName("GhostBtn")
        self.btn_test.clicked.connect(self._run_test)
        footer.addWidget(self.btn_test)
        footer.addStretch(1)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.setObjectName("GhostBtn")
        btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton("Save && Use Provider")
        self.btn_save.setObjectName("AccentBtn")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self._save_and_accept)
        footer.addWidget(btn_cancel)
        footer.addWidget(self.btn_save)
        layout.addLayout(footer)

        self._on_provider_changed()

    def current_provider_id(self) -> str:
        return str(self.provider_combo.currentData() or "gemini")

    def _toggle_key_visibility(self, checked: bool) -> None:
        self.api_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )

    def _on_provider_changed(self) -> None:
        pid = self.current_provider_id()
        needs_key = AIProviderRegistry.requires_api_key(pid)
        self._key_lbl.setVisible(needs_key)
        self._key_row_widget.setVisible(needs_key)
        self.chk_remember_consent.setVisible(needs_key)

        show_url = pid in ("openrouter", "ollama")
        self._base_url_lbl.setVisible(show_url)
        self.base_url_edit.setVisible(show_url)

        is_gemini = pid == "gemini"
        self._thinking_lbl.setVisible(is_gemini)
        self.thinking_combo.setVisible(is_gemini)
        self.btn_fetch_models.setVisible(pid in ("gemini", "ollama"))
        if is_gemini:
            saved_think = str(self.db.get_setting("gemini_thinking_level", "high") or "high").lower()
            t_idx = self.thinking_combo.findData(saved_think)
            if t_idx >= 0:
                self.thinking_combo.setCurrentIndex(t_idx)

        if pid == "ollama":
            self.base_url_edit.setText(
                self.db.get_setting("ollama_url", DEFAULT_BASE_URLS["ollama"])
            )
        elif pid == "openrouter":
            self.base_url_edit.setText(
                self.db.get_setting("openrouter_url", DEFAULT_BASE_URLS["openrouter"])
            )

        # Populate model presets
        self.model_combo.clear()
        for preset in AIProviderRegistry.model_presets(pid):
            self.model_combo.addItem(preset)
        saved_model = self.db.get_setting(f"ai_model_{pid}", "") or (
            self.db.get_setting("ai_model", "") if self.db.get_setting("ai_provider") == pid else ""
        )
        if saved_model:
            self.model_combo.setCurrentText(str(saved_model))

        # Consent checkbox
        self.chk_remember_consent.setChecked(
            bool(self.db.get_setting(f"cloud_consent_{pid}", False))
        )

        # Key status pill
        self.api_key_edit.clear()
        self.test_result_lbl.clear()
        self._refresh_key_pill()

    def _refresh_key_pill(self) -> None:
        pid = self.current_provider_id()
        if not AIProviderRegistry.requires_api_key(pid):
            self.key_status_pill.setText("● Local Provider (No API Key Required)")
            self.key_status_pill.setObjectName("StatusPillOk")
        else:
            src = self.credentials.key_source(pid)
            masked = self.credentials.masked_key(pid)
            if src == "keyring":
                self.key_status_pill.setText(f"● Saved in Windows Vault ({masked})")
                self.key_status_pill.setObjectName("StatusPillOk")
                self.api_key_edit.setPlaceholderText(f"Saved ({masked}) — leave blank to keep, or paste new key")
            elif src == "env":
                self.key_status_pill.setText(f"● Loaded from Environment Variable ({masked})")
                self.key_status_pill.setObjectName("StatusPillOk")
                self.api_key_edit.setPlaceholderText(f"From ENV ({masked}) — paste key here to save in Vault")
            elif src == "memory":
                self.key_status_pill.setText(f"● Active in Session ({masked})")
                self.key_status_pill.setObjectName("StatusPillInfo")
                self.api_key_edit.setPlaceholderText(f"Active ({masked}) — paste new key to replace")
            else:
                self.key_status_pill.setText("○ API Key Not Configured")
                self.key_status_pill.setObjectName("StatusPillWarn")
                self.api_key_edit.setPlaceholderText("Paste your API key here...")
        self.key_status_pill.style().unpolish(self.key_status_pill)
        self.key_status_pill.style().polish(self.key_status_pill)

    def _clear_current_key(self) -> None:
        pid = self.current_provider_id()
        self.credentials.delete_api_key(pid)
        self.api_key_edit.clear()
        self._refresh_key_pill()
        self.test_result_lbl.setText(f"Cleared stored API key for '{pid}'.")

    def _fetch_live_models(self) -> None:
        if self._test_worker is not None and self._test_worker.isRunning():
            return
        pid = self.current_provider_id()
        typed = self.api_key_edit.text().strip()
        base_url = self.base_url_edit.text().strip() or None
        provider = self.registry.create(
            pid,
            model=self.model_combo.currentText().strip() or None,
            base_url=base_url if pid in ("openrouter", "ollama") else None,
            api_key_override=typed or None,
        )
        if provider is None:
            return

        fetch_fn = getattr(provider, "list_models", None) or getattr(provider, "list_local_models", None)
        if fetch_fn is None:
            return

        self.btn_fetch_models.setEnabled(False)
        self.test_result_lbl.setText("Fetching available models...")
        worker = PipelineWorker(fetch_fn)

        def _ok(models) -> None:
            if models:
                current = self.model_combo.currentText().strip()
                self.model_combo.clear()
                for m in models:
                    self.model_combo.addItem(m)
                if current and self.model_combo.findText(current) >= 0:
                    self.model_combo.setCurrentText(current)
                self.test_result_lbl.setText(f"✓ Loaded {len(models)} live model(s) from {provider.display_name}.")
                self.test_result_lbl.setStyleSheet("color: #10B981; font-weight: 600;")
            else:
                self.test_result_lbl.setText("Could not fetch models — verify your API key or network.")
                self.test_result_lbl.setStyleSheet("color: #F59E0B; font-weight: 600;")

        def _err(err: str, _tb: str) -> None:
            self.test_result_lbl.setText(f"✖ {err}")
            self.test_result_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")

        def _done() -> None:
            self.btn_fetch_models.setEnabled(True)
            if self._test_worker is worker:
                self._test_worker = None
            worker.deleteLater()

        worker.succeeded.connect(_ok)
        worker.failed.connect(_err)
        worker.finished.connect(_done)
        self._test_worker = worker
        worker.start()

    def _run_test(self) -> None:
        if self._test_worker is not None and self._test_worker.isRunning():
            return
        pid = self.current_provider_id()
        typed = self.api_key_edit.text().strip()
        model = self.model_combo.currentText().strip() or None
        base_url = self.base_url_edit.text().strip() or None
        provider = self.registry.create(
            pid,
            model=model,
            base_url=base_url if pid in ("openrouter", "ollama") else None,
            api_key_override=typed or None,
        )
        if provider is None:
            return

        self.btn_test.setEnabled(False)
        self.test_result_lbl.setText("Testing connection...")
        worker = PipelineWorker(provider.test_connection)

        def _ok(res) -> None:
            ok, msg = res
            prefix = "✓ " if ok else "✖ "
            self.test_result_lbl.setText(f"{prefix}{msg}")
            self.test_result_lbl.setStyleSheet(
                "color: #10B981; font-weight: 600;" if ok else "color: #EF4444; font-weight: 600;"
            )

        def _err(err: str, _tb: str) -> None:
            self.test_result_lbl.setText(f"✖ {err}")
            self.test_result_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")

        def _done() -> None:
            self.btn_test.setEnabled(True)
            if self._test_worker is worker:
                self._test_worker = None
            worker.deleteLater()

        worker.succeeded.connect(_ok)
        worker.failed.connect(_err)
        worker.finished.connect(_done)
        self._test_worker = worker
        worker.start()

    def _save_and_accept(self) -> None:
        pid = self.current_provider_id()
        typed = self.api_key_edit.text().strip()
        if typed and AIProviderRegistry.requires_api_key(pid):
            self.credentials.set_api_key(pid, typed)
        model = self.model_combo.currentText().strip()
        self.db.set_setting("ai_provider", pid)
        self.db.set_setting("ai_model", model)
        self.db.set_setting(f"ai_model_{pid}", model)
        if pid == "gemini":
            self.db.set_setting("gemini_thinking_level", str(self.thinking_combo.currentData() or "high"))
        if pid == "ollama":
            self.db.set_setting("ollama_url", self.base_url_edit.text().strip() or DEFAULT_BASE_URLS["ollama"])
        elif pid == "openrouter":
            self.db.set_setting("openrouter_url", self.base_url_edit.text().strip() or DEFAULT_BASE_URLS["openrouter"])
        if AIProviderRegistry.requires_api_key(pid):
            self.db.set_setting(f"cloud_consent_{pid}", self.chk_remember_consent.isChecked())
        self.selected_provider = pid
        self.accept()

    def closeEvent(self, event) -> None:
        if self._test_worker is not None and self._test_worker.isRunning():
            self._test_worker.wait(1500)
        super().closeEvent(event)

