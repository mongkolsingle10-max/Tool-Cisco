"""Pydantic v2 domain models representing Cisco Packet Tracer exercises and projects."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from models.validation import ValidationReport


class GenerationMode(str, Enum):
    AUTO_SOLVE = "auto_solve"
    PRACTICE = "practice"
    STEP_BY_STEP = "step_by_step"


class DeviceType(str, Enum):
    ROUTER = "router"
    L2_SWITCH = "l2_switch"
    L3_SWITCH = "l3_switch"
    PC = "pc"
    LAPTOP = "laptop"
    SERVER = "server"
    ACCESS_POINT = "access_point"
    WIRELESS_ROUTER = "wireless_router"
    FIREWALL = "firewall"
    IP_PHONE = "ip_phone"
    CLOUD = "cloud"
    MODEM = "modem"


class CableType(str, Enum):
    STRAIGHT_THROUGH = "straight_through"
    CROSSOVER = "crossover"
    SERIAL_DCE = "serial_dce"
    SERIAL_DTE = "serial_dte"
    FIBER = "fiber"
    CONSOLE = "console"
    COAXIAL = "coaxial"
    PHONE = "phone"
    WIRELESS = "wireless"


class InterfaceConfig(BaseModel):
    name: str
    ip_address: str | None = None
    subnet_mask: str | None = None
    ipv6_address: str | None = None  # e.g. "2001:db8:1::1/64"
    ipv6_link_local: str | None = None
    description: str | None = None
    switchport_mode: str | None = None  # "access", "trunk", "routed"
    access_vlan: int | None = None
    voice_vlan: int | None = None
    allowed_vlans: str | None = None  # e.g. "10,20,30" or "all"
    native_vlan: int | None = None
    encapsulation_dot1q: int | None = None  # For router-on-a-stick subinterfaces
    is_native_subinterface: bool = False
    shutdown: bool = False
    clock_rate: int | None = None
    dhcp_client: bool = False
    nat_direction: str | None = None  # "inside" or "outside"
    port_security: bool = False
    port_security_max: int = 1
    port_security_mac_sticky: bool = True
    port_security_violation: str = "shutdown"  # shutdown | restrict | protect
    channel_group: int | None = None
    channel_mode: str | None = None  # active | passive | desirable | auto | on
    acl_in: str | None = None
    acl_out: str | None = None
    ospf_area: int | None = None
    spanning_tree_portfast: bool = False
    spanning_tree_bpduguard: bool = False
    # ASA Firewall interface fields
    nameif: str | None = None
    security_level: int | None = None


class VlanSpec(BaseModel):
    vlan_id: int = Field(..., ge=1, le=4094)
    name: str
    subnet: str | None = None
    gateway: str | None = None
    svi_ip: str | None = None
    svi_mask: str | None = None


class StaticRouteSpec(BaseModel):
    destination: str  # e.g. "0.0.0.0" or "192.168.20.0"
    mask: str  # e.g. "0.0.0.0" or "255.255.255.0" or prefix length for IPv6
    next_hop: str | None = None
    exit_interface: str | None = None
    admin_distance: int | None = None
    is_ipv6: bool = False


class RoutingSpec(BaseModel):
    protocol: str  # "rip", "ospf", "eigrp"
    process_id: int = 1
    asn: int | None = None
    router_id: str | None = None
    networks: list[dict[str, Any]] = Field(default_factory=list)
    # Each network dict: {"network": "192.168.10.0", "wildcard": "0.0.0.255", "area": 0}
    passive_interfaces: list[str] = Field(default_factory=list)
    default_information_originate: bool = False
    rip_version: int = 2
    no_auto_summary: bool = True


class DhcpPoolSpec(BaseModel):
    pool_name: str
    network: str
    subnet_mask: str
    default_router: str | None = None
    dns_server: str | None = None
    excluded_ranges: list[tuple[str, str]] = Field(default_factory=list)
    start_ip: str | None = None
    max_users: int = 100


class DnsRecordSpec(BaseModel):
    domain: str
    ip_address: str
    record_type: str = "A-REC"  # A-REC | CNAME | NS


class NatRuleSpec(BaseModel):
    mode: str = "pat"  # "static", "dynamic", "pat"
    inside_local: str | None = None
    inside_global: str | None = None
    acl_id: str = "1"
    pool_name: str | None = None
    pool_start: str | None = None
    pool_end: str | None = None
    pool_mask: str | None = None
    overload_interface: str | None = None
    inside_interfaces: list[str] = Field(default_factory=list)
    outside_interfaces: list[str] = Field(default_factory=list)
    source_networks: list[tuple[str, str]] = Field(default_factory=list)  # (network, wildcard)


class AclRuleSpec(BaseModel):
    acl_id: str  # number or name
    acl_type: str = "standard"  # "standard" | "extended"
    entries: list[str] = Field(default_factory=list)
    # e.g. ["permit 192.168.10.0 0.0.0.255", "deny any"]
    apply_interface: str | None = None
    apply_direction: str = "in"  # "in" | "out"


class SecuritySpec(BaseModel):
    enable_secret: str | None = None
    console_password: str | None = None
    vty_password: str | None = None
    banner_motd: str | None = None
    domain_name: str | None = None
    ssh_username: str | None = None
    ssh_password: str | None = None
    ssh_version: int = 2
    rsa_bits: int = 1024
    service_password_encryption: bool = False
    stp_mode: str | None = None  # "pvst" | "rapid-pvst"
    stp_root_vlans: list[int] = Field(default_factory=list)
    stp_priority: int | None = None
    ntp_server: str | None = None
    ntp_master: bool = False


class ServerServicesSpec(BaseModel):
    http_enabled: bool = False
    https_enabled: bool = False
    dns_enabled: bool = False
    dns_records: list[DnsRecordSpec] = Field(default_factory=list)
    dhcp_enabled: bool = False
    dhcp_pools: list[DhcpPoolSpec] = Field(default_factory=list)
    ftp_enabled: bool = False
    ftp_users: list[dict[str, str]] = Field(default_factory=list)
    ntp_enabled: bool = False


class WirelessSpec(BaseModel):
    ssid: str = "PacketLabWiFi"
    security_mode: str = "WPA2-PSK"  # Open | WPA2-PSK
    passphrase: str | None = None
    channel: int = 6
    lan_ip: str | None = None
    lan_mask: str | None = None
    dhcp_enabled: bool = True


class DeviceSpec(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    hostname: str
    device_type: DeviceType
    model: str
    x: float = 0.0
    y: float = 0.0
    power: bool = True
    modules: list[str] = Field(default_factory=list)
    interfaces: list[InterfaceConfig] = Field(default_factory=list)
    default_gateway: str | None = None
    ipv6_default_gateway: str | None = None
    dns_server: str | None = None
    dhcp_enabled: bool = False
    ipv6_unicast_routing: bool = False
    vlans: list[VlanSpec] = Field(default_factory=list)
    static_routes: list[StaticRouteSpec] = Field(default_factory=list)
    routing: list[RoutingSpec] = Field(default_factory=list)
    dhcp_pools: list[DhcpPoolSpec] = Field(default_factory=list)
    nat_rules: list[NatRuleSpec] = Field(default_factory=list)
    acls: list[AclRuleSpec] = Field(default_factory=list)
    security: SecuritySpec = Field(default_factory=SecuritySpec)
    server_services: ServerServicesSpec = Field(default_factory=ServerServicesSpec)
    wireless: WirelessSpec | None = None
    custom_commands: list[str] = Field(default_factory=list)
    notes: str = ""


class LinkSpec(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    source_device: str  # hostname
    source_port: str
    target_device: str  # hostname
    target_port: str
    cable_type: CableType = CableType.STRAIGHT_THROUGH
    dce_device: str | None = None
    clock_rate: int = 128000
    label: str = ""


class ConnectivityTestSpec(BaseModel):
    source_device: str
    target: str  # IP address or device hostname
    protocol: str = "ping"  # ping | traceroute | http | dns | ssh
    expected_success: bool = True
    description: str = ""


class AnalysisIssue(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:8])
    severity: str = "warning"  # error | warning | info
    category: str = "requirement"
    field_path: str = ""
    message_en: str
    message_km: str = ""
    suggested_resolution: str = ""
    resolved: bool = False


class LearningStep(BaseModel):
    step_number: int
    device: str
    command: str
    explanation_en: str
    explanation_km: str
    category: str = "basic"


class QuestionAnswer(BaseModel):
    question: str
    answer_en: str
    answer_km: str = ""


class ExerciseDocument(BaseModel):
    source_paths: list[str] = Field(default_factory=list)
    pdf_paths: list[str] = Field(default_factory=list)
    page_count: int = 0
    raw_text: str = ""
    extracted_images: list[str] = Field(default_factory=list)
    ocr_text: str = ""
    imported_pkt_devices: list[dict[str, Any]] = Field(default_factory=list)
    imported_pkt_links: list[dict[str, Any]] = Field(default_factory=list)
    parser_warnings: list[str] = Field(default_factory=list)
    ocr_engine_used: str | None = None


class ExerciseProject(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    name: str = "Untitled Cisco Exercise"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    mode: GenerationMode = GenerationMode.AUTO_SOLVE
    language: str = "en"  # "en" | "km"
    objectives: list[str] = Field(default_factory=list)
    raw_prompt: str = ""
    source_files: list[str] = Field(default_factory=list)
    document: ExerciseDocument | None = None
    devices: list[DeviceSpec] = Field(default_factory=list)
    links: list[LinkSpec] = Field(default_factory=list)
    vlans: list[VlanSpec] = Field(default_factory=list)
    connectivity_tests: list[ConnectivityTestSpec] = Field(default_factory=list)
    analysis_issues: list[AnalysisIssue] = Field(default_factory=list)
    canvas_notes: list[dict[str, Any]] = Field(default_factory=list)
    device_configs: dict[str, list[str]] = Field(default_factory=dict)
    learning_steps: list[LearningStep] = Field(default_factory=list)
    ai_answer_summary_en: str = ""
    ai_answer_summary_km: str = ""
    ai_answer_markdown_en: str = ""
    ai_answer_markdown_km: str = ""
    qa_answers: list[QuestionAnswer] = Field(default_factory=list)
    verification_commands: list[str] = Field(default_factory=list)
    validation_report: ValidationReport | None = None
    export_paths: dict[str, str] = Field(default_factory=dict)
    ai_provider_used: str = "offline_deterministic"
    ai_consent_granted: bool = False
    pkt_adapter_used: str | None = None
    detected_pt_version: str | None = None

    def get_device(self, hostname: str) -> DeviceSpec | None:
        target = hostname.strip().lower()
        for dev in self.devices:
            if dev.hostname.strip().lower() == target:
                return dev
        return None
