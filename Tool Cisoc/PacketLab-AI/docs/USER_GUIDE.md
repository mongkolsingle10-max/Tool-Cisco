# PacketLab AI — User Documentation

## Workflow Overview

```
Upload Exercise  →  Analyze  →  Build Network  →  Configure  →  Validate  →  Export Real .pkt
```

### 1. Upload or Enter an Exercise (`New Exercise`)
- Drag and drop files directly anywhere onto the PacketLab AI window, or click **Add Exercise Files...**.
- Supported formats: `.pdf` (text + scanned pages via OCR + embedded diagrams), `.docx` (paragraphs + addressing tables), `.png`/`.jpg` screenshots, `.txt`/`.md`, and existing `.pkt` starter topologies.
- You can also paste natural-language instructions or select one of the **7 built-in CCNA/CCNP sample labs** from the Dashboard or dropdown.
- Choose a **Generation Mode** from the top toolbar:
  - **Auto Solve**: Produces a fully configured, ready-to-run Cisco Packet Tracer lab.
  - **Practice Mode**: Creates the topology, cables, and canvas notes without solving the device configurations so students can practice manually.
  - **Step-by-Step Learning**: Builds the full solution and explains every Cisco IOS command in **English** and **Khmer (ភាសាខ្មែរ)**.

### 2. Review AI Analysis & Issues (Right Sidebar)
- Click **Analyze** (or **Run Full Pipeline**).
- PacketLab AI preserves every IP address, subnet mask, VLAN ID, and hostname from the exercise without silently changing them.
- Any missing information (e.g., missing default gateway or subnet mask) or conflict (e.g., duplicate IP address) is surfaced in the **AI Analysis & Issues** tab for your review.

### 3. Inspect & Edit Network Topology (`Network Topology`)
- **Zoom**: Scroll mouse wheel or click **Zoom + / Zoom - / Fit Canvas**.
- **Pan**: Click and drag empty canvas area.
- **Move Devices**: Drag any router, switch, firewall, server, or PC node; coordinates persist into the exported `.pkt` file.
- **Add Devices / Cables**: Use **+ Add Device** and **+ Add Link** to extend topologies manually.
- Click any device to edit its hostname, verified Packet Tracer model, default gateway, DNS server, or DHCP mode in the **Device Properties** sidebar.

### 4. Inspect & Customize Cisco CLI (`Device Configuration`)
- View syntax-highlighted Cisco IOS/ASA running configurations per device.
- Edit commands manually and click **Save Manual Edits**, or click **Copy Copy-Paste CLI** to copy an executable `enable / configure terminal / copy running-config startup-config` script.
- In **Step-by-Step Learning** mode, review the bilingual English/Khmer command table beside the editor or in the bottom dock.

### 5. Edit Addressing, VLANs & Cables (`IP Address Table`)
- Double-click IPv4, Subnet Mask, Default Gateway, or IPv6 cells to update addressing directly.
- Export the multi-sheet workbook (`Addressing Table`, `VLANs`, `Links & Cabling`) via **Export Excel (.xlsx)**.

### 6. Network Validation (`Network Validation`)
Validation results are strictly separated into three transparent layers:
1. **Static Configuration Validation**: Checks IP conflicts, subnet masks, model-specific port validity, cable compatibility, default gateways, VLAN/trunk symmetry, routing coverage, unsupported IOS commands, and physical graph reachability. Safe mechanical fixes (such as missing VLAN definitions, missing parent `no shutdown`, or missing Serial `HWIC-2T` modules / DCE clock rates) are applied automatically without changing original exercise IPs, VLAN IDs, or hostnames.
2. **Native PKT Container Audit**: Cryptographically decodes the generated `.pkt` binary (`EAX` + `qCompress` + XML) to verify every device is powered on and all links serialized accurately.
3. **Live Packet Tracer Simulator**: Connects to Cisco Packet Tracer IPC when an ExApp listener is running; otherwise clearly reports `Not Connected (Static Only)` so static checks are never confused with live simulator runs.

### 7. Export Deliverables (`Export PKT`)
Click **Export PKT** to choose an output directory and generate any or all of the 7 deliverables:
- `network_solution.pkt` — Real, editable Cisco Packet Tracer binary file
- `network_topology.png` — High-resolution color-coded topology diagram
- `ip_address_table.xlsx` — Formatted Excel workbook
- `device_configurations.txt` — Copy-pasteable Cisco CLI scripts
- `validation_report.pdf` — Detailed validation & audit report
- `solution_guide.pdf` — Complete solution guide with embedded topology image & Step-by-Step explanations
- `project.json` — Full structured project backup

Click **Open in PT** to launch the generated `.pkt` directly in your installed Cisco Packet Tracer application.
