"""Validation models distinguishing static analysis, PKT audit, and live PT simulator checks."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, Field


class ValidationSeverity(str, Enum):
    PASS = "pass"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ValidationSource(str, Enum):
    STATIC_ANALYSIS = "static_analysis"
    PKT_CONTAINER_AUDIT = "pkt_container_audit"
    PACKET_TRACER_SIMULATOR = "packet_tracer_simulator"


class ValidationFinding(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    severity: ValidationSeverity
    category: str  # ip_conflict, subnet_mask, interface, gateway, vlan, trunk, routing, command, cable, connectivity
    source: ValidationSource = ValidationSource.STATIC_ANALYSIS
    device: str = ""
    interface: str = ""
    message_en: str
    message_km: str = ""
    auto_fixable: bool = False
    auto_fixed: bool = False
    fix_description: str = ""


class SimulatorCommandResult(BaseModel):
    device: str
    command: str
    output: str = ""
    succeeded: bool = False
    adapter_used: str = ""
    error: str | None = None


class ValidationReport(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    static_passed: bool = False
    pkt_audit_passed: bool | None = None
    simulator_available: bool = False
    simulator_passed: bool | None = None
    simulator_note: str = ""
    findings: list[ValidationFinding] = Field(default_factory=list)
    simulator_results: list[SimulatorCommandResult] = Field(default_factory=list)
    auto_fixes_applied: list[str] = Field(default_factory=list)
    summary_en: str = ""
    summary_km: str = ""

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == ValidationSeverity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == ValidationSeverity.WARNING)

    @property
    def pass_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == ValidationSeverity.PASS)
