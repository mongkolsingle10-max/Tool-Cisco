"""Acceptance test suite covering all 7 Cisco Packet Tracer labs, 3 modes,
all 7 export formats, EAX binary .pkt verification, and negative/error detection."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from pkt_core import decode

from core.pipeline import PacketLabPipeline
from models.device_catalog import is_command_supported
from models.exercise import DeviceSpec, DeviceType, ExerciseProject, GenerationMode, InterfaceConfig
from templates.sample_exercises import SAMPLE_EXERCISES


@pytest.mark.parametrize(
    "lab_key,expected_devices,expected_keywords",
    [
        (
            "basic_lan",
            {"R1", "S1", "PC1", "PC2", "Server1"},
            {"R1": ["ip address 192.168.10.1 255.255.255.0", "ip ssh version 2"], "S1": ["ip default-gateway 192.168.10.1"]},
        ),
        (
            "vlan_trunking",
            {"S1", "S2", "PC1", "PC2", "PC3", "PC4"},
            {"S1": ["vlan 10", "name Sales", "vlan 20", "switchport mode trunk", "switchport trunk native vlan 99", "spanning-tree mode rapid-pvst", "switchport port-security"]},
        ),
        (
            "inter_vlan",
            {"R1", "S1", "PC1", "PC2", "PC3"},
            {"R1": ["interface GigabitEthernet0/0.10", "encapsulation dot1Q 10", "ip address 192.168.10.1 255.255.255.0", "encapsulation dot1Q 30"], "S1": ["switchport mode trunk", "vlan 30"]},
        ),
        (
            "static_routing",
            {"R1", "R2", "S1", "S2", "PC1", "Server1"},
            {"R1": ["ip route 0.0.0.0 0.0.0.0 10.0.0.2", "clock rate 128000"], "R2": ["ip route 192.168.10.0 255.255.255.0 10.0.0.1"]},
        ),
        (
            "ospf_routing",
            {"R1", "R2", "R3", "S1", "S2", "S3", "PC1", "PC2", "PC3"},
            {"R1": ["router ospf 1", "router-id 1.1.1.1", "area 0", "passive-interface GigabitEthernet0/0"], "R3": ["router ospf 1", "router-id 3.3.3.3"]},
        ),
        (
            "dhcp_service",
            {"R1", "S1", "PC1", "PC2", "Server1"},
            {"R1": ["ip dhcp excluded-address 192.168.50.1 192.168.50.10", "ip dhcp pool OFFICE_LAN", "network 192.168.50.0 255.255.255.0", "default-router 192.168.50.1"]},
        ),
        (
            "nat_acl",
            {"R1", "ISP", "S1", "PC1", "Server1", "WebISP"},
            {"R1": ["ip nat inside", "ip nat outside", "ip nat inside source static 192.168.100.20 209.165.200.226", "overload", "access-list 110 deny icmp", "ip access-group 110 in"]},
        ),
    ],
)
def test_seven_acceptance_labs_end_to_end(
    tmp_path: Path,
    lab_key: str,
    expected_devices: set[str],
    expected_keywords: dict[str, list[str]],
) -> None:
    pipeline = PacketLabPipeline(db_path=tmp_path / "db.sqlite")
    info = SAMPLE_EXERCISES[lab_key]

    proj = pipeline.analyze_exercise(prompt_text=info["text"], mode=GenerationMode.AUTO_SOLVE, project_name=info["title"])
    pipeline.build_topology(proj)
    pipeline.generate_configurations(proj)
    val = pipeline.validate_network(proj, auto_fix=True, try_live_ipc=False)

    # Devices preserved accurately
    actual_devices = {d.hostname for d in proj.devices}
    assert expected_devices.issubset(actual_devices), f"{lab_key}: missing {expected_devices - actual_devices}"

    # Static validation passed with zero errors and simulator is NOT fabricated
    assert val.static_passed is True, f"{lab_key} validation failed: {[f.message_en for f in val.findings if f.severity.value == 'error']}"
    assert val.simulator_available is False
    assert val.simulator_passed is None

    # Expected Cisco IOS keywords present
    for host, keywords in expected_keywords.items():
        cfg = "\n".join(proj.device_configs[host])
        for kw in keywords:
            assert kw in cfg, f"{lab_key}/{host} missing expected IOS line '{kw}'\nCFG:\n{cfg}"

    # Export ALL 7 deliverables
    out_dir = tmp_path / lab_key
    bundle = pipeline.export_project(proj, out_dir)
    assert bundle.pkt_success is True, f"{lab_key} PKT generation failed: {bundle.pkt_error}"
    for key in ("pkt", "png", "xlsx", "txt", "validation_pdf", "guide_pdf", "json"):
        fp = Path(bundle.files[key])
        assert fp.exists() and fp.stat().st_size > 200, f"{lab_key} missing or empty deliverable: {key}"

    # Verify project.json is valid JSON
    parsed_json = json.loads(Path(bundle.files["json"]).read_text(encoding="utf-8"))
    assert parsed_json["name"] == info["title"]

    # Cryptographic EAX round-trip decode & deep XML verification of real .pkt binary!
    container = decode(bundle.files["pkt"])
    assert container.format_name == "pkt"
    assert container.root_tag == "PACKETTRACER5"
    root = ET.fromstring(container.xml)

    # Version must be <= detected installed PT version (supports PT 8.2.x, 9.0.0, 9.0.1+)
    ver_parts = [int(x) for x in (root.findtext("VERSION") or "0.0.0.0").split(".")[:3]]
    installed_parts = [
        int(x) for x in (pipeline.pt_manager.pt_info.pkt_xml_version or "9.0.0.0").split(".")[:3]
    ]
    assert tuple(ver_parts) <= tuple(installed_parts)

    xml_devs = root.findall(".//NETWORK/DEVICES/DEVICE")
    xml_links = root.findall(".//NETWORK/LINKS/LINK")
    assert len(xml_devs) == len(proj.devices)
    assert len(xml_links) == len(proj.links)

    # Every device must have <ENGINE><POWER>true</POWER>
    for xd in xml_devs:
        assert (xd.findtext("ENGINE/POWER") or "").lower() == "true"

    # Specific XML checks per technology
    if lab_key == "dhcp_service":
        pc1 = next(d for d in xml_devs if d.findtext("ENGINE/NAME") == "PC1")
        assert pc1.findtext(".//PORT/PORT_DHCP_ENABLE") == "true"
        srv = next(d for d in xml_devs if d.findtext("ENGINE/NAME") == "Server1")
        assert srv.findtext("ENGINE/DNS_SERVER/ENABLED") == "1"
        assert srv.findtext("ENGINE/HTTP_SERVER/ENABLED") == "1"

    if lab_key == "inter_vlan":
        s1 = next(d for d in xml_devs if d.findtext("ENGINE/NAME") == "S1")
        vlan_nums = {v.get("number") for v in s1.findall("ENGINE/VLANS/VLAN")}
        assert {"10", "20", "30"}.issubset(vlan_nums)

    if lab_key in ("static_routing", "ospf_routing"):
        r1 = next(d for d in xml_devs if d.findtext("ENGINE/NAME") == "R1")
        mod_models = [m.text for m in r1.findall(".//SLOT/MODULE/MODEL")]
        assert "HWIC-2T" in mod_models


def test_three_generation_modes_and_khmer_learning(tmp_path: Path) -> None:
    pipeline = PacketLabPipeline(db_path=tmp_path / "modes.sqlite")
    text = SAMPLE_EXERCISES["inter_vlan"]["text"]

    # Practice Mode: topology built, student IOS configs left unsolved
    p_prac = pipeline.analyze_exercise(prompt_text=text, mode=GenerationMode.PRACTICE)
    pipeline.build_topology(p_prac)
    pipeline.generate_configurations(p_prac)
    r1_prac = "\n".join(p_prac.device_configs["R1"])
    assert "hostname R1" in r1_prac
    assert "encapsulation dot1Q" not in r1_prac
    prac_res = pipeline.pt_manager.generate_pkt(p_prac, tmp_path / "practice.pkt")
    assert prac_res.success

    # Step-by-Step Learning Mode: full solution + EN & KM explanations
    p_step = pipeline.analyze_exercise(prompt_text=text, mode=GenerationMode.STEP_BY_STEP, language="km")
    pipeline.build_topology(p_step)
    pipeline.generate_configurations(p_step)
    assert len(p_step.learning_steps) >= 15
    assert all(st.explanation_en and st.explanation_km for st in p_step.learning_steps)


def test_validation_catches_conflicts_and_unsupported_commands(tmp_path: Path) -> None:
    pipeline = PacketLabPipeline(db_path=tmp_path / "neg.sqlite")

    # Model-specific unsupported command check
    ok_2960, _ = is_command_supported("switchport trunk encapsulation dot1q", "2960-24TT", "l2_switch")
    assert ok_2960 is False
    ok_3560, _ = is_command_supported("switchport trunk encapsulation dot1q", "3560-24PS", "l3_switch")
    assert ok_3560 is True
    ok_l2_route, _ = is_command_supported("ip routing", "2960-24TT", "l2_switch")
    assert ok_l2_route is False

    # Duplicate IP conflict MUST be detected (and NOT silently changed!)
    proj = ExerciseProject(
        name="Conflict Test",
        devices=[
            DeviceSpec(
                hostname="PC1",
                device_type=DeviceType.PC,
                model="PC-PT",
                interfaces=[InterfaceConfig(name="FastEthernet0", ip_address="192.168.1.10", subnet_mask="255.255.255.0")],
            ),
            DeviceSpec(
                hostname="PC2",
                device_type=DeviceType.PC,
                model="PC-PT",
                interfaces=[InterfaceConfig(name="FastEthernet0", ip_address="192.168.1.10", subnet_mask="255.255.255.0")],
            ),
        ],
    )
    rep = pipeline.validate_network(proj, auto_fix=True, try_live_ipc=False)
    assert rep.static_passed is False
    assert any(f.category == "ip_conflict" and f.severity.value == "error" for f in rep.findings)
    # Original IPs preserved (never silently mutated)
    assert proj.get_device("PC1").interfaces[0].ip_address == "192.168.1.10"
    assert proj.get_device("PC2").interfaces[0].ip_address == "192.168.1.10"
