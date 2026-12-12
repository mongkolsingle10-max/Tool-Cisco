"""Generates sample exercise files (TXT, DOCX, PDF, PNG) and verified sample .pkt outputs."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as pdf_canvas

from core.pipeline import PacketLabPipeline
from models.exercise import GenerationMode
from templates.sample_exercises import SAMPLE_EXERCISES


def generate_samples() -> None:
    samples_dir = ROOT / "templates" / "samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    exports_dir = ROOT / "exports" / "samples"
    exports_dir.mkdir(parents=True, exist_ok=True)

    # 1. Write all 7 sample exercises as .txt files
    for idx, (key, info) in enumerate(SAMPLE_EXERCISES.items(), start=1):
        txt_file = samples_dir / f"{idx:02d}_{key}.txt"
        txt_file.write_text(info["text"].strip() + "\n", encoding="utf-8")

    # 2. Write a rich .docx sample with an actual Word Addressing Table (Inter-VLAN Routing)
    docx_path = samples_dir / "sample_inter_vlan.docx"
    doc = Document()
    doc.add_heading("Cisco Packet Tracer Lab: Inter-VLAN Routing (Router-on-a-Stick)", level=1)
    doc.add_paragraph("Devices: R1 (2911), S1 (2960-24TT), PC1, PC2")
    doc.add_paragraph("VLAN 10: Admin (192.168.10.0/24)")
    doc.add_paragraph("VLAN 20: Faculty (192.168.20.0/24)")
    tbl = doc.add_table(rows=5, cols=5)
    headers = ["Device", "Interface", "IP Address", "Subnet Mask", "Default Gateway"]
    rows = [
        ["R1", "G0/0.10", "192.168.10.1", "255.255.255.0", "N/A"],
        ["R1", "G0/0.20", "192.168.20.1", "255.255.255.0", "N/A"],
        ["PC1", "NIC", "192.168.10.10", "255.255.255.0", "192.168.10.1"],
        ["PC2", "NIC", "192.168.20.10", "255.255.255.0", "192.168.20.1"],
    ]
    for c, h in enumerate(headers):
        tbl.cell(0, c).text = h
    for r, row in enumerate(rows, start=1):
        for c, val in enumerate(row):
            tbl.cell(r, c).text = val
    doc.add_paragraph("Connections: R1 G0/0 -- S1 G0/1, PC1 Fa0 -- S1 Fa0/1, PC2 Fa0 -- S1 Fa0/2")
    doc.add_paragraph("S1 Fa0/1 -> VLAN 10")
    doc.add_paragraph("S1 Fa0/2 -> VLAN 20")
    doc.add_paragraph("Configure router-on-a-stick on R1 G0/0 and trunk on S1 G0/1.")
    doc.save(str(docx_path))

    # 3. Write a real .pdf sample (OSPF Lab)
    pdf_path = samples_dir / "sample_ospf_lab.pdf"
    c = pdf_canvas.Canvas(str(pdf_path), pagesize=A4)
    c.setFont("Helvetica", 10)
    y = 800
    for line in SAMPLE_EXERCISES["ospf_routing"]["text"].splitlines():
        c.drawString(40, y, line)
        y -= 15
        if y < 60:
            c.showPage()
            c.setFont("Helvetica", 10)
            y = 800
    c.save()

    # 4. Write a clean PNG exercise screenshot for OCR testing
    png_path = samples_dir / "sample_basic_lan_ocr.png"
    img = Image.new("RGB", (980, 440), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    ocr_lines = [
        "Title: OCR Basic LAN Lab",
        "Devices: R1 (2911), S1 (2960-24TT), PC1",
        "R1 G0/0 192.168.1.1 255.255.255.0",
        "PC1 NIC 192.168.1.10 255.255.255.0 192.168.1.1",
        "Connect R1 G0/0 to S1 G0/1",
        "Connect PC1 Fa0 to S1 Fa0/1",
    ]
    yy = 30
    for ln in ocr_lines:
        draw.text((30, yy), ln, fill="black", font=font)
        yy += 56
    img.save(str(png_path))

    # 5. Generate verified native .pkt files & complete export bundles for all 7 CCNA/CCNP labs
    pipeline = PacketLabPipeline(db_path=ROOT / "database" / "packetlab.db")
    for idx, (key, info) in enumerate(SAMPLE_EXERCISES.items(), start=1):
        mode = GenerationMode.STEP_BY_STEP if key == "inter_vlan" else GenerationMode.AUTO_SOLVE
        proj = pipeline.analyze_exercise(
            file_paths=[samples_dir / f"{idx:02d}_{key}.txt"],
            mode=mode,
            project_name=info["title"],
        )
        pipeline.build_topology(proj)
        pipeline.generate_configurations(proj)
        pipeline.validate_network(proj, auto_fix=True, try_live_ipc=False)
        out_folder = exports_dir / f"{idx:02d}_{key}"
        bundle = pipeline.export_project(proj, out_folder)
        assert bundle.pkt_success, f"Failed generating PKT for {key}: {bundle.pkt_error}"
        print(
            f"[OK] {key:16s} -> {bundle.files['pkt']} "
            f"(devices={len(proj.devices)}, links={len(proj.links)}, errors={proj.validation_report.error_count})"
        )


if __name__ == "__main__":
    generate_samples()
