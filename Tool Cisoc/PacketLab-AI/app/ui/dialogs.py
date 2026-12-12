"""Modal dialogs for PacketLab AI (Add Device, Add Link, Export Deliverables)."""

from __future__ import annotations

from pathlib import Path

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
