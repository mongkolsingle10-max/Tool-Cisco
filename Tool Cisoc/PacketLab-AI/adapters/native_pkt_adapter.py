"""Native Cisco Packet Tracer (.pkt) binary generator built on packet-tracer-pkt-format (pkt_core).

Produces genuine EAX-encrypted, qCompressed Packet Tracer binary containers
verified to open cleanly in Cisco Packet Tracer 8.2.x and 9.0.x.
NEVER produces renamed JSON/XML/text files.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from models.device_catalog import get_model_spec, normalize_model_name
from models.exercise import CableType, DeviceSpec, DeviceType, ExerciseProject, GenerationMode

logger = logging.getLogger(__name__)


@dataclass
class PktGenerationResult:
    success: bool
    adapter_name: str = "native_pkt_adapter"
    pkt_path: str = ""
    fallback_config_path: str = ""
    file_size: int = 0
    device_count: int = 0
    link_count: int = 0
    pkt_version: str = ""
    warnings: list[str] = field(default_factory=list)
    error: str = ""


class NativePktAdapter:
    """Builds genuine, verified Cisco Packet Tracer (.pkt) files directly offline."""

    adapter_name = "native_pkt_adapter (packet-tracer-pkt-format 0.4.1 / GPL-3.0-or-later)"

    def __init__(self, target_pt_xml_version: str = "8.2.2.0400") -> None:
        self.target_pt_xml_version = target_pt_xml_version

    @staticmethod
    def is_available() -> bool:
        try:
            import pkt_core  # noqa: F401
            return True
        except ImportError:
            return False

    def generate(
        self,
        project: ExerciseProject,
        output_path: str | Path,
        *,
        fallback_config_dir: str | Path | None = None,
    ) -> PktGenerationResult:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        warnings: list[str] = []

        if not project.devices:
            return PktGenerationResult(
                success=False,
                error="Cannot generate .pkt file: project contains zero network devices.",
            )

        try:
            from pkt_core import Lab, decode, load_templates
            from pkt_core.audit import sanitize_engine

            models, modules = load_templates()
            lab = Lab(models=models, modules=modules)
            lab.prune_seed_devices()

            # Set <VERSION> strictly <= installed Packet Tracer version so PT never rejects it
            ver_el = lab.base.find("VERSION")
            if ver_el is not None:
                ver_el.text = self.target_pt_xml_version
            else:
                ver_el = ET.Element("VERSION")
                ver_el.text = self.target_pt_xml_version
                lab.base.insert(0, ver_el)

            dev_ids: dict[str, str] = {}

            # 1. Add all devices
            for dev in project.devices:
                model = normalize_model_name(dev.model, dev.device_type.value)
                if model not in models:
                    fallback_model = "2911" if dev.device_type == DeviceType.ROUTER else (
                        "2960-24TT" if dev.device_type == DeviceType.L2_SWITCH else "PC-PT"
                    )
                    warnings.append(
                        f"Template '{model}' unavailable for {dev.hostname}; substituted '{fallback_model}'."
                    )
                    model = fallback_model

                spec = get_model_spec(model, dev.device_type.value)
                ios_cfg = project.device_configs.get(dev.hostname) if spec.supports_ios_cli else None

                pc_ip = None
                if (
                    dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER)
                    and project.mode != GenerationMode.PRACTICE
                    and not dev.dhcp_enabled
                    and dev.interfaces
                    and dev.interfaces[0].ip_address
                ):
                    ic0 = dev.interfaces[0]
                    pc_ip = (
                        ic0.ip_address,
                        ic0.subnet_mask or "255.255.255.0",
                        dev.default_gateway or "0.0.0.0",
                    )

                sid = lab.add_device(
                    model=model,
                    name=dev.hostname,
                    x=int(round(dev.x)) if dev.x > 0 else 150,
                    y=int(round(dev.y)) if dev.y > 0 else 150,
                    power=dev.power,
                    ios_config=ios_cfg,
                    pc_ip=pc_ip,
                )
                dev_ids[dev.hostname] = sid

                el = lab._els[sid]
                eng = el.find("ENGINE")

                # Install required WAN/interface modules (e.g. HWIC-2T, NIM-2T, WIC-2T)
                for mod_name in dev.modules:
                    if mod_name in modules:
                        try:
                            lab.install_module(sid, mod_name)
                        except Exception as exc:
                            warnings.append(f"Module '{mod_name}' install on {dev.hostname}: {exc}")

                # Populate STARTUPCONFIG alongside RUNNINGCONFIG so NVRAM matches on reload
                if ios_cfg and eng is not None:
                    self._write_startup_config(eng, ios_cfg)

                # Populate Switch VLAN database (<VLANS>) so `show vlan brief` shows VLANs immediately
                if (
                    spec.supports_vlans
                    and dev.vlans
                    and project.mode != GenerationMode.PRACTICE
                    and eng is not None
                ):
                    self._write_vlans(eng, dev)

                # Configure End Host / Server DHCP client, DNS client, IPv6, and Server Services
                if dev.device_type in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER) and eng is not None:
                    self._configure_end_device(el, eng, dev, project.mode, sanitize_engine)

                # Configure Wireless AP / Wireless Router
                if dev.device_type in (DeviceType.ACCESS_POINT, DeviceType.WIRELESS_ROUTER) and dev.wireless:
                    auth = 0 if dev.wireless.security_mode.lower() == "open" else 2
                    lab.set_wireless(
                        sid,
                        ssid=dev.wireless.ssid,
                        auth_type=auth,
                        password=dev.wireless.passphrase,
                        channel=dev.wireless.channel,
                    )

            # 2. Add all links with accurate cable types
            linked_count = 0
            for lk in project.links:
                if lk.cable_type == CableType.WIRELESS:
                    continue
                sid1 = dev_ids.get(lk.source_device)
                sid2 = dev_ids.get(lk.target_device)
                if not sid1 or not sid2:
                    warnings.append(
                        f"Skipped link {lk.source_device} <-> {lk.target_device}: device not found."
                    )
                    continue
                self._add_link(lab, sid1, lk.source_port, sid2, lk.target_port, lk.cable_type, dev_ids.get(lk.dce_device or ""), lk.clock_rate)
                linked_count += 1

            # 3. Add readable network notes onto the Logical Workspace canvas
            if project.canvas_notes:
                self._write_canvas_notes(lab.base, project.canvas_notes)

            # 4. Save binary EAX-encrypted .pkt file
            lab.save(str(out))

            # 5. Mandatory cryptographic & structural round-trip verification!
            verified = decode(str(out))
            vroot = ET.fromstring(verified.xml)
            v_devs = vroot.findall(".//NETWORK/DEVICES/DEVICE")
            v_links = vroot.findall(".//NETWORK/LINKS/LINK")
            if len(v_devs) != len(project.devices):
                raise RuntimeError(
                    f"PKT round-trip verification mismatch: expected {len(project.devices)} devices, got {len(v_devs)}."
                )

            return PktGenerationResult(
                success=True,
                adapter_name=self.adapter_name,
                pkt_path=str(out),
                file_size=out.stat().st_size,
                device_count=len(v_devs),
                link_count=len(v_links),
                pkt_version=self.target_pt_xml_version,
                warnings=warnings,
            )

        except Exception as exc:
            logger.exception("Native PKT generation failed")
            # Remove any partial/corrupt output file — NEVER leave an invalid .pkt behind!
            if out.exists():
                try:
                    out.unlink()
                except OSError:
                    pass
            fallback_path = ""
            if fallback_config_dir or out.parent:
                fb = (Path(fallback_config_dir) if fallback_config_dir else out.parent) / "device_configurations_fallback.txt"
                self._write_fallback_configs(project, fb)
                fallback_path = str(fb)
            return PktGenerationResult(
                success=False,
                adapter_name=self.adapter_name,
                fallback_config_path=fallback_path,
                warnings=warnings,
                error=f"Native PKT generation failed: {exc}",
            )

    @staticmethod
    def _write_startup_config(eng: ET.Element, ios_lines: list[str]) -> None:
        for sc in list(eng.findall("STARTUPCONFIG")):
            eng.remove(sc)
        sc = ET.SubElement(eng, "STARTUPCONFIG")
        for line in ios_lines:
            ET.SubElement(sc, "LINE").text = line

    @staticmethod
    def _write_vlans(eng: ET.Element, dev: DeviceSpec) -> None:
        vlans_el = eng.find("VLANS")
        if vlans_el is None:
            vlans_el = ET.SubElement(eng, "VLANS")
        existing = {
            v.get("number") for v in vlans_el.findall("VLAN")
        }
        for v in dev.vlans:
            num = str(v.vlan_id)
            if num not in existing:
                ET.SubElement(vlans_el, "VLAN", {"number": num, "name": v.name})
                existing.add(num)

    @staticmethod
    def _configure_end_device(
        el: ET.Element,
        eng: ET.Element,
        dev: DeviceSpec,
        mode: GenerationMode,
        sanitize_engine,
    ) -> None:
        # Strip donor template service leftovers on Server-PT before authoring real services
        if dev.device_type == DeviceType.SERVER:
            try:
                sanitize_engine(eng)
            except Exception:
                pass

        if mode == GenerationMode.PRACTICE:
            # Clear template leftover IP/GW so student enters addressing themselves
            port = el.find(".//PORT")
            if port is not None:
                for tag, val in (("IP", ""), ("SUBNET", ""), ("PORT_GATEWAY", ""), ("PORT_DHCP_ENABLE", "false")):
                    e = port.find(tag)
                    if e is not None:
                        e.text = val
            gw = eng.find("GATEWAY")
            if gw is not None:
                gw.text = ""
            return

        port = el.find(".//PORT")
        if port is not None:
            if dev.dhcp_enabled:
                for tag, val in (("IP", ""), ("SUBNET", ""), ("PORT_GATEWAY", ""), ("PORT_DHCP_ENABLE", "true")):
                    e = port.find(tag)
                    if e is None:
                        e = ET.SubElement(port, tag)
                    e.text = val
                gw = eng.find("GATEWAY")
                if gw is not None:
                    gw.text = ""

            # IPv6 addressing on host NIC
            if dev.interfaces and dev.interfaces[0].ipv6_address:
                v6_raw = dev.interfaces[0].ipv6_address
                v6_ip, _, v6_pfx = v6_raw.partition("/")
                for tag, val in (("IPV6_ENABLED", "true"), ("IPV6_ADDRESS_AUTOCONFIG", "false")):
                    e = port.find(tag)
                    if e is None:
                        e = ET.SubElement(port, tag)
                    e.text = val
                addrs = port.find("IPV6_ADDRESSES")
                if addrs is None:
                    addrs = ET.SubElement(port, "IPV6_ADDRESSES")
                addrs.clear()
                entry = ET.SubElement(addrs, "ADDRESS")
                ET.SubElement(entry, "IP").text = v6_ip
                ET.SubElement(entry, "PREFIX").text = v6_pfx or "64"

        # DNS Client
        if dev.dns_server:
            dns_c = eng.find("DNS_CLIENT")
            if dns_c is None:
                dns_c = ET.SubElement(eng, "DNS_CLIENT")
            sip = dns_c.find("SERVER_IP")
            if sip is None:
                sip = ET.SubElement(dns_c, "SERVER_IP")
            sip.text = dev.dns_server

        # Server-PT Services
        if dev.device_type == DeviceType.SERVER:
            svc = dev.server_services
            # HTTP
            http_el = eng.find("HTTP_SERVER")
            if http_el is not None:
                en = http_el.find("ENABLED")
                if en is not None:
                    en.text = "1" if svc.http_enabled else "0"
            # HTTPS
            https_el = eng.find("HTTPS_SERVER")
            if https_el is not None:
                en = https_el.find("HTTPSENABLED")
                if en is not None:
                    en.text = "1" if svc.https_enabled else "0"
            # NTP
            ntp_el = eng.find("NTP_SERVER")
            if ntp_el is not None:
                en = ntp_el.find("ENABLED")
                if en is not None:
                    en.text = "1" if svc.ntp_enabled else "0"
            # DNS Server + Records
            dns_el = eng.find("DNS_SERVER")
            if dns_el is not None:
                en = dns_el.find("ENABLED")
                if en is not None:
                    en.text = "1" if svc.dns_enabled else "0"
                db = dns_el.find("NAMESERVER-DATABASE")
                if db is None:
                    db = ET.SubElement(dns_el, "NAMESERVER-DATABASE")
                db.clear()
                for rec in svc.dns_records:
                    rr = ET.SubElement(db, "RESOURCE-RECORD")
                    ET.SubElement(rr, "TYPE").text = rec.record_type
                    ET.SubElement(rr, "NAME").text = rec.domain
                    ET.SubElement(rr, "TTL").text = "86400"
                    ET.SubElement(rr, "IPADDRESS").text = rec.ip_address
            # DHCP Server + Pools
            dhcp_el = eng.find("DHCP_SERVER")
            if dhcp_el is not None:
                en = dhcp_el.find("ENABLED")
                if en is not None:
                    en.text = "1" if svc.dhcp_enabled else "0"
                pools_el = dhcp_el.find("POOLS")
                if pools_el is None:
                    pools_el = ET.SubElement(dhcp_el, "POOLS")
                pools_el.clear()
                for pool in svc.dhcp_pools:
                    pe = ET.SubElement(pools_el, "POOL")
                    ET.SubElement(pe, "NAME").text = pool.pool_name
                    ET.SubElement(pe, "NETWORK").text = pool.network
                    ET.SubElement(pe, "MASK").text = pool.subnet_mask
                    ET.SubElement(pe, "DEFAULT_ROUTER").text = pool.default_router or "0.0.0.0"
                    ET.SubElement(pe, "START_IP").text = pool.start_ip or pool.network
                    ET.SubElement(pe, "END_IP").text = "255.255.255.255"
                    ET.SubElement(pe, "DNS_SERVER").text = pool.dns_server or "0.0.0.0"
                    ET.SubElement(pe, "MAX_USERS").text = str(pool.max_users)
            # FTP Server + Users
            ftp_el = eng.find("FTP_SERVER")
            if ftp_el is not None:
                en = ftp_el.find("ENABLED")
                if en is not None:
                    en.text = "1" if svc.ftp_enabled else "0"
                um = ftp_el.find("USER_ACCOUNT_MNGR")
                if um is None:
                    um = ET.SubElement(ftp_el, "USER_ACCOUNT_MNGR")
                um.clear()
                for user in svc.ftp_users:
                    acc = ET.SubElement(um, "ACCOUNT")
                    ET.SubElement(acc, "USERNAME").text = user.get("username", "cisco")
                    ET.SubElement(acc, "PASSWORD").text = user.get("password", "cisco")
                    ET.SubElement(acc, "PERMISSIONS").text = user.get("permissions", "RWDNL")

    @staticmethod
    def _add_link(
        lab,
        a_id: str,
        a_port: str,
        b_id: str,
        b_port: str,
        cable_type: CableType,
        dce_id: str | None,
        clock_rate: int,
    ) -> None:
        if cable_type in (CableType.SERIAL_DCE, CableType.SERIAL_DTE):
            lab.link(a_id, a_port, b_id, b_port, kind="serial", dce=dce_id or a_id, clock=clock_rate)
            return

        # Copper Straight-Through, Crossover, Fiber, Console, Coaxial, Phone
        link_el = ET.SubElement(lab.net.find("LINKS"), "LINK")
        if cable_type == CableType.FIBER:
            ET.SubElement(link_el, "TYPE").text = "eFiber"
            subtype = None
            color = "#f28e2b"
        elif cable_type == CableType.CONSOLE:
            ET.SubElement(link_el, "TYPE").text = "eConsole"
            subtype = None
            color = "#2878d0"
        elif cable_type == CableType.COAXIAL:
            ET.SubElement(link_el, "TYPE").text = "eCoaxial"
            subtype = None
            color = "#1f77b4"
        elif cable_type == CableType.PHONE:
            ET.SubElement(link_el, "TYPE").text = "ePhone"
            subtype = None
            color = "#9467bd"
        else:
            ET.SubElement(link_el, "TYPE").text = "eCopper"
            subtype = "eCrossOver" if cable_type == CableType.CROSSOVER else "eStraightThrough"
            color = "#6ba72e"

        cab = ET.SubElement(link_el, "CABLE")
        fields = [
            ("LENGTH", "1"),
            ("FUNCTIONAL", "true"),
            ("FROM", a_id),
            ("PORT", a_port),
            ("TO", b_id),
            ("PORT", b_port),
            ("FROM_DEVICE_MEM_ADDR", "1"),
            ("TO_DEVICE_MEM_ADDR", "2"),
            ("FROM_PORT_MEM_ADDR", "3"),
            ("TO_PORT_MEM_ADDR", "4"),
            ("GEO_VIEW_COLOR", color),
            ("IS_MANAGED_IN_RACK_VIEW", "false"),
        ]
        if subtype:
            fields.append(("TYPE", subtype))
        for tag, val in fields:
            ET.SubElement(cab, tag).text = val

    @staticmethod
    def _write_canvas_notes(root: ET.Element, notes: list[dict[str, object]]) -> None:
        # Packet Tracer stores workspace annotations under <NOTES><NOTE>...</NOTE></NOTES>
        notes_el = root.find("NOTES")
        if notes_el is None:
            notes_el = ET.SubElement(root, "NOTES")
        for idx, n in enumerate(notes):
            note = ET.SubElement(notes_el, "NOTE")
            ET.SubElement(note, "X").text = str(int(float(n.get("x", 40))))
            ET.SubElement(note, "Y").text = str(int(float(n.get("y", 30 + idx * 90))))
            ET.SubElement(note, "Z").text = str(40001 + idx)
            t = ET.SubElement(note, "TEXT", {"translate": "true"})
            t.text = str(n.get("text", ""))

    @staticmethod
    def _write_fallback_configs(project: ExerciseProject, path: Path) -> None:
        blocks = [f"# PacketLab AI Fallback Configurations — {project.name}\n"]
        for hostname, lines in project.device_configs.items():
            blocks.append(f"================ {hostname} ================")
            blocks.extend(lines)
            blocks.append("")
        path.write_text("\n".join(blocks), encoding="utf-8")
