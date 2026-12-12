"""Generates all PacketLab AI export deliverables:
- network_solution.pkt
- network_topology.png
- ip_address_table.xlsx
- device_configurations.txt
- validation_report.pdf
- solution_guide.pdf
- project.json
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from core.config_engine.ios_generator import CiscoConfigEngine
from integrations.packet_tracer.manager import PacketTracerManager
from models.exercise import CableType, DeviceSpec, DeviceType, ExerciseProject
from models.validation import ValidationSeverity

logger = logging.getLogger(__name__)

# PacketLab AI Official Brand Palette
NAVY = "#14263D"
SLATE = "#34465C"
BLUE = "#2878D0"
LIGHT_GRAY = "#E9EEF4"
WHITE = "#FFFFFF"
AMBER = "#E9A23B"
GREEN = "#1F8A5B"
RED = "#C83E3B"


@dataclass
class ExportBundleResult:
    output_dir: str
    files: dict[str, str] = field(default_factory=dict)
    pkt_success: bool = False
    pkt_error: str = ""
    warnings: list[str] = field(default_factory=list)


def _find_unicode_font() -> tuple[str, str | None]:
    """Locate a TTF font supporting English + Khmer on Windows for ReportLab PDFs."""
    candidates = [
        ("PacketLabUnicode", Path(r"C:\Windows\Fonts\KhmerOSsiemreap.ttf")),
        ("PacketLabUnicode", Path(r"C:\Windows\Fonts\KhmerUI.ttf")),
        ("PacketLabUnicode", Path(r"C:\Windows\Fonts\LeelawUI.ttf")),
        ("PacketLabUnicode", Path(r"C:\Windows\Fonts\segoeui.ttf")),
    ]
    for name, path in candidates:
        if path.exists():
            return name, str(path)
    return "Helvetica", None


class ProjectExporter:
    """Exports complete engineering deliverables for a PacketLab AI project."""

    def __init__(self, pt_manager: PacketTracerManager | None = None) -> None:
        self.pt_manager = pt_manager or PacketTracerManager()

    def export_all(
        self,
        project: ExerciseProject,
        output_dir: str | Path,
        *,
        selected: set[str] | None = None,
    ) -> ExportBundleResult:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        want = selected or {"pkt", "png", "xlsx", "txt", "validation_pdf", "guide_pdf", "json"}
        res = ExportBundleResult(output_dir=str(out))

        # Ensure configs exist
        if not project.device_configs:
            CiscoConfigEngine().generate_all(project)

        # 1. network_topology.png (generate early so solution_guide.pdf can embed it!)
        png_path = out / "network_topology.png"
        if "png" in want or "guide_pdf" in want:
            self.export_topology_png(project, png_path)
            if "png" in want:
                res.files["png"] = str(png_path)
                project.export_paths["png"] = str(png_path)

        # 2. network_solution.pkt
        if "pkt" in want:
            pkt_path = out / "network_solution.pkt"
            pkt_res = self.pt_manager.generate_pkt(project, pkt_path)
            res.pkt_success = pkt_res.success
            res.warnings.extend(pkt_res.warnings)
            if pkt_res.success:
                res.files["pkt"] = pkt_res.pkt_path
                project.export_paths["pkt"] = pkt_res.pkt_path
            else:
                res.pkt_error = pkt_res.error
                if pkt_res.fallback_config_path:
                    res.files["fallback_txt"] = pkt_res.fallback_config_path

        # 3. ip_address_table.xlsx
        if "xlsx" in want:
            xlsx_path = out / "ip_address_table.xlsx"
            self.export_ip_table_xlsx(project, xlsx_path)
            res.files["xlsx"] = str(xlsx_path)
            project.export_paths["xlsx"] = str(xlsx_path)

        # 4. device_configurations.txt
        if "txt" in want:
            txt_path = out / "device_configurations.txt"
            self.export_configs_txt(project, txt_path)
            res.files["txt"] = str(txt_path)
            project.export_paths["txt"] = str(txt_path)

        # 5. validation_report.pdf
        if "validation_pdf" in want:
            val_path = out / "validation_report.pdf"
            self.export_validation_pdf(project, val_path)
            res.files["validation_pdf"] = str(val_path)
            project.export_paths["validation_pdf"] = str(val_path)

        # 6. solution_guide.pdf
        if "guide_pdf" in want:
            guide_path = out / "solution_guide.pdf"
            self.export_solution_guide_pdf(project, guide_path, topology_png=png_path if png_path.exists() else None)
            res.files["guide_pdf"] = str(guide_path)
            project.export_paths["guide_pdf"] = str(guide_path)

        # 7. project.json
        if "json" in want:
            json_path = out / "project.json"
            self.export_project_json(project, json_path)
            res.files["json"] = str(json_path)
            project.export_paths["json"] = str(json_path)

        return res

    # ------------------------------------------------------------------ #
    # 1. network_topology.png
    # ------------------------------------------------------------------ #
    def export_topology_png(self, project: ExerciseProject, output_path: str | Path) -> Path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        pad_x, pad_y = 180, 140
        if project.devices:
            min_x = min(d.x for d in project.devices)
            max_x = max(d.x for d in project.devices)
            min_y = min(d.y for d in project.devices)
            max_y = max(d.y for d in project.devices)
        else:
            min_x = min_y = 0.0
            max_x, max_y = 800.0, 400.0

        width = int(max(1280, (max_x - min_x) + pad_x * 2))
        height = int(max(760, (max_y - min_y) + pad_y * 2 + 90))
        ox = pad_x - min_x
        oy = pad_y + 70 - min_y

        img = Image.new("RGB", (width, height), "#F7F9FC")
        draw = ImageDraw.Draw(img)

        # Load clean Windows UI fonts with safe fallback
        def load_font(size: int, bold: bool = False):
            candidates = (
                [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
                if bold
                else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
            )
            for c in candidates:
                if Path(c).exists():
                    try:
                        return ImageFont.truetype(c, size)
                    except Exception:
                        pass
            return ImageFont.load_default()

        font_title = load_font(22, bold=True)
        font_sub = load_font(13)
        font_dev = load_font(14, bold=True)
        font_small = load_font(11)

        # Subtle engineering grid
        for gx in range(0, width, 40):
            draw.line([(gx, 66), (gx, height)], fill="#E9EEF4", width=1)
        for gy in range(66, height, 40):
            draw.line([(0, gy), (width, gy)], fill="#E9EEF4", width=1)

        # Header bar
        draw.rectangle([(0, 0), (width, 66)], fill=NAVY)
        draw.text((24, 14), f"PacketLab AI  |  {project.name}", fill=WHITE, font=font_title)
        draw.text(
            (24, 42),
            f"Devices: {len(project.devices)}   Links: {len(project.links)}   Mode: {project.mode.value.replace('_', ' ').title()}",
            fill="#C7D7EB",
            font=font_sub,
        )

        # Device lookup positions
        pos = {d.hostname: (d.x + ox, d.y + oy) for d in project.devices}

        # Draw cables
        for lk in project.links:
            if lk.source_device not in pos or lk.target_device not in pos:
                continue
            x1, y1 = pos[lk.source_device]
            x2, y2 = pos[lk.target_device]
            if lk.cable_type in (CableType.SERIAL_DCE, CableType.SERIAL_DTE):
                color = "#C83E3B"
                draw.line([(x1, y1), (x2, y2)], fill=color, width=3)
            elif lk.cable_type == CableType.CROSSOVER:
                color = "#2878D0"
                # Dashed line for crossover
                steps = max(8, int(math.hypot(x2 - x1, y2 - y1) / 14))
                for i in range(0, steps, 2):
                    sx = x1 + (x2 - x1) * (i / steps)
                    sy = y1 + (y2 - y1) * (i / steps)
                    ex = x1 + (x2 - x1) * (min(i + 1, steps) / steps)
                    ey = y1 + (y2 - y1) * (min(i + 1, steps) / steps)
                    draw.line([(sx, sy), (ex, ey)], fill=color, width=3)
            elif lk.cable_type == CableType.FIBER:
                draw.line([(x1, y1), (x2, y2)], fill=AMBER, width=3)
            else:
                draw.line([(x1, y1), (x2, y2)], fill="#34465C", width=3)

            # Port labels placed clear of the hostname/model caption below each icon
            def short_port(p: str) -> str:
                return (
                    p.replace("GigabitEthernet", "Gi")
                    .replace("FastEthernet", "Fa")
                    .replace("Serial", "Se")
                    .replace("Ethernet", "Et")
                )

            f1 = 0.48 if y2 > y1 + 40 else 0.24
            f2 = 0.52 if y1 > y2 + 40 else 0.76
            p1x = x1 + (x2 - x1) * f1 + (30 if abs(x2 - x1) < 25 else 0)
            p1y = y1 + (y2 - y1) * f1
            p2x = x1 + (x2 - x1) * f2 + (30 if abs(x2 - x1) < 25 else 0)
            p2y = y1 + (y2 - y1) * f2
            if lk.source_port:
                sp = short_port(lk.source_port)
                draw.rectangle([(p1x - 26, p1y - 10), (p1x + 26, p1y + 10)], fill=WHITE, outline="#C9D5E4")
                draw.text((p1x, p1y), sp, fill=SLATE, font=font_small, anchor="mm")
            if lk.target_port:
                tp = short_port(lk.target_port)
                draw.rectangle([(p2x - 26, p2y - 10), (p2x + 26, p2y + 10)], fill=WHITE, outline="#C9D5E4")
                draw.text((p2x, p2y), tp, fill=SLATE, font=font_small, anchor="mm")

        # Draw devices
        type_colors = {
            DeviceType.ROUTER: "#14263D",
            DeviceType.L2_SWITCH: "#2878D0",
            DeviceType.L3_SWITCH: "#1B5EA8",
            DeviceType.FIREWALL: "#B83B3B",
            DeviceType.SERVER: "#2E6F5E",
            DeviceType.PC: "#34465C",
            DeviceType.LAPTOP: "#435A75",
            DeviceType.ACCESS_POINT: "#7B52AB",
            DeviceType.WIRELESS_ROUTER: "#6B429B",
            DeviceType.IP_PHONE: "#2C7A7B",
            DeviceType.CLOUD: "#5C7694",
            DeviceType.MODEM: "#64748B",
        }
        type_glyph = {
            DeviceType.ROUTER: "RTR",
            DeviceType.L2_SWITCH: "SW",
            DeviceType.L3_SWITCH: "L3SW",
            DeviceType.FIREWALL: "ASA",
            DeviceType.SERVER: "SRV",
            DeviceType.PC: "PC",
            DeviceType.LAPTOP: "LAP",
            DeviceType.ACCESS_POINT: "AP",
            DeviceType.WIRELESS_ROUTER: "WIFI",
            DeviceType.IP_PHONE: "VOIP",
            DeviceType.CLOUD: "WAN",
            DeviceType.MODEM: "DSL",
        }

        for dev in project.devices:
            cx, cy = pos[dev.hostname]
            fill = type_colors.get(dev.device_type, SLATE)
            glyph = type_glyph.get(dev.device_type, "DEV")

            if dev.device_type in (DeviceType.ROUTER, DeviceType.CLOUD):
                draw.ellipse([(cx - 32, cy - 32), (cx + 32, cy + 32)], fill=fill, outline=WHITE, width=3)
            else:
                draw.rounded_rectangle(
                    [(cx - 34, cy - 26), (cx + 34, cy + 26)],
                    radius=10,
                    fill=fill,
                    outline=WHITE,
                    width=3,
                )
            draw.text((cx, cy), glyph, fill=WHITE, font=font_dev, anchor="mm")

            # Hostname + model + IP badge below with clean white card backing
            ips = [ic.ip_address for ic in dev.interfaces if ic.ip_address]
            card_h = 46 if ips else 32
            draw.rounded_rectangle(
                [(cx - 50, cy + 31), (cx + 50, cy + 31 + card_h)],
                radius=5,
                fill="#FFFFFF",
                outline="#DCE4EE",
            )
            draw.text((cx, cy + 40), dev.hostname, fill=NAVY, font=font_dev, anchor="mm")
            draw.text((cx, cy + 54), dev.model, fill="#586A80", font=font_small, anchor="mm")
            if ips:
                draw.text((cx, cy + 68), ips[0], fill=BLUE, font=font_small, anchor="mm")

        # Legend footer
        draw.rectangle([(16, height - 42), (620, height - 12)], fill=WHITE, outline="#CBD5E1")
        draw.line([(28, height - 27), (64, height - 27)], fill="#34465C", width=3)
        draw.text((70, height - 34), "Straight-Through", fill=NAVY, font=font_small)
        draw.line([(185, height - 27), (221, height - 27)], fill="#2878D0", width=3)
        draw.text((228, height - 34), "Crossover (Dashed)", fill=NAVY, font=font_small)
        draw.line([(355, height - 27), (391, height - 27)], fill="#C83E3B", width=3)
        draw.text((398, height - 34), "Serial WAN (DCE/DTE)", fill=NAVY, font=font_small)

        img.save(str(out), format="PNG")
        return out

    # ------------------------------------------------------------------ #
    # 2. ip_address_table.xlsx
    # ------------------------------------------------------------------ #
    def export_ip_table_xlsx(self, project: ExerciseProject, output_path: str | Path) -> Path:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()

        header_fill = PatternFill("solid", fgColor="14263D")
        header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        zebra_fill = PatternFill("solid", fgColor="F3F6FA")
        body_font = Font(name="Segoe UI", size=10, color="14263D")
        thin = Side(style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        def style_sheet(ws, headers: list[str], rows: list[list[str]]) -> None:
            ws.append(headers)
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="left", vertical="center")
                cell.border = border
            for r_idx, row in enumerate(rows, start=2):
                ws.append(row)
                for col_idx in range(1, len(headers) + 1):
                    cell = ws.cell(row=r_idx, column=col_idx)
                    cell.font = body_font
                    cell.border = border
                    if r_idx % 2 == 1:
                        cell.fill = zebra_fill
            for col in ws.columns:
                max_len = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 14), 42)
            ws.freeze_panes = "A2"

        # Sheet 1: Addressing Table
        ws1 = wb.active
        ws1.title = "Addressing Table"
        addr_rows: list[list[str]] = []
        for dev in project.devices:
            if not dev.interfaces:
                addr_rows.append(
                    [dev.hostname, dev.model, "-", "DHCP" if dev.dhcp_enabled else "-", "-", dev.default_gateway or "-", dev.dns_server or "-", "-"]
                )
            for ic in dev.interfaces:
                ip_val = "DHCP" if (ic.dhcp_client or dev.dhcp_enabled) else (ic.ip_address or "-")
                vlan_note = (
                    f"Access VLAN {ic.access_vlan}"
                    if ic.switchport_mode == "access" and ic.access_vlan
                    else (f"Trunk ({ic.allowed_vlans or 'all'})" if ic.switchport_mode == "trunk" else (f"dot1Q {ic.encapsulation_dot1q}" if ic.encapsulation_dot1q else "-"))
                )
                addr_rows.append(
                    [
                        dev.hostname,
                        dev.model,
                        ic.name,
                        ip_val,
                        ic.subnet_mask or "-",
                        dev.default_gateway or "-",
                        ic.ipv6_address or "-",
                        vlan_note,
                    ]
                )
        style_sheet(
            ws1,
            ["Device", "Model", "Interface", "IPv4 Address", "Subnet Mask", "Default Gateway", "IPv6 Address", "VLAN / Mode"],
            addr_rows,
        )

        # Sheet 2: VLANs
        ws2 = wb.create_sheet("VLANs")
        vlan_rows = [
            [str(v.vlan_id), v.name, v.subnet or "-", v.gateway or "-"]
            for v in project.vlans
        ]
        style_sheet(ws2, ["VLAN ID", "VLAN Name", "Subnet", "Gateway"], vlan_rows)

        # Sheet 3: Links & Cabling
        ws3 = wb.create_sheet("Links & Cabling")
        link_rows = [
            [
                lk.source_device,
                lk.source_port,
                lk.target_device,
                lk.target_port,
                lk.cable_type.value,
                lk.dce_device or "-",
            ]
            for lk in project.links
        ]
        style_sheet(
            ws3,
            ["Source Device", "Source Port", "Target Device", "Target Port", "Cable Type", "Serial DCE"],
            link_rows,
        )

        wb.save(str(out))
        return out

    # ------------------------------------------------------------------ #
    # 3. device_configurations.txt
    # ------------------------------------------------------------------ #
    def export_configs_txt(self, project: ExerciseProject, output_path: str | Path) -> Path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        chunks = [
            "=" * 72,
            f"PacketLab AI — Device Configurations",
            f"Project : {project.name}",
            f"Mode    : {project.mode.value}",
            "=" * 72,
            "",
        ]
        for dev in project.devices:
            lines = project.device_configs.get(dev.hostname, [])
            chunks.append(f"### DEVICE: {dev.hostname} ({dev.model} / {dev.device_type.value}) ###")
            if any(not l.startswith("!") for l in lines):
                chunks.append(CiscoConfigEngine.format_cli_script(lines))
            else:
                chunks.extend(lines)
            chunks.append("")
        out.write_text("\n".join(chunks), encoding="utf-8")
        return out

    # ------------------------------------------------------------------ #
    # 4. validation_report.pdf
    # ------------------------------------------------------------------ #
    def export_validation_pdf(self, project: ExerciseProject, output_path: str | Path) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        font_name, font_path = _find_unicode_font()
        if font_path:
            try:
                pdfmetrics.registerFont(TTFont(font_name, font_path))
            except Exception:
                font_name = "Helvetica"

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("PLTitle", parent=styles["Title"], fontName=font_name, textColor=colors.HexColor(NAVY), fontSize=18)
        h2_style = ParagraphStyle("PLH2", parent=styles["Heading2"], fontName=font_name, textColor=colors.HexColor(BLUE), fontSize=13)
        body_style = ParagraphStyle("PLBody", parent=styles["Normal"], fontName=font_name, fontSize=9.5, leading=13)

        doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        story = [
            Paragraph(f"PacketLab AI — Network Validation Report", title_style),
            Paragraph(f"<b>Exercise:</b> {project.name} | <b>Mode:</b> {project.mode.value}", body_style),
            Spacer(1, 10),
        ]

        rep = project.validation_report
        if rep is None:
            story.append(Paragraph("No validation has been executed yet for this project.", body_style))
        else:
            story.append(Paragraph("1. Validation Summary", h2_style))
            story.append(Paragraph(rep.summary_en, body_style))
            if rep.simulator_note:
                story.append(Paragraph(f"<i>Simulator Status:</i> {rep.simulator_note}", body_style))
            story.append(Spacer(1, 10))

            if rep.auto_fixes_applied:
                story.append(Paragraph("2. Automatic Non-Destructive Repairs Applied", h2_style))
                for fix in rep.auto_fixes_applied:
                    story.append(Paragraph(f"• {fix}", body_style))
                story.append(Spacer(1, 10))

            story.append(Paragraph("3. Detailed Validation Findings", h2_style))
            tdata = [["Severity", "Source", "Category", "Device", "Details"]]
            for f in rep.findings:
                msg = f.message_km if (project.language == "km" and f.message_km) else f.message_en
                tdata.append(
                    [
                        f.severity.value.upper(),
                        f.source.value,
                        f.category,
                        f.device or "-",
                        Paragraph(msg, body_style),
                    ]
                )
            tbl = Table(tdata, colWidths=[58, 95, 72, 65, 230], repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, -1), font_name),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FB")]),
                    ]
                )
            )
            story.append(tbl)

            if rep.simulator_results:
                story.append(Spacer(1, 12))
                story.append(Paragraph("4. Live Packet Tracer Simulator Verification Results", h2_style))
                sdata = [["Device", "Command", "Status", "Output"]]
                for sr in rep.simulator_results:
                    sdata.append(
                        [
                            sr.device,
                            sr.command,
                            "PASS" if sr.succeeded else "FAIL",
                            Paragraph((sr.output or sr.error or "")[:300], body_style),
                        ]
                    )
                stbl = Table(sdata, colWidths=[70, 120, 50, 280], repeatRows=1)
                stbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(SLATE)),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("FONTNAME", (0, 0), (-1, -1), font_name),
                            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ]
                    )
                )
                story.append(stbl)

        doc.build(story)
        return out

    # ------------------------------------------------------------------ #
    # 5. solution_guide.pdf
    # ------------------------------------------------------------------ #
    def export_solution_guide_pdf(
        self,
        project: ExerciseProject,
        output_path: str | Path,
        *,
        topology_png: Path | None = None,
    ) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import Image as RLImage
        from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        font_name, font_path = _find_unicode_font()
        if font_path:
            try:
                pdfmetrics.registerFont(TTFont(font_name, font_path))
            except Exception:
                font_name = "Helvetica"

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("SGTitle", parent=styles["Title"], fontName=font_name, textColor=colors.HexColor(NAVY), fontSize=18)
        h2_style = ParagraphStyle("SGH2", parent=styles["Heading2"], fontName=font_name, textColor=colors.HexColor(BLUE), fontSize=13)
        body_style = ParagraphStyle("SGBody", parent=styles["Normal"], fontName=font_name, fontSize=9.5, leading=13)
        code_style = ParagraphStyle("SGCode", parent=styles["Code"], fontName="Courier", fontSize=8, leading=10)

        doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
        story = [
            Paragraph(f"PacketLab AI — Cisco Lab Solution Guide", title_style),
            Paragraph(f"<b>Exercise:</b> {project.name}  |  <b>Mode:</b> {project.mode.value}", body_style),
            Spacer(1, 8),
        ]

        if project.objectives:
            story.append(Paragraph("1. Exercise Objectives", h2_style))
            for obj in project.objectives:
                story.append(Paragraph(f"• {obj}", body_style))
            story.append(Spacer(1, 8))

        if topology_png and topology_png.exists():
            story.append(Paragraph("2. Network Topology Diagram", h2_style))
            with Image.open(topology_png) as im:
                iw, ih = im.size
            max_w = 520.0
            scale = min(max_w / max(iw, 1), 300.0 / max(ih, 1))
            story.append(RLImage(str(topology_png), width=iw * scale, height=ih * scale))
            story.append(Spacer(1, 10))

        story.append(Paragraph("3. Addressing Table", h2_style))
        tdata = [["Device", "Model", "Interface", "IP Address", "Subnet Mask", "Gateway"]]
        for dev in project.devices:
            for ic in dev.interfaces:
                if ic.ip_address or ic.dhcp_client or dev.dhcp_enabled:
                    tdata.append(
                        [
                            dev.hostname,
                            dev.model,
                            ic.name,
                            "DHCP" if (ic.dhcp_client or dev.dhcp_enabled) else (ic.ip_address or "-"),
                            ic.subnet_mask or "-",
                            dev.default_gateway or "-",
                        ]
                    )
        if len(tdata) > 1:
            tbl = Table(tdata, colWidths=[68, 74, 100, 92, 96, 90], repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, -1), font_name),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FB")]),
                    ]
                )
            )
            story.append(tbl)
            story.append(Spacer(1, 10))

        story.append(Paragraph("4. Device Configurations", h2_style))
        for dev in project.devices:
            lines = project.device_configs.get(dev.hostname, [])
            if not lines:
                continue
            story.append(Paragraph(f"<b>{dev.hostname} ({dev.model})</b>", body_style))
            story.append(Preformatted("\n".join(lines[:120]), code_style))
            story.append(Spacer(1, 6))

        if project.learning_steps:
            story.append(Paragraph("5. Step-by-Step Command Explanations", h2_style))
            sdata = [["#", "Device", "Command", "Explanation"]]
            for st in project.learning_steps[:150]:
                exp = st.explanation_km if project.language == "km" else st.explanation_en
                sdata.append(
                    [
                        str(st.step_number),
                        st.device,
                        Paragraph(f"<font name='Courier'>{st.command}</font>", body_style),
                        Paragraph(exp, body_style),
                    ]
                )
            stbl = Table(sdata, colWidths=[28, 60, 180, 252], repeatRows=1)
            stbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(SLATE)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, -1), font_name),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(stbl)

        doc.build(story)
        return out

    # ------------------------------------------------------------------ #
    # 6. project.json
    # ------------------------------------------------------------------ #
    def export_project_json(self, project: ExerciseProject, output_path: str | Path) -> Path:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(project.model_dump_json(indent=2), encoding="utf-8")
        return out
