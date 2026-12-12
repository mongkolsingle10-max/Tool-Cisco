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
                consent_granted=consent_granted,
            )
            project = self._from_ai_json(ai_json, document, baseline)
            project.ai_provider_used = f"{provider.provider_id}:{provider.config.model}"
            project.ai_consent_granted = consent_granted
            project.language = language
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
                    suggested_resolution="Verify API key/network in Settings or continue reviewing the offline analysis.",
                )
            )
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

        # If AI returned empty devices unexpectedly, fall back cleanly
        if not project.devices and baseline.devices:
            return baseline

        # Run requirement audit so conflicts/missing fields are always caught
        self.deterministic._audit_requirements(project)
        return project
