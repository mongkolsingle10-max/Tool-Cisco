# PacketLab AI — Cisco Packet Tracer Exercise to PKT Converter

**PacketLab AI** is a Windows desktop network engineering workstation (Python + PySide6) that automatically converts Cisco Packet Tracer exercises (PDF, DOCX, PNG/JPG screenshots with OCR, TXT, natural-language prompts, or existing `.pkt` files) into **genuine, verified, editable Cisco Packet Tracer (`.pkt`) files**, complete with topology layout, device-specific Cisco IOS/ASA configurations, validation reports, Excel addressing tables, and bilingual English/Khmer solution guides.

---

## Verified Native `.pkt` Architecture & Technical Research

PacketLab AI **never** generates fake renamed JSON/XML/text files and **never** fabricates Packet Tracer simulator outputs. Its adapter-based PKT engine integrates three verified components:

1. **Primary Native PKT Engine (`adapters/native_pkt_adapter.py`)**
   - Built on [`packet-tracer-pkt-format`](https://pypi.org/project/packet-tracer-pkt-format/) (`pkt_core` v0.4.1, License: **GPL-3.0-or-later**, source: [aacanadaa/packet-tracer-pkt-format](https://github.com/aacanadaa/packet-tracer-pkt-format)).
   - Verified compatibility with Cisco Packet Tracer 4.1 through **9.0.x** (dynamically stamps `<VERSION>` to match the installed Packet Tracer build such as `9.0.0.0810` or `8.2.2.0400`).
   - Compiles byte-exact EAX-authenticated, `qCompress`-compressed native `.pkt` containers with 137 verified Packet Tracer device templates and 78 interface/WAN modules (`HWIC-2T`, `NIM-2T`, `WIC-2T`, etc.).
   - Writes `<RUNNINGCONFIG>`, `<STARTUPCONFIG>`, switch `<VLANS>` (`vlan.dat`), PC/Server NIC IPv4/IPv6/DHCP/DNS settings, `Server-PT` services (HTTP, HTTPS, DNS records, DHCP pools, FTP accounts, NTP), wireless SSID/security, cable types (`eStraightThrough`, `eCrossOver`, `eSerial` with DCE clock rate, `eFiber`, `eConsole`), and logical workspace `<NOTES>`.
   - Runs a mandatory cryptographic `pkt_core.decode()` round-trip verification after every save. If generation fails, no invalid `.pkt` is produced; fallback `.txt` configurations are exported instead.

2. **Cisco Packet Tracer Extensions IPC Adapter (`adapters/ipc_adapter.py`)**
   - Implements version-aware TCP probing & ExApp IPC dispatch aligned with the official Cisco Packet Tracer Extensions API (`help/default/IpcAPI/index.html` / `pt-cep-java-framework`).
   - Strictly distinguishes **Static Validation** and **PKT Container Audit** from **Live Simulator Verification**. When Packet Tracer IPC is not active, PacketLab AI explicitly reports `Simulator: Not Connected (Static Only)` instead of fabricating command output.

3. **Windows Desktop UI Automation Adapter (`adapters/desktop_adapter.py`)**
   - Automatically detects installed Cisco Packet Tracer directories and versions from Windows Registry and `Program Files`.
   - Launches generated `.pkt` files directly in Cisco Packet Tracer and inspects top-level windows via Windows UI Automation (`pywinauto` UIA backend) to detect login gates or error dialogs.

---

## Features

- **Multi-Format Input**: PDF (text + embedded images + scanned-page OCR via PyMuPDF), Microsoft Word `.docx` (paragraphs + addressing tables + embedded images), PNG/JPG screenshots (Tesseract OCR + zero-dependency Windows native WinRT OCR + multimodal Vision AI), TXT/Markdown, natural-language prompts, existing `.pkt` topologies, and multi-file uploads.
- **Pluggable AI Providers & Strict Privacy**:
  - Built-in **Offline Deterministic CCNP Analyzer** (works 100% offline with zero API key).
  - Optional **OpenAI API**, **Anthropic Claude API**, **Google Gemini API**, and **Local Ollama**.
  - API keys are stored exclusively in the **Windows Credential Manager** (`keyring`) — never in plain-text config files.
  - Cloud AI providers require **explicit user consent** before transmitting any uploaded exercise data.
- **3 Generation Modes**:
  1. **Auto Solve**: Full working topology, IP addressing, VLANs, routing, services, security, and saved configs.
  2. **Practice Mode**: Topology and exercise notes without completing student configurations.
  3. **Step-by-Step Learning**: Full configuration accompanied by bilingual **English and Khmer (ភាសាខ្មែរ)** explanations for every Cisco IOS command.
- **Supported Cisco Technologies**:
  - **Devices**: Routers (`2911`, `1941`, `2901`, `ISR4321`, `ISR4331`, `2811`, `1841`, `Router-PT`), L2 Switches (`2960-24TT`, `2950-24`, `Switch-PT`), L3 Switches (`3560-24PS`, `3650-24PS`), PCs, Laptops, Servers, Access Points, Wireless Routers (`Linksys-WRT300N`, `HomeRouter-PT-AC`), ASA `5505` Firewall, IP Phone `7960`, `Cloud-PT`, `DSL-Modem-PT`.
  - **Technologies**: IPv4/IPv6 addressing, SSHv2, Console/VTY/Enable passwords, VLANs, Access & 802.1Q Trunk ports, Router-on-a-Stick, L3 Switch SVIs, STP/RSTP (`rapid-pvst`), EtherChannel (LACP/PAgP), Port Security, Static & Default Routing, RIPv2, OSPF, EIGRP, Router & Server DHCP, DNS, Static/Dynamic NAT & PAT Overload, HTTP/HTTPS/FTP/NTP, Standard & Extended ACLs.
  - **Model-Specific Command Guard**: Prevents unsupported commands per model (e.g., blocks `switchport trunk encapsulation dot1q` and `ip routing` on Catalyst `2960-24TT`).
- **Professional Workstation UI (PySide6)**:
  - 8 navigation views: Dashboard, New Exercise, Network Topology (zoom/pan/drag-and-drop), Device Configuration (syntax-highlighted Cisco IOS editor), IP Address Table (editable live tables), Network Validation, Project History (SQLite), and Settings.
  - Light & Dark themes using the Navy (`#14263D`), Slate (`#34465C`), Blue (`#2878D0`), Light Gray (`#E9EEF4`), White (`#FFFFFF`), and Amber (`#E9A23B`) engineering palette.
  - Full **English** and **Khmer (ភាសាខ្មែរ)** UI support.
- **7 Export Deliverables**:
  - `network_solution.pkt`
  - `network_topology.png`
  - `ip_address_table.xlsx`
  - `device_configurations.txt`
  - `validation_report.pdf`
  - `solution_guide.pdf`
  - `project.json`

---

## Installation & Usage

### Option A: Windows Installer (Recommended for End Users)
Run `dist\PacketLab-AI-Setup.exe` to install PacketLab AI with Desktop and Start Menu shortcuts plus Windows Add/Remove Programs support.

### Option B: Portable Windows Application
Extract or open `dist\PacketLab-AI-Portable\` and run `PacketLab-AI.exe` directly — no installation required.

### Option C: Run from Python Source
Requirements: Windows 10/11 (64-bit), Python 3.10+ (tested on Python 3.14.6).

```bat
setup.bat
run.bat
```

### Build Portable App & Windows Installer from Source
```bat
build.bat
```
Outputs:
- `dist\PacketLab-AI-Portable\PacketLab-AI.exe` (Portable Windows application)
- `dist\PacketLab-AI-Portable.zip` (Portable archive)
- `dist\PacketLab-AI-Setup.exe` (Windows installer executable)

---

## Automated & Live Acceptance Testing

Run the full automated `pytest` acceptance suite (covering all 7 Cisco labs, document parsers, OCR, cloud consent enforcement, modes, negative error tests, and PySide6 UI):
```bat
.venv\Scripts\python.exe -m pytest tests -v
```

Run live Cisco Packet Tracer GUI launch & error-dialog verification (requires Cisco Packet Tracer installed):
```powershell
$env:PACKETLAB_LIVE_PT_TEST = "1"
.\.venv\Scripts\python.exe -m pytest tests\test_packet_tracer_integration.py -v
```

---

## Known Limitations & Documented Notes

1. **Cisco Networking Academy Login Gate**: Cisco Packet Tracer 8.2+/9.0 requires an active NetAcad/Skills for All user sign-in on first launch before interactive CLI/simulation panes unlock. PacketLab AI never attempts to bypass Cisco login screens.
2. **Live IPC CLI Execution**: Executing `show`/`ping` commands inside a running Packet Tracer instance via IPC requires an active signed Packet Tracer ExApp (`.pta`) listener on TCP port `39000`. When unavailable, PacketLab AI runs full Static Validation + cryptographic PKT Container Audit and transparently labels simulator verification as not connected.
3. **Khmer Offline OCR**: Windows built-in WinRT OCR (`en-US`) handles English text offline out of the box. For scanned Khmer-script images, install Tesseract OCR with the `khm` traineddata pack or enable a multimodal Vision AI provider (Gemini/OpenAI/Claude/Ollama Vision) in Settings.
4. **License Notice**: Native `.pkt` encoding/decoding uses `packet-tracer-pkt-format` (`pkt_core`), licensed under **GPL-3.0-or-later**.
