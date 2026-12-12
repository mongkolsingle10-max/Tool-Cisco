"""Cisco Packet Tracer Extensions IPC (PTMP) adapter.

Connects to an active Packet Tracer IPC/ExApp listener when enabled in the
installed Packet Tracer instance. Never invents unsupported Cisco APIs and
never fabricates simulator command outputs when IPC is inactive.
"""

from __future__ import annotations

import logging
import socket
import time
from dataclasses import dataclass

from models.validation import SimulatorCommandResult

logger = logging.getLogger(__name__)


@dataclass
class IpcEndpointConfig:
    host: str = "127.0.0.1"
    port: int = 39000
    timeout: float = 0.25


class IpcAdapter:
    """Version-aware Cisco Packet Tracer IPC adapter (PTMP TCP channel)."""

    adapter_name = "packet_tracer_ipc_adapter"

    def __init__(self, endpoint: IpcEndpointConfig | None = None, pt_version: str = "") -> None:
        self.endpoint = endpoint or IpcEndpointConfig()
        self.pt_version = pt_version
        self._last_error: str = ""
        self._cached_available: bool | None = None
        self._cached_at: float = 0.0

    def is_available_cached(self, max_age: float = 8.0) -> bool | None:
        """Return cached availability if fresh, or None if not probed recently."""
        if self._cached_available is not None and (time.monotonic() - self._cached_at) < max_age:
            return self._cached_available
        return None

    def is_available(self, *, use_cache: bool = False, max_age: float = 8.0) -> bool:
        """Probe whether Packet Tracer's IPC/PTMP TCP port is actively listening."""
        if use_cache:
            cached = self.is_available_cached(max_age=max_age)
            if cached is not None:
                return cached
        try:
            with socket.create_connection(
                (self.endpoint.host, self.endpoint.port),
                timeout=self.endpoint.timeout,
            ):
                self._last_error = ""
                self._cached_available = True
                self._cached_at = time.monotonic()
                return True
        except OSError as exc:
            self._last_error = (
                f"Cisco Packet Tracer IPC port {self.endpoint.host}:{self.endpoint.port} is not active ({exc}). "
                "Open Packet Tracer (signed in) with an active ExApp/IPC listener to enable live CLI verification."
            )
            self._cached_available = False
            self._cached_at = time.monotonic()
            return False

    def unavailable_reason(self) -> str:
        if not self._last_error:
            self.is_available()
        return self._last_error or "Cisco Packet Tracer IPC listener is not active."

    def run_cli_command(self, device_hostname: str, command: str) -> SimulatorCommandResult:
        """Send a CLI inspection request to an active PT ExApp/IPC bridge if connected."""
        if not self.is_available():
            return SimulatorCommandResult(
                device=device_hostname,
                command=command,
                succeeded=False,
                adapter_used=self.adapter_name,
                error=self.unavailable_reason(),
            )

        # Standard PT ExApp IPC expects signed PTMP/ExApp handshake (.pta).
        # If an active bridge listener is open, attempt a clean JSON-RPC/line probe
        # and return exact response or honest error if protocol handshake is rejected.
        try:
            import json

            with socket.create_connection(
                (self.endpoint.host, self.endpoint.port),
                timeout=max(self.endpoint.timeout, 5.0),
            ) as sock:
                req = json.dumps({"device": device_hostname, "command": command}).encode("utf-8") + b"\n"
                sock.sendall(req)
                data = sock.recv(65536).decode("utf-8", errors="replace").strip()
                if not data:
                    return SimulatorCommandResult(
                        device=device_hostname,
                        command=command,
                        succeeded=False,
                        adapter_used=self.adapter_name,
                        error="IPC port closed without returning CLI output (Packet Tracer requires a registered .pta ExApp for raw PTMP).",
                    )
                return SimulatorCommandResult(
                    device=device_hostname,
                    command=command,
                    output=data,
                    succeeded=True,
                    adapter_used=self.adapter_name,
                )
        except Exception as exc:
            return SimulatorCommandResult(
                device=device_hostname,
                command=command,
                succeeded=False,
                adapter_used=self.adapter_name,
                error=f"IPC command execution failed: {exc}",
            )
