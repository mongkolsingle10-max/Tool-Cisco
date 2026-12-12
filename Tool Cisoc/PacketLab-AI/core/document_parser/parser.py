"""Unified document parser for PDF, DOCX, Images, TXT, Natural Language, and PKT files."""

from __future__ import annotations

import logging
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Sequence

from core.document_parser.ocr_engine import OCREngine
from models.exercise import ExerciseDocument

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {
    ".pdf",
    ".docx",
    ".txt",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".webp",
    ".pkt",
}


class DocumentParser:
    """Extracts structured text, tables, images, OCR text, and existing PKT topologies."""

    def __init__(self, scratch_dir: str | Path | None = None) -> None:
        self.scratch_dir = (
            Path(scratch_dir)
            if scratch_dir
            else Path(tempfile.gettempdir()) / "PacketLabAI_extracted"
        )
        self.scratch_dir.mkdir(parents=True, exist_ok=True)
        self.ocr = OCREngine()

    def parse_inputs(
        self,
        file_paths: Sequence[str | Path] | None = None,
        prompt_text: str = "",
    ) -> ExerciseDocument:
        doc = ExerciseDocument()
        text_chunks: list[str] = []
        ocr_chunks: list[str] = []

        if prompt_text.strip():
            text_chunks.append(f"=== USER PROMPT ===\n{prompt_text.strip()}")

        for fp in file_paths or []:
            path = Path(fp)
            if not path.exists():
                doc.parser_warnings.append(f"File not found: {path}")
                continue
            doc.source_paths.append(str(path))
            ext = path.suffix.lower()
            try:
                if ext == ".pdf":
                    t, o, imgs, warns, eng, page_cnt = self._parse_pdf(path)
                    doc.pdf_paths.append(str(path.resolve()))
                    doc.page_count += page_cnt
                    if t:
                        text_chunks.append(f"=== PDF: {path.name} ({page_cnt} page(s)) ===\n{t}")
                    if o:
                        ocr_chunks.append(f"=== PDF OCR: {path.name} ===\n{o}")
                    doc.extracted_images.extend(imgs)
                    doc.parser_warnings.extend(warns)
                    if eng and not doc.ocr_engine_used:
                        doc.ocr_engine_used = eng
                elif ext == ".docx":
                    t, imgs, warns = self._parse_docx(path)
                    if t:
                        text_chunks.append(f"=== DOCX: {path.name} ===\n{t}")
                    doc.extracted_images.extend(imgs)
                    doc.parser_warnings.extend(warns)
                elif ext in (".txt", ".md"):
                    content = path.read_text(encoding="utf-8", errors="replace").strip()
                    if content:
                        text_chunks.append(f"=== TEXT: {path.name} ===\n{content}")
                elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
                    doc.extracted_images.append(str(path.resolve()))
                    res = self.ocr.extract_text(path)
                    if res.engine != "none":
                        doc.ocr_engine_used = res.engine
                    if res.text:
                        ocr_chunks.append(f"=== IMAGE OCR: {path.name} ===\n{res.text}")
                    doc.parser_warnings.extend(res.warnings)
                elif ext == ".pkt":
                    summary, devs, links, warns = self._parse_pkt(path)
                    if summary:
                        text_chunks.append(f"=== EXISTING PKT TOPOLOGY: {path.name} ===\n{summary}")
                    doc.imported_pkt_devices.extend(devs)
                    doc.imported_pkt_links.extend(links)
                    doc.parser_warnings.extend(warns)
                else:
                    doc.parser_warnings.append(f"Unsupported file format skipped: {path.name}")
            except Exception as exc:
                logger.exception("Failed parsing %s", path)
                doc.parser_warnings.append(f"Failed parsing {path.name}: {exc}")

        doc.ocr_text = "\n\n".join(ocr_chunks).strip()
        combined = "\n\n".join(text_chunks)
        if doc.ocr_text:
            combined = f"{combined}\n\n{doc.ocr_text}" if combined else doc.ocr_text
        doc.raw_text = combined.strip()
        return doc

    def _parse_pdf(
        self, path: Path
    ) -> tuple[str, str, list[str], list[str], str | None, int]:
        import pymupdf

        texts: list[str] = []
        ocr_texts: list[str] = []
        extracted_images: list[str] = []
        warnings: list[str] = []
        ocr_engine: str | None = None
        rendered_pages = 0

        with pymupdf.open(str(path)) as pdf:
            page_count = len(pdf)
            for page_idx, page in enumerate(pdf):
                page_text = (page.get_text("text") or "").strip()
                page_blocks: list[str] = []
                if page_text:
                    page_blocks.append(page_text)

                # Extract structured addressing/VLAN tables cleanly when present
                try:
                    table_finder = page.find_tables()
                    tables = getattr(table_finder, "tables", None) or []
                    for t_idx, tbl in enumerate(tables, start=1):
                        raw_rows = tbl.extract() or []
                        formatted_rows: list[str] = []
                        for row in raw_rows:
                            cells = [
                                (str(c).strip().replace("\n", " / ") if c is not None else "")
                                for c in row
                            ]
                            if any(cells):
                                formatted_rows.append(" | ".join(cells))
                        if formatted_rows:
                            page_blocks.append(
                                f"[PDF Page {page_idx + 1} Table {t_idx}]\n" + "\n".join(formatted_rows)
                            )
                except Exception:
                    pass

                if page_blocks:
                    texts.append(f"--- Page {page_idx + 1} ---\n" + "\n\n".join(page_blocks))

                # Extract embedded diagrams/topology images
                page_imgs = page.get_images(full=True)
                for img_idx, img_info in enumerate(page_imgs):
                    try:
                        xref = img_info[0]
                        base = pdf.extract_image(xref)
                        ext = base.get("ext", "png")
                        out_img = self.scratch_dir / f"{path.stem}_p{page_idx + 1}_img{img_idx + 1}.{ext}"
                        out_img.write_bytes(base["image"])
                        extracted_images.append(str(out_img))
                    except Exception as exc:
                        warnings.append(f"Could not extract image on PDF page {page_idx + 1}: {exc}")

                # Render page image if scanned (<40 chars) OR contains vector topology diagrams
                is_scanned = len(page_text) < 40
                has_vector_diagram = False
                if not is_scanned and not page_imgs and rendered_pages < 6:
                    try:
                        has_vector_diagram = len(page.get_drawings()) > 15
                    except Exception:
                        has_vector_diagram = False

                if is_scanned or (has_vector_diagram and rendered_pages < 6):
                    try:
                        dpi = 200 if is_scanned else 150
                        pix = page.get_pixmap(dpi=dpi)
                        suffix = "scan" if is_scanned else "diagram"
                        render_path = self.scratch_dir / f"{path.stem}_p{page_idx + 1}_{suffix}.png"
                        pix.save(str(render_path))
                        extracted_images.append(str(render_path))
                        rendered_pages += 1
                        if is_scanned:
                            res = self.ocr.extract_text(render_path)
                            if res.engine != "none":
                                ocr_engine = res.engine
                            if res.text:
                                ocr_texts.append(f"--- Page {page_idx + 1} (OCR) ---\n{res.text}")
                            warnings.extend(res.warnings)
                    except Exception as exc:
                        warnings.append(f"PDF page render/OCR failed on page {page_idx + 1}: {exc}")

        return "\n\n".join(texts), "\n\n".join(ocr_texts), extracted_images, warnings, ocr_engine, page_count

    def _parse_docx(self, path: Path) -> tuple[str, list[str], list[str]]:
        from docx import Document

        doc = Document(str(path))
        parts: list[str] = []
        images: list[str] = []
        warnings: list[str] = []

        for para in doc.paragraphs:
            txt = para.text.strip()
            if txt:
                parts.append(txt)

        # Preserve Cisco addressing tables cleanly in pipe-delimited format
        for t_idx, table in enumerate(doc.tables):
            rows_txt: list[str] = [f"[Table {t_idx + 1}]"]
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " / ") for c in row.cells]
                rows_txt.append(" | ".join(cells))
            parts.append("\n".join(rows_txt))

        # Extract embedded images from docx relationships
        img_counter = 0
        for rel in doc.part.rels.values():
            if "image" in rel.reltype:
                try:
                    img_counter += 1
                    blob = rel.target_part.blob
                    ext = Path(rel.target_ref).suffix or ".png"
                    out_img = self.scratch_dir / f"{path.stem}_docx_img{img_counter}{ext}"
                    out_img.write_bytes(blob)
                    images.append(str(out_img))
                    res = self.ocr.extract_text(out_img)
                    if res.text:
                        parts.append(f"[Embedded Image {img_counter} OCR]\n{res.text}")
                except Exception as exc:
                    warnings.append(f"Failed extracting DOCX image {img_counter}: {exc}")

        return "\n".join(parts), images, warnings

    def _parse_pkt(
        self, path: Path
    ) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]], list[str]]:
        """Decode an existing native .pkt file via pkt_core and extract topology + configs."""
        from pkt_core import decode

        warnings: list[str] = []
        container = decode(str(path))
        root = ET.fromstring(container.xml)

        devices: list[dict[str, Any]] = []
        ref_to_name: dict[str, str] = {}

        for dev in root.findall(".//NETWORK/DEVICES/DEVICE"):
            eng = dev.find("ENGINE")
            if eng is None:
                continue
            name = (eng.findtext("NAME") or "").strip()
            ty = eng.find("TYPE")
            model = (ty.get("model") or "") if ty is not None else ""
            kind = (ty.text or "") if ty is not None else ""
            ref_id = (eng.findtext("SAVE_REF_ID") or "").strip()
            if ref_id:
                ref_to_name[ref_id] = name

            lg = dev.find("WORKSPACE/LOGICAL")
            x = float(lg.findtext("X") or 0) if lg is not None else 0.0
            y = float(lg.findtext("Y") or 0) if lg is not None else 0.0

            running_cfg: list[str] = []
            rc = eng.find("RUNNINGCONFIG")
            if rc is not None:
                running_cfg = [line.text or "" for line in rc.findall("LINE")]

            port_ip = ""
            port_mask = ""
            port_gw = (eng.findtext("GATEWAY") or "").strip()
            first_port = dev.find(".//PORT")
            if first_port is not None:
                port_ip = (first_port.findtext("IP") or "").strip()
                port_mask = (first_port.findtext("SUBNET") or "").strip()
                if not port_gw:
                    port_gw = (first_port.findtext("PORT_GATEWAY") or "").strip()

            vlans: list[dict[str, Any]] = []
            v_el = eng.find("VLANS")
            if v_el is not None:
                for v in v_el.findall("VLAN"):
                    vid = v.get("number")
                    vname = v.get("name") or ""
                    if vid and vid.isdigit() and int(vid) not in (1002, 1003, 1004, 1005):
                        vlans.append({"vlan_id": int(vid), "name": vname})

            devices.append(
                {
                    "hostname": name,
                    "model": model,
                    "kind": kind,
                    "x": x,
                    "y": y,
                    "ip_address": port_ip,
                    "subnet_mask": port_mask,
                    "default_gateway": port_gw,
                    "vlans": vlans,
                    "running_config": running_cfg,
                }
            )

        links: list[dict[str, Any]] = []
        for lk in root.findall(".//NETWORK/LINKS/LINK"):
            cab = lk.find("CABLE")
            if cab is None:
                continue
            ports = [p.text or "" for p in cab.findall("PORT")]
            src_ref = cab.findtext("FROM") or ""
            dst_ref = cab.findtext("TO") or ""
            links.append(
                {
                    "source_device": ref_to_name.get(src_ref, src_ref),
                    "source_port": ports[0] if len(ports) > 0 else "",
                    "target_device": ref_to_name.get(dst_ref, dst_ref),
                    "target_port": ports[1] if len(ports) > 1 else "",
                    "link_type": lk.findtext("TYPE") or "eCopper",
                    "cable_subtype": cab.findtext("TYPE") or "",
                }
            )

        summary_lines = [
            f"Packet Tracer Version: {root.findtext('VERSION') or 'unknown'}",
            f"Devices ({len(devices)}):",
        ]
        for d in devices:
            ip_note = f" | IP: {d['ip_address']}/{d['subnet_mask']} GW: {d['default_gateway']}" if d["ip_address"] else ""
            summary_lines.append(f"  - {d['hostname']} ({d['model']} / {d['kind']}){ip_note}")
        summary_lines.append(f"Links ({len(links)}):")
        for l in links:
            summary_lines.append(
                f"  - {l['source_device']}:{l['source_port']} <-> {l['target_device']}:{l['target_port']} ({l['link_type']})"
            )

        return "\n".join(summary_lines), devices, links, warnings
