"""Tests for PDF, DOCX, PNG/OCR, TXT, PKT, and multi-file document parsing."""

from __future__ import annotations

from pathlib import Path

from core.document_parser import DocumentParser
from core.pipeline import PacketLabPipeline
from templates.sample_exercises import SAMPLE_EXERCISES


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "templates" / "samples"


def test_parse_txt_docx_pdf_png_and_pkt(tmp_path: Path) -> None:
    parser = DocumentParser(scratch_dir=tmp_path / "scratch")

    # 1. TXT
    txt_doc = parser.parse_inputs([SAMPLES / "01_basic_lan.txt"])
    assert "192.168.10.1" in txt_doc.raw_text
    assert "R1" in txt_doc.raw_text

    # 2. DOCX with addressing table
    docx_doc = parser.parse_inputs([SAMPLES / "sample_inter_vlan.docx"])
    assert "192.168.10.1" in docx_doc.raw_text
    assert "G0/0.20" in docx_doc.raw_text
    assert "[Table 1]" in docx_doc.raw_text

    # 3. PDF (tracks pdf_paths, page_count, and extracts text/tables)
    pdf_doc = parser.parse_inputs([SAMPLES / "sample_ospf_lab.pdf"])
    assert "OSPF" in pdf_doc.raw_text
    assert "10.1.1.1" in pdf_doc.raw_text
    assert pdf_doc.page_count >= 1
    assert len(pdf_doc.pdf_paths) == 1

    # 4. PNG OCR (Windows WinRT OCR or Tesseract)
    png_doc = parser.parse_inputs([SAMPLES / "sample_basic_lan_ocr.png"])
    assert len(png_doc.extracted_images) == 1
    assert "192.168.1.1" in png_doc.raw_text or "192.168.1.10" in png_doc.raw_text

    # 5. Existing native .pkt topology import
    pkt_sample = ROOT / "exports" / "samples" / "01_basic_lan" / "network_solution.pkt"
    assert pkt_sample.exists()
    pkt_doc = parser.parse_inputs([pkt_sample])
    assert len(pkt_doc.imported_pkt_devices) == 5
    assert len(pkt_doc.imported_pkt_links) == 4
    hostnames = {d["hostname"] for d in pkt_doc.imported_pkt_devices}
    assert {"R1", "S1", "PC1", "PC2", "Server1"} == hostnames

    # 6. Multi-file + prompt combined
    multi = parser.parse_inputs(
        [SAMPLES / "01_basic_lan.txt", SAMPLES / "sample_inter_vlan.docx"],
        prompt_text="Additional note: verify SSH on R1",
    )
    assert "Additional note: verify SSH on R1" in multi.raw_text
    assert "01_basic_lan.txt" in multi.raw_text
    assert "sample_inter_vlan.docx" in multi.raw_text
