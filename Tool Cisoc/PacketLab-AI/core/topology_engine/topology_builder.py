"""Automatic Cisco Packet Tracer topology generator, port allocator, and layout engine."""

from __future__ import annotations

import ipaddress
from collections import defaultdict

import networkx as nx

from models.device_catalog import (
    canonicalize_interface,
    get_model_spec,
    infer_cable_type,
    normalize_model_name,
)
from models.exercise import (
    AnalysisIssue,
    CableType,
    DeviceSpec,
    DeviceType,
    ExerciseProject,
    InterfaceConfig,
    LinkSpec,
)

# Logical tier vertical bands (top to bottom) for clean hierarchical network diagrams
TIER_BY_TYPE: dict[DeviceType, int] = {
    DeviceType.CLOUD: 0,
    DeviceType.MODEM: 0,
    DeviceType.FIREWALL: 1,
    DeviceType.ROUTER: 1,
    DeviceType.WIRELESS_ROUTER: 2,
    DeviceType.L3_SWITCH: 2,
    DeviceType.L2_SWITCH: 3,
    DeviceType.ACCESS_POINT: 3,
    DeviceType.SERVER: 4,
    DeviceType.PC: 4,
    DeviceType.LAPTOP: 4,
    DeviceType.IP_PHONE: 4,
}


class TopologyEngine:
    """Builds a conflict-free network topology with validated ports, modules, cables, and coordinates."""

    def build(self, project: ExerciseProject, *, preserve_existing_positions: bool = False) -> ExerciseProject:
        # 1. Deduplicate devices & normalize models
        self._deduplicate_and_normalize_devices(project)

        # 2. Allocate & validate ports on links, install serial WAN modules when needed
        self._resolve_links_and_ports(project)

        # 3. Ensure every linked port exists in the device's interface list
        self._sync_interfaces_from_links(project)

        # 4. Compute clean hierarchical canvas layout via NetworkX
        self._compute_layout(project, preserve_existing=preserve_existing_positions)

        # 5. Generate readable subnet & VLAN canvas annotations
        self._generate_canvas_notes(project)

        return project

    def to_networkx(self, project: ExerciseProject) -> nx.MultiGraph:
        g = nx.MultiGraph()
        for dev in project.devices:
            g.add_node(
                dev.hostname,
                device_type=dev.device_type.value,
                model=dev.model,
                x=dev.x,
                y=dev.y,
            )
        for lk in project.links:
            if project.get_device(lk.source_device) and project.get_device(lk.target_device):
                g.add_edge(
                    lk.source_device,
                    lk.target_device,
                    key=lk.id,
                    source_port=lk.source_port,
                    target_port=lk.target_port,
                    cable_type=lk.cable_type.value,
                )
        return g

    def _deduplicate_and_normalize_devices(self, project: ExerciseProject) -> None:
        unique: dict[str, DeviceSpec] = {}
        ordered: list[DeviceSpec] = []
        for dev in project.devices:
            key = dev.hostname.strip().lower()
            dev.model = normalize_model_name(dev.model, dev.device_type.value)
            if key in unique:
                # Merge interfaces & configs instead of creating duplicate devices
                existing = unique[key]
                existing_ifaces = {ic.name.lower() for ic in existing.interfaces}
                for ic in dev.interfaces:
                    if ic.name.lower() not in existing_ifaces:
                        existing.interfaces.append(ic)
                        existing_ifaces.add(ic.name.lower())
                if not existing.default_gateway and dev.default_gateway:
                    existing.default_gateway = dev.default_gateway
                continue
            unique[key] = dev
            ordered.append(dev)
        project.devices = ordered

    def _available_ports(self, dev: DeviceSpec, *, prefer_serial: bool = False, prefer_gig: bool = False) -> list[str]:
        spec = get_model_spec(dev.model, dev.device_type.value)
        if prefer_serial:
            ports = list(spec.serial_ports) + list(spec.serial_module_ports)
            if ports:
                return ports
        if prefer_gig:
            gigs = [p for p in spec.ethernet_ports if p.startswith("GigabitEthernet")]
            others = [p for p in spec.ethernet_ports if not p.startswith("GigabitEthernet")]
            return gigs + others
        return list(spec.ethernet_ports) + list(spec.other_ports) + list(spec.wireless_ports)

    def _ensure_serial_module(self, dev: DeviceSpec, port_name: str) -> None:
        if not port_name.lower().startswith("serial"):
            return
        spec = get_model_spec(dev.model, dev.device_type.value)
        if port_name in spec.serial_ports:
            return
        if spec.serial_module:
            # Determine how many 2-port serial modules are needed
            needed_slots = 2 if ("/1/" in port_name and spec.serial_module == "HWIC-2T") else 1
            while dev.modules.count(spec.serial_module) < needed_slots and len(dev.modules) < spec.max_module_slots:
                dev.modules.append(spec.serial_module)

    def _resolve_links_and_ports(self, project: ExerciseProject) -> None:
        occupied: dict[str, set[str]] = defaultdict(set)
        valid_links: list[LinkSpec] = []
        seen_endpoints: set[tuple[str, str, str, str]] = set()

        for lk in project.links:
            src = project.get_device(lk.source_device)
            dst = project.get_device(lk.target_device)
            if not src or not dst or src.hostname == dst.hostname:
                continue

            # Canonicalize exact hostnames
            lk.source_device = src.hostname
            lk.target_device = dst.hostname

            is_serial = (
                lk.cable_type in (CableType.SERIAL_DCE, CableType.SERIAL_DTE)
                or lk.source_port.lower().startswith("serial")
                or lk.target_port.lower().startswith("serial")
            )

            # Allocate/validate source port
            lk.source_port = self._allocate_port(
                src,
                lk.source_port,
                occupied[src.hostname],
                prefer_serial=is_serial,
                prefer_gig=(dst.device_type in (DeviceType.ROUTER, DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)),
            )
            # Allocate/validate target port
            lk.target_port = self._allocate_port(
                dst,
                lk.target_port,
                occupied[dst.hostname],
                prefer_serial=is_serial,
                prefer_gig=(src.device_type in (DeviceType.ROUTER, DeviceType.L2_SWITCH, DeviceType.L3_SWITCH)),
            )

            if not lk.source_port or not lk.target_port:
                project.analysis_issues.append(
                    AnalysisIssue(
                        severity="error",
                        category="topology",
                        field_path=f"link.{src.hostname}-{dst.hostname}",
                        message_en=f"No free compatible interface available to connect {src.hostname} and {dst.hostname}.",
                        message_km=f"មិនមានច្រកទំនេរដែលត្រូវគ្នាដើម្បីភ្ជាប់ {src.hostname} និង {dst.hostname} ទេ។",
                        suggested_resolution="Choose a switch/router model with more interfaces or add an interface module.",
                    )
                )
                continue

            # Deduplicate identical port-to-port link
            ep = (src.hostname, lk.source_port, dst.hostname, lk.target_port)
            rep = (dst.hostname, lk.target_port, src.hostname, lk.source_port)
            if ep in seen_endpoints or rep in seen_endpoints:
                continue
            seen_endpoints.add(ep)

            occupied[src.hostname].add(lk.source_port.lower())
            occupied[dst.hostname].add(lk.target_port.lower())

            # Ensure required serial modules are installed
            self._ensure_serial_module(src, lk.source_port)
            self._ensure_serial_module(dst, lk.target_port)

            # Ensure cable type matches physical ports & device types
            inferred = infer_cable_type(
                src.device_type.value, dst.device_type.value, lk.source_port, lk.target_port
            )
            if is_serial:
                lk.cable_type = CableType.SERIAL_DCE
                if not lk.dce_device:
                    lk.dce_device = src.hostname
            elif lk.cable_type not in (CableType.FIBER, CableType.CONSOLE, CableType.WIRELESS):
                lk.cable_type = CableType(inferred)

            valid_links.append(lk)

        project.links = valid_links

    def _allocate_port(
        self,
        dev: DeviceSpec,
        requested: str,
        used_ports: set[str],
        *,
        prefer_serial: bool = False,
        prefer_gig: bool = False,
    ) -> str:
        spec = get_model_spec(dev.model, dev.device_type.value)
        all_valid = list(spec.ethernet_ports) + list(spec.serial_ports) + list(spec.serial_module_ports) + list(spec.other_ports) + list(spec.wireless_ports)
        valid_lookup = {p.lower(): p for p in all_valid}

        if requested:
            canon = canonicalize_interface(requested, dev.model)
            # Strip subinterface suffix for physical cabling (e.g. G0/0.10 -> G0/0)
            phys = canon.split(".")[0] if "." in canon else canon
            if phys.lower() in valid_lookup and phys.lower() not in used_ports:
                return valid_lookup[phys.lower()]
            # If requested port wasn't in catalog (e.g. G0/0 requested on 2811 which has Fa0/0),
            # map gracefully to first matching free Ethernet/Serial port!
            if phys.lower() not in used_ports and dev.device_type == DeviceType.CLOUD:
                return phys

        # Also check if the device already has configured interfaces with IPs that aren't yet linked
        candidates = self._available_ports(dev, prefer_serial=prefer_serial, prefer_gig=prefer_gig)
        configured_free = [
            ic.name.split(".")[0]
            for ic in dev.interfaces
            if ic.name.split(".")[0].lower() in valid_lookup
            and ic.name.split(".")[0].lower() not in used_ports
            and (not prefer_serial or ic.name.lower().startswith("serial"))
        ]
        for p in configured_free:
            return valid_lookup[p.lower()]

        for p in candidates:
            if p.lower() not in used_ports:
                return p
        return ""

    def _sync_interfaces_from_links(self, project: ExerciseProject) -> None:
        for lk in project.links:
            for hostname, port_name in (
                (lk.source_device, lk.source_port),
                (lk.target_device, lk.target_port),
            ):
                dev = project.get_device(hostname)
                if not dev or not port_name:
                    continue
                if not any(ic.name.lower() == port_name.lower() for ic in dev.interfaces):
                    ic = InterfaceConfig(name=port_name, shutdown=False)
                    if lk.cable_type == CableType.SERIAL_DCE and lk.dce_device == dev.hostname:
                        ic.clock_rate = lk.clock_rate
                    dev.interfaces.append(ic)
                else:
                    for ic in dev.interfaces:
                        if ic.name.lower() == port_name.lower():
                            ic.shutdown = False
                            if lk.cable_type == CableType.SERIAL_DCE and lk.dce_device == dev.hostname:
                                ic.clock_rate = lk.clock_rate
                self._ensure_serial_module(dev, port_name)

        # Also check configured serial interfaces not yet linked
        for dev in project.devices:
            for ic in dev.interfaces:
                if ic.name.lower().startswith("serial"):
                    self._ensure_serial_module(dev, ic.name)

    def _compute_layout(self, project: ExerciseProject, *, preserve_existing: bool = False) -> None:
        if not project.devices:
            return
        if preserve_existing and all((d.x > 10 or d.y > 10) for d in project.devices):
            return

        g = self.to_networkx(project)
        tiers: dict[int, list[DeviceSpec]] = defaultdict(list)
        for dev in project.devices:
            t = TIER_BY_TYPE.get(dev.device_type, 3)
            tiers[t].append(dev)

        active_tiers = sorted(tiers.keys())
        base_y = 120.0
        row_pitch = 175.0
        col_pitch = 220.0
        center_x = 520.0

        placed_x: dict[str, float] = {}

        for row_idx, tier in enumerate(active_tiers):
            devs = tiers[tier]
            # Order devices horizontally by average X of already-placed neighbors (barycenter heuristic)
            def sort_key(d: DeviceSpec) -> tuple[float, str]:
                nbr_xs = [placed_x[n] for n in g.neighbors(d.hostname) if n in placed_x]
                if nbr_xs:
                    return (sum(nbr_xs) / len(nbr_xs), d.hostname)
                return (0.0, d.hostname)

            devs.sort(key=sort_key)
            n = len(devs)
            total_w = (n - 1) * col_pitch
            start_x = max(120.0, center_x - total_w / 2.0)
            y = base_y + row_idx * row_pitch

            for i, d in enumerate(devs):
                x = start_x + i * col_pitch
                d.x = round(x, 1)
                d.y = round(y, 1)
                placed_x[d.hostname] = d.x

    def _generate_canvas_notes(self, project: ExerciseProject) -> None:
        """Create clear, non-overlapping Packet Tracer canvas notes summarizing title, subnets, and VLANs."""
        notes: list[dict[str, object]] = []
        title_lines = [f"PacketLab AI — {project.name}", f"Mode: {project.mode.value.replace('_', ' ').title()}"]
        if project.vlans:
            vlan_str = ", ".join(f"VLAN {v.vlan_id} ({v.name})" for v in project.vlans if v.vlan_id != 1)
            if vlan_str:
                title_lines.append(f"VLANs: {vlan_str}")
        notes.append({"x": 40, "y": 24, "text": "\n".join(title_lines)})

        # Collect distinct subnets to label cleanly on the side
        subnets: list[str] = []
        seen: set[str] = set()
        for dev in project.devices:
            for ic in dev.interfaces:
                if ic.ip_address and ic.subnet_mask:
                    try:
                        net = str(ipaddress.IPv4Interface(f"{ic.ip_address}/{ic.subnet_mask}").network)
                        if net not in seen:
                            seen.add(net)
                            subnets.append(net)
                    except Exception:
                        pass
        if subnets:
            notes.append(
                {
                    "x": 40,
                    "y": 115,
                    "text": "Subnets:\n" + "\n".join(f"• {s}" for s in subnets[:10]),
                }
            )
        project.canvas_notes = notes
