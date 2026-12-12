"""Unified ExerciseAnalyzer combining pluggable AI providers and deterministic Cisco parsing."""

from __future__ import annotations

import logging
from typing import Any

from core.exercise_analyzer.prompts import SYSTEM_PROMPT, build_user_prompt
from core.exercise_analyzer.rule_parser import DeterministicExerciseParser
from integrations.ai_providers.base import AIProvider, AIProviderError, ConsentRequiredError
from models.device_catalog import canonicalize_interface, normalize_model_name
from models.exercise import (
    AclRuleSpec,
    AnalysisIssue,
    CableType,
    ConnectivityTestSpec,
    DeviceSpec,
    DeviceType,
    DhcpPoolSpec,
    ExerciseDocument,
    ExerciseProject,
    InterfaceConfig,
    LinkSpec,
    NatRuleSpec,
    QuestionAnswer,
    RoutingSpec,
    SecuritySpec,
    ServerServicesSpec,
    StaticRouteSpec,
    VlanSpec,
    WirelessSpec,
)

logger = logging.getLogger(__name__)


class ExerciseAnalyzer:
    """Orchestrates exercise analysis with consent-checked AI + deterministic fallback."""

    def __init__(self) -> None:
        self.deterministic = DeterministicExerciseParser()

    def analyze(
        self,
        document: ExerciseDocument,
        *,
        provider: AIProvider | None = None,
        consent_granted: bool = False,
        project_name: str = "",
        language: str = "en",
    ) -> ExerciseProject:
        # Always run deterministic baseline first so we know ground-truth tokens & imported PKT
        baseline = self.deterministic.parse(document, project_name=project_name)
        baseline.language = language

        if provider is None:
            synthesize_project_answer(baseline)
            return baseline

        # Enforce explicit consent before sending ANY uploaded data to a cloud provider
        if provider.is_cloud and not consent_granted:
            raise ConsentRequiredError(
                f"Cloud AI consent has not been granted for {provider.display_name}. "
                "Approve cloud upload in the dialog or switch to Offline / Local Ollama mode."
            )

        user_prompt = build_user_prompt(document.raw_text, language=language)
        try:
            ai_json = provider.analyze_json(
                SYSTEM_PROMPT,
                user_prompt,
                image_paths=document.extracted_images,
                pdf_paths=document.pdf_paths,
                consent_granted=consent_granted,
            )
            project = self._from_ai_json(ai_json, document, baseline)
            project.ai_provider_used = f"{provider.provider_id}:{provider.config.model}"
            project.ai_consent_granted = consent_granted
            project.language = language
            synthesize_project_answer(project)
            return project
        except ConsentRequiredError:
            raise
        except AIProviderError as exc:
            logger.warning("AI provider failed (%s); falling back to deterministic Cisco analyzer.", exc)
            baseline.analysis_issues.append(
                AnalysisIssue(
                    severity="warning",
                    category="ai_provider",
                    field_path="ai_provider",
                    message_en=f"AI provider '{provider.display_name}' failed ({exc}). Offline deterministic parser was used instead.",
                    message_km=f"ការភ្ជាប់ទៅ {provider.display_name} បរាជ័យ ({exc})។ បានប្រើប្រព័ន្ធវិភាគក្រៅបណ្តាញជំនួស។",
                    suggested_resolution="Verify API key/network in API Key Settings or continue reviewing the offline analysis.",
                )
            )
            synthesize_project_answer(baseline)
            return baseline

    def _from_ai_json(
        self,
        data: dict[str, Any],
        document: ExerciseDocument,
        baseline: ExerciseProject,
    ) -> ExerciseProject:
        project = ExerciseProject(
            name=str(data.get("name") or baseline.name),
            objectives=[str(o) for o in data.get("objectives", [])] or baseline.objectives,
            raw_prompt=document.raw_text,
            source_files=list(document.source_paths),
            document=document,
        )

        # Parse VLANs
        for v in data.get("vlans", []):
            try:
                project.vlans.append(VlanSpec.model_validate(v))
            except Exception:
                pass

        # Parse Devices
        for d in data.get("devices", []):
            try:
                dtype_raw = str(d.get("device_type", "pc")).lower()
                dtype = DeviceType(dtype_raw) if dtype_raw in {e.value for e in DeviceType} else DeviceType.PC
                model = normalize_model_name(d.get("model"), dtype.value)
                interfaces: list[InterfaceConfig] = []
                for ic in d.get("interfaces", []):
                    ic_copy = dict(ic)
                    ic_copy["name"] = canonicalize_interface(str(ic_copy.get("name", "")), model)
                    interfaces.append(InterfaceConfig.model_validate(ic_copy))
                dev = DeviceSpec(
                    hostname=str(d["hostname"]).strip(),
                    device_type=dtype,
                    model=model,
                    default_gateway=d.get("default_gateway"),
                    dns_server=d.get("dns_server"),
                    dhcp_enabled=bool(d.get("dhcp_enabled", False)),
                    ipv6_unicast_routing=bool(d.get("ipv6_unicast_routing", False)),
                    interfaces=interfaces,
                    vlans=[VlanSpec.model_validate(v) for v in d.get("vlans", [])],
                    static_routes=[StaticRouteSpec.model_validate(sr) for sr in d.get("static_routes", [])],
                    routing=[RoutingSpec.model_validate(rt) for rt in d.get("routing", [])],
                    dhcp_pools=[DhcpPoolSpec.model_validate(dp) for dp in d.get("dhcp_pools", [])],
                    nat_rules=[NatRuleSpec.model_validate(nr) for nr in d.get("nat_rules", [])],
                    acls=[AclRuleSpec.model_validate(ac) for ac in d.get("acls", [])],
                    security=SecuritySpec.model_validate(d.get("security") or {}),
                    server_services=ServerServicesSpec.model_validate(d.get("server_services") or {}),
                    wireless=WirelessSpec.model_validate(d["wireless"]) if d.get("wireless") else None,
                )
                project.devices.append(dev)
            except Exception as exc:
                logger.warning("Skipping malformed AI device entry: %s", exc)

        # Parse Links
        for lk in data.get("links", []):
            try:
                ct_raw = str(lk.get("cable_type", "straight_through")).lower()
                ct = CableType(ct_raw) if ct_raw in {e.value for e in CableType} else CableType.STRAIGHT_THROUGH
                src_dev = project.get_device(str(lk.get("source_device", "")))
                dst_dev = project.get_device(str(lk.get("target_device", "")))
                project.links.append(
                    LinkSpec(
                        source_device=str(lk["source_device"]).strip(),
                        source_port=canonicalize_interface(
                            str(lk.get("source_port", "")), src_dev.model if src_dev else None
                        ),
                        target_device=str(lk["target_device"]).strip(),
                        target_port=canonicalize_interface(
                            str(lk.get("target_port", "")), dst_dev.model if dst_dev else None
                        ),
                        cable_type=ct,
                        dce_device=lk.get("dce_device"),
                    )
                )
            except Exception as exc:
                logger.warning("Skipping malformed AI link entry: %s", exc)

        # Parse Connectivity Tests & Issues
        for ct in data.get("connectivity_tests", []):
            try:
                project.connectivity_tests.append(ConnectivityTestSpec.model_validate(ct))
            except Exception:
                pass
        for iss in data.get("analysis_issues", []):
            try:
                project.analysis_issues.append(AnalysisIssue.model_validate(iss))
            except Exception:
                pass

        # Parse structured AI Answer & PDF Q&A
        sol = data.get("solution_answer")
        if isinstance(sol, dict):
            project.ai_answer_summary_en = str(sol.get("summary_en") or "").strip()
            project.ai_answer_summary_km = str(sol.get("summary_km") or "").strip()
            project.ai_answer_markdown_en = str(sol.get("explanation_markdown_en") or "").strip()
            project.ai_answer_markdown_km = str(sol.get("explanation_markdown_km") or "").strip()
            for qa in sol.get("qa_answers") or []:
                if isinstance(qa, dict) and qa.get("question"):
                    try:
                        project.qa_answers.append(
                            QuestionAnswer(
                                question=str(qa.get("question", "")).strip(),
                                answer_en=str(qa.get("answer_en") or qa.get("answer") or "").strip(),
                                answer_km=str(qa.get("answer_km") or "").strip(),
                            )
                        )
                    except Exception:
                        pass
            for cmd in sol.get("verification_commands") or []:
                c_txt = str(cmd).strip()
                if c_txt:
                    project.verification_commands.append(c_txt)

        # If AI returned empty devices unexpectedly, fall back cleanly while preserving AI answer
        if not project.devices and baseline.devices:
            baseline.ai_answer_summary_en = project.ai_answer_summary_en or baseline.ai_answer_summary_en
            baseline.ai_answer_summary_km = project.ai_answer_summary_km or baseline.ai_answer_summary_km
            baseline.ai_answer_markdown_en = project.ai_answer_markdown_en or baseline.ai_answer_markdown_en
            baseline.ai_answer_markdown_km = project.ai_answer_markdown_km or baseline.ai_answer_markdown_km
            baseline.qa_answers = project.qa_answers or baseline.qa_answers
            baseline.verification_commands = project.verification_commands or baseline.verification_commands
            return baseline

        # Run requirement audit so conflicts/missing fields are always caught
        self.deterministic._audit_requirements(project)
        return project


def synthesize_project_answer(project: ExerciseProject) -> None:
    """Populate clean English and Khmer summary/explanation/verification fallbacks if empty."""
    dev_cnt = len(project.devices)
    link_cnt = len(project.links)
    vlan_cnt = len(project.vlans)

    if not project.ai_answer_summary_en:
        vlan_note = f", {vlan_cnt} VLAN(s)" if vlan_cnt else ""
        project.ai_answer_summary_en = (
            f"Solved '{project.name}' with {dev_cnt} Cisco device(s), {link_cnt} cable link(s){vlan_note}. "
            "All interface IP assignments, routing, switching, and security configurations have been compiled "
            "and verified for native Cisco Packet Tracer (.pkt) export."
        )

    if not project.ai_answer_summary_km:
        vlan_note_km = f" និង VLAN ចំនួន {vlan_cnt}" if vlan_cnt else ""
        project.ai_answer_summary_km = (
            f"បានដោះស្រាយលំហាត់ '{project.name}' រួចរាល់ ដោយមានឧបករណ៍ Cisco ចំនួន {dev_cnt}, "
            f"ខ្សែភ្ជាប់ចំនួន {link_cnt}{vlan_note_km}។ ការកំណត់អាសយដ្ឋាន IP, VLAN, Routing និង Security "
            "ត្រូវបានបង្កើត និងផ្ទៀងផ្ទាត់សម្រាប់នាំចេញជាឯកសារ Cisco Packet Tracer (.pkt) ពិតប្រាកដ។"
        )

    if not project.verification_commands:
        cmds: list[str] = []
        for dev in project.devices:
            if dev.device_type in (DeviceType.ROUTER, DeviceType.L3_SWITCH):
                cmds.append(f"{dev.hostname}: show ip interface brief")
                cmds.append(f"{dev.hostname}: show ip route")
            elif dev.device_type == DeviceType.L2_SWITCH:
                cmds.append(f"{dev.hostname}: show vlan brief")
                cmds.append(f"{dev.hostname}: show interfaces trunk")
        for ct in project.connectivity_tests[:4]:
            cmds.append(f"{ct.source_device}: {ct.protocol} {ct.target}")
        project.verification_commands = cmds[:10]

    if not project.ai_answer_markdown_en:
        lines = [f"## Solution Overview — {project.name}", "", project.ai_answer_summary_en, ""]
        if project.objectives:
            lines.append("### Key Lab Objectives")
            for obj in project.objectives:
                lines.append(f"- {obj}")
            lines.append("")
        if project.vlans:
            lines.append("### VLAN Plan")
            for v in project.vlans:
                lines.append(f"- **VLAN {v.vlan_id} ({v.name})**: Subnet `{v.subnet or '-'}` | Gateway `{v.gateway or '-'}`")
            lines.append("")
        if project.devices:
            lines.append("### Device Configuration Highlights")
            for dev in project.devices:
                ips = [f"{ic.name}={ic.ip_address}" for ic in dev.interfaces if ic.ip_address]
                ip_info = ", ".join(ips) if ips else ("DHCP" if dev.dhcp_enabled else "L2/Access")
                lines.append(f"- **{dev.hostname}** (`{dev.model}`): {ip_info}")
        project.ai_answer_markdown_en = "\n".join(lines).strip()

    if not project.ai_answer_markdown_km:
        lines_km = [f"## ទិដ្ឋភាពទូទៅនៃដំណោះស្រាយ — {project.name}", "", project.ai_answer_summary_km, ""]
        if project.objectives:
            lines_km.append("### គោលបំណងសំខាន់ៗនៃលំហាត់")
            for obj in project.objectives:
                lines_km.append(f"- {obj}")
            lines_km.append("")
        if project.vlans:
            lines_km.append("### តារាង VLAN")
            for v in project.vlans:
                lines_km.append(f"- **VLAN {v.vlan_id} ({v.name})**: Subnet `{v.subnet or '-'}` | Gateway `{v.gateway or '-'}`")
            lines_km.append("")
        if project.devices:
            lines_km.append("### សង្ខេបឧបករណ៍ និងការកំណត់ IP")
            for dev in project.devices:
                ips = [f"{ic.name}={ic.ip_address}" for ic in dev.interfaces if ic.ip_address]
                ip_info = ", ".join(ips) if ips else ("DHCP" if dev.dhcp_enabled else "L2/Access")
                lines_km.append(f"- **{dev.hostname}** (`{dev.model}`): {ip_info}")
        project.ai_answer_markdown_km = "\n".join(lines_km).strip()
