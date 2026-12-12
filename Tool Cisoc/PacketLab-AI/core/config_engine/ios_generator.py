"""Cisco IOS/ASA configuration engine supporting Auto Solve, Practice, and Step-by-Step modes.

Generates only commands verified as supported on the selected Cisco Packet Tracer
device model (IOS 12.x / 15.x / 16.x / ASA 8.4) and generates bilingual English &
Khmer explanations for Step-by-Step Learning mode.
"""

from __future__ import annotations

import ipaddress
import re

from models.device_catalog import get_model_spec, is_command_supported
from models.exercise import (
    DeviceSpec,
    DeviceType,
    ExerciseProject,
    GenerationMode,
    InterfaceConfig,
    LearningStep,
)


def _explain_command(cmd: str, device: str) -> tuple[str, str, str]:
    """Return (explanation_en, explanation_km, category) for a Cisco IOS command line."""
    c = cmd.strip()
    low = c.lower()
    if low.startswith("hostname "):
        return (
            f"Sets the device hostname to '{c.split(None, 1)[1]}' for identification.",
            f"កំណត់ឈ្មោះឧបករណ៍ (Hostname) ទៅជា '{c.split(None, 1)[1]}' ដើម្បីងាយស្រួលសម្គាល់។",
            "basic",
        )
    if low.startswith("no ip domain-lookup"):
        return (
            "Disables accidental DNS lookup when mistyping CLI commands.",
            "បិទការស្វែងរក DNS ដោយស្វ័យប្រវត្តិពេលវាយពាក្យបញ្ជា CLI ខុស។",
            "basic",
        )
    if low.startswith("enable secret "):
        return (
            "Configures an encrypted privileged EXEC mode password.",
            "កំណត់ពាក្យសម្ងាត់អ៊ិនគ្រីបសម្រាប់ចូលទៅកាន់ Privileged EXEC Mode។",
            "security",
        )
    if low.startswith("service password-encryption"):
        return (
            "Encrypts plain-text passwords stored in the running configuration.",
            "អ៊ិនគ្រីបពាក្យសម្ងាត់ទាំងអស់ដែលរក្សាទុកក្នុងការកំណត់រចនាសម្ព័ន្ធ។",
            "security",
        )
    if low.startswith("banner motd"):
        return (
            "Displays a warning banner when users log into the device.",
            "បង្ហាញសារព្រមាននៅពេលអ្នកប្រើប្រាស់ភ្ជាប់ចូលឧបករណ៍។",
            "security",
        )
    if low.startswith("ip domain-name "):
        return (
            "Sets the DNS domain name required before generating RSA keys for SSH.",
            "កំណត់ឈ្មោះ Domain ដែលចាំបាច់មុនពេលបង្កើតសោ RSA សម្រាប់ SSH។",
            "security",
        )
    if low.startswith("username "):
        return (
            "Creates a local user account for SSH/console authentication.",
            "បង្កើតគណនីអ្នកប្រើប្រាស់ក្នុងមូលដ្ឋានសម្រាប់ផ្ទៀងផ្ទាត់ SSH។",
            "security",
        )
    if low.startswith("crypto key generate rsa"):
        return (
            "Generates RSA cryptographic keys required to enable SSHv2.",
            "បង្កើតសោអ៊ិនគ្រីប RSA ដើម្បីបើកដំណើរការ SSHv2។",
            "security",
        )
    if low.startswith("ip ssh version"):
        return (
            "Enforces SSH version 2 for secure remote management.",
            "កំណត់ឲ្យប្រើ SSH ជំនាន់ទី 2 សម្រាប់ការគ្រប់គ្រងពីចម្ងាយដោយសុវត្ថិភាព។",
            "security",
        )
    if low.startswith("vlan "):
        return (
            f"Creates Layer 2 broadcast domain {c}.",
            f"បង្កើតបណ្តាញនិម្មិត {c} នៅស្រទាប់ Layer 2។",
            "switching",
        )
    if low.startswith("name "):
        return (
            f"Assigns the descriptive name '{c.split(None, 1)[1]}' to the VLAN.",
            f"ដាក់ឈ្មោះសម្គាល់ '{c.split(None, 1)[1]}' ដល់ VLAN នេះ។",
            "switching",
        )
    if low.startswith("spanning-tree mode rapid-pvst"):
        return (
            "Enables Rapid Per-VLAN Spanning Tree (RSTP) for faster Layer 2 convergence.",
            "បើកដំណើរការ Rapid-PVST (RSTP) ដើម្បីទប់ស្កាត់ Loop និងភ្ជាប់ឡើងវិញបានលឿន។",
            "switching",
        )
    if low.startswith("interface "):
        return (
            f"Enters interface configuration mode for {c.split(None, 1)[1]}.",
            f"ចូលទៅកាន់ការកំណត់ច្រក {c.split(None, 1)[1]} នៅលើ {device}។",
            "basic",
        )
    if low.startswith("encapsulation dot1q "):
        return (
            f"Binds this subinterface to 802.1Q VLAN tag ({c}) for Router-on-a-Stick inter-VLAN routing.",
            f"ភ្ជាប់ Subinterface នេះទៅនឹងស្លាក 802.1Q ({c}) សម្រាប់ Inter-VLAN Routing។",
            "switching",
        )
    if low.startswith("ip address "):
        return (
            f"Assigns IPv4 address and subnet mask ({c}).",
            f"កំណត់អាសយដ្ឋាន IPv4 និង Subnet Mask ({c})។",
            "basic",
        )
    if low.startswith("ipv6 address "):
        return (
            f"Assigns an IPv6 address ({c}) to the interface.",
            f"កំណត់អាសយដ្ឋាន IPv6 ({c}) ទៅលើច្រកនេះ។",
            "basic",
        )
    if low == "ipv6 unicast-routing":
        return (
            "Enables global IPv6 packet forwarding on this Layer 3 device.",
            "បើកដំណើរការបញ្ជូនកញ្ចប់ទិន្នន័យ IPv6 នៅលើឧបករណ៍ Layer 3 នេះ។",
            "routing",
        )
    if low == "ip routing":
        return (
            "Enables Layer 3 IPv4 routing on the multilayer switch.",
            "បើកដំណើរការ Routing នៅស្រទាប់ Layer 3 លើ Multilayer Switch។",
            "routing",
        )
    if low == "no shutdown":
        return (
            "Administratively enables the interface so it can pass traffic.",
            "បើកដំណើរការច្រក (Administratively Up) ដើម្បីអាចបញ្ជូនទិន្នន័យបាន។",
            "basic",
        )
    if low.startswith("clock rate "):
        return (
            f"Sets the serial DCE synchronization timing ({c}).",
            f"កំណត់ល្បឿនសមកាលកម្ម Clock Rate ({c}) នៅលើច្រក Serial DCE។",
            "basic",
        )
    if low.startswith("switchport mode access"):
        return (
            "Configures the switch port as an access port carrying a single VLAN.",
            "កំណត់ច្រក Switch ជា Access Port សម្រាប់ឧបករណ៍ចុងក្រោយក្នុង VLAN តែមួយ។",
            "switching",
        )
    if low.startswith("switchport access vlan "):
        return (
            f"Assigns this access port to VLAN {c.split()[-1]}.",
            f"ភ្ជាប់ច្រក Access Port នេះទៅកាន់ VLAN {c.split()[-1]}។",
            "switching",
        )
    if low.startswith("switchport trunk encapsulation dot1q"):
        return (
            "Sets 802.1Q trunking encapsulation (required on Catalyst 3560 before trunk mode).",
            "កំណត់ប្រភេទ Encapsulation 802.1Q មុនពេលបើក Trunk Mode (សម្រាប់ Catalyst 3560)។",
            "switching",
        )
    if low.startswith("switchport mode trunk"):
        return (
            "Configures the port as an 802.1Q trunk to carry traffic for multiple VLANs.",
            "កំណត់ច្រកជា Trunk Port ដើម្បីបញ្ជូនទិន្នន័យ VLAN ច្រើនឆ្លងកាត់ខ្សែតែមួយ។",
            "switching",
        )
    if low.startswith("switchport trunk allowed vlan "):
        return (
            f"Restricts which VLANs are permitted across this trunk ({c.split()[-1]}).",
            f"កំណត់ VLAN ដែលត្រូវបានអនុញ្ញាតឲ្យឆ្លងកាត់ Trunk ({c.split()[-1]})។",
            "switching",
        )
    if low.startswith("switchport trunk native vlan "):
        return (
            f"Changes the untagged native VLAN on this trunk to VLAN {c.split()[-1]}.",
            f"ផ្លាស់ប្តូរ Native VLAN (Untagged) លើ Trunk ទៅជា VLAN {c.split()[-1]}។",
            "switching",
        )
    if low.startswith("switchport port-security"):
        return (
            f"Applies Layer 2 port security control ({c}) to protect against unauthorized MAC addresses.",
            f"អនុវត្តសុវត្ថិភាពច្រក Port Security ({c}) ដើម្បីការពារ MAC Address ដែលគ្មានសិទ្ធិ។",
            "security",
        )
    if low.startswith("channel-group "):
        return (
            f"Bundles this physical port into an EtherChannel ({c}) for aggregated bandwidth and redundancy.",
            f"បញ្ចូលច្រកនេះទៅក្នុង EtherChannel ({c}) ដើម្បីបង្កើនល្បឿន និងភាពធន់។",
            "switching",
        )
    if low.startswith("ip default-gateway "):
        return (
            f"Sets the management default gateway ({c.split()[-1]}) for the Layer 2 switch.",
            f"កំណត់ Default Gateway ({c.split()[-1]}) សម្រាប់ការគ្រប់គ្រង Layer 2 Switch។",
            "basic",
        )
    if low.startswith("ip route "):
        return (
            f"Adds a static/default IPv4 route ({c}).",
            f"បន្ថែមផ្លូវ Static ឬ Default Route ({c}) ទៅក្នុង Routing Table។",
            "routing",
        )
    if low.startswith("router ospf "):
        return (
            f"Starts OSPF routing process {c.split()[-1]}.",
            f"ចាប់ផ្តើមដំណើរការពិធីការ OSPF (Process {c.split()[-1]})។",
            "routing",
        )
    if low.startswith("router eigrp "):
        return (
            f"Starts EIGRP routing for Autonomous System {c.split()[-1]}.",
            f"ចាប់ផ្តើមដំណើរការពិធីការ EIGRP (AS {c.split()[-1]})។",
            "routing",
        )
    if low.startswith("router rip"):
        return (
            "Enables RIP dynamic routing.",
            "បើកដំណើរការពិធីការ RIP។",
            "routing",
        )
    if low.startswith("network "):
        return (
            f"Advertises the subnet ({c}) in the dynamic routing protocol.",
            f"ផ្សព្វផ្សាយបណ្តាញ ({c}) នៅក្នុងពិធីការ Dynamic Routing។",
            "routing",
        )
    if low.startswith("passive-interface "):
        return (
            f"Stops routing hello packets from being sent out LAN interface {c.split()[-1]}.",
            f"បញ្ឈប់ការផ្ញើកញ្ចប់ Routing Hello តាមច្រក LAN {c.split()[-1]} ដើម្បីសុវត្ថិភាព។",
            "routing",
        )
    if low.startswith("ip dhcp excluded-address"):
        return (
            f"Reserves static IP addresses ({c}) so DHCP will not lease them to clients.",
            f"ទុកអាសយដ្ឋាន IP ថេរ ({c}) មិនឲ្យ DHCP ចែកចាយទៅកាន់ម៉ាស៊ីនភ្ញៀវ។",
            "services",
        )
    if low.startswith("ip dhcp pool "):
        return (
            f"Creates DHCP address pool '{c.split()[-1]}' to lease IPs automatically.",
            f"បង្កើត DHCP Pool ឈ្មោះ '{c.split()[-1]}' សម្រាប់ចែកអាសយដ្ឋាន IP ស្វ័យប្រវត្តិ។",
            "services",
        )
    if low.startswith("ip nat "):
        return (
            f"Configures NAT/PAT address translation ({c}).",
            f"កំណត់ការបម្លែងអាសយដ្ឋាន NAT/PAT ({c})។",
            "services",
        )
    if low.startswith("access-list ") or low.startswith("ip access-list "):
        return (
            f"Defines traffic filtering rule ({c}).",
            f"កំណត់ច្បាប់ត្រងចរាចរណ៍បណ្តាញ ACL ({c})។",
            "security",
        )
    if low.startswith("ip access-group "):
        return (
            f"Applies the Access Control List ({c}) to filter traffic on this interface.",
            f"អនុវត្ត ACL ({c}) ដើម្បីត្រងចរាចរណ៍ចេញចូលលើច្រកនេះ។",
            "security",
        )
    if low.startswith("ntp "):
        return (
            f"Configures Network Time Protocol synchronization ({c}).",
            f"កំណត់ការធ្វើសមកាលកម្មម៉ោងតាមរយៈ NTP ({c})។",
            "services",
        )
    if low in ("end", "write memory", "copy running-config startup-config"):
        return (
            "Exits configuration mode / saves configuration to NVRAM startup-config.",
            "ចាកចេញពី Configuration Mode ឬរក្សាទុកការកំណត់ទៅក្នុង NVRAM (startup-config)។",
            "basic",
        )
    return (
        f"Applies Cisco IOS setting '{c}' on {device}.",
        f"អនុវត្តពាក្យបញ្ជា Cisco IOS '{c}' នៅលើ {device}។",
        "basic",
    )


class CiscoConfigEngine:
    """Generates validated device-specific Cisco IOS/ASA configurations and learning steps."""

    def generate_all(self, project: ExerciseProject) -> dict[str, list[str]]:
        configs: dict[str, list[str]] = {}
        learning_steps: list[LearningStep] = []
        step_counter = 1

        for dev in project.devices:
            spec = get_model_spec(dev.model, dev.device_type.value)
            if not spec.supports_ios_cli:
                # Document host/server/wireless configuration clearly for CLI preview & guides
                configs[dev.hostname] = self._generate_non_ios_summary(dev, project.mode)
                continue

            if spec.ios_family == "asa":
                lines = self._generate_asa_config(dev, project.mode)
            else:
                lines = self._generate_ios_config(dev, project.mode)

            # Strictly filter out any command unsupported on this PT model
            filtered: list[str] = []
            for line in lines:
                ok, _reason = is_command_supported(line, dev.model, dev.device_type.value)
                if ok:
                    filtered.append(line)

            configs[dev.hostname] = filtered

            if project.mode == GenerationMode.STEP_BY_STEP:
                for line in filtered:
                    stripped = line.strip()
                    if not stripped or stripped == "!" or stripped.startswith("version "):
                        continue
                    en, km, cat = _explain_command(stripped, dev.hostname)
                    learning_steps.append(
                        LearningStep(
                            step_number=step_counter,
                            device=dev.hostname,
                            command=stripped,
                            explanation_en=en,
                            explanation_km=km,
                            category=cat,
                        )
                    )
                    step_counter += 1

        project.device_configs = configs
        project.learning_steps = learning_steps
        return configs

    def _generate_non_ios_summary(self, dev: DeviceSpec, mode: GenerationMode) -> list[str]:
        lines = [f"! Non-IOS Device: {dev.hostname} ({dev.model})"]
        if mode == GenerationMode.PRACTICE:
            lines.append("! Practice Mode: Configure IP/Gateway/Services in Packet Tracer Desktop tab.")
            if dev.interfaces and dev.interfaces[0].ip_address:
                lines.append(
                    f"! Target IP: {dev.interfaces[0].ip_address} / {dev.interfaces[0].subnet_mask or '255.255.255.0'}"
                )
            if dev.default_gateway:
                lines.append(f"! Target Default Gateway: {dev.default_gateway}")
            return lines

        if dev.dhcp_enabled:
            lines.append("! IPv4 Configuration: DHCP Client Enabled")
        elif dev.interfaces:
            ic = dev.interfaces[0]
            if ic.ip_address:
                lines.append(f"! IPv4 Address : {ic.ip_address}")
                lines.append(f"! Subnet Mask  : {ic.subnet_mask or '255.255.255.0'}")
            if ic.ipv6_address:
                lines.append(f"! IPv6 Address : {ic.ipv6_address}")
        if dev.default_gateway:
            lines.append(f"! Default GW   : {dev.default_gateway}")
        if dev.dns_server:
            lines.append(f"! DNS Server   : {dev.dns_server}")
        if dev.device_type == DeviceType.SERVER:
            svc = dev.server_services
            enabled = [
                name
                for name, flag in (
                    ("HTTP", svc.http_enabled),
                    ("HTTPS", svc.https_enabled),
                    ("DNS", svc.dns_enabled),
                    ("DHCP", svc.dhcp_enabled),
                    ("FTP", svc.ftp_enabled),
                    ("NTP", svc.ntp_enabled),
                )
                if flag
            ]
            if enabled:
                lines.append(f"! Enabled Server Services: {', '.join(enabled)}")
            for rec in svc.dns_records:
                lines.append(f"!   DNS {rec.record_type}: {rec.domain} -> {rec.ip_address}")
            for pool in svc.dhcp_pools:
                lines.append(f"!   DHCP Pool {pool.pool_name}: {pool.network}/{pool.subnet_mask} GW {pool.default_router}")
        if dev.wireless:
            lines.append(
                f"! Wireless SSID: {dev.wireless.ssid} | Security: {dev.wireless.security_mode}"
            )
        return lines

    def _generate_ios_config(self, dev: DeviceSpec, mode: GenerationMode) -> list[str]:
        spec = get_model_spec(dev.model, dev.device_type.value)
        lines: list[str] = [f"version {spec.ios_version}", "!"]

        # Practice mode: provide clean baseline topology with hostname only (no solved configs!)
        if mode == GenerationMode.PRACTICE:
            lines.append(f"hostname {dev.hostname}")
            lines.append("!")
            # Keep physical interfaces clean/default so student configures them
            lines.append("end")
            return lines

        # --- Basic Configuration ---
        if dev.security.service_password_encryption:
            lines.append("service password-encryption")
        lines.append(f"hostname {dev.hostname}")
        lines.append("no ip domain-lookup")

        if dev.security.enable_secret:
            lines.append(f"enable secret {dev.security.enable_secret}")
        if dev.security.banner_motd:
            lines.append(f"banner motd #{dev.security.banner_motd}#")

        if dev.ipv6_unicast_routing and spec.supports_l3_routing and spec.supports_ipv6:
            lines.append("ipv6 unicast-routing")

        if dev.device_type == DeviceType.L3_SWITCH and spec.supports_l3_routing:
            has_l3_feature = (
                len([ic for ic in dev.interfaces if ic.ip_address]) >= 2
                or bool(dev.static_routes)
                or bool(dev.routing)
            )
            if has_l3_feature:
                lines.append("ip routing")

        # --- SSH / Domain ---
        if dev.security.domain_name and spec.supports_ssh:
            lines.append(f"ip domain-name {dev.security.domain_name}")
        if dev.security.ssh_username and dev.security.ssh_password:
            lines.append(f"username {dev.security.ssh_username} secret {dev.security.ssh_password}")
        if dev.security.ssh_username and spec.supports_ssh:
            lines.append(f"ip ssh version {dev.security.ssh_version}")

        # --- STP / RSTP ---
        if spec.supports_rstp and dev.security.stp_mode:
            lines.append(f"spanning-tree mode {dev.security.stp_mode}")
            for vid in dev.security.stp_root_vlans:
                lines.append(f"spanning-tree vlan {vid} root primary")
            if dev.security.stp_priority is not None:
                lines.append(f"spanning-tree vlan 1 priority {dev.security.stp_priority}")

        # --- DHCP Pools (Router/L3 Switch IOS) ---
        if spec.supports_dhcp_server and dev.dhcp_pools:
            lines.append("!")
            for pool in dev.dhcp_pools:
                for start_ip, end_ip in pool.excluded_ranges:
                    if start_ip == end_ip:
                        lines.append(f"ip dhcp excluded-address {start_ip}")
                    else:
                        lines.append(f"ip dhcp excluded-address {start_ip} {end_ip}")
            for pool in dev.dhcp_pools:
                lines.append(f"ip dhcp pool {pool.pool_name}")
                lines.append(f" network {pool.network} {pool.subnet_mask}")
                if pool.default_router:
                    lines.append(f" default-router {pool.default_router}")
                if pool.dns_server:
                    lines.append(f" dns-server {pool.dns_server}")
                lines.append("!")

        # --- VLAN Definitions ---
        if spec.supports_vlans and dev.vlans:
            lines.append("!")
            for v in sorted(dev.vlans, key=lambda x: x.vlan_id):
                if v.vlan_id == 1:
                    continue
                lines.append(f"vlan {v.vlan_id}")
                lines.append(f" name {v.name}")
            lines.append("!")

        # --- Interfaces ---
        # Track EtherChannel Port-channels created
        port_channels: dict[int, InterfaceConfig] = {}

        # Sort interfaces: physical first, subinterfaces after their parent, SVIs & Loopbacks last
        def iface_sort_key(ic: InterfaceConfig) -> tuple[int, str]:
            low = ic.name.lower()
            if low.startswith("loopback"):
                return (0, low)
            if low.startswith("vlan"):
                return (3, low)
            if "." in low:
                return (2, low)
            return (1, low)

        for ic in sorted(dev.interfaces, key=iface_sort_key):
            lines.append(f"interface {ic.name}")
            if ic.description:
                lines.append(f" description {ic.description}")

            # Router-on-a-stick subinterface encapsulation MUST come before IP address!
            if ic.encapsulation_dot1q is not None and spec.supports_subinterfaces:
                native_kw = " native" if ic.is_native_subinterface else ""
                lines.append(f" encapsulation dot1Q {ic.encapsulation_dot1q}{native_kw}")

            # Layer 3 routed port on multilayer switch
            if dev.device_type == DeviceType.L3_SWITCH and ic.switchport_mode == "routed" and not ic.name.lower().startswith("vlan"):
                lines.append(" no switchport")

            # Switchport Access / Trunk
            if spec.supports_vlans and not ic.name.lower().startswith("vlan"):
                if ic.switchport_mode == "access":
                    lines.append(" switchport mode access")
                    if ic.access_vlan is not None:
                        lines.append(f" switchport access vlan {ic.access_vlan}")
                    if ic.voice_vlan is not None:
                        lines.append(f" switchport voice vlan {ic.voice_vlan}")
                    if ic.port_security and spec.supports_port_security:
                        lines.append(" switchport port-security")
                        lines.append(f" switchport port-security maximum {ic.port_security_max}")
                        if ic.port_security_mac_sticky:
                            lines.append(" switchport port-security mac-address sticky")
                        lines.append(f" switchport port-security violation {ic.port_security_violation}")
                    if ic.spanning_tree_portfast:
                        lines.append(" spanning-tree portfast")
                    if ic.spanning_tree_bpduguard:
                        lines.append(" spanning-tree bpduguard enable")
                elif ic.switchport_mode == "trunk":
                    if spec.supports_dot1q_encap_on_trunk:
                        lines.append(" switchport trunk encapsulation dot1q")
                    lines.append(" switchport mode trunk")
                    if ic.native_vlan is not None:
                        lines.append(f" switchport trunk native vlan {ic.native_vlan}")
                    if ic.allowed_vlans:
                        lines.append(f" switchport trunk allowed vlan {ic.allowed_vlans}")

            # EtherChannel membership
            if ic.channel_group is not None and spec.supports_etherchannel:
                lines.append(f" channel-group {ic.channel_group} mode {ic.channel_mode or 'active'}")
                if ic.channel_group not in port_channels:
                    port_channels[ic.channel_group] = ic

            # IPv4 / DHCP / IPv6
            if ic.dhcp_client and spec.supports_l3_routing:
                lines.append(" ip address dhcp")
            elif ic.ip_address:
                mask = ic.subnet_mask or "255.255.255.0"
                lines.append(f" ip address {ic.ip_address} {mask}")
            if ic.ipv6_address and spec.supports_ipv6:
                lines.append(f" ipv6 address {ic.ipv6_address}")
            if ic.ipv6_link_local and spec.supports_ipv6:
                lines.append(f" ipv6 address {ic.ipv6_link_local} link-local")

            # NAT direction
            if ic.nat_direction in ("inside", "outside") and spec.supports_nat:
                lines.append(f" ip nat {ic.nat_direction}")

            # ACL binding on interface (from interface field or device ACL list)
            acl_in = ic.acl_in
            acl_out = ic.acl_out
            for acl in dev.acls:
                if acl.apply_interface and acl.apply_interface.lower() == ic.name.lower():
                    if acl.apply_direction == "out":
                        acl_out = acl.acl_id
                    else:
                        acl_in = acl.acl_id
            if acl_in and spec.supports_acl:
                lines.append(f" ip access-group {acl_in} in")
            if acl_out and spec.supports_acl:
                lines.append(f" ip access-group {acl_out} out")

            # Serial clock rate
            if ic.clock_rate and ic.name.lower().startswith("serial"):
                lines.append(f" clock rate {ic.clock_rate}")

            if ic.shutdown:
                lines.append(" shutdown")
            else:
                lines.append(" no shutdown")
            lines.append("!")

        # Port-channel logical interfaces
        for ch_id, sample_ic in sorted(port_channels.items()):
            lines.append(f"interface Port-channel{ch_id}")
            if sample_ic.switchport_mode == "trunk":
                if spec.supports_dot1q_encap_on_trunk:
                    lines.append(" switchport trunk encapsulation dot1q")
                lines.append(" switchport mode trunk")
                if sample_ic.allowed_vlans:
                    lines.append(f" switchport trunk allowed vlan {sample_ic.allowed_vlans}")
                if sample_ic.native_vlan is not None:
                    lines.append(f" switchport trunk native vlan {sample_ic.native_vlan}")
            lines.append("!")

        # --- Layer 2 Switch Default Gateway ---
        if dev.device_type == DeviceType.L2_SWITCH and dev.default_gateway:
            lines.append(f"ip default-gateway {dev.default_gateway}")
            lines.append("!")

        # --- Dynamic Routing Protocols ---
        if spec.supports_l3_routing and dev.routing:
            for rt in dev.routing:
                proto = rt.protocol.lower()
                if proto == "ospf" and spec.supports_ospf:
                    lines.append(f"router ospf {rt.process_id}")
                    if rt.router_id:
                        lines.append(f" router-id {rt.router_id}")
                    for pi in rt.passive_interfaces:
                        lines.append(f" passive-interface {pi}")
                    for net in rt.networks:
                        lines.append(
                            f" network {net['network']} {net.get('wildcard', '0.0.0.255')} area {net.get('area', 0)}"
                        )
                    if rt.default_information_originate:
                        lines.append(" default-information originate")
                    lines.append("!")
                elif proto == "eigrp" and spec.supports_eigrp:
                    lines.append(f"router eigrp {rt.asn or 100}")
                    if rt.no_auto_summary:
                        lines.append(" no auto-summary")
                    for pi in rt.passive_interfaces:
                        lines.append(f" passive-interface {pi}")
                    for net in rt.networks:
                        wc = net.get("wildcard")
                        if wc:
                            lines.append(f" network {net['network']} {wc}")
                        else:
                            lines.append(f" network {net['network']}")
                    lines.append("!")
                elif proto == "rip" and spec.supports_rip:
                    lines.append("router rip")
                    lines.append(f" version {rt.rip_version}")
                    if rt.no_auto_summary:
                        lines.append(" no auto-summary")
                    for pi in rt.passive_interfaces:
                        lines.append(f" passive-interface {pi}")
                    for net in rt.networks:
                        lines.append(f" network {net['network']}")
                    lines.append("!")

        # --- Static & Default Routes ---
        if spec.supports_l3_routing and dev.static_routes:
            for sr in dev.static_routes:
                target = " ".join(x for x in (sr.exit_interface, sr.next_hop) if x)
                if not target:
                    continue
                ad = f" {sr.admin_distance}" if sr.admin_distance else ""
                if sr.is_ipv6 and spec.supports_ipv6:
                    lines.append(f"ipv6 route {sr.destination}/{sr.mask} {target}{ad}")
                else:
                    lines.append(f"ip route {sr.destination} {sr.mask} {target}{ad}")
            lines.append("!")

        # --- NAT & PAT ---
        if spec.supports_nat and dev.nat_rules:
            emitted_nat_acls: set[str] = set()
            for nat in dev.nat_rules:
                if nat.mode == "static" and nat.inside_local and nat.inside_global:
                    lines.append(f"ip nat inside source static {nat.inside_local} {nat.inside_global}")
                elif nat.mode == "pat" and nat.overload_interface:
                    if nat.acl_id not in emitted_nat_acls:
                        for net_addr, wc in nat.source_networks:
                            lines.append(f"access-list {nat.acl_id} permit {net_addr} {wc}")
                        emitted_nat_acls.add(nat.acl_id)
                    lines.append(
                        f"ip nat inside source list {nat.acl_id} interface {nat.overload_interface} overload"
                    )
                elif nat.mode == "dynamic" and nat.pool_name and nat.pool_start and nat.pool_end:
                    if nat.acl_id not in emitted_nat_acls:
                        for net_addr, wc in nat.source_networks:
                            lines.append(f"access-list {nat.acl_id} permit {net_addr} {wc}")
                        emitted_nat_acls.add(nat.acl_id)
                    lines.append(
                        f"ip nat pool {nat.pool_name} {nat.pool_start} {nat.pool_end} netmask {nat.pool_mask or '255.255.255.0'}"
                    )
                    lines.append(f"ip nat inside source list {nat.acl_id} pool {nat.pool_name} overload")
            lines.append("!")

        # --- ACLs ---
        if spec.supports_acl and dev.acls:
            for acl in dev.acls:
                if acl.acl_id.isdigit():
                    for entry in acl.entries:
                        lines.append(f"access-list {acl.acl_id} {entry}")
                else:
                    lines.append(f"ip access-list {acl.acl_type} {acl.acl_id}")
                    for entry in acl.entries:
                        lines.append(f" {entry}")
            lines.append("!")

        # --- NTP ---
        if dev.security.ntp_server:
            lines.append(f"ntp server {dev.security.ntp_server}")
        if dev.security.ntp_master and dev.device_type == DeviceType.ROUTER:
            lines.append("ntp master")

        # --- Console & VTY Lines ---
        if dev.security.console_password:
            lines.append("line con 0")
            lines.append(f" password {dev.security.console_password}")
            lines.append(" login")
            lines.append(" logging synchronous")
        if dev.security.ssh_username and spec.supports_ssh:
            lines.append("line vty 0 4")
            lines.append(" login local")
            lines.append(" transport input ssh")
        elif dev.security.vty_password:
            lines.append("line vty 0 4")
            lines.append(f" password {dev.security.vty_password}")
            lines.append(" login")

        # --- Custom user commands ---
        for cmd in dev.custom_commands:
            if cmd.strip():
                lines.append(cmd.strip())

        lines.append("!")
        lines.append("end")
        return lines

    def _generate_asa_config(self, dev: DeviceSpec, mode: GenerationMode) -> list[str]:
        lines = ["ASA Version 8.4(2)", "!", f"hostname {dev.hostname}"]
        if mode == GenerationMode.PRACTICE:
            lines.append("end")
            return lines

        if dev.security.enable_secret:
            lines.append(f"enable password {dev.security.enable_secret}")

        # ASA 5505 uses Vlan1 (inside) / Vlan2 (outside) and switchport access ports
        has_svi = any(ic.name.lower().startswith("vlan") for ic in dev.interfaces)
        for idx, ic in enumerate(dev.interfaces):
            lines.append(f"interface {ic.name}")
            if ic.name.lower().startswith("vlan") or not has_svi:
                nameif = ic.nameif or ("inside" if idx == 0 else "outside")
                sec_lvl = ic.security_level if ic.security_level is not None else (100 if nameif == "inside" else 0)
                if ic.name.lower().startswith("vlan"):
                    lines.append(f" nameif {nameif}")
                    lines.append(f" security-level {sec_lvl}")
                if ic.ip_address:
                    lines.append(f" ip address {ic.ip_address} {ic.subnet_mask or '255.255.255.0'}")
            elif ic.access_vlan is not None:
                lines.append(f" switchport access vlan {ic.access_vlan}")
            lines.append(" no shutdown")
            lines.append("!")

        for sr in dev.static_routes:
            if sr.next_hop:
                iface = sr.exit_interface or "outside"
                lines.append(f"route {iface} {sr.destination} {sr.mask} {sr.next_hop} 1")

        lines.append("end")
        return lines

    @staticmethod
    def format_cli_script(lines: list[str], *, include_save: bool = True) -> str:
        """Format running-config lines as copy-pasteable Cisco CLI exec commands."""
        out = ["enable", "configure terminal"]
        for line in lines:
            s = line.strip()
            if not s or s == "!" or s.startswith("version ") or s.startswith("ASA Version"):
                continue
            if s.lower() == "end":
                continue
            out.append(line)
        out.append("end")
        if include_save:
            out.append("copy running-config startup-config")
        return "\n".join(out)
