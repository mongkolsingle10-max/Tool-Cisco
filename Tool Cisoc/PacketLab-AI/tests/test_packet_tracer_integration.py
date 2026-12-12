"""Live Cisco Packet Tracer integration test (runs when Packet Tracer is installed)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from integrations.packet_tracer import PacketTracerManager

ROOT = Path(__file__).resolve().parents[1]
SAMPLES_PKT = ROOT / "exports" / "samples" / "03_inter_vlan" / "network_solution.pkt"


@pytest.mark.skipif(
    os.environ.get("PACKETLAB_LIVE_PT_TEST") != "1",
    reason="Set PACKETLAB_LIVE_PT_TEST=1 to launch live Cisco Packet Tracer GUI verification.",
)
def test_live_packet_tracer_opens_generated_pkt() -> None:
    mgr = PacketTracerManager()
    assert mgr.pt_info.installed, "Cisco Packet Tracer is not installed."
    assert SAMPLES_PKT.exists(), "Run templates/generate_samples.py first."

    res = mgr.open_in_packet_tracer(SAMPLES_PKT, wait_seconds=7.0, close_after_check=True)
    assert res.launched is True, res.message
    assert res.error_dialogs == [], f"Packet Tracer displayed error dialog(s): {res.error_dialogs}"
    assert res.opened_without_error is True, res.message
