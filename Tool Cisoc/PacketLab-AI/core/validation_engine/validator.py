"""Comprehensive static, container-audit, and live Packet Tracer validation engine.

Strictly separates static validation results from actual Packet Tracer simulator
execution results (never fabricates simulator outputs).
"""

from __future__ import annotations

import ipaddress
import xml.etree.ElementTree as ET
from pathlib import Path

import networkx as nx

from core.config_engine.ios_generator import CiscoConfigEngine
from models.device_catalog import (
    get_model_spec,
    infer_cable_type,
    is_command_supported,
)
from models.exercise import (
    CableType,
    DeviceSpec,
    DeviceType,
    ExerciseProject,
    InterfaceConfig,
    VlanSpec,
)
from models.validation import (
    SimulatorCommandResult,
    ValidationFinding,
    ValidationReport,
    ValidationSeverity,
    ValidationSource,
)


class NetworkValidator:
    """Validates topologies, addressing, VLANs, routing, IOS commands, and PKT integrity."""

    def __init__(self) -> None:
        self.config_engine = CiscoConfigEngine()

    def validate(
        self,
        project: ExerciseProject,
        *,
        auto_fix: bool = True,
        pkt_path: str | Path | None = None,
        simulator_adapter=None,
    ) -> ValidationReport:
        report = ValidationReport()

        # Optional non-destructive auto-fix pass (preserves exercise IPs, VLAN IDs, and hostnames!)
        if auto_fix:
            fixes = self._apply_safe_auto_fixes(project)
            report.auto_fixes_applied.extend(fixes)
            if fixes:
                self.config_engine.generate_all(project)

        # Ensure configs exist before static check
        if not project.device_configs:
            self.config_engine.generate_all(project)

        # 1. Static Configuration & Topology Checks
        self._check_ip_and_subnets(project, report)
        self._check_interfaces_and_cables(project, report)
        self._check_gateways(project, report)
        self._check_vlans_and_trunks(project, report)
        self._check_routing_and_reachability(project, report)
        self._check_supported_commands(project, report)

        # 2. Native PKT Container Audit (if a generated PKT path was supplied)
        if pkt_path and Path(pkt_path).exists():
            self._audit_pkt_file(Path(pkt_path), project, report)

        # 3. Actual Packet Tracer Simulator Verification (STRICTLY SEPARATE!)
        if simulator_adapter is not None:
            self._run_simulator_verification(project, simulator_adapter, report)
        else:
            report.simulator_available = False
            report.simulator_passed = None
            report.simulator_note = (
                "Live Packet Tracer simulator CLI verification was not executed in this pass "
                "(requires an active Packet Tracer IPC session). Static validation results are shown separately."
            )

        static_errors = [
            f
            for f in report.findings
            if f.source == ValidationSource.STATIC_ANALYSIS
            and f.severity == ValidationSeverity.ERROR
        ]
        report.static_passed = len(static_errors) == 0

        sim_label_en = (
            "Simulator: Verified"
            if report.simulator_passed is True
            else ("Simulator: Failed" if report.simulator_passed is False else "Simulator: Not Connected (Static Only)")
        )
        sim_label_km = (
            "កម្មវិធី Packet Tracer: បានផ្ទៀងផ្ទាត់"
            if report.simulator_passed is True
            else ("កម្មវិធី Packet Tracer: បរាជ័យ" if report.simulator_passed is False else "កម្មវិធី Packet Tracer: មិនទាន់ភ្ជាប់ (ផ្ទៀងផ្ទាត់ស្ទាទិកប៉ុណ្ណោះ)")
        )
        report.summary_en = (
            f"Static Validation: {'PASSED' if report.static_passed else 'FAILED'} "
            f"({report.pass_count} passed, {report.warning_count} warnings, {report.error_count} errors) | {sim_label_en}"
        )
        report.summary_km = (
            f"ការផ្ទៀងផ្ទាត់ស្ទាទិក: {'ជោគជ័យ' if report.static_passed else 'មានកំហុស'} "
            f"(ជោគជ័យ {report.pass_count}, ការព្រមាន {report.warning_count}, កំហុស {report.error_count}) | {sim_label_km}"
        )
        project.validation_report = report
        return report

    def _apply_safe_auto_fixes(self, project: ExerciseProject) -> list[str]:
        """Automatically repair mechanical config errors without changing exercise IPs, VLAN IDs, or hostnames."""
        fixes: list[str] = []

        # 1. Add missing VLAN definitions to switches whose ports reference them
        global_vlan_names = {v.vlan_id: v.name for v in project.vlans}
        for dev in project.devices:
            if dev.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                defined = {v.vlan_id for v in dev.vlans} | {1}
                referenced: set[int] = set()
                for ic in dev.interfaces:
                    if ic.access_vlan:
                        referenced.add(ic.access_vlan)
                    if ic.native_vlan:
                        referenced.add(ic.native_vlan)
                    if ic.name.lower().startswith("vlan") and ic.name[4:].isdigit():
                        referenced.add(int(ic.name[4:]))
                for vid in sorted(referenced - defined):
                    vname = global_vlan_names.get(vid, f"VLAN{vid}")
                    dev.vlans.append(VlanSpec(vlan_id=vid, name=vname))
                    fixes.append(f"Auto-added missing VLAN {vid} ({vname}) definition on {dev.hostname}.")

        # 2. Ensure parent physical interface of Router-on-a-Stick subinterfaces is administratively UP
        for dev in project.devices:
            if dev.device_type == DeviceType.ROUTER:
                parents_needed = {
                    ic.name.split(".")[0] for ic in dev.interfaces if "." in ic.name and ic.encapsulation_dot1q
                }
                for parent_name in parents_needed:
                    existing = next((i for i in dev.interfaces if i.name.lower() == parent_name.lower()), None)
                    if existing is None:
                        dev.interfaces.append(InterfaceConfig(name=parent_name, shutdown=False))
                        fixes.append(f"Auto-enabled parent interface {parent_name} on {dev.hostname} for subinterfaces.")
                    elif existing.shutdown:
                        existing.shutdown = False
                        fixes.append(f"Auto-removed shutdown on parent interface {parent_name} on {dev.hostname}.")

        # 3. Ensure trunk symmetry on switch-to-switch links when one side is trunk
        for lk in project.links:
            d1 = project.get_device(lk.source_device)
            d2 = project.get_device(lk.target_device)
            if not d1 or not d2:
                continue
            if d1.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and d2.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                ic1 = next((i for i in d1.interfaces if i.name.lower() == lk.source_port.lower()), None)
                ic2 = next((i for i in d2.interfaces if i.name.lower() == lk.target_port.lower()), None)
                if ic1 and ic2:
                    if ic1.switchport_mode == "trunk" and ic2.switchport_mode != "trunk":
                        ic2.switchport_mode = "trunk"
                        ic2.allowed_vlans = ic1.allowed_vlans
                        ic2.native_vlan = ic1.native_vlan
                        fixes.append(f"Auto-matched trunk configuration on {d2.hostname} {ic2.name} to match {d1.hostname} {ic1.name}.")
                    elif ic2.switchport_mode == "trunk" and ic1.switchport_mode != "trunk":
                        ic1.switchport_mode = "trunk"
                        ic1.allowed_vlans = ic2.allowed_vlans
                        ic1.native_vlan = ic2.native_vlan
                        fixes.append(f"Auto-matched trunk configuration on {d1.hostname} {ic1.name} to match {d2.hostname} {ic2.name}.")

        # 4. Ensure serial links have DCE clock rate and serial module installed
        for lk in project.links:
            if lk.source_port.lower().startswith("serial") or lk.target_port.lower().startswith("serial"):
                if lk.cable_type != CableType.SERIAL_DCE:
                    lk.cable_type = CableType.SERIAL_DCE
                    fixes.append(f"Auto-corrected cable between {lk.source_device} and {lk.target_device} to Serial DCE.")
                if not lk.dce_device:
                    lk.dce_device = lk.source_device
                dce_dev = project.get_device(lk.dce_device)
                if dce_dev:
                    port_name = lk.source_port if dce_dev.hostname == lk.source_device else lk.target_port
                    for ic in dce_dev.interfaces:
                        if ic.name.lower() == port_name.lower() and not ic.clock_rate:
                            ic.clock_rate = lk.clock_rate
                            fixes.append(f"Auto-added clock rate {lk.clock_rate} on DCE interface {dce_dev.hostname} {port_name}.")

        return fixes

    def _check_ip_and_subnets(self, project: ExerciseProject, report: ValidationReport) -> None:
        seen_ipv4: dict[str, tuple[str, str]] = {}
        conflicts = 0
        mask_errors = 0

        for dev in project.devices:
            for ic in dev.interfaces:
                if not ic.ip_address:
                    continue
                # Validate IPv4 address syntax
                try:
                    addr = ipaddress.IPv4Address(ic.ip_address)
                except ValueError:
                    mask_errors += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="subnet_mask",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"Invalid IPv4 address '{ic.ip_address}' on {dev.hostname} {ic.name}.",
                            message_km=f"អាសយដ្ឋាន IPv4 មិនត្រឹមត្រូវ '{ic.ip_address}' នៅលើ {dev.hostname} {ic.name}។",
                        )
                    )
                    continue

                # Check duplicate IP
                if ic.ip_address in seen_ipv4:
                    other_d, other_i = seen_ipv4[ic.ip_address]
                    conflicts += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="ip_conflict",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"IP conflict: {ic.ip_address} is duplicated on {other_d} ({other_i}) and {dev.hostname} ({ic.name}).",
                            message_km=f"IP ជាន់គ្នា: {ic.ip_address} ត្រូវបានប្រើទាំងលើ {other_d} ({other_i}) និង {dev.hostname} ({ic.name})។",
                        )
                    )
                else:
                    seen_ipv4[ic.ip_address] = (dev.hostname, ic.name)

                # Validate subnet mask & ensure host address is not network/broadcast (unless /31 or /32 loopback)
                mask = ic.subnet_mask or ""
                if not mask:
                    mask_errors += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="subnet_mask",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"Missing subnet mask on {dev.hostname} {ic.name} ({ic.ip_address}).",
                            message_km=f"ខ្វះ Subnet Mask លើ {dev.hostname} {ic.name} ({ic.ip_address})។",
                        )
                    )
                    continue
                try:
                    iface = ipaddress.IPv4Interface(f"{addr}/{mask}")
                    net = iface.network
                    if net.prefixlen < 31 and not ic.name.lower().startswith("loopback"):
                        if addr == net.network_address or addr == net.broadcast_address:
                            mask_errors += 1
                            report.findings.append(
                                ValidationFinding(
                                    severity=ValidationSeverity.ERROR,
                                    category="subnet_mask",
                                    device=dev.hostname,
                                    interface=ic.name,
                                    message_en=f"{ic.ip_address}/{net.prefixlen} on {dev.hostname} {ic.name} is a network/broadcast address, not a valid host IP.",
                                    message_km=f"{ic.ip_address}/{net.prefixlen} លើ {dev.hostname} {ic.name} ជាអាសយដ្ឋាន Network ឬ Broadcast។",
                                )
                            )
                except ValueError:
                    mask_errors += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="subnet_mask",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"Invalid subnet mask '{mask}' on {dev.hostname} {ic.name}.",
                            message_km=f"Subnet Mask មិនត្រឹមត្រូវ '{mask}' លើ {dev.hostname} {ic.name}។",
                        )
                    )

        if conflicts == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="ip_conflict",
                    message_en=f"No IPv4 address conflicts detected across {len(seen_ipv4)} configured interface(s).",
                    message_km=f"គ្មានការជាន់គ្នានៃអាសយដ្ឋាន IPv4 ក្នុងចំណោមច្រកចំនួន {len(seen_ipv4)}។",
                )
            )
        if mask_errors == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="subnet_mask",
                    message_en="All IPv4 addresses and subnet masks are syntactically and mathematically valid.",
                    message_km="អាសយដ្ឋាន IPv4 និង Subnet Mask ទាំងអស់ត្រឹមត្រូវ។",
                )
            )

    def _check_interfaces_and_cables(self, project: ExerciseProject, report: ValidationReport) -> None:
        iface_errors = 0
        cable_errors = 0

        for dev in project.devices:
            spec = get_model_spec(dev.model, dev.device_type.value)
            allowed = {p.lower() for p in spec.all_ports}
            if spec.serial_module and spec.serial_module in dev.modules:
                allowed |= {p.lower() for p in spec.serial_module_ports}
            for ic in dev.interfaces:
                low = ic.name.lower()
                if low.startswith(("vlan", "loopback", "port-channel")):
                    continue
                phys = low.split(".")[0]
                if allowed and phys not in allowed and dev.device_type != DeviceType.CLOUD:
                    iface_errors += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="interface",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"Interface '{ic.name}' does not exist on Packet Tracer model '{dev.model}' (modules: {dev.modules}).",
                            message_km=f"ច្រក '{ic.name}' មិនមាននៅលើម៉ូដែល '{dev.model}' ទេ។",
                        )
                    )

        # Cable compatibility & subnet mismatch on point-to-point L3 links
        for lk in project.links:
            d1 = project.get_device(lk.source_device)
            d2 = project.get_device(lk.target_device)
            if not d1 or not d2:
                continue
            expected = infer_cable_type(d1.device_type.value, d2.device_type.value, lk.source_port, lk.target_port)
            if expected == "serial_dce" and lk.cable_type not in (CableType.SERIAL_DCE, CableType.SERIAL_DTE):
                cable_errors += 1
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.ERROR,
                        category="cable",
                        device=d1.hostname,
                        interface=lk.source_port,
                        message_en=f"Serial link {d1.hostname}:{lk.source_port} <-> {d2.hostname}:{lk.target_port} requires a Serial cable.",
                        message_km=f"ការភ្ជាប់ Serial រវាង {d1.hostname} និង {d2.hostname} ត្រូវការខ្សែ Serial។",
                    )
                )
            elif expected in ("straight_through", "crossover") and lk.cable_type in (CableType.SERIAL_DCE, CableType.SERIAL_DTE):
                cable_errors += 1
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.ERROR,
                        category="cable",
                        device=d1.hostname,
                        interface=lk.source_port,
                        message_en=f"Ethernet link {d1.hostname}:{lk.source_port} <-> {d2.hostname}:{lk.target_port} cannot use a Serial cable.",
                        message_km=f"ច្រក Ethernet រវាង {d1.hostname} និង {d2.hostname} មិនអាចប្រើខ្សែ Serial បានទេ។",
                    )
                )

            # Check L3-to-L3 directly connected subnet consistency
            ic1 = next((i for i in d1.interfaces if i.name.lower() == lk.source_port.lower()), None)
            ic2 = next((i for i in d2.interfaces if i.name.lower() == lk.target_port.lower()), None)
            if ic1 and ic2 and ic1.ip_address and ic1.subnet_mask and ic2.ip_address and ic2.subnet_mask:
                try:
                    n1 = ipaddress.IPv4Interface(f"{ic1.ip_address}/{ic1.subnet_mask}").network
                    n2 = ipaddress.IPv4Interface(f"{ic2.ip_address}/{ic2.subnet_mask}").network
                    if n1 != n2:
                        report.findings.append(
                            ValidationFinding(
                                severity=ValidationSeverity.ERROR,
                                category="subnet_mask",
                                device=d1.hostname,
                                interface=lk.source_port,
                                message_en=f"Direct link subnet mismatch: {d1.hostname}:{lk.source_port} ({n1}) != {d2.hostname}:{lk.target_port} ({n2}).",
                                message_km=f"Subnet មិនត្រូវគ្នាលើខ្សែភ្ជាប់ផ្ទាល់រវាង {d1.hostname} ({n1}) និង {d2.hostname} ({n2})។",
                            )
                        )
                except ValueError:
                    pass

        if iface_errors == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="interface",
                    message_en="All configured interfaces match verified hardware ports for their Packet Tracer device models.",
                    message_km="ច្រកទាំងអស់ត្រូវគ្នានឹងម៉ូដែលឧបករណ៍ Packet Tracer។",
                )
            )
        if cable_errors == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="cable",
                    message_en=f"All {len(project.links)} cable connection(s) use physically compatible media.",
                    message_km=f"ខ្សែភ្ជាប់ទាំង {len(project.links)} ត្រឹមត្រូវតាមប្រភេទច្រក។",
                )
            )

    def _check_gateways(self, project: ExerciseProject, report: ValidationReport) -> None:
        l3_ips: set[str] = set()
        for dev in project.devices:
            if dev.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH, DeviceType.FIREWALL, DeviceType.WIRELESS_ROUTER):
                for ic in dev.interfaces:
                    if ic.ip_address:
                        l3_ips.add(ic.ip_address)
                if dev.wireless and dev.wireless.lan_ip:
                    l3_ips.add(dev.wireless.lan_ip)

        gw_issues = 0
        for dev in project.devices:
            if dev.device_type not in (DeviceType.PC, DeviceType.LAPTOP, DeviceType.SERVER):
                continue
            if dev.dhcp_enabled:
                continue
            ic = dev.interfaces[0] if dev.interfaces else None
            if not ic or not ic.ip_address:
                continue
            if not dev.default_gateway:
                if l3_ips:
                    gw_issues += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.WARNING,
                            category="gateway",
                            device=dev.hostname,
                            message_en=f"Missing default gateway on {dev.hostname} ({ic.ip_address}). Off-subnet traffic will fail.",
                            message_km=f"ខ្វះ Default Gateway នៅលើ {dev.hostname} ({ic.ip_address})។",
                        )
                    )
                continue
            try:
                gw_ip = ipaddress.IPv4Address(dev.default_gateway)
                host_net = ipaddress.IPv4Interface(f"{ic.ip_address}/{ic.subnet_mask or '255.255.255.0'}").network
                if gw_ip not in host_net:
                    gw_issues += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="gateway",
                            device=dev.hostname,
                            message_en=f"Default gateway {dev.default_gateway} on {dev.hostname} is NOT in host subnet {host_net}.",
                            message_km=f"Default Gateway {dev.default_gateway} លើ {dev.hostname} មិនស្ថិតក្នុង Subnet {host_net} ទេ។",
                        )
                    )
                elif l3_ips and dev.default_gateway not in l3_ips:
                    gw_issues += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.WARNING,
                            category="gateway",
                            device=dev.hostname,
                            message_en=f"Default gateway {dev.default_gateway} on {dev.hostname} does not match any router/L3 switch interface in topology.",
                            message_km=f"Default Gateway {dev.default_gateway} លើ {dev.hostname} មិនត្រូវនឹងច្រក Router ណាមួយក្នុងតូប៉ូឡូជីទេ។",
                        )
                    )
            except ValueError:
                gw_issues += 1
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.ERROR,
                        category="gateway",
                        device=dev.hostname,
                        message_en=f"Invalid default gateway IP '{dev.default_gateway}' on {dev.hostname}.",
                        message_km=f"Default Gateway មិនត្រឹមត្រូវ '{dev.default_gateway}' លើ {dev.hostname}។",
                    )
                )

        if gw_issues == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="gateway",
                    message_en="All end-host default gateways are valid and aligned with their local subnets.",
                    message_km="Default Gateway របស់ម៉ាស៊ីនភ្ញៀវទាំងអស់ត្រឹមត្រូវ។",
                )
            )

    def _check_vlans_and_trunks(self, project: ExerciseProject, report: ValidationReport) -> None:
        vlan_issues = 0
        trunk_issues = 0

        for dev in project.devices:
            if dev.device_type not in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                continue
            defined = {v.vlan_id for v in dev.vlans} | {1}
            for ic in dev.interfaces:
                if ic.switchport_mode == "access" and ic.access_vlan and ic.access_vlan not in defined:
                    vlan_issues += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="vlan",
                            device=dev.hostname,
                            interface=ic.name,
                            message_en=f"Port {ic.name} on {dev.hostname} references undefined VLAN {ic.access_vlan}.",
                            message_km=f"ច្រក {ic.name} លើ {dev.hostname} ប្រើ VLAN {ic.access_vlan} ដែលមិនទាន់បានបង្កើត។",
                        )
                    )

        # Check trunk symmetry and native VLAN match across switch-to-switch links
        for lk in project.links:
            d1 = project.get_device(lk.source_device)
            d2 = project.get_device(lk.target_device)
            if not d1 or not d2:
                continue
            ic1 = next((i for i in d1.interfaces if i.name.lower() == lk.source_port.lower()), None)
            ic2 = next((i for i in d2.interfaces if i.name.lower() == lk.target_port.lower()), None)
            if d1.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH) and d2.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                if ic1 and ic2:
                    if (ic1.switchport_mode == "trunk") != (ic2.switchport_mode == "trunk"):
                        trunk_issues += 1
                        report.findings.append(
                            ValidationFinding(
                                severity=ValidationSeverity.ERROR,
                                category="trunk",
                                device=d1.hostname,
                                interface=lk.source_port,
                                message_en=f"Trunk mismatch between {d1.hostname}:{lk.source_port} ({ic1.switchport_mode}) and {d2.hostname}:{lk.target_port} ({ic2.switchport_mode}).",
                                message_km=f"ការកំណត់ Trunk មិនស៊ីគ្នារវាង {d1.hostname}:{lk.source_port} និង {d2.hostname}:{lk.target_port}។",
                            )
                        )
                    elif ic1.switchport_mode == "trunk" and ic1.native_vlan != ic2.native_vlan:
                        trunk_issues += 1
                        report.findings.append(
                            ValidationFinding(
                                severity=ValidationSeverity.ERROR,
                                category="trunk",
                                device=d1.hostname,
                                interface=lk.source_port,
                                message_en=f"Native VLAN mismatch on trunk {d1.hostname}:{lk.source_port} (VLAN {ic1.native_vlan or 1}) vs {d2.hostname}:{lk.target_port} (VLAN {ic2.native_vlan or 1}).",
                                message_km=f"Native VLAN មិនត្រូវគ្នាលើ Trunk រវាង {d1.hostname} និង {d2.hostname}។",
                            )
                        )

        if project.vlans and vlan_issues == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="vlan",
                    message_en=f"All {len(project.vlans)} VLAN(s) are properly defined across switches.",
                    message_km=f"VLAN ទាំង {len(project.vlans)} ត្រូវបានកំណត់ត្រឹមត្រូវ។",
                )
            )
        if trunk_issues == 0 and any(
            ic.switchport_mode == "trunk" for d in project.devices for ic in d.interfaces
        ):
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="trunk",
                    message_en="802.1Q trunk modes and native VLANs are consistent across switch links.",
                    message_km="ការកំណត់ 802.1Q Trunk និង Native VLAN ត្រឹមត្រូវស៊ីគ្នា។",
                )
            )

    def _check_routing_and_reachability(self, project: ExerciseProject, report: ValidationReport) -> None:
        g = nx.Graph()
        for dev in project.devices:
            g.add_node(dev.hostname)
        for lk in project.links:
            if project.get_device(lk.source_device) and project.get_device(lk.target_device):
                g.add_edge(lk.source_device, lk.target_device)

        l3_devs = [d for d in project.devices if d.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH)]

        # Check multi-router routing protocol or static route coverage
        if len(l3_devs) >= 2:
            routing_missing = []
            for d in l3_devs:
                if not d.routing and not d.static_routes:
                    routing_missing.append(d.hostname)
            if routing_missing:
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.WARNING,
                        category="routing",
                        device=", ".join(routing_missing),
                        message_en=f"Multi-router topology detected, but {', '.join(routing_missing)} has neither static nor dynamic routing configured.",
                        message_km=f"តូប៉ូឡូជីមាន Router ច្រើន ប៉ុន្តែ {', '.join(routing_missing)} មិនទាន់មានការកំណត់ Routing ទេ។",
                    )
                )
            else:
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.PASS,
                        category="routing",
                        message_en=f"All {len(l3_devs)} Layer 3 devices have static or dynamic routing configured.",
                        message_km=f"ឧបករណ៍ Layer 3 ទាំង {len(l3_devs)} មានការកំណត់ Routing គ្រប់គ្រាន់។",
                    )
                )

        # Static path reachability check for connectivity tests
        path_failures = 0
        for test in project.connectivity_tests:
            src_dev = project.get_device(test.source_device)
            dst_dev = project.get_device(test.target)
            if dst_dev is None:
                # Resolve target IP to device hostname
                for d in project.devices:
                    if any(ic.ip_address == test.target for ic in d.interfaces):
                        dst_dev = d
                        break
            if src_dev and dst_dev:
                if not nx.has_path(g, src_dev.hostname, dst_dev.hostname):
                    path_failures += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="connectivity",
                            device=src_dev.hostname,
                            message_en=f"No physical Layer 1/2 path exists between {src_dev.hostname} and {dst_dev.hostname} ({test.target}).",
                            message_km=f"គ្មានខ្សែភ្ជាប់រវាង {src_dev.hostname} និង {dst_dev.hostname} ({test.target}) ទេ។",
                        )
                    )
        if project.connectivity_tests and path_failures == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="connectivity",
                    message_en=f"Static topology graph verifies physical path availability for all {len(project.connectivity_tests)} connectivity test(s).",
                    message_km=f"ការវិភាគតូប៉ូឡូជីបញ្ជាក់ថាមានផ្លូវភ្ជាប់សម្រាប់ការសាកល្បងទាំង {len(project.connectivity_tests)}។",
                )
            )

    def _check_supported_commands(self, project: ExerciseProject, report: ValidationReport) -> None:
        bad_cmds = 0
        for hostname, lines in project.device_configs.items():
            dev = project.get_device(hostname)
            if not dev:
                continue
            spec = get_model_spec(dev.model, dev.device_type.value)
            if not spec.supports_ios_cli:
                continue
            for line in lines:
                ok, reason = is_command_supported(line, dev.model, dev.device_type.value)
                if not ok:
                    bad_cmds += 1
                    report.findings.append(
                        ValidationFinding(
                            severity=ValidationSeverity.ERROR,
                            category="command",
                            device=hostname,
                            message_en=f"Unsupported command '{line.strip()}' on {hostname} ({dev.model}): {reason}",
                            message_km=f"ពាក្យបញ្ជា '{line.strip()}' មិនត្រូវបានគាំទ្រលើ {hostname} ({dev.model}) ទេ។",
                        )
                    )
        if bad_cmds == 0:
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS,
                    category="command",
                    message_en="All generated Cisco IOS/ASA commands are supported by their target Packet Tracer device models.",
                    message_km="ពាក្យបញ្ជា Cisco IOS ទាំងអស់ត្រូវបានគាំទ្រដោយម៉ូដែលឧបករណ៍ Packet Tracer។",
                )
            )

    def _audit_pkt_file(self, pkt_path: Path, project: ExerciseProject, report: ValidationReport) -> None:
        try:
            from pkt_core import decode

            container = decode(str(pkt_path))
            root = ET.fromstring(container.xml)
            devs = root.findall(".//NETWORK/DEVICES/DEVICE")
            links = root.findall(".//NETWORK/LINKS/LINK")
            powered_off = [
                d.findtext("ENGINE/NAME")
                for d in devs
                if (d.findtext("ENGINE/POWER") or "").lower() != "true"
            ]
            if len(devs) == len(project.devices) and not powered_off:
                report.pkt_audit_passed = True
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.PASS,
                        category="pkt_integrity",
                        source=ValidationSource.PKT_CONTAINER_AUDIT,
                        message_en=(
                            f"Native PKT container EAX-verified ({container.format_name}, {container.root_tag}): "
                            f"{len(devs)} device(s) powered ON, {len(links)} cable link(s) serialized."
                        ),
                        message_km=(
                            f"ឯកសារ .pkt ដើមត្រូវបានផ្ទៀងផ្ទាត់ត្រឹមត្រូវ ({len(devs)} ឧបករណ៍, {len(links)} ខ្សែភ្ជាប់)។"
                        ),
                    )
                )
            else:
                report.pkt_audit_passed = False
                report.findings.append(
                    ValidationFinding(
                        severity=ValidationSeverity.ERROR,
                        category="pkt_integrity",
                        source=ValidationSource.PKT_CONTAINER_AUDIT,
                        message_en=f"PKT container mismatch: expected {len(project.devices)} devices, got {len(devs)}; powered_off={powered_off}.",
                        message_km=f"ឯកសារ .pkt មិនត្រូវគ្នា: រំពឹង {len(project.devices)} ឧបករណ៍ ប៉ុន្តែមាន {len(devs)}។",
                    )
                )
        except Exception as exc:
            report.pkt_audit_passed = False
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.ERROR,
                    category="pkt_integrity",
                    source=ValidationSource.PKT_CONTAINER_AUDIT,
                    message_en=f"PKT container decode/audit failed: {exc}",
                    message_km=f"ការផ្ទៀងផ្ទាត់ឯកសារ .pkt បរាជ័យ: {exc}",
                )
            )

    def _run_simulator_verification(
        self, project: ExerciseProject, adapter, report: ValidationReport
    ) -> None:
        if not adapter.is_available():
            report.simulator_available = False
            report.simulator_passed = None
            report.simulator_note = adapter.unavailable_reason()
            return

        report.simulator_available = True
        results: list[SimulatorCommandResult] = []
        for dev in project.devices:
            cmds: list[str] = []
            if dev.device_type == DeviceType.ROUTER:
                cmds = ["show ip interface brief", "show ip route"]
                if any(r.protocol == "ospf" for r in dev.routing):
                    cmds.append("show ip ospf neighbor")
            elif dev.device_type in (DeviceType.L2_SWITCH, DeviceType.L3_SWITCH):
                cmds = ["show vlan brief", "show interfaces trunk"]
                if dev.device_type == DeviceType.L3_SWITCH:
                    cmds.append("show ip route")
            for cmd in cmds:
                res = adapter.run_cli_command(dev.hostname, cmd)
                results.append(res)

        for test in project.connectivity_tests:
            cmd = f"{test.protocol} {test.target}"
            res = adapter.run_cli_command(test.source_device, cmd)
            results.append(res)

        report.simulator_results = results
        if results:
            all_ok = all(r.succeeded for r in results)
            report.simulator_passed = all_ok
            report.findings.append(
                ValidationFinding(
                    severity=ValidationSeverity.PASS if all_ok else ValidationSeverity.ERROR,
                    category="simulator",
                    source=ValidationSource.PACKET_TRACER_SIMULATOR,
                    message_en=f"Executed {len(results)} verification command(s) in Cisco Packet Tracer ({sum(r.succeeded for r in results)} succeeded).",
                    message_km=f"បានដំណើរការពាក្យបញ្ជាផ្ទៀងផ្ទាត់ចំនួន {len(results)} នៅក្នុង Cisco Packet Tracer។",
                )
            )
