# Tool-Cisco — PacketLab AI

**PacketLab AI** is a Windows desktop network engineering workstation (Python + PySide6) that converts Cisco Packet Tracer exercises (PDF, DOCX, PNG/JPG screenshots with OCR, TXT, prompts, or `.pkt` files) into genuine, verified Cisco Packet Tracer (`.pkt`) files with topology diagrams, Cisco IOS/ASA configurations, validation reports, Excel IP addressing tables, and English/Khmer study guides.

## Project Location

The application source lives in [`Tool Cisoc/PacketLab-AI/`](./Tool%20Cisoc/PacketLab-AI/).

## Quick Start (Windows, Python 3.10+)

```bat
cd "Tool Cisoc\PacketLab-AI"
setup.bat
run.bat
```

To create Desktop and Start Menu shortcuts:

```bat
create_desktop_shortcut.bat
```

To run the automated test suite:

```bat
.venv\Scripts\python.exe -m pytest tests -v
```
