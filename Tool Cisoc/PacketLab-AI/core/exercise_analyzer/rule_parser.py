"""Deterministic CCNP-aware offline Cisco Packet Tracer exercise parser.

Extracts structured devices, interfaces, addressing tables, links, VLANs,
inter-VLAN routing, static/dynamic routing (RIP/OSPF/EIGRP), DHCP, DNS,
NAT/PAT, ACLs, SSH/security, wireless, and connectivity tests directly from
text, tables, natural-language prompts, and imported .pkt files without needing
any cloud API key.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any

from models.device_catalog import (
    canonicalize_interface,
    get_default_model,
    get_model_spec,
    infer_cable_type,
    normalize_model_name,
)
from models.exercise import (
    AclRuleSpec,
    AnalysisIssue,
    CableType,
    ConnectivityTestSpec,
    DeviceSpec,
    DeviceType,
    DhcpPoolSpec,
    DnsRecordSpec,
    ExerciseDocument,
    ExerciseProject,
    InterfaceConfig,
    LinkSpec,
    NatRuleSpec,
    RoutingSpec,
    SecuritySpec,
    ServerServicesSpec,
    StaticRouteSpec,
    VlanSpec,
    WirelessSpec,
)

IPV4_RE = r"(?:\d{1,3}\.){3}\d{1,3}"
CIDR_RE = rf"({IPV4_RE})/(\d{{1,2}})"
IPV6_CIDR_RE = r"([0-9a-fA-F:]+::[0-9a-fA-F:]*/\d{1,3}|(?:[0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}/\d{1,3})"
IFACE_TOKEN_RE = (
    r"(?:\b(?:GigabitEthernet|FastEthernet|Ethernet|Serial|Loopback|Vlan|Port-channel|"
    r"Gig|Gi|Ge|Fa|Fe|Se|Lo|Po)\s*\d+(?:/\d+)*(?:\.\d+)?|"
    r"\b[GFSE]\d+/\d+(?:/\d+)?(?:\.\d+)?)"
)


def prefix_to_mask(prefix: int) -> str:
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask)


def mask_to_wildcard(mask: str) -> str:
    try:
        return str(ipaddress.IPv4Network(f"0.0.0.0/{mask}").hostmask)
    except Exception:
        return "0.0.0.255"


def network_of(ip_str: str, mask_str: str) -> tuple[str, str]:
    iface = ipaddress.IPv4Interface(f"{ip_str}/{mask_str}")
    return str(iface.network.network_address), str(iface.network.hostmask)


def _guess_device_type(name: str, context: str = "") -> DeviceType:
    low = name.lower()
    ctx = context.lower()
    if any(k in low for k in ("mls", "l3sw", "l3-sw", "core-sw", "dist-sw", "3560", "3650")):
        return DeviceType.L3_SWITCH
    if re.search(r"\b(3560|3650|layer\s*3\s*switch|multilayer\s*switch)\b", ctx):
        if low.startswith(("sw", "s", "mls", "dsw", "csw")):
            return DeviceType.L3_SWITCH
    if any(k in low for k in ("asa", "fw", "firewall")):
        return DeviceType.FIREWALL
    if any(k in low for k in ("phone", "voip", "7960")):
        return DeviceType.IP_PHONE
    if any(k in low for k in ("cloud", "isp-cloud", "wan-cloud")):
        return DeviceType.CLOUD
    if any(k in low for k in ("modem", "dsl")):
        return DeviceType.MODEM
    if any(k in low for k in ("wrt", "wrouter", "wifi-r", "home-r")) or re.match(r"^wr\d+$", low):
        return DeviceType.WIRELESS_ROUTER
    if re.match(r"^(ap|wap)\d*$", low) or "accesspoint" in low or "access-point" in low:
        return DeviceType.ACCESS_POINT
    if any(k in low for k in ("srv", "server", "web", "dns", "dhcp-s", "ftp", "ntp", "tftp")):
        return DeviceType.SERVER
    if "laptop" in low or re.match(r"^lap\d*$", low):
        return DeviceType.LAPTOP
    if re.match(r"^(pc|host|client|ws|user)[-_a-z0-9]*$", low):
        return DeviceType.PC
    if re.match(r"^(sw|s|switch)[-_]?\d+[a-z0-9-]*$", low) or "switch" in low:
        return DeviceType.L2_SWITCH
    if re.match(r"^(r|rtr|router|hq|branch|isp|gw|edge|core)[-_]?\d*[a-z0-9-]*$", low) or "router" in low:
        return DeviceType.ROUTER
    return DeviceType.PC


def _pt_kind_to_device_type(kind: str, model: str) -> DeviceType:
    m = (model or "").lower()
    k = (kind or "").lower()
    if "3560" in m or "3650" in m:
        return DeviceType.L3_SWITCH
    if "5505" in m or "asa" in m or "firewall" in k:
        return DeviceType.FIREWALL
    if "7960" in m or "phone" in k:
        return DeviceType.IP_PHONE
    if "cloud" in m or "cloud" in k:
        return DeviceType.CLOUD
    if "modem" in m:
        return DeviceType.MODEM
    if "wrt" in m or "homerouter" in m:
        return DeviceType.WIRELESS_ROUTER
    if "accesspoint" in m or "ap" in k:
        return DeviceType.ACCESS_POINT
    if "server" in m or "server" in k:
        return DeviceType.SERVER
    if "laptop" in m or "laptop" in k:
        return DeviceType.LAPTOP
    if "pc" in m or "pc" in k:
        return DeviceType.PC
    if "switch" in k or "2960" in m or "2950" in m:
        return DeviceType.L2_SWITCH
    if "router" in k or any(r in m for r in ("2911", "1941", "2811", "1841", "4321", "4331", "2901")):
        return DeviceType.ROUTER
    return DeviceType.PC


class DeterministicExerciseParser:
    """Offline Cisco exercise specification extractor preserving every explicit requirement."""

    def parse(self, document: ExerciseDocument, project_name: str = "") -> ExerciseProject:
        raw = document.raw_text or ""
        project = ExerciseProject(
            name=project_name or self._extract_title(raw),
            raw_prompt=raw,
            source_files=list(document.source_paths),
            document=document,
            ai_provider_used="offline_deterministic",
        )

        # 1. Seed from imported .pkt topology if present
        self._import_existing_pkt(document, project)

        # 2. Extract objectives
        project.objectives = self._extract_objectives(raw)

        # 3. Extract VLANs
        project.vlans = self._extract_vlans(raw)

        # 4. Extract explicit device declarations and addressing tables
        self._extract_devices_from_declarations(raw, project)
        self._extract_addressing_table(raw, project)
        self._extract_inline_device_ips(raw, project)

        # 5. Extract links / cabling statements
        self._extract_links(raw, project)

        # 6. Extract VLAN port assignments, trunks, router-on-a-stick, L3 SVIs
        self._extract_vlan_and_trunk_rules(raw, project)

        # 7. Extract routing (Static, Default, RIP, OSPF, EIGRP, L3 switch routing)
        self._extract_routing(raw, project)

        # 8. Extract services (DHCP, DNS, NAT/PAT, HTTP/HTTPS, FTP, NTP, ACLs)
        self._extract_dhcp(raw, project)
        self._extract_dns_and_server_services(raw, project)
        self._extract_nat(raw, project)
        self._extract_acls(raw, project)

        # 9. Extract security, SSH, port security, STP/RSTP, EtherChannel, wireless
        self._extract_security_and_switching(raw, project)
        self._extract_wireless(raw, project)

        # 10. Extract connectivity tests
        project.connectivity_tests = self._extract_connectivity_tests(raw, project)

        # 11. Infer missing links only when topology is unambiguously implied (e.g., subnet matching),
        #     and flag any missing or conflicting requirements in analysis_issues.
        self._infer_missing_subnet_links(project)
        self._audit_requirements(project)

        return project

    def _extract_title(self, raw: str) -> str:
        for line in raw.splitlines():
            s = line.strip().lstrip("#").strip()
            if not s or s.startswith(("===", "---", "[PDF ", "[Table ")):
                continue
            m = re.match(r"^(?:title|lab|exercise|project)\s*[:\-]\s*(.+)$", s, re.I)
            if m:
                return m.group(1).strip()[:90]
            if 5 <= len(s) <= 85 and not re.match(r"^(?:device|interface|step|part)\b", s, re.I):
                return s[:90]
        return "Cisco Packet Tracer Lab"

    def _extract_objectives(self, raw: str) -> list[str]:
        objectives: list[str] = []
        in_obj = False
        for line in raw.splitlines():
            s = line.strip()
            if re.match(r"^(?:#*\s*)?(?:objectives?|goals?|requirements?|tasks?)\b", s, re.I):
                in_obj = True
                continue
            if in_obj:
                if not s:
                    if objectives:
                        in_obj = False
                    continue
                if re.match(r"^(?:#*\s*)?(?:addressing|topology|devices?|instructions?|step\s+1|part\s+1|===)", s, re.I):
                    in_obj = False
                    continue
                cleaned = re.sub(r"^[-*•\d.)]+\s*", "", s).strip()
                if len(cleaned) >= 6:
                    objectives.append(cleaned)
        if not objectives:
            # Summarize detected technical domains as objectives
            low = raw.lower()
            if "vlan" in low:
                objectives.append("Configure VLANs, access ports, and 802.1Q trunking.")
            if "inter-vlan" in low or "router-on-a-stick" in low or "subinterface" in low:
                objectives.append("Configure Inter-VLAN routing for cross-VLAN connectivity.")
            if "ospf" in low:
                objectives.append("Configure OSPF dynamic routing across routers.")
            if "eigrp" in low:
                objectives.append("Configure EIGRP dynamic routing.")
            if re.search(r"\brip\b", low):
                objectives.append("Configure RIPv2 dynamic routing.")
            if "static route" in low or "default route" in low:
                objectives.append("Configure static and/or default routing.")
            if "dhcp" in low:
                objectives.append("Configure DHCP address assignment and exclusions.")
            if "nat" in low or "pat" in low:
                objectives.append("Configure NAT/PAT address translation.")
            if "acl" in low or "access-list" in low or "access list" in low:
                objectives.append("Configure and apply Cisco IOS Access Control Lists (ACLs).")
            if not objectives:
                objectives.append("Build network topology, assign IP addressing, and verify end-to-end connectivity.")
        return objectives[:12]

    def _import_existing_pkt(self, doc: ExerciseDocument, project: ExerciseProject) -> None:
        for d in doc.imported_pkt_devices:
            hostname = d.get("hostname") or "Device"
            dtype = _pt_kind_to_device_type(d.get("kind", ""), d.get("model", ""))
            model = normalize_model_name(d.get("model"), dtype.value)
            dev = DeviceSpec(
                hostname=hostname,
                device_type=dtype,
                model=model,
                x=float(d.get("x") or 0.0),
                y=float(d.get("y") or 0.0),
                default_gateway=d.get("default_gateway") or None,
            )
            if d.get("ip_address"):
                dev.interfaces.append(
                    InterfaceConfig(
                        name="FastEthernet0",
                        ip_address=d["ip_address"],
                        subnet_mask=d.get("subnet_mask") or "255.255.255.0",
                    )
                )
            for v in d.get("vlans", []):
                if v["vlan_id"] != 1:
                    dev.vlans.append(VlanSpec(vlan_id=v["vlan_id"], name=v.get("name") or f"VLAN{v['vlan_id']}"))
            project.devices.append(dev)

        for lk in doc.imported_pkt_links:
            src = lk.get("source_device", "")
            dst = lk.get("target_device", "")
            if src and dst:
                ctype = CableType.SERIAL_DCE if lk.get("link_type") == "eSerial" else (
                    CableType.CROSSOVER if lk.get("cable_subtype") == "eCrossOver" else CableType.STRAIGHT_THROUGH
                )
                project.links.append(
                    LinkSpec(
                        source_device=src,
                        source_port=lk.get("source_port", ""),
                        target_device=dst,
                        target_port=lk.get("target_port", ""),
                        cable_type=ctype,
                    )
                )

    def _ensure_device(
        self,
        project: ExerciseProject,
        hostname: str,
        device_type: DeviceType | None = None,
        model: str | None = None,
        context: str = "",
    ) -> DeviceSpec:
        clean_name = hostname.strip().strip(".,:;()[]{}")
        existing = project.get_device(clean_name)
        if existing is not None:
            if model:
                resolved = normalize_model_name(model, existing.device_type.value)
                existing.model = resolved
                if resolved in ("3560-24PS", "3650-24PS"):
                    existing.device_type = DeviceType.L3_SWITCH
            return existing

        dtype = device_type or _guess_device_type(clean_name, context)
        resolved_model = normalize_model_name(model, dtype.value) if model else get_default_model(dtype.value)
        if resolved_model in ("3560-24PS", "3650-24PS"):
            dtype = DeviceType.L3_SWITCH
        elif resolved_model == "5505":
            dtype = DeviceType.FIREWALL
        dev = DeviceSpec(hostname=clean_name, device_type=dtype, model=resolved_model)
        project.devices.append(dev)
        return dev

    def _ensure_interface(self, dev: DeviceSpec, iface_name: str) -> InterfaceConfig:
        canon = canonicalize_interface(iface_name, dev.model)
        for iface in dev.interfaces:
            if iface.name.lower() == canon.lower():
                return iface
        ic = InterfaceConfig(name=canon)
        dev.interfaces.append(ic)
        return ic

    def _extract_vlans(self, raw: str) -> list[VlanSpec]:
        vlans: dict[int, VlanSpec] = {}
        # Patterns like: "VLAN 10: Sales (192.168.10.0/24)", "VLAN 20 - Engineering", "VLAN 10 Name Students"
        for m in re.finditer(
            r"\bVLAN\s+(\d{1,4})\b(?:[^\n]{0,60})",
            raw,
            re.I,
        ):
            vid = int(m.group(1))
            if vid < 1 or vid > 4094 or vid in (1002, 1003, 1004, 1005):
                continue
            tail = m.group(0)[m.end(1) - m.start(0) :]
            name = None
            nm = re.search(
                r"(?:\bname\b\s*[:=]?\s*|^\s*[:\-–=]\s*|\(\s*)([A-Za-z][A-Za-z0-9_-]{1,28})",
                tail,
                re.I,
            )
            if nm:
                cand = nm.group(1).strip()
                if cand.lower() not in (
                    "and", "to", "on", "for", "with", "is", "are", "ports", "port",
                    "trunk", "access", "interface", "subnet", "network", "gateway", "ip",
                    "pc", "switch", "router", "only", "allowed", "tagged", "untagged",
                ):
                    name = cand
            subnet = None
            sm = re.search(CIDR_RE, tail)
            if sm:
                subnet = f"{sm.group(1)}/{sm.group(2)}"
            if vid not in vlans:
                vlans[vid] = VlanSpec(vlan_id=vid, name=name or f"VLAN{vid}", subnet=subnet)
            else:
                if name and vlans[vid].name == f"VLAN{vid}":
                    vlans[vid].name = name
                if subnet and not vlans[vid].subnet:
                    vlans[vid].subnet = subnet
        return [vlans[k] for k in sorted(vlans)]

    def _extract_devices_from_declarations(self, raw: str, project: ExerciseProject) -> None:
        # Pattern 1: "R1 (2911)", "S1 (Cisco 2960)", "MLS1 (3560-24PS)", "ASA1 (ASA 5505)"
        model_pat = (
            r"(?:Cisco\s+|Catalyst\s+|ISR\s*|ASA\s*|Linksys\s*)?"
            r"(?:2911|1941|2901|4321|4331|ISR4321|ISR4331|2811|1841|Router-PT|"
            r"2960(?:-24TT)?|2950(?:-24)?|Switch-PT|3560(?:-24PS)?|3650(?:-24PS)?|"
            r"PC-PT|Laptop-PT|Server-PT|AccessPoint-PT(?:-N)?|WRT300N|Linksys-WRT300N|"
            r"HomeRouter-PT-AC|5505|7960|Cloud-PT|DSL-Modem-PT)"
        )
        name_pat = r"\b([A-Za-z][A-Za-z0-9_-]{1,20})\b"

        for line in raw.splitlines():
            # e.g. "Router R1 (2911)" or "R1: Cisco 2911" or "S1 (2960)"
            for m in re.finditer(rf"{name_pat}\s*\(\s*({model_pat})\s*\)", line, re.I):
                dname, dmodel = m.group(1), m.group(2)
                if dname.lower() in ("cisco", "catalyst", "router", "switch", "model", "type", "device", "use", "with"):
                    continue
                self._ensure_device(project, dname, model=dmodel, context=line)

            # e.g. "2911 Router: R1, R2" or "Cisco 2960 switches: S1, S2" or "Switches (2960): S1, S2"
            m2 = re.search(
                rf"({model_pat})[^\n:]{{0,30}}:\s*([A-Za-z0-9_,\s-]+)$",
                line.strip(),
                re.I,
            )
            if m2:
                dmodel = m2.group(1)
                names_str = m2.group(2)
                for tok in re.split(r"[,/&]|\band\b", names_str):
                    tok = tok.strip().split()[0] if tok.strip() else ""
                    if re.match(r"^[A-Za-z][A-Za-z0-9_-]{0,18}$", tok) and tok.lower() not in (
                        "router", "routers", "switch", "switches", "pc", "pcs", "server", "servers", "with", "using"
                    ):
                        self._ensure_device(project, tok, model=dmodel, context=line)

            # e.g. "Devices: R1, S1, PC1, PC2, Server1" or "PCs: PC1, PC2"
            m3 = re.match(
                r"^(?:[-*•]\s*)?(?:devices?|routers?|switches?|layer\s*3\s*switches?|mls|pcs?|hosts?|laptops?|servers?|firewalls?|access\s*points?|wireless\s*routers?|ip\s*phones?|clouds?)\s*(?:\(([^)]+)\))?\s*[:\-]\s*(.+)$",
                line.strip(),
                re.I,
            )
            if m3:
                hint_model = m3.group(1)
                prefix_low = line.split(":")[0].lower()
                hint_type: DeviceType | None = None
                if "layer 3" in prefix_low or "mls" in prefix_low:
                    hint_type = DeviceType.L3_SWITCH
                elif "wireless router" in prefix_low:
                    hint_type = DeviceType.WIRELESS_ROUTER
                elif "access point" in prefix_low:
                    hint_type = DeviceType.ACCESS_POINT
                elif "firewall" in prefix_low:
                    hint_type = DeviceType.FIREWALL
                elif "phone" in prefix_low:
                    hint_type = DeviceType.IP_PHONE
                elif "cloud" in prefix_low:
                    hint_type = DeviceType.CLOUD
                elif "router" in prefix_low:
                    hint_type = DeviceType.ROUTER
                elif "switch" in prefix_low:
                    hint_type = DeviceType.L2_SWITCH
                elif "server" in prefix_low:
                    hint_type = DeviceType.SERVER
                elif "laptop" in prefix_low:
                    hint_type = DeviceType.LAPTOP
                elif "pc" in prefix_low or "host" in prefix_low:
                    hint_type = DeviceType.PC

                for chunk in re.split(r"[,;]", m3.group(2)):
                    chunk = chunk.strip()
                    if not chunk:
                        continue
                    sub_m = re.match(rf"^([A-Za-z][A-Za-z0-9_-]{{0,18}})(?:\s*\(([^)]+)\))?", chunk)
                    if sub_m:
                        cand_name = sub_m.group(1)
                        cand_model = sub_m.group(2) or hint_model
                        if cand_name.lower() not in (
                            "and", "or", "with", "connected", "to", "configure", "the", "a", "an", "ip", "vlan"
                        ):
                            self._ensure_device(
                                project,
                                cand_name,
                                device_type=hint_type,
                                model=cand_model if cand_model and re.search(model_pat, cand_model, re.I) else None,
                                context=line,
                            )

    def _extract_addressing_table(self, raw: str, project: ExerciseProject) -> None:
        """Parse pipe-delimited or whitespace-column addressing tables accurately."""
        last_device: str | None = None
        for line in raw.splitlines():
            stripped = line.strip()
            if not stripped or set(stripped) <= set("-|=+: "):
                continue
            # Ignore header lines
            if re.search(r"\bdevice\b.*\b(interface|ip\s*address)\b", stripped, re.I):
                continue

            # Pipe-delimited table row (DOCX / Markdown)
            if "|" in stripped:
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                if len(cells) >= 3:
                    self._parse_table_cells(cells, project, last_device_ref := [last_device])
                    last_device = last_device_ref[0]
                    continue

            # Whitespace-aligned row containing an IPv4 or IPv6 address or DHCP keyword
            has_ip = bool(re.search(IPV4_RE, stripped)) or bool(re.search(IPV6_CIDR_RE, stripped))
            has_dhcp = bool(re.search(r"\bDHCP\b", stripped, re.I)) and bool(re.search(r"\b(?:NIC|Fa|Gi|G0|F0|Vlan|S0)\b", stripped, re.I))
            if has_ip or has_dhcp:
                # Match rows like: "R1   G0/0   192.168.10.1   255.255.255.0   N/A"
                # or "     G0/1   192.168.20.1/24"
                # or "PC1  NIC    192.168.10.10  255.255.255.0   192.168.10.1"
                row_m = re.match(
                    rf"^(?:[-*•]\s*)?(?:([A-Za-z][A-Za-z0-9_-]{{0,18}})\s+)?({IFACE_TOKEN_RE}|NIC|LAN|WAN)\s+(.+)$",
                    stripped,
                    re.I,
                )
                if row_m:
                    dname = row_m.group(1) or last_device
                    iface_raw = row_m.group(2)
                    rest = row_m.group(3)
                    if dname and dname.lower() not in (
                        "interface", "ip", "address", "network", "route", "static", "default", "pool", "vlan", "connect", "ping", "from", "to", "permit", "deny", "nat"
                    ):
                        last_device = dname
                        self._apply_address_row(project, dname, iface_raw, rest, stripped)

    def _parse_table_cells(
        self, cells: list[str], project: ExerciseProject, last_device_ref: list[str | None]
    ) -> None:
        dcell = cells[0].strip()
        if dcell and dcell.lower() not in ("", '""', "same"):
            if re.match(r"^[A-Za-z][A-Za-z0-9_-]{0,20}$", dcell):
                last_device_ref[0] = dcell
        dname = last_device_ref[0]
        if not dname:
            return
        if dname.lower() in ("device", "hostname", "router", "switch", "vlan", "network", "pool"):
            return

        iface_raw = cells[1].strip() if len(cells) > 1 else ""
        rest = " ".join(cells[2:])
        if not (re.search(IPV4_RE, rest) or re.search(IPV6_CIDR_RE, rest) or "dhcp" in rest.lower()):
            return
        self._apply_address_row(project, dname, iface_raw, rest, " | ".join(cells))

    def _apply_address_row(
        self, project: ExerciseProject, dname: str, iface_raw: str, rest: str, full_line: str
    ) -> None:
        dev = self._ensure_device(project, dname, context=full_line)
        iface_name = iface_raw.strip()
        if iface_name.lower() in ("nic", "lan", "", "eth0"):
            iface_name = "FastEthernet0" if dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER) else "GigabitEthernet0/0"
        iface = self._ensure_interface(dev, iface_name)

        # Subinterface dot1Q auto-detection (e.g. G0/0.10 -> encap dot1q 10)
        sub_m = re.search(r"\.(\d+)$", iface.name)
        if sub_m and iface.encapsulation_dot1q is None:
            iface.encapsulation_dot1q = int(sub_m.group(1))

        # Check DHCP
        if re.search(r"\bDHCP\b", rest, re.I) and not re.search(IPV4_RE, rest):
            iface.dhcp_client = True
            dev.dhcp_enabled = True
            return

        # Parse IPv6 CIDR if present
        v6_m = re.search(IPV6_CIDR_RE, rest)
        if v6_m:
            iface.ipv6_address = v6_m.group(1)
            if dev.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH):
                dev.ipv6_unicast_routing = True

        # Parse IPv4 CIDR (e.g., 192.168.10.1/24) or IP + Mask + Gateway
        cidr_m = re.search(CIDR_RE, rest)
        ips = re.findall(IPV4_RE, rest)
        if cidr_m:
            iface.ip_address = cidr_m.group(1)
            prefix = int(cidr_m.group(2))
            if 0 <= prefix <= 32:
                iface.subnet_mask = prefix_to_mask(prefix)
            # Remaining IPs after CIDR could be gateway / DNS
            remaining_ips = [ip for ip in ips if ip != iface.ip_address]
            if remaining_ips and dev.device_type in (
                DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER, DeviceType.L2_SWITCH
            ):
                dev.default_gateway = remaining_ips[0]
                if len(remaining_ips) > 1:
                    dev.dns_server = remaining_ips[1]
        elif ips:
            iface.ip_address = ips[0]
            if len(ips) >= 2 and (ips[1].startswith("255.") or ips[1].startswith("254.") or ips[1].startswith("128.")):
                iface.subnet_mask = ips[1]
                if len(ips) >= 3 and dev.device_type in (
                    DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER, DeviceType.L2_SWITCH
                ):
                    dev.default_gateway = ips[2]
                if len(ips) >= 4 and dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER):
                    dev.dns_server = ips[3]
            elif len(ips) >= 2:
                # Possibly IP + Gateway without explicit mask
                if dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER):
                    dev.default_gateway = ips[1]

        # Also check explicit "GW 192.168.10.1" or "gateway: 192.168.10.1" or "DNS 192.168.10.20"
        gw_m = re.search(rf"(?:default[- ]?gateway|gateway|gw)\s*[:=]?\s*({IPV4_RE})", full_line, re.I)
        if gw_m:
            dev.default_gateway = gw_m.group(1)
        dns_m = re.search(rf"(?:dns(?:\s+server)?)\s*[:=]?\s*({IPV4_RE})", full_line, re.I)
        if dns_m:
            dev.dns_server = dns_m.group(1)

    def _extract_inline_device_ips(self, raw: str, project: ExerciseProject) -> None:
        """Parse inline natural-language IP sentences like 'PC1 has IP 192.168.10.10/24 gateway 192.168.10.1'."""
        for line in raw.splitlines():
            s = line.strip()
            if not s or "|" in s:
                continue
            # e.g. "PC1: 192.168.10.10/24, gateway 192.168.10.1" or "Server1 IP 192.168.10.20 255.255.255.0"
            m = re.match(
                rf"^(?:[-*•]\s*)?([A-Za-z][A-Za-z0-9_-]{{0,18}})\s*(?:\(([^)]+)\))?\s*(?:[:\-]|has\s+|with\s+|ip(?:\s+address)?\s*[:=]?\s*)(.+)$",
                s,
                re.I,
            )
            if not m:
                continue
            dname = m.group(1)
            if dname.lower() in (
                "title", "lab", "exercise", "project", "objectives", "objective", "instructions",
                "configuration", "services", "routing", "connections", "topology", "addressing",
                "vlan", "vlans", "pool", "dhcp", "dns", "nat", "pat", "acl", "ospf", "eigrp", "rip",
                "static", "default", "route", "network", "subnet", "connect", "link", "ping",
                "step", "part", "task", "server", "router", "switch", "device",
                "devices", "routers", "switches", "pcs", "hosts", "servers", "note", "excluded",
            ):
                continue
            tail = m.group(3)
            # Check if tail has explicit interface+IP pairs like "G0/0 192.168.1.1/24, G0/1 10.0.0.1/30"
            iface_pairs = list(
                re.finditer(
                    rf"({IFACE_TOKEN_RE})\s*(?:[:=]|ip(?:\s+address)?\s*)?\s*({IPV4_RE})(?:/(\d{{1,2}})|\s+(255\.\d{{1,3}}\.\d{{1,3}}\.\d{{1,3}}))?",
                    tail,
                    re.I,
                )
            )
            if iface_pairs:
                dev = self._ensure_device(project, dname, context=s)
                for im in iface_pairs:
                    ic = self._ensure_interface(dev, im.group(1))
                    ic.ip_address = im.group(2)
                    if im.group(3):
                        ic.subnet_mask = prefix_to_mask(int(im.group(3)))
                    elif im.group(4):
                        ic.subnet_mask = im.group(4)
                    sub_m = re.search(r"\.(\d+)$", ic.name)
                    if sub_m:
                        ic.encapsulation_dot1q = int(sub_m.group(1))
                continue

            # End device IP without interface name
            if re.search(r"\bDHCP\b", tail, re.I) and not re.search(IPV4_RE, tail):
                dev = self._ensure_device(project, dname, context=s)
                if dev.device_type in (DeviceType.PC, DeviceType.LAPTOP):
                    ic = self._ensure_interface(dev, "FastEthernet0")
                    ic.dhcp_client = True
                    dev.dhcp_enabled = True
                continue

            cidr_m = re.search(CIDR_RE, tail)
            ip_mask_m = re.search(rf"({IPV4_RE})\s+(255\.\d{{1,3}}\.\d{{1,3}}\.\d{{1,3}})", tail)
            if cidr_m or ip_mask_m:
                dev = self._ensure_device(project, dname, context=s)
                default_if = "FastEthernet0" if dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER) else (
                    "Vlan1" if dev.device_type == DeviceType.L2_SWITCH else "GigabitEthernet0/0"
                )
                ic = self._ensure_interface(dev, default_if)
                if cidr_m:
                    ic.ip_address = cidr_m.group(1)
                    ic.subnet_mask = prefix_to_mask(int(cidr_m.group(2)))
                elif ip_mask_m:
                    ic.ip_address = ip_mask_m.group(1)
                    ic.subnet_mask = ip_mask_m.group(2)
                gw_m = re.search(rf"(?:gateway|gw)\s*[:=]?\s*({IPV4_RE})", tail, re.I)
                if gw_m:
                    dev.default_gateway = gw_m.group(1)
                dns_m = re.search(rf"(?:dns)\s*[:=]?\s*({IPV4_RE})", tail, re.I)
                if dns_m:
                    dev.dns_server = dns_m.group(1)

    def _extract_links(self, raw: str, project: ExerciseProject) -> None:
        """Extract explicit connection statements like 'R1 G0/0 -- S1 G0/1' or 'Connect PC1 to S1 Fa0/1'."""
        # Pattern A: "DEV1 [PORT1] (--|<-->|to|connected to) DEV2 [PORT2]"
        link_patterns = [
            re.compile(
                rf"\b([A-Za-z][A-Za-z0-9_-]{{0,18}})\s+({IFACE_TOKEN_RE})(?:\s*\((DCE|DTE)\))?\s*"
                rf"(?:<-->|<->|-->|--|to|connected\s+to)\s*"
                rf"([A-Za-z][A-Za-z0-9_-]{{0,18}})\s+({IFACE_TOKEN_RE})(?:\s*\((DCE|DTE)\))?",
                re.I,
            ),
            re.compile(
                rf"\bconnect\s+([A-Za-z][A-Za-z0-9_-]{{0,18}})(?:\s*\(?({IFACE_TOKEN_RE})\)?)?\s+"
                rf"to\s+([A-Za-z][A-Za-z0-9_-]{{0,18}})(?:\s*\(?({IFACE_TOKEN_RE})\)?)?",
                re.I,
            ),
            re.compile(
                rf"\b([A-Za-z][A-Za-z0-9_-]{{0,18}})\s*(?:<-->|<->|--)\s*([A-Za-z][A-Za-z0-9_-]{{0,18}})\b",
                re.I,
            ),
        ]

        seen_pairs: set[tuple[str, str, str, str]] = {
            (l.source_device.lower(), l.source_port.lower(), l.target_device.lower(), l.target_port.lower())
            for l in project.links
        }
        known_names = {d.hostname.lower(): d.hostname for d in project.devices}

        for line in raw.splitlines():
            s = line.strip()
            if not s or "|" in s:
                continue

            # Try explicit port-to-port match first
            matched = False
            for m in link_patterns[0].finditer(s):
                d1, p1, role1, d2, p2, role2 = m.groups()
                if d1.lower() in ("connect", "link", "from", "cable") or d2.lower() in ("with", "using", "via"):
                    continue
                dev1 = self._ensure_device(project, d1, context=s)
                dev2 = self._ensure_device(project, d2, context=s)
                cp1 = canonicalize_interface(p1, dev1.model)
                cp2 = canonicalize_interface(p2, dev2.model)
                key = (dev1.hostname.lower(), cp1.lower(), dev2.hostname.lower(), cp2.lower())
                rkey = (dev2.hostname.lower(), cp2.lower(), dev1.hostname.lower(), cp1.lower())
                if key not in seen_pairs and rkey not in seen_pairs:
                    ctype_str = infer_cable_type(dev1.device_type.value, dev2.device_type.value, cp1, cp2)
                    if "crossover" in s.lower():
                        ctype_str = "crossover"
                    elif "fiber" in s.lower():
                        ctype_str = "fiber"
                    elif "serial" in s.lower() or cp1.lower().startswith("serial"):
                        ctype_str = "serial_dce"
                    dce_dev = None
                    if ctype_str == "serial_dce":
                        if role2 and role2.upper() == "DCE":
                            dce_dev = dev2.hostname
                        else:
                            dce_dev = dev1.hostname
                    project.links.append(
                        LinkSpec(
                            source_device=dev1.hostname,
                            source_port=cp1,
                            target_device=dev2.hostname,
                            target_port=cp2,
                            cable_type=CableType(ctype_str),
                            dce_device=dce_dev,
                        )
                    )
                    seen_pairs.add(key)
                matched = True
            if matched:
                continue

            # Pattern B: "Connect PC1 to S1 Fa0/1"
            for m in link_patterns[1].finditer(s):
                d1, p1, d2, p2 = m.groups()
                if d1.lower() in ("the", "all", "a", "each", "devices") or d2.lower() in ("the", "all", "a"):
                    continue
                dev1 = self._ensure_device(project, d1, context=s)
                dev2 = self._ensure_device(project, d2, context=s)
                cp1 = canonicalize_interface(p1, dev1.model) if p1 else ""
                cp2 = canonicalize_interface(p2, dev2.model) if p2 else ""
                key = (dev1.hostname.lower(), cp1.lower(), dev2.hostname.lower(), cp2.lower())
                rkey = (dev2.hostname.lower(), cp2.lower(), dev1.hostname.lower(), cp1.lower())
                if key not in seen_pairs and rkey not in seen_pairs:
                    ctype_str = infer_cable_type(dev1.device_type.value, dev2.device_type.value, cp1, cp2)
                    project.links.append(
                        LinkSpec(
                            source_device=dev1.hostname,
                            source_port=cp1,
                            target_device=dev2.hostname,
                            target_port=cp2,
                            cable_type=CableType(ctype_str),
                            dce_device=dev1.hostname if ctype_str == "serial_dce" else None,
                        )
                    )
                    seen_pairs.add(key)
                matched = True
            if matched:
                continue

            # Pattern C: "R1 -- S1" (only when both names are already known devices)
            known_names = {d.hostname.lower(): d.hostname for d in project.devices}
            for m in link_patterns[2].finditer(s):
                d1, d2 = m.group(1), m.group(2)
                if d1.lower() in known_names and d2.lower() in known_names and d1.lower() != d2.lower():
                    dev1 = project.get_device(d1)
                    dev2 = project.get_device(d2)
                    if dev1 and dev2:
                        already = any(
                            {l.source_device.lower(), l.target_device.lower()}
                            == {dev1.hostname.lower(), dev2.hostname.lower()}
                            for l in project.links
                        )
                        if not already:
                            ctype_str = infer_cable_type(dev1.device_type.value, dev2.device_type.value)
                            project.links.append(
                                LinkSpec(
                                    source_device=dev1.hostname,
                                    source_port="",
                                    target_device=dev2.hostname,
                                    target_port="",
                                    cable_type=CableType(ctype_str),
                                )
                            )

    def _expand_port_range(self, range_expr: str) -> list[str]:
        """Expand 'Fa0/1-4' or 'FastEthernet0/1 - 5' into individual canonical port names."""
        m = re.match(
            r"^(GigabitEthernet|FastEthernet|Ethernet|Gig|Gi|Fa|Fe|G|F)\s*(\d+(?:/\d+)?/)(\d+)\s*-\s*(\d+)$",
            range_expr.strip(),
            re.I,
        )
        if m:
            prefix, slot_part, start_s, end_s = m.groups()
            start, end = int(start_s), int(end_s)
            if start <= end <= start + 48:
                return [canonicalize_interface(f"{prefix}{slot_part}{i}") for i in range(start, end + 1)]
        return [canonicalize_interface(range_expr)]

    def _extract_vlan_and_trunk_rules(self, raw: str, project: ExerciseProject) -> None:
        switches = [d for d in project.devices if d.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)]
        routers = [d for d in project.devices if d.device_type == DeviceType.ROUTER]

        # Propagate project VLANs to all switches (preserving switch-specific VLANs too)
        for sw in switches:
            existing_ids = {v.vlan_id for v in sw.vlans}
            for v in project.vlans:
                if v.vlan_id not in existing_ids and v.vlan_id != 1:
                    sw.vlans.append(v.model_copy())

        native_vlan: int | None = None
        nv_m = re.search(r"\bnative\s+vlan\s+(\d{1,4})\b", raw, re.I)
        if nv_m:
            native_vlan = int(nv_m.group(1))

        for line in raw.splitlines():
            s = line.strip()
            low = s.lower()

            # Access port assignment: "S1 Fa0/1-5 -> VLAN 10" or "Assign Fa0/1 to VLAN 10 on S1"
            acc_m = re.search(
                rf"(?:([A-Za-z][A-Za-z0-9_-]{{0,16}})\s+)?({IFACE_TOKEN_RE}(?:\s*-\s*\d+)?)\s*(?:in|to|->|:|is\s+in|assigned\s+to|access)\s*VLAN\s*(\d{{1,4}})\b",
                s,
                re.I,
            )
            if acc_m and "trunk" not in low:
                sw_name, port_expr, vid = acc_m.group(1), acc_m.group(2), int(acc_m.group(3))
                target_sw = project.get_device(sw_name) if sw_name else (switches[0] if len(switches) == 1 else None)
                if target_sw and target_sw.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                    for pname in self._expand_port_range(port_expr):
                        ic = self._ensure_interface(target_sw, pname)
                        ic.switchport_mode = "access"
                        ic.access_vlan = vid

            # Also match: "PC1 is in VLAN 10" -> assign connected switch port to VLAN 10!
            pc_vlan_m = re.search(r"\b([A-Za-z][A-Za-z0-9_-]{0,16})\b[^\n]{0,25}\b(?:in|member\s+of|assigned\s+to|belongs\s+to|on)\s+VLAN\s*(\d{1,4})\b", s, re.I)
            if pc_vlan_m:
                host_name = pc_vlan_m.group(1)
                vid = int(pc_vlan_m.group(2))
                host_dev = project.get_device(host_name)
                if host_dev and host_dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER, DeviceType.IP_PHONE):
                    for lk in project.links:
                        if lk.source_device.lower() == host_dev.hostname.lower():
                            peer = project.get_device(lk.target_device)
                            if peer and peer.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and lk.target_port:
                                ic = self._ensure_interface(peer, lk.target_port)
                                ic.switchport_mode = "access"
                                ic.access_vlan = vid
                        elif lk.target_device.lower() == host_dev.hostname.lower():
                            peer = project.get_device(lk.source_device)
                            if peer and peer.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and lk.source_port:
                                ic = self._ensure_interface(peer, lk.source_port)
                                ic.switchport_mode = "access"
                                ic.access_vlan = vid

            # Trunk port assignment: "Trunk on S1 G0/1" or "S1 Fa0/24 trunk"
            if "trunk" in low:
                for tm in re.finditer(rf"(?:([A-Za-z][A-Za-z0-9_-]{{0,16}})\s+)?({IFACE_TOKEN_RE})", s, re.I):
                    dname, pname = tm.group(1), tm.group(2)
                    target = project.get_device(dname) if dname else None
                    if target is None and len(switches) == 1:
                        target = switches[0]
                    if target and target.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                        ic = self._ensure_interface(target, pname)
                        ic.switchport_mode = "trunk"
                        if native_vlan:
                            ic.native_vlan = native_vlan
                        if project.vlans:
                            allowed = sorted({v.vlan_id for v in project.vlans} | ({native_vlan} if native_vlan else set()))
                            ic.allowed_vlans = ",".join(str(v) for v in allowed)

        # Auto-configure switch-to-switch & router-on-a-stick trunks when VLANs exist
        if project.vlans:
            vlan_ids = sorted({v.vlan_id for v in project.vlans} | ({native_vlan} if native_vlan else set()))
            allowed_str = ",".join(str(v) for v in vlan_ids)
            for lk in project.links:
                d1 = project.get_device(lk.source_device)
                d2 = project.get_device(lk.target_device)
                if not d1 or not d2:
                    continue
                # Switch <-> Switch trunk
                if d1.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and d2.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                    for dev, port in ((d1, lk.source_port), (d2, lk.target_port)):
                        if port:
                            ic = self._ensure_interface(dev, port)
                            if ic.switchport_mode is None:
                                ic.switchport_mode = "trunk"
                                ic.allowed_vlans = allowed_str
                                if native_vlan:
                                    ic.native_vlan = native_vlan
                # Switch <-> Router with subinterfaces (Router-on-a-stick)
                for sw_dev, sw_port, r_dev, r_port in (
                    (d1, lk.source_port, d2, lk.target_port),
                    (d2, lk.target_port, d1, lk.source_port),
                ):
                    if sw_dev.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and r_dev.device_type == DeviceType.ROUTER:
                        has_subs = any(
                            ic.encapsulation_dot1q is not None and ic.name.startswith(r_port + ".")
                            for ic in r_dev.interfaces
                        ) if r_port else any(ic.encapsulation_dot1q is not None for ic in r_dev.interfaces)
                        if has_subs or "router-on-a-stick" in raw.lower() or "inter-vlan" in raw.lower():
                            if sw_port:
                                sw_ic = self._ensure_interface(sw_dev, sw_port)
                                sw_ic.switchport_mode = "trunk"
                                sw_ic.allowed_vlans = allowed_str
                                if native_vlan:
                                    sw_ic.native_vlan = native_vlan
                            # Ensure parent router interface exists and is up
                            if r_port:
                                parent_ic = self._ensure_interface(r_dev, r_port)
                                parent_ic.shutdown = False
                                # If router-on-a-stick requested and VLAN gateways known but subinterfaces missing, create them
                                if not has_subs and ("router-on-a-stick" in raw.lower() or "inter-vlan" in raw.lower()):
                                    for v in project.vlans:
                                        if v.subnet and v.vlan_id != 1:
                                            net = ipaddress.IPv4Network(v.subnet, strict=False)
                                            gw = v.gateway or str(list(net.hosts())[0])
                                            sub = self._ensure_interface(r_dev, f"{r_port}.{v.vlan_id}")
                                            sub.encapsulation_dot1q = v.vlan_id
                                            sub.ip_address = gw
                                            sub.subnet_mask = str(net.netmask)

            # Match PCs/Servers by subnet to VLANs if not explicitly assigned
            vlan_nets: list[tuple[int, ipaddress.IPv4Network]] = []
            for v in project.vlans:
                if v.subnet:
                    try:
                        vlan_nets.append((v.vlan_id, ipaddress.IPv4Network(v.subnet, strict=False)))
                    except Exception:
                        pass
            # Also learn VLAN subnets from router subinterfaces or L3 SVIs
            for dev in project.devices:
                for ic in dev.interfaces:
                    vid = ic.encapsulation_dot1q
                    if vid is None and ic.name.lower().startswith("vlan"):
                        try:
                            vid = int(ic.name[4:])
                        except ValueError:
                            vid = None
                    if vid and vid != 1 and ic.ip_address and ic.subnet_mask:
                        try:
                            net = ipaddress.IPv4Interface(f"{ic.ip_address}/{ic.subnet_mask}").network
                            vlan_nets.append((vid, net))
                        except Exception:
                            pass

            for lk in project.links:
                d1 = project.get_device(lk.source_device)
                d2 = project.get_device(lk.target_device)
                if not d1 or not d2:
                    continue
                for host, sw_dev, sw_port in (
                    (d1, d2, lk.target_port),
                    (d2, d1, lk.source_port),
                ):
                    if host.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER) and sw_dev.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and sw_port:
                        sw_ic = self._ensure_interface(sw_dev, sw_port)
                        if sw_ic.switchport_mode is None and host.interfaces and host.interfaces[0].ip_address:
                            try:
                                hip = ipaddress.IPv4Address(host.interfaces[0].ip_address)
                                for vid, net in vlan_nets:
                                    if hip in net:
                                        sw_ic.switchport_mode = "access"
                                        sw_ic.access_vlan = vid
                                        break
                            except Exception:
                                pass

        # Layer 3 switch SVI routing if L3 switch has multiple VLAN SVIs
        for dev in project.devices:
            if dev.device_type == DeviceType.L3_SWITCH:
                svis = [ic for ic in dev.interfaces if ic.name.lower().startswith("vlan") and ic.ip_address]
                if len(svis) >= 2 or "inter-vlan" in raw.lower():
                    # Ensure every project VLAN with known subnet has an SVI if none set
                    if not svis:
                        for v in project.vlans:
                            if v.subnet and v.vlan_id != 1:
                                net = ipaddress.IPv4Network(v.subnet, strict=False)
                                gw = v.gateway or str(list(net.hosts())[0])
                                svi = self._ensure_interface(dev, f"Vlan{v.vlan_id}")
                                svi.ip_address = gw
                                svi.subnet_mask = str(net.netmask)

    def _extract_routing(self, raw: str, project: ExerciseProject) -> None:
        l3_devices = [d for d in project.devices if d.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH)]
        if not l3_devices:
            return
        low = raw.lower()

        # 1. Explicit static & default routes
        for line in raw.splitlines():
            s = line.strip()
            # "R1: ip route 192.168.20.0 255.255.255.0 10.0.0.2" or "Static route on R1 to 192.168.20.0/24 via 10.0.0.2"
            st_m = re.search(
                rf"(?:([A-Za-z][A-Za-z0-9_-]{{0,16}})[^\n]{{0,20}})?\bip\s+route\s+({IPV4_RE})\s+({IPV4_RE})\s+({IPV4_RE}|{IFACE_TOKEN_RE})",
                s,
                re.I,
            )
            if st_m:
                dname, dest, mask, nh = st_m.groups()
                target = project.get_device(dname) if dname else (l3_devices[0] if len(l3_devices) == 1 else None)
                if target:
                    is_ip = bool(re.match(rf"^{IPV4_RE}$", nh))
                    target.static_routes.append(
                        StaticRouteSpec(
                            destination=dest,
                            mask=mask,
                            next_hop=nh if is_ip else None,
                            exit_interface=None if is_ip else canonicalize_interface(nh, target.model),
                        )
                    )
                continue

            # Natural language static route (either "Static route on R2 to 192.168.10.0/24 via 10.0.0.1"
            # or "R2: static route to 192.168.10.0/24 via 10.0.0.1")
            if re.search(r"\bstatic\s+route\b", s, re.I):
                cidr_m = re.search(rf"({IPV4_RE})/(\d{{1,2}})", s)
                via_m = re.search(rf"(?:via|next[- ]?hop)\s+({IPV4_RE}|{IFACE_TOKEN_RE})", s, re.I)
                if cidr_m and via_m:
                    target = None
                    on_m = re.search(r"\bon\s+([A-Za-z][A-Za-z0-9_-]{0,16})\b", s, re.I)
                    if on_m:
                        target = project.get_device(on_m.group(1))
                    if target is None:
                        for d in l3_devices:
                            if re.search(rf"\b{re.escape(d.hostname)}\b", s):
                                target = d
                                break
                    if target:
                        nh = via_m.group(1)
                        is_ip = bool(re.match(rf"^{IPV4_RE}$", nh))
                        target.static_routes.append(
                            StaticRouteSpec(
                                destination=cidr_m.group(1),
                                mask=prefix_to_mask(int(cidr_m.group(2))),
                                next_hop=nh if is_ip else None,
                                exit_interface=None if is_ip else canonicalize_interface(nh, target.model),
                            )
                        )
                    continue

            # Natural language default route ("Default route on R1 via 10.0.0.2" or "R1 default route via 10.0.0.2")
            if re.search(r"\bdefault\s+route\b", s, re.I):
                via_m = re.search(rf"(?:via|next[- ]?hop|through|out)\s+({IPV4_RE}|{IFACE_TOKEN_RE})", s, re.I)
                if via_m:
                    target = None
                    on_m = re.search(r"\bon\s+([A-Za-z][A-Za-z0-9_-]{0,16})\b", s, re.I)
                    if on_m:
                        target = project.get_device(on_m.group(1))
                    if target is None:
                        for d in l3_devices:
                            if re.search(rf"\b{re.escape(d.hostname)}\b", s):
                                target = d
                                break
                    if target:
                        nh = via_m.group(1)
                        is_ip = bool(re.match(rf"^{IPV4_RE}$", nh))
                        target.static_routes.append(
                            StaticRouteSpec(
                                destination="0.0.0.0",
                                mask="0.0.0.0",
                                next_hop=nh if is_ip else None,
                                exit_interface=None if is_ip else canonicalize_interface(nh, target.model),
                            )
                        )
                    continue

        # 2. OSPF
        if re.search(r"\bospf\b", low):
            proc_m = re.search(r"\bospf\s+(?:process(?:\s+id)?\s*)?(\d+)\b", raw, re.I)
            area_m = re.search(r"\barea\s+(\d+)\b", raw, re.I)
            pid = int(proc_m.group(1)) if proc_m else 1
            area = int(area_m.group(1)) if area_m else 0
            default_orig = "default-information originate" in low or "default route" in low
            for dev in l3_devices:
                if any(r.protocol == "ospf" for r in dev.routing):
                    continue
                nets = self._connected_networks_for(dev, area=area)
                if nets:
                    rid_m = re.search(rf"\b{re.escape(dev.hostname)}\b[^\n]{{0,40}}router-id\s+({IPV4_RE})", raw, re.I)
                    passive = self._lan_passive_interfaces(dev, project)
                    dev.routing.append(
                        RoutingSpec(
                            protocol="ospf",
                            process_id=pid,
                            router_id=rid_m.group(1) if rid_m else None,
                            networks=nets,
                            passive_interfaces=passive,
                            default_information_originate=default_orig and any(
                                sr.destination == "0.0.0.0" for sr in dev.static_routes
                            ),
                        )
                    )

        # 3. EIGRP
        if re.search(r"\beigrp\b", low):
            as_m = re.search(r"\beigrp\s+(?:as\s*)?(\d+)\b", raw, re.I)
            asn = int(as_m.group(1)) if as_m else 100
            for dev in l3_devices:
                if any(r.protocol == "eigrp" for r in dev.routing):
                    continue
                nets = self._connected_networks_for(dev)
                if nets:
                    dev.routing.append(
                        RoutingSpec(
                            protocol="eigrp",
                            asn=asn,
                            networks=nets,
                            passive_interfaces=self._lan_passive_interfaces(dev, project),
                            no_auto_summary=True,
                        )
                    )

        # 4. RIP
        if re.search(r"\brip(?:\s*v?2)?\b", low):
            for dev in l3_devices:
                if any(r.protocol == "rip" for r in dev.routing):
                    continue
                nets = self._connected_networks_for(dev)
                if nets:
                    dev.routing.append(
                        RoutingSpec(
                            protocol="rip",
                            rip_version=2,
                            networks=nets,
                            passive_interfaces=self._lan_passive_interfaces(dev, project),
                            no_auto_summary=True,
                        )
                    )

    def _connected_networks_for(self, dev: DeviceSpec, area: int | None = None) -> list[dict[str, Any]]:
        seen: set[tuple[str, str]] = set()
        nets: list[dict[str, Any]] = []
        for ic in dev.interfaces:
            if ic.ip_address and ic.subnet_mask and ic.nat_direction != "outside":
                try:
                    net_addr, wildcard = network_of(ic.ip_address, ic.subnet_mask)
                    if (net_addr, wildcard) not in seen:
                        seen.add((net_addr, wildcard))
                        entry: dict[str, Any] = {"network": net_addr, "wildcard": wildcard}
                        if area is not None:
                            entry["area"] = area
                        nets.append(entry)
                except Exception:
                    pass
        return nets

    def _lan_passive_interfaces(self, dev: DeviceSpec, project: ExerciseProject) -> list[str]:
        """Interfaces facing switches/PCs/servers (not another router) are passive in OSPF/EIGRP/RIP."""
        passive: list[str] = []
        for lk in project.links:
            for me, my_port, peer_name in (
                (lk.source_device, lk.source_port, lk.target_device),
                (lk.target_device, lk.target_port, lk.source_device),
            ):
                if me.lower() == dev.hostname.lower() and my_port:
                    peer = project.get_device(peer_name)
                    if peer and peer.device_type not in (DeviceType.ROUTER, DeviceType.L3_SWITCH, DeviceType.CLOUD):
                        if my_port not in passive:
                            passive.append(my_port)
        return passive

    def _extract_dhcp(self, raw: str, project: ExerciseProject) -> None:
        if "dhcp" not in raw.lower():
            return
        routers = [d for d in project.devices if d.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH)]
        servers = [d for d in project.devices if d.device_type == DeviceType.SERVER]

        # Collect excluded ranges
        excluded: list[tuple[str, str]] = []
        for ex_m in re.finditer(
            rf"(?:excluded[- ]?address(?:es)?|exclude)\s*[:=]?\s*({IPV4_RE})(?:\s*(?:-|to|\s)\s*({IPV4_RE}))?",
            raw,
            re.I,
        ):
            start_ip = ex_m.group(1)
            end_ip = ex_m.group(2) or start_ip
            excluded.append((start_ip, end_ip))

        # Explicit pool lines: "DHCP pool LAN10: 192.168.10.0/24, gateway 192.168.10.1, DNS 192.168.10.20"
        pools_found = False
        for line in raw.splitlines():
            pm = re.search(
                rf"(?:([A-Za-z][A-Za-z0-9_-]{{0,16}})[^\n]{{0,20}})?\bdhcp\s+pool\s+([A-Za-z0-9_-]+)(.*)",
                line,
                re.I,
            )
            if not pm:
                continue
            dname, pool_name, tail = pm.groups()
            target = project.get_device(dname) if dname else (routers[0] if routers else (servers[0] if servers else None))
            if not target:
                continue
            cidr_m = re.search(CIDR_RE, tail)
            ip_mask_m = re.search(rf"({IPV4_RE})\s+(255\.\d{{1,3}}\.\d{{1,3}}\.\d{{1,3}})", tail)
            net_ip = mask = None
            if cidr_m:
                net_ip = cidr_m.group(1)
                mask = prefix_to_mask(int(cidr_m.group(2)))
            elif ip_mask_m:
                net_ip = ip_mask_m.group(1)
                mask = ip_mask_m.group(2)
            gw_m = re.search(rf"(?:default[- ]?router|gateway|gw)\s*[:=]?\s*({IPV4_RE})", tail, re.I)
            dns_m = re.search(rf"(?:dns[- ]?server|dns)\s*[:=]?\s*({IPV4_RE})", tail, re.I)
            if net_ip and mask:
                net = ipaddress.IPv4Network(f"{net_ip}/{mask}", strict=False)
                gw = gw_m.group(1) if gw_m else str(list(net.hosts())[0])
                pool_ex = [
                    (a, b) for (a, b) in excluded
                    if ipaddress.IPv4Address(a) in net
                ]
                if not pool_ex:
                    pool_ex = [(gw, gw)]
                pool = DhcpPoolSpec(
                    pool_name=pool_name,
                    network=str(net.network_address),
                    subnet_mask=str(net.netmask),
                    default_router=gw,
                    dns_server=dns_m.group(1) if dns_m else None,
                    excluded_ranges=pool_ex,
                )
                if target.device_type == DeviceType.SERVER:
                    target.server_services.dhcp_enabled = True
                    target.server_services.dhcp_pools.append(pool)
                else:
                    target.dhcp_pools.append(pool)
                pools_found = True

        # If DHCP requested on a router but no explicit pool line was written, derive from LAN interfaces
        if not pools_found and routers and re.search(r"\bconfigure\s+dhcp\b|\bdhcp\s+server\b", raw, re.I):
            r = routers[0]
            for idx, ic in enumerate(r.interfaces):
                if ic.ip_address and ic.subnet_mask and ic.nat_direction != "outside" and not ic.name.lower().startswith("serial"):
                    net = ipaddress.IPv4Interface(f"{ic.ip_address}/{ic.subnet_mask}").network
                    if net.prefixlen <= 29:
                        pool_ex = [
                            (a, b) for (a, b) in excluded if ipaddress.IPv4Address(a) in net
                        ] or [(ic.ip_address, ic.ip_address)]
                        r.dhcp_pools.append(
                            DhcpPoolSpec(
                                pool_name=f"LAN_POOL_{idx + 1}",
                                network=str(net.network_address),
                                subnet_mask=str(net.netmask),
                                default_router=ic.ip_address,
                                excluded_ranges=pool_ex,
                            )
                        )

    def _extract_dns_and_server_services(self, raw: str, project: ExerciseProject) -> None:
        servers = [d for d in project.devices if d.device_type == DeviceType.SERVER]
        if not servers:
            return
        low = raw.lower()
        srv = servers[0]
        if re.search(r"\bhttp\b", low):
            srv.server_services.http_enabled = True
        if re.search(r"\bhttps\b", low):
            srv.server_services.https_enabled = True
        if re.search(r"\bftp\b", low):
            srv.server_services.ftp_enabled = True
            if not srv.server_services.ftp_users:
                srv.server_services.ftp_users.append({"username": "cisco", "password": "cisco", "permissions": "RWDNL"})
        if re.search(r"\bntp\b", low):
            srv.server_services.ntp_enabled = True

        # DNS records: "DNS record www.example.com -> 192.168.10.20"
        for dm in re.finditer(
            rf"(?:dns\s+record|a\s+record|resolve|domain)\s+([a-z0-9.-]+\.[a-z]{{2,}})\s*(?:->|to|=|:|is)\s*({IPV4_RE})",
            raw,
            re.I,
        ):
            srv.server_services.dns_enabled = True
            srv.server_services.dns_records.append(
                DnsRecordSpec(domain=dm.group(1).lower(), ip_address=dm.group(2))
            )

    def _extract_nat(self, raw: str, project: ExerciseProject) -> None:
        low = raw.lower()
        if not re.search(r"\b(?:nat|pat)\b", low):
            return
        routers = [d for d in project.devices if d.device_type == DeviceType.ROUTER]
        if not routers:
            return

        # Identify target NAT router (prefer router named Edge/NAT/R1 or mentioned near NAT)
        nat_router = routers[0]
        for r in routers:
            if re.search(rf"\b{re.escape(r.hostname)}\b[^\n]{{0,45}}\b(?:nat|pat)\b|\b(?:nat|pat)\b[^\n]{{0,45}}\b{re.escape(r.hostname)}\b", raw, re.I):
                nat_router = r
                break

        # Detect inside / outside interfaces
        inside_ifs: list[str] = []
        outside_ifs: list[str] = []
        for m in re.finditer(rf"({IFACE_TOKEN_RE})[^\n]{{0,25}}\b(inside|outside)\b|\b(inside|outside)\b[^\n]{{0,25}}({IFACE_TOKEN_RE})", raw, re.I):
            if m.group(1):
                iface_n, direction = canonicalize_interface(m.group(1), nat_router.model), m.group(2).lower()
            else:
                direction, iface_n = m.group(3).lower(), canonicalize_interface(m.group(4), nat_router.model)
            ic = self._ensure_interface(nat_router, iface_n)
            ic.nat_direction = direction
            if direction == "inside" and iface_n not in inside_ifs:
                inside_ifs.append(iface_n)
            elif direction == "outside" and iface_n not in outside_ifs:
                outside_ifs.append(iface_n)

        # Fallback: serial or WAN-facing interface is outside, LAN interfaces are inside
        if not outside_ifs:
            for ic in nat_router.interfaces:
                if ic.name.lower().startswith("serial") or (ic.ip_address and not ipaddress.IPv4Address(ic.ip_address).is_private):
                    ic.nat_direction = "outside"
                    outside_ifs.append(ic.name)
            if not outside_ifs and len(nat_router.interfaces) >= 2:
                nat_router.interfaces[-1].nat_direction = "outside"
                outside_ifs.append(nat_router.interfaces[-1].name)

        if not inside_ifs:
            for ic in nat_router.interfaces:
                if ic.name not in outside_ifs and ic.ip_address:
                    ic.nat_direction = "inside"
                    inside_ifs.append(ic.name)

        # Static NAT: "Static NAT 192.168.10.20 to 209.165.200.226"
        for sm in re.finditer(
            rf"static\s+nat[^\n]{{0,25}}?({IPV4_RE})\s*(?:to|->|=>)\s*({IPV4_RE})",
            raw,
            re.I,
        ):
            nat_router.nat_rules.append(
                NatRuleSpec(
                    mode="static",
                    inside_local=sm.group(1),
                    inside_global=sm.group(2),
                    inside_interfaces=list(inside_ifs),
                    outside_interfaces=list(outside_ifs),
                )
            )

        # PAT / Overload
        if "pat" in low or "overload" in low or not nat_router.nat_rules:
            src_nets: list[tuple[str, str]] = []
            for ic in nat_router.interfaces:
                if ic.name in inside_ifs and ic.ip_address and ic.subnet_mask:
                    src_nets.append(network_of(ic.ip_address, ic.subnet_mask))
            if not src_nets:
                # Gather private networks from project PCs/servers
                for d in project.devices:
                    for ic in d.interfaces:
                        if ic.ip_address and ic.subnet_mask and ipaddress.IPv4Address(ic.ip_address).is_private:
                            nw = network_of(ic.ip_address, ic.subnet_mask)
                            if nw not in src_nets:
                                src_nets.append(nw)
            acl_m = re.search(r"\b(?:nat\s+acl|access-list)\s+(\d+)\b", raw, re.I)
            nat_router.nat_rules.append(
                NatRuleSpec(
                    mode="pat",
                    acl_id=acl_m.group(1) if acl_m else "1",
                    overload_interface=outside_ifs[0] if outside_ifs else None,
                    inside_interfaces=list(inside_ifs),
                    outside_interfaces=list(outside_ifs),
                    source_networks=src_nets,
                )
            )

    def _extract_acls(self, raw: str, project: ExerciseProject) -> None:
        if not re.search(r"\b(?:acl|access[- ]list)\b", raw, re.I):
            return
        routers = [d for d in project.devices if d.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH)]
        if not routers:
            return

        # Parse explicit IOS access-list lines if provided
        grouped: dict[tuple[str, str], AclRuleSpec] = {}
        current_router = routers[0]
        for line in raw.splitlines():
            s = line.strip()
            for r in routers:
                if re.search(rf"\b{re.escape(r.hostname)}\b", s):
                    current_router = r
                    break
            m = re.match(r"^access-list\s+(\d+)\s+(permit|deny)\s+(.+)$", s, re.I)
            if m:
                aid = m.group(1)
                atype = "extended" if int(aid) >= 100 else "standard"
                key = (current_router.hostname, aid)
                if key not in grouped:
                    grouped[key] = AclRuleSpec(acl_id=aid, acl_type=atype)
                grouped[key].entries.append(f"{m.group(2).lower()} {m.group(3).strip()}")

            # Natural language: "ACL 100 on R1 G0/0 in: deny icmp 192.168.10.0/24 to 192.168.20.20"
            nl_m = re.search(
                rf"\b(?:standard|extended)?\s*acl\s+(\w+)(?:[^\n]{{0,30}}?\bon\s+([A-Za-z][A-Za-z0-9_-]{{0,16}})\s+({IFACE_TOKEN_RE})\s+(in|out))?",
                s,
                re.I,
            )
            if nl_m and ("deny" in s.lower() or "permit" in s.lower() or "block" in s.lower() or "allow" in s.lower()):
                aid = nl_m.group(1)
                rname = nl_m.group(2)
                apply_if = nl_m.group(3)
                apply_dir = (nl_m.group(4) or "in").lower()
                target = project.get_device(rname) if rname else current_router
                if target:
                    atype = "extended" if (aid.isdigit() and int(aid) >= 100) or "extended" in s.lower() or any(
                        p in s.lower() for p in ("tcp", "udp", "icmp", "http", "ssh", "port 80", "port 22")
                    ) else "standard"
                    key = (target.hostname, aid)
                    if key not in grouped:
                        grouped[key] = AclRuleSpec(
                            acl_id=aid,
                            acl_type=atype,
                            apply_interface=canonicalize_interface(apply_if, target.model) if apply_if else None,
                            apply_direction=apply_dir,
                        )
                    # Build entry from sentence if no raw IOS entries yet
                    action = "deny" if ("deny" in s.lower() or "block" in s.lower()) else "permit"
                    proto = "tcp" if any(k in s.lower() for k in ("tcp", "http", "ssh", "www")) else (
                        "icmp" if ("icmp" in s.lower() or "ping" in s.lower()) else ("udp" if "udp" in s.lower() else "ip")
                    )
                    cidrs = re.findall(CIDR_RE, s)
                    ips = re.findall(IPV4_RE, s)
                    if atype == "extended":
                        src_expr = f"{cidrs[0][0]} {mask_to_wildcard(prefix_to_mask(int(cidrs[0][1])))}" if cidrs else (f"host {ips[0]}" if ips else "any")
                        dst_expr = (
                            f"{cidrs[1][0]} {mask_to_wildcard(prefix_to_mask(int(cidrs[1][1])))}" if len(cidrs) >= 2
                            else (f"host {ips[-1]}" if len(ips) >= 2 else "any")
                        )
                        port_suffix = " eq 80" if "http" in s.lower() or " 80" in s.lower() else (" eq 22" if "ssh" in s.lower() else "")
                        entry = f"{action} {proto} {src_expr} {dst_expr}{port_suffix}"
                        if entry not in grouped[key].entries:
                            grouped[key].entries.append(entry)
                        if action == "deny" and "permit ip any any" not in grouped[key].entries:
                            grouped[key].entries.append("permit ip any any")
                    else:
                        src_expr = f"{cidrs[0][0]} {mask_to_wildcard(prefix_to_mask(int(cidrs[0][1])))}" if cidrs else (f"host {ips[0]}" if ips else "any")
                        entry = f"{action} {src_expr}"
                        if entry not in grouped[key].entries:
                            grouped[key].entries.append(entry)
                        if action == "deny" and "permit any" not in grouped[key].entries:
                            grouped[key].entries.append("permit any")

        for (rname, _), acl in grouped.items():
            dev = project.get_device(rname)
            if dev:
                dev.acls.append(acl)

    def _extract_security_and_switching(self, raw: str, project: ExerciseProject) -> None:
        low = raw.lower()
        ios_devs = [
            d for d in project.devices
            if d.device_type in (DeviceType.ROUTER, DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)
        ]
        switches = [d for d in project.devices if d.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)]

        en_m = re.search(r"enable\s+secret\s+['\"]?(\S+?)['\"]?(?:\s|$|,)", raw, re.I)
        con_m = re.search(r"console\s+password\s+['\"]?(\S+?)['\"]?(?:\s|$|,)", raw, re.I)
        vty_m = re.search(r"vty\s+password\s+['\"]?(\S+?)['\"]?(?:\s|$|,)", raw, re.I)
        dom_m = re.search(r"domain[- ]name\s+['\"]?([A-Za-z0-9.-]+\.[A-Za-z]{2,})['\"]?", raw, re.I)
        ssh_u = re.search(r"(?:ssh\s+)?username\s+['\"]?(\S+?)['\"]?\s+(?:password|secret)\s+['\"]?(\S+?)['\"]?(?:\s|$|,)", raw, re.I)
        banner_m = re.search(r"banner\s+(?:motd\s+)?['\"]([^'\"]+)['\"]", raw, re.I)
        ntp_m = re.search(rf"ntp\s+server\s+({IPV4_RE})", raw, re.I)

        want_ssh = bool(re.search(r"\bssh\b", low))
        want_pwd_enc = "password-encryption" in low or "encrypt all passwords" in low or "encrypt passwords" in low
        want_rstp = "rapid-pvst" in low or "rstp" in low
        want_psec = "port-security" in low or "port security" in low
        want_ec = "etherchannel" in low or "lacp" in low or "pagp" in low

        for d in ios_devs:
            if en_m:
                d.security.enable_secret = en_m.group(1)
            if con_m:
                d.security.console_password = con_m.group(1)
            if vty_m:
                d.security.vty_password = vty_m.group(1)
            if banner_m:
                d.security.banner_motd = banner_m.group(1)
            if want_pwd_enc:
                d.security.service_password_encryption = True
            if ntp_m:
                d.security.ntp_server = ntp_m.group(1)
            if want_ssh:
                d.security.domain_name = dom_m.group(1) if dom_m else "packetlab.local"
                if ssh_u:
                    d.security.ssh_username = ssh_u.group(1)
                    d.security.ssh_password = ssh_u.group(2)
                else:
                    d.security.ssh_username = "admin"
                    d.security.ssh_password = en_m.group(1) if en_m else "cisco123"
                if not d.security.enable_secret:
                    d.security.enable_secret = "cisco"

        for sw in switches:
            if want_rstp:
                sw.security.stp_mode = "rapid-pvst"
            if want_psec:
                max_m = re.search(r"maximum\s+(\d+)", raw, re.I)
                viol_m = re.search(r"violation\s+(shutdown|restrict|protect)", raw, re.I)
                for ic in sw.interfaces:
                    if ic.switchport_mode == "access":
                        ic.port_security = True
                        ic.port_security_max = int(max_m.group(1)) if max_m else 2
                        ic.port_security_violation = viol_m.group(1).lower() if viol_m else "restrict"
            if want_ec:
                # Apply channel-group 1 mode active on parallel links between two switches
                pair_ports: dict[str, list[str]] = {}
                for lk in project.links:
                    if lk.source_device == sw.hostname:
                        peer = project.get_device(lk.target_device)
                        if peer and peer.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                            pair_ports.setdefault(peer.hostname, []).append(lk.source_port)
                    elif lk.target_device == sw.hostname:
                        peer = project.get_device(lk.source_device)
                        if peer and peer.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                            pair_ports.setdefault(peer.hostname, []).append(lk.target_port)
                grp = 1
                for _, ports in pair_ports.items():
                    if len(ports) >= 2:
                        for p in ports:
                            if p:
                                ic = self._ensure_interface(sw, p)
                                ic.channel_group = grp
                                ic.channel_mode = "active"
                        grp += 1

    def _extract_wireless(self, raw: str, project: ExerciseProject) -> None:
        ssid_m = re.search(r"\bssid\s*[:=]?\s*['\"]?([A-Za-z0-9_-]{2,32})['\"]?", raw, re.I)
        pass_m = re.search(r"(?:wpa2?(?:-psk)?|passphrase|wifi\s+password)\s*[:=]?\s*['\"]?(\S{8,63})['\"]?", raw, re.I)
        for dev in project.devices:
            if dev.device_type in (DeviceType.ACCESS_POINT, DeviceType.WIRELESS_ROUTER):
                dev.wireless = WirelessSpec(
                    ssid=ssid_m.group(1) if ssid_m else "PacketLabWiFi",
                    security_mode="WPA2-PSK" if pass_m else "Open",
                    passphrase=pass_m.group(1) if pass_m else None,
                )

    def _extract_connectivity_tests(self, raw: str, project: ExerciseProject) -> list[ConnectivityTestSpec]:
        tests: list[ConnectivityTestSpec] = []
        for m in re.finditer(
            rf"\b(ping|traceroute)\s+(?:from\s+)?([A-Za-z][A-Za-z0-9_-]{{0,16}})\s+to\s+({IPV4_RE}|[A-Za-z][A-Za-z0-9_-]{{0,16}})",
            raw,
            re.I,
        ):
            proto, src, dst = m.group(1).lower(), m.group(2), m.group(3)
            if project.get_device(src):
                tests.append(
                    ConnectivityTestSpec(
                        source_device=src,
                        target=dst,
                        protocol=proto,
                        expected_success="fail" not in raw[max(0, m.start() - 30) : m.end() + 40].lower()
                        and "deny" not in raw[max(0, m.start() - 30) : m.end() + 40].lower(),
                        description=f"Verify {proto} from {src} to {dst}",
                    )
                )
        # Generate default end-to-end ping tests between PCs/Servers if none were explicitly listed
        if not tests:
            hosts = [d for d in project.devices if d.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER)]
            if len(hosts) >= 2:
                first = hosts[0]
                for other in hosts[1:4]:
                    target_ip = (
                        other.interfaces[0].ip_address
                        if other.interfaces and other.interfaces[0].ip_address
                        else other.hostname
                    )
                    tests.append(
                        ConnectivityTestSpec(
                            source_device=first.hostname,
                            target=target_ip,
                            protocol="ping",
                            expected_success=True,
                            description=f"End-to-end connectivity check: {first.hostname} -> {other.hostname} ({target_ip})",
                        )
                    )
        return tests

    def _infer_missing_subnet_links(self, project: ExerciseProject) -> None:
        """If devices exist without any explicit links, connect them conservatively using subnet/role matching."""
        if project.links or len(project.devices) < 2:
            return
        routers = [d for d in project.devices if d.device_type == DeviceType.ROUTER]
        switches = [d for d in project.devices if d.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)]
        hosts = [d for d in project.devices if d.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER)]

        # Connect routers together if they share a /30 or point-to-point subnet
        for i in range(len(routers)):
            for j in range(i + 1, len(routers)):
                r1, r2 = routers[i], routers[j]
                for ic1 in r1.interfaces:
                    if not (ic1.ip_address and ic1.subnet_mask):
                        continue
                    n1 = ipaddress.IPv4Interface(f"{ic1.ip_address}/{ic1.subnet_mask}").network
                    for ic2 in r2.interfaces:
                        if not (ic2.ip_address and ic2.subnet_mask):
                            continue
                        n2 = ipaddress.IPv4Interface(f"{ic2.ip_address}/{ic2.subnet_mask}").network
                        if n1 == n2:
                            ctype = infer_cable_type("router", "router", ic1.name, ic2.name)
                            project.links.append(
                                LinkSpec(
                                    source_device=r1.hostname,
                                    source_port=ic1.name,
                                    target_device=r2.hostname,
                                    target_port=ic2.name,
                                    cable_type=CableType(ctype),
                                    dce_device=r1.hostname if ctype == "serial_dce" else None,
                                )
                            )

        # Connect switches to routers and hosts to switches
        if switches:
            for idx, sw in enumerate(switches):
                if routers:
                    r = routers[min(idx, len(routers) - 1)]
                    project.links.append(
                        LinkSpec(
                            source_device=r.hostname,
                            source_port="",
                            target_device=sw.hostname,
                            target_port="",
                            cable_type=CableType.STRAIGHT_THROUGH,
                        )
                    )
            for idx, h in enumerate(hosts):
                sw = switches[idx % len(switches)]
                project.links.append(
                    LinkSpec(
                        source_device=sw.hostname,
                        source_port="",
                        target_device=h.hostname,
                        target_port="FastEthernet0",
                        cable_type=CableType.STRAIGHT_THROUGH,
                    )
                )
        elif routers:
            for h in hosts:
                project.links.append(
                    LinkSpec(
                        source_device=routers[0].hostname,
                        source_port="",
                        target_device=h.hostname,
                        target_port="FastEthernet0",
                        cable_type=CableType.CROSSOVER,
                    )
                )

    def _audit_requirements(self, project: ExerciseProject) -> None:
        """Identify missing or conflicting exercise requirements for user review without silently altering them."""
        issues: list[AnalysisIssue] = []

        if not project.devices:
            issues.append(
                AnalysisIssue(
                    severity="error",
                    category="missing_info",
                    field_path="devices",
                    message_en="No network devices were detected in the uploaded exercise.",
                    message_km="រកមិនឃើញឧបករណ៍បណ្តាញនៅក្នុងលំហាត់ដែលបានបញ្ចូលទេ។",
                    suggested_resolution="Add device names/models or enable an AI provider in Settings for complex diagrams.",
                )
            )
            project.analysis_issues = issues
            return

        # 1. Check duplicate IPv4 addresses
        seen_ips: dict[str, tuple[str, str]] = {}
        for dev in project.devices:
            for ic in dev.interfaces:
                if ic.ip_address:
                    if ic.ip_address in seen_ips:
                        other_dev, other_if = seen_ips[ic.ip_address]
                        issues.append(
                            AnalysisIssue(
                                severity="error",
                                category="conflict",
                                field_path=f"{dev.hostname}.{ic.name}.ip_address",
                                message_en=f"Conflicting IP address {ic.ip_address} assigned to both {other_dev} ({other_if}) and {dev.hostname} ({ic.name}).",
                                message_km=f"អាសយដ្ឋាន IP {ic.ip_address} ជាន់គ្នារវាង {other_dev} ({other_if}) និង {dev.hostname} ({ic.name})។",
                                suggested_resolution="Review the exercise addressing table and assign unique host IP addresses.",
                            )
                        )
                    else:
                        seen_ips[ic.ip_address] = (dev.hostname, ic.name)
                    if not ic.subnet_mask:
                        issues.append(
                            AnalysisIssue(
                                severity="warning",
                                category="missing_info",
                                field_path=f"{dev.hostname}.{ic.name}.subnet_mask",
                                message_en=f"Subnet mask missing for {dev.hostname} {ic.name} ({ic.ip_address}).",
                                message_km=f"ខ្វះ Subnet Mask សម្រាប់ {dev.hostname} {ic.name} ({ic.ip_address})។",
                                suggested_resolution="Specify a subnet mask (e.g. 255.255.255.0) before generating configurations.",
                            )
                        )

            # Missing gateway on static PC/Laptop/Server when a router exists
            has_router = any(d.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH) for d in project.devices)
            if (
                has_router
                and dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER)
                and not dev.dhcp_enabled
                and not dev.default_gateway
                and any(ic.ip_address for ic in dev.interfaces)
            ):
                issues.append(
                    AnalysisIssue(
                        severity="warning",
                        category="missing_info",
                        field_path=f"{dev.hostname}.default_gateway",
                        message_en=f"No default gateway specified for {dev.hostname}.",
                        message_km=f"មិនទាន់បានកំណត់ Default Gateway សម្រាប់ {dev.hostname} ទេ។",
                        suggested_resolution="Set the router interface IP on the same subnet as the default gateway.",
                    )
                )

        # 2. Check isolated devices
        linked = set()
        for lk in project.links:
            linked.add(lk.source_device.lower())
            linked.add(lk.target_device.lower())
        for dev in project.devices:
            if dev.hostname.lower() not in linked and dev.device_type not in (DeviceType.ACCESS_POINT,):
                issues.append(
                    AnalysisIssue(
                        severity="warning",
                        category="topology",
                        field_path=f"{dev.hostname}.links",
                        message_en=f"Device {dev.hostname} has no cable connections defined.",
                        message_km=f"ឧបករណ៍ {dev.hostname} មិនទាន់មានខ្សែភ្ជាប់នៅក្នុងតូប៉ូឡូជីទេ។",
                        suggested_resolution="Connect this device to an appropriate switch or router in the Topology editor.",
                    )
                )

        project.analysis_issues = issues
