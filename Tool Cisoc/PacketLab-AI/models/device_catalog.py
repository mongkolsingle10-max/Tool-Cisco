"""Cisco Packet Tracer device model catalog, port definitions, and IOS capabilities.

Every model name and port name here matches the verified Packet Tracer 9.0.0
device templates bundled in ``packet-tracer-pkt-format`` (pkt_core).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DeviceModelSpec:
    """Verified hardware & IOS capability specification for a Packet Tracer model."""

    pt_model: str
    device_type: str
    display_name: str
    ios_family: str  # "router_ios15", "router_ios12", "switch_l2", "switch_l3", "asa", "end_host", "wireless", "wan"
    ios_version: str
    ethernet_ports: tuple[str, ...]
    serial_ports: tuple[str, ...] = ()
    wireless_ports: tuple[str, ...] = ()
    other_ports: tuple[str, ...] = ()
    serial_module: str | None = None
    serial_module_ports: tuple[str, ...] = ()
    max_module_slots: int = 0
    supports_ios_cli: bool = False
    supports_vlans: bool = False
    supports_l3_routing: bool = False
    supports_ipv6: bool = True
    supports_ssh: bool = False
    supports_ospf: bool = False
    supports_eigrp: bool = False
    supports_rip: bool = False
    supports_nat: bool = False
    supports_dhcp_server: bool = False
    supports_acl: bool = False
    supports_etherchannel: bool = False
    supports_port_security: bool = False
    supports_rstp: bool = False
    supports_subinterfaces: bool = False
    supports_dot1q_encap_on_trunk: bool = False  # 3560 needs `switchport trunk encapsulation dot1q`; 2960 does NOT!
    aliases: tuple[str, ...] = field(default_factory=tuple)

    @property
    def all_ports(self) -> tuple[str, ...]:
        return self.ethernet_ports + self.serial_ports + self.wireless_ports + self.other_ports


def _fa_range(slot: int, start: int, end: int) -> tuple[str, ...]:
    return tuple(f"FastEthernet{slot}/{i}" for i in range(start, end + 1))


def _gi_range(prefix: str, start: int, end: int) -> tuple[str, ...]:
    return tuple(f"GigabitEthernet{prefix}{i}" for i in range(start, end + 1))


DEVICE_CATALOG: dict[str, DeviceModelSpec] = {
    # --- Cisco Routers ---
    "2911": DeviceModelSpec(
        pt_model="2911",
        device_type="router",
        display_name="Cisco 2911 ISR Router",
        ios_family="router_ios15",
        ios_version="15.1",
        ethernet_ports=("GigabitEthernet0/0", "GigabitEthernet0/1", "GigabitEthernet0/2"),
        serial_module="HWIC-2T",
        serial_module_ports=("Serial0/0/0", "Serial0/0/1", "Serial0/1/0", "Serial0/1/1"),
        max_module_slots=4,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("cisco 2911", "2911", "r2911", "isr2911"),
    ),
    "1941": DeviceModelSpec(
        pt_model="1941",
        device_type="router",
        display_name="Cisco 1941 ISR Router",
        ios_family="router_ios15",
        ios_version="15.1",
        ethernet_ports=("GigabitEthernet0/0", "GigabitEthernet0/1"),
        serial_module="HWIC-2T",
        serial_module_ports=("Serial0/0/0", "Serial0/0/1", "Serial0/1/0", "Serial0/1/1"),
        max_module_slots=2,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("cisco 1941", "1941", "r1941", "isr1941"),
    ),
    "2901": DeviceModelSpec(
        pt_model="2901",
        device_type="router",
        display_name="Cisco 2901 ISR Router",
        ios_family="router_ios15",
        ios_version="15.1",
        ethernet_ports=("GigabitEthernet0/0", "GigabitEthernet0/1"),
        serial_module="HWIC-2T",
        serial_module_ports=("Serial0/0/0", "Serial0/0/1", "Serial0/1/0", "Serial0/1/1"),
        max_module_slots=4,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("cisco 2901", "2901"),
    ),
    "ISR4321": DeviceModelSpec(
        pt_model="ISR4321",
        device_type="router",
        display_name="Cisco ISR 4321 Router",
        ios_family="router_ios15",
        ios_version="15.4",
        ethernet_ports=("GigabitEthernet0/0/0", "GigabitEthernet0/0/1"),
        serial_module="NIM-2T",
        serial_module_ports=("Serial0/1/0", "Serial0/1/1", "Serial0/2/0", "Serial0/2/1"),
        max_module_slots=2,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("4321", "isr4321", "cisco 4321", "isr 4321"),
    ),
    "ISR4331": DeviceModelSpec(
        pt_model="ISR4331",
        device_type="router",
        display_name="Cisco ISR 4331 Router",
        ios_family="router_ios15",
        ios_version="16.6",
        ethernet_ports=("GigabitEthernet0/0/0", "GigabitEthernet0/0/1", "GigabitEthernet0/0/2"),
        serial_module="NIM-2T",
        serial_module_ports=("Serial0/1/0", "Serial0/1/1", "Serial0/2/0", "Serial0/2/1"),
        max_module_slots=3,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("4331", "isr4331", "cisco 4331", "isr 4331"),
    ),
    "2811": DeviceModelSpec(
        pt_model="2811",
        device_type="router",
        display_name="Cisco 2811 Router",
        ios_family="router_ios12",
        ios_version="12.4",
        ethernet_ports=("FastEthernet0/0", "FastEthernet0/1"),
        serial_module="HWIC-2T",
        serial_module_ports=("Serial0/0/0", "Serial0/0/1", "Serial0/1/0", "Serial0/1/1"),
        max_module_slots=4,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("cisco 2811", "2811"),
    ),
    "1841": DeviceModelSpec(
        pt_model="1841",
        device_type="router",
        display_name="Cisco 1841 Router",
        ios_family="router_ios12",
        ios_version="12.4",
        ethernet_ports=("FastEthernet0/0", "FastEthernet0/1"),
        serial_ports=("Serial0/0/0", "Serial0/0/1"),
        serial_module="WIC-2T",
        serial_module_ports=("Serial0/1/0", "Serial0/1/1"),
        max_module_slots=1,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("cisco 1841", "1841"),
    ),
    "Router-PT": DeviceModelSpec(
        pt_model="Router-PT",
        device_type="router",
        display_name="Generic Router-PT",
        ios_family="router_ios12",
        ios_version="12.2",
        ethernet_ports=("FastEthernet0/0", "FastEthernet1/0", "FastEthernet4/0", "FastEthernet5/0"),
        serial_ports=("Serial2/0", "Serial3/0"),
        max_module_slots=4,
        supports_ios_cli=True,
        supports_l3_routing=True,
        supports_ssh=False,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_subinterfaces=True,
        aliases=("router-pt", "generic router", "pt-router"),
    ),

    # --- Layer 2 Switches ---
    "2960-24TT": DeviceModelSpec(
        pt_model="2960-24TT",
        device_type="l2_switch",
        display_name="Cisco Catalyst 2960-24TT Switch",
        ios_family="switch_l2",
        ios_version="15.0",
        ethernet_ports=_fa_range(0, 1, 24) + ("GigabitEthernet0/1", "GigabitEthernet0/2"),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=False,
        supports_ssh=True,
        supports_etherchannel=True,
        supports_port_security=True,
        supports_rstp=True,
        supports_dot1q_encap_on_trunk=False,
        aliases=("2960", "2960-24tt", "catalyst 2960", "cisco 2960", "c2960"),
    ),
    "2950-24": DeviceModelSpec(
        pt_model="2950-24",
        device_type="l2_switch",
        display_name="Cisco Catalyst 2950-24 Switch",
        ios_family="switch_l2",
        ios_version="12.1",
        ethernet_ports=_fa_range(0, 1, 24),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=False,
        supports_ipv6=False,
        supports_ssh=False,
        supports_etherchannel=True,
        supports_port_security=True,
        supports_rstp=True,
        supports_dot1q_encap_on_trunk=False,
        aliases=("2950", "2950-24", "2950t", "2950t-24"),
    ),
    "Switch-PT": DeviceModelSpec(
        pt_model="Switch-PT",
        device_type="l2_switch",
        display_name="Generic Switch-PT",
        ios_family="switch_l2",
        ios_version="12.2",
        ethernet_ports=("FastEthernet0/1", "FastEthernet1/1", "FastEthernet2/1", "FastEthernet3/1"),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=False,
        supports_port_security=True,
        supports_rstp=True,
        aliases=("switch-pt", "generic switch", "pt-switch"),
    ),

    # --- Layer 3 / Multilayer Switches ---
    "3560-24PS": DeviceModelSpec(
        pt_model="3560-24PS",
        device_type="l3_switch",
        display_name="Cisco Catalyst 3560-24PS Multilayer Switch",
        ios_family="switch_l3",
        ios_version="12.2",
        ethernet_ports=_fa_range(0, 1, 24) + ("GigabitEthernet0/1", "GigabitEthernet0/2"),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_etherchannel=True,
        supports_port_security=True,
        supports_rstp=True,
        supports_dot1q_encap_on_trunk=True,
        aliases=("3560", "3560-24ps", "mls", "multilayer switch", "l3 switch", "layer 3 switch"),
    ),
    "3650-24PS": DeviceModelSpec(
        pt_model="3650-24PS",
        device_type="l3_switch",
        display_name="Cisco Catalyst 3650-24PS Multilayer Switch",
        ios_family="switch_l3",
        ios_version="16.3",
        ethernet_ports=_gi_range("1/0/", 1, 24) + _gi_range("1/1/", 1, 4),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_ospf=True,
        supports_eigrp=True,
        supports_rip=True,
        supports_dhcp_server=True,
        supports_acl=True,
        supports_etherchannel=True,
        supports_port_security=True,
        supports_rstp=True,
        supports_dot1q_encap_on_trunk=False,
        aliases=("3650", "3650-24ps", "catalyst 3650"),
    ),

    # --- End Devices ---
    "PC-PT": DeviceModelSpec(
        pt_model="PC-PT",
        device_type="pc",
        display_name="End Host PC-PT",
        ios_family="end_host",
        ios_version="PT-OS",
        ethernet_ports=("FastEthernet0",),
        aliases=("pc", "pc-pt", "desktop", "workstation", "host", "client"),
    ),
    "Laptop-PT": DeviceModelSpec(
        pt_model="Laptop-PT",
        device_type="laptop",
        display_name="Laptop-PT",
        ios_family="end_host",
        ios_version="PT-OS",
        ethernet_ports=("FastEthernet0",),
        wireless_ports=("Wireless0",),
        aliases=("laptop", "laptop-pt", "notebook"),
    ),
    "Server-PT": DeviceModelSpec(
        pt_model="Server-PT",
        device_type="server",
        display_name="Server-PT (HTTP/DNS/DHCP/FTP/NTP)",
        ios_family="end_host",
        ios_version="PT-Server",
        ethernet_ports=("FastEthernet0",),
        supports_dhcp_server=True,
        aliases=("server", "server-pt", "web server", "dns server", "dhcp server", "ftp server", "ntp server"),
    ),

    # --- Wireless ---
    "AccessPoint-PT": DeviceModelSpec(
        pt_model="AccessPoint-PT",
        device_type="access_point",
        display_name="Wireless AccessPoint-PT",
        ios_family="wireless",
        ios_version="PT-AP",
        ethernet_ports=("Port 0",),
        wireless_ports=("Port 1",),
        aliases=("ap", "access point", "accesspoint-pt", "wap", "wireless ap"),
    ),
    "AccessPoint-PT-N": DeviceModelSpec(
        pt_model="AccessPoint-PT-N",
        device_type="access_point",
        display_name="Wireless AccessPoint-PT-N",
        ios_family="wireless",
        ios_version="PT-AP",
        ethernet_ports=("Port 0",),
        wireless_ports=("Port 1",),
        aliases=("accesspoint-pt-n", "ap-n"),
    ),
    "Linksys-WRT300N": DeviceModelSpec(
        pt_model="Linksys-WRT300N",
        device_type="wireless_router",
        display_name="Linksys WRT300N Wireless Router",
        ios_family="wireless",
        ios_version="WRT300N",
        ethernet_ports=("Internet", "Ethernet 1", "Ethernet 2", "Ethernet 3", "Ethernet 4"),
        wireless_ports=("Wireless",),
        supports_dhcp_server=True,
        supports_nat=True,
        aliases=("wrt300n", "linksys", "linksys-wrt300n", "wireless router", "wifi router"),
    ),
    "HomeRouter-PT-AC": DeviceModelSpec(
        pt_model="HomeRouter-PT-AC",
        device_type="wireless_router",
        display_name="HomeRouter-PT-AC Wireless Router",
        ios_family="wireless",
        ios_version="HomeRouter",
        ethernet_ports=("Internet", "GigabitEthernet 1", "GigabitEthernet 2", "GigabitEthernet 3", "GigabitEthernet 4"),
        wireless_ports=("Wireless",),
        supports_dhcp_server=True,
        supports_nat=True,
        aliases=("homerouter", "home router", "homerouter-pt-ac"),
    ),

    # --- Security / Firewalls ---
    "5505": DeviceModelSpec(
        pt_model="5505",
        device_type="firewall",
        display_name="Cisco ASA 5505 Firewall",
        ios_family="asa",
        ios_version="8.4",
        ethernet_ports=tuple(f"Ethernet0/{i}" for i in range(8)),
        supports_ios_cli=True,
        supports_vlans=True,
        supports_l3_routing=True,
        supports_ssh=True,
        supports_nat=True,
        supports_dhcp_server=True,
        supports_acl=True,
        aliases=("asa", "asa 5505", "5505", "asa5505", "firewall", "asa 5506", "5506-x"),
    ),

    # --- Voice / IP Telephony ---
    "7960": DeviceModelSpec(
        pt_model="7960",
        device_type="ip_phone",
        display_name="Cisco IP Phone 7960",
        ios_family="end_host",
        ios_version="SCCP",
        ethernet_ports=("Switch", "PC"),
        aliases=("ip phone", "7960", "cisco 7960", "phone", "voip phone"),
    ),

    # --- Cloud & WAN ---
    "Cloud-PT": DeviceModelSpec(
        pt_model="Cloud-PT",
        device_type="cloud",
        display_name="WAN Cloud-PT",
        ios_family="wan",
        ios_version="PT-WAN",
        ethernet_ports=("Ethernet6",),
        serial_ports=("Serial0", "Serial1", "Serial2", "Serial3"),
        other_ports=("Modem4", "Modem5", "Coaxial7"),
        aliases=("cloud", "cloud-pt", "isp cloud", "wan cloud", "internet cloud", "wan"),
    ),
    "DSL-Modem-PT": DeviceModelSpec(
        pt_model="DSL-Modem-PT",
        device_type="modem",
        display_name="DSL-Modem-PT",
        ios_family="wan",
        ios_version="PT-WAN",
        ethernet_ports=("Port 1",),
        other_ports=("Port 0",),
        aliases=("dsl modem", "dsl-modem-pt", "modem"),
    ),
}

DEFAULT_MODEL_BY_TYPE: dict[str, str] = {
    "router": "2911",
    "l2_switch": "2960-24TT",
    "l3_switch": "3560-24PS",
    "pc": "PC-PT",
    "laptop": "Laptop-PT",
    "server": "Server-PT",
    "access_point": "AccessPoint-PT",
    "wireless_router": "Linksys-WRT300N",
    "firewall": "5505",
    "ip_phone": "7960",
    "cloud": "Cloud-PT",
    "modem": "DSL-Modem-PT",
}

# Cable compatibility between device categories:
# Straight-through connects unlike MDI/MDIX groups (e.g., Router/PC/Server <-> Switch),
# Crossover connects like groups (Switch <-> Switch, Router <-> Router, PC <-> Router, PC <-> PC).
_MDI_TYPES = {"router", "pc", "laptop", "server", "firewall", "wireless_router", "ip_phone"}
_MDIX_TYPES = {"l2_switch", "l3_switch", "access_point", "cloud", "modem"}

CABLE_COMPATIBILITY: dict[str, tuple[str, ...]] = {
    "straight_through": ("copper", "eCopper", "eStraightThrough"),
    "crossover": ("copper", "eCopper", "eCrossOver"),
    "serial_dce": ("serial", "eSerial"),
    "serial_dte": ("serial", "eSerial"),
    "fiber": ("fiber", "eFiber"),
    "console": ("console", "eConsole"),
    "coaxial": ("coaxial", "eCoaxial"),
    "phone": ("phone", "ePhone"),
    "wireless": ("wireless",),
}


def get_default_model(device_type: str) -> str:
    return DEFAULT_MODEL_BY_TYPE.get(device_type.lower().strip(), "PC-PT")


def normalize_model_name(model: str | None, device_type: str = "pc") -> str:
    """Resolve user/AI model names like 'Cisco 2960' or '4321' to verified PT template names."""
    if not model:
        return get_default_model(device_type)
    cleaned = model.strip()
    if cleaned in DEVICE_CATALOG:
        return cleaned
    low = cleaned.lower()
    for pt_model, spec in DEVICE_CATALOG.items():
        if low == pt_model.lower() or low in spec.aliases:
            return pt_model
    for pt_model, spec in DEVICE_CATALOG.items():
        for alias in spec.aliases:
            if alias in low or low in alias:
                if len(alias) >= 3:
                    return pt_model
    return get_default_model(device_type)


def get_model_spec(model: str | None, device_type: str = "pc") -> DeviceModelSpec:
    resolved = normalize_model_name(model, device_type)
    return DEVICE_CATALOG[resolved]


_IFACE_PREFIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^(?:gigabitethernet|gigabit|gig|gi|ge|g)\s*(\d+(?:/\d+)*(?:\.\d+)?)$", re.I), "GigabitEthernet"),
    (re.compile(r"^(?:fastethernet|fasteth|fast|fa|fe|f)\s*(\d+(?:/\d+)*(?:\.\d+)?)$", re.I), "FastEthernet"),
    (re.compile(r"^(?:ethernet|eth|e)\s*(\d+(?:/\d+)*(?:\.\d+)?)$", re.I), "Ethernet"),
    (re.compile(r"^(?:serial|ser|se|s)\s*(\d+(?:/\d+)*(?:\.\d+)?)$", re.I), "Serial"),
    (re.compile(r"^(?:vlan|vl)\s*(\d+)$", re.I), "Vlan"),
    (re.compile(r"^(?:loopback|lo)\s*(\d+)$", re.I), "Loopback"),
    (re.compile(r"^(?:port-channel|po)\s*(\d+)$", re.I), "Port-channel"),
)


def canonicalize_interface(name: str, model: str | None = None) -> str:
    """Normalize shorthand interface names (e.g. 'g0/0', 'Fa0/1', 's0/0/0') to PT canonical names."""
    raw = name.strip()
    if not raw:
        return raw
    for pattern, prefix in _IFACE_PREFIXES:
        m = pattern.match(raw)
        if m:
            suffix = m.group(1)
            # End devices use FastEthernet0 rather than FastEthernet0/0
            if model in ("PC-PT", "Laptop-PT", "Server-PT") and prefix == "FastEthernet":
                return "FastEthernet0"
            return f"{prefix}{suffix}"
    return raw


def infer_cable_type(
    source_type: str,
    target_type: str,
    source_port: str = "",
    target_port: str = "",
) -> str:
    """Select the physically appropriate Cisco Packet Tracer cable type."""
    sp = source_port.lower()
    tp = target_port.lower()
    if sp.startswith("serial") or tp.startswith("serial"):
        return "serial_dce"
    if "wireless" in sp or "wireless" in tp:
        return "wireless"
    if "coax" in sp or "coax" in tp:
        return "coaxial"
    if "modem" in sp or "modem" in tp:
        return "phone"

    s_grp = "mdi" if source_type in _MDI_TYPES else "mdix"
    t_grp = "mdi" if target_type in _MDI_TYPES else "mdix"
    if s_grp == t_grp:
        return "crossover"
    return "straight_through"


# Commands known to be unsupported on specific Packet Tracer IOS models/families
_UNSUPPORTED_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "switch_l2",
        re.compile(r"^\s*ip\s+routing\b", re.I),
        "Layer 2 switches (e.g., 2960-24TT) do not support 'ip routing'; use a Layer 3 switch (3560/3650) or router.",
    ),
    (
        "switch_l2",
        re.compile(r"^\s*router\s+(ospf|eigrp|rip|bgp)\b", re.I),
        "Layer 2 switches do not support dynamic routing protocols.",
    ),
    (
        "switch_l2",
        re.compile(r"^\s*switchport\s+trunk\s+encapsulation\s+dot1q\b", re.I),
        "Catalyst 2960 uses 802.1Q exclusively and rejects 'switchport trunk encapsulation dot1q' in Packet Tracer.",
    ),
    (
        "switch_l2",
        re.compile(r"^\s*no\s+switchport\b", re.I),
        "Layer 2 switches do not support routed interfaces ('no switchport').",
    ),
    (
        "router_ios15",
        re.compile(r"^\s*switchport\b", re.I),
        "Standard ISR router routed interfaces do not support 'switchport' commands without an EtherSwitch module.",
    ),
    (
        "router_ios12",
        re.compile(r"^\s*switchport\b", re.I),
        "Standard router routed interfaces do not support 'switchport' commands without an EtherSwitch module.",
    ),
)


def is_command_supported(command: str, model: str, device_type: str = "router") -> tuple[bool, str | None]:
    """Validate whether a Cisco IOS/ASA CLI line is supported on the target Packet Tracer model."""
    spec = get_model_spec(model, device_type)
    cmd = command.strip()
    if not cmd or cmd.startswith("!"):
        return True, None

    if not spec.supports_ios_cli:
        return False, f"Model {spec.pt_model} does not run Cisco IOS CLI."

    # Check family-level rules
    for family, rx, reason in _UNSUPPORTED_RULES:
        if spec.ios_family == family and rx.search(cmd):
            return False, reason

    # Check 3650 specifically (IOS-XE switch does not accept `switchport trunk encapsulation dot1q`)
    if spec.pt_model == "3650-24PS" and re.match(r"^\s*switchport\s+trunk\s+encapsulation\b", cmd, re.I):
        return False, "Catalyst 3650-24PS only supports 802.1Q and does not accept 'switchport trunk encapsulation dot1q'."

    # Check SSH support on older models
    if not spec.supports_ssh and re.match(r"^\s*(crypto\s+key\s+generate|ip\s+ssh)\b", cmd, re.I):
        return False, f"Model {spec.pt_model} does not support SSH configuration in Packet Tracer."

    # Check NAT on switches
    if not spec.supports_nat and re.match(r"^\s*ip\s+nat\b", cmd, re.I):
        return False, f"Model {spec.pt_model} does not support NAT/PAT in Packet Tracer."

    return True, None
