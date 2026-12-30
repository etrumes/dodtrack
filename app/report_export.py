# -*- coding: utf-8 -*-
import csv
import io
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from fastapi.responses import JSONResponse, Response
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .db import rows_to_list
from .services import (
    get_sprint_or_404,
    sprint_metrics,
    story_dod_compliance,
    verification_map,
)

ReportFormat = Literal["json", "csv", "xlsx", "pdf"]

METRIC_ROWS = (
    ("Cumplimiento DoD (%)", "cumplimientoDoD"),
    ("Tasa de retrabajo (%)", "tasaRetrabajo"),
    ("Historias cerradas", "historiasCerradas"),
    ("Historias reabiertas", "historiasReabiertas"),
    ("Historias totales", "historiasTotal"),
    ("Tiempo verificación (ms)", "tiempoVerificacionMs"),
)

STORY_HEADERS = (
    "Historia",
    "Estado",
    "Puntos",
    "Cumplimiento DoD (%)",
    "Reaperturas",
)

# Encabezados cortos en PDF para evitar cortes de línea en celdas estrechas.
PDF_STORY_HEADERS = (
    "Historia",
    "Estado",
    "Puntos",
    "DoD (%)",
    "Reaperturas",
)


def _status_label(status: str) -> str:
    return {"in_progress": "En curso", "closed": "Cerrada"}.get(status, status)


def _format_exported_at(iso_value: str) -> str:
    try:
        normalized = iso_value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        return parsed.strftime("%d/%m/%Y %H:%M UTC")
    except ValueError:
        return iso_value


def _autosize_columns(ws, *, min_width: float = 12, max_width: float = 58):
    for column_cells in ws.columns:
        letter = get_column_letter(column_cells[0].column)
        longest = 0
        for cell in column_cells:
            if cell.value is None:
                continue
            lines = str(cell.value).splitlines()
            longest = max(longest, max(len(line) for line in lines))
        ws.column_dimensions[letter].width = min(max_width, max(min_width, longest + 2))


def _story_table_rows(payload: dict) -> list[list]:
    rows = [list(STORY_HEADERS)]
    for story in payload["stories"]:
        rows.append(
            [
                story["title"] or "",
                _status_label(story["status"]),
                story.get("points", 0),
                story.get("compliance", 0),
                story.get("reopen_count", 0),
            ]
        )
    return rows


def _safe_filename_part(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.strip())
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    cleaned = "".join(ch if ch.isalnum() or ch in ("-", "_") else "-" for ch in ascii_text)
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-")[:48] or "sprint"


def build_report_payload(conn, sprint_id: str) -> dict:
    sprint_row = get_sprint_or_404(conn, sprint_id)
    sprint = dict(sprint_row)
    project_row = conn.execute(
        "SELECT id, name FROM projects WHERE id = ?",
        (sprint["project_id"],),
    ).fetchone()
    if not project_row:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    project = dict(project_row)

    stories_raw = rows_to_list(
        conn.execute("SELECT * FROM stories WHERE sprint_id = ?", (sprint_id,)).fetchall()
    )
    stories = []
    for story in stories_raw:
        entry = dict(story)
        compliance = story_dod_compliance(conn, story["id"])
        entry["compliance"] = compliance
        entry["verifications"] = list(verification_map(conn, story["id"]).values())
        stories.append(entry)

    metrics = sprint_metrics(conn, sprint_id)
    return {
        "project": project,
        "sprint": sprint,
        "metrics": metrics,
        "stories": stories,
        "exported_at": datetime.now(timezone.utc).isoformat(),
    }


def report_filename(payload: dict, fmt: ReportFormat) -> str:
    sprint_name = _safe_filename_part(payload["sprint"].get("name", "sprint"))
    ext = {"json": "json", "csv": "csv", "xlsx": "xlsx", "pdf": "pdf"}[fmt]
    return f"dodtrack-{sprint_name}.{ext}"


def export_report_response(payload: dict, fmt: ReportFormat):
    filename = report_filename(payload, fmt)
    disposition = f'attachment; filename="{filename}"'

    if fmt == "json":
        return JSONResponse(
            payload,
            headers={"Content-Disposition": disposition},
        )

    if fmt == "csv":
        content = render_csv(payload)
        return Response(
            content=content.encode("utf-8-sig"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": disposition},
        )

    if fmt == "xlsx":
        content = render_xlsx(payload)
        return Response(
            content=content,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": disposition},
        )

    if fmt == "pdf":
        content = render_pdf(payload)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": disposition},
        )

    raise HTTPException(status_code=400, detail="Formato no soportado")


def render_csv(payload: dict) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    exported = _format_exported_at(payload["exported_at"])
    metrics = payload["metrics"]
    writer.writerow(["Sección", "Campo", "Valor"])
    writer.writerow(["Encabezado", "Título", "DoDTrack — Reporte de sprint"])
    writer.writerow(["Encabezado", "Proyecto", payload["project"]["name"]])
    writer.writerow(["Encabezado", "Sprint", payload["sprint"]["name"]])
    writer.writerow(["Encabezado", "Exportado", exported])
    writer.writerow([])
    writer.writerow(["Métricas", "Indicador", "Valor"])
    for label, key in METRIC_ROWS:
        writer.writerow(["Métricas", label, metrics[key]])
    writer.writerow([])
    writer.writerow(["Historias", *STORY_HEADERS])
    for story in payload["stories"]:
        writer.writerow(
            [
                "Historias",
                story["title"] or "",
                _status_label(story["status"]),
                story.get("points", 0),
                story.get("compliance", 0),
                story.get("reopen_count", 0),
            ]
        )
    return buffer.getvalue()


def render_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    summary = wb.active
    summary.title = "Resumen"
    bold = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="007332")
    label_font = Font(bold=True)
    wrap_top = Alignment(wrap_text=True, vertical="top")
    metrics = payload["metrics"]
    exported = _format_exported_at(payload["exported_at"])

    summary.merge_cells("A1:B1")
    title_cell = summary["A1"]
    title_cell.value = "DoDTrack — Reporte de sprint"
    title_cell.font = Font(bold=True, size=14)

    meta_rows = (
        ("Proyecto", payload["project"]["name"]),
        ("Sprint", payload["sprint"]["name"]),
        ("Exportado", exported),
    )
    row_idx = 3
    for label, value in meta_rows:
        summary[f"A{row_idx}"] = label
        summary[f"A{row_idx}"].font = label_font
        summary[f"B{row_idx}"] = value
        summary[f"B{row_idx}"].alignment = wrap_top
        row_idx += 1

    row_idx += 1
    summary[f"A{row_idx}"] = "Métrica"
    summary[f"B{row_idx}"] = "Valor"
    for cell in (summary[f"A{row_idx}"], summary[f"B{row_idx}"]):
        cell.font = bold
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    row_idx += 1
    for label, key in METRIC_ROWS:
        summary[f"A{row_idx}"] = label
        summary[f"B{row_idx}"] = metrics[key]
        summary[f"A{row_idx}"].alignment = wrap_top
        row_idx += 1

    _autosize_columns(summary, min_width=14, max_width=52)

    stories_sheet = wb.create_sheet("Historias")
    for col, header in enumerate(STORY_HEADERS, start=1):
        cell = stories_sheet.cell(row=1, column=col, value=header)
        cell.font = bold
        cell.fill = PatternFill("solid", fgColor="7FB536")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for idx, row in enumerate(_story_table_rows(payload)[1:], start=2):
        for col, value in enumerate(row, start=1):
            cell = stories_sheet.cell(row=idx, column=col, value=value)
            cell.alignment = wrap_top
    stories_sheet.freeze_panes = "A2"
    _autosize_columns(stories_sheet, min_width=12, max_width=64)
    stories_sheet.column_dimensions["A"].width = max(
        stories_sheet.column_dimensions["A"].width or 0,
        46,
    )

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _pdf_header_font(base_font: str) -> str:
    if base_font == "DoDTrack":
        return "DoDTrack-Bold" if "DoDTrack-Bold" in pdfmetrics.getRegisteredFontNames() else "DoDTrack"
    if base_font == "Helvetica":
        return "Helvetica-Bold"
    return base_font


def _register_pdf_fonts() -> str:
    bundled = Path(__file__).resolve().parent / "fonts"
    candidates = (
        (bundled / "DejaVuSans.ttf", bundled / "DejaVuSans-Bold.ttf"),
        (
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ),
        (
            Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
        ),
        (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
    )
    for regular, bold in candidates:
        if not regular.exists():
            continue
        pdfmetrics.registerFont(TTFont("DoDTrack", str(regular)))
        if bold.exists():
            pdfmetrics.registerFont(TTFont("DoDTrack-Bold", str(bold)))
            pdfmetrics.registerFontFamily(
                "DoDTrack",
                normal="DoDTrack",
                bold="DoDTrack-Bold",
                italic="DoDTrack",
                boldItalic="DoDTrack-Bold",
            )
        else:
            pdfmetrics.registerFontFamily("DoDTrack", normal="DoDTrack", bold="DoDTrack")
        return "DoDTrack"
    return "Helvetica"


def _pdf_table_style(font: str, header_color: str) -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_color)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), _pdf_header_font(font)),
            ("FONTNAME", (0, 1), (-1, -1), font),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9AA68A")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f8ec")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("WORDWRAP", (0, 0), (-1, 0), False),
            ("WORDWRAP", (0, 1), (-1, -1), True),
        ]
    )


def _normalize_pdf_text(text: str, *, ascii_only: bool) -> str:
    plain = str(text)
    replacements = {
        "·": " - ",
        "—": "-",
        "–": "-",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
    }
    for source, target in replacements.items():
        plain = plain.replace(source, target)
    if ascii_only:
        return plain.encode("ascii", "replace").decode("ascii")
    return plain


def _escape_pdf(text: str, *, ascii_only: bool = True) -> str:
    return (
        _normalize_pdf_text(text, ascii_only=ascii_only)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def render_pdf(payload: dict) -> bytes:
    font = _register_pdf_fonts()
    ascii_only = font == "Helvetica"
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title="DoDTrack reporte",
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontName=font,
        fontSize=16,
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["Normal"],
        fontName=font,
        fontSize=10,
        leading=13,
    )
    cell_style = ParagraphStyle(
        "ReportCell",
        parent=styles["Normal"],
        fontName=font,
        fontSize=9,
        leading=11,
    )
    usable_width = doc.width

    exported = _format_exported_at(payload["exported_at"])
    elements = [
        Paragraph("DoDTrack — Reporte de sprint", title_style),
        Paragraph(
            f"<b>Proyecto:</b> {_escape_pdf(payload['project']['name'], ascii_only=ascii_only)}",
            body_style,
        ),
        Paragraph(
            f"<b>Sprint:</b> {_escape_pdf(payload['sprint']['name'], ascii_only=ascii_only)}",
            body_style,
        ),
        Paragraph(f"<b>Exportado:</b> {_escape_pdf(exported, ascii_only=ascii_only)}", body_style),
        Spacer(1, 12),
        Paragraph("<b>Métricas del sprint</b>", body_style),
        Spacer(1, 6),
    ]

    metrics = payload["metrics"]
    metric_data = [["Métrica", "Valor"]]
    for label, key in METRIC_ROWS:
        metric_data.append([label, str(metrics[key])])
    metric_table = Table(
        metric_data,
        colWidths=[usable_width * 0.62, usable_width * 0.38],
        repeatRows=1,
    )
    metric_table.setStyle(_pdf_table_style(font, "#007332"))
    elements.extend([metric_table, Spacer(1, 14)])

    header_style = ParagraphStyle(
        "ReportHeaderCell",
        parent=cell_style,
        fontSize=8.5,
        leading=10,
    )
    story_rows = [
        [
            Paragraph(f"<b>{_escape_pdf(h, ascii_only=ascii_only)}</b>", header_style)
            for h in PDF_STORY_HEADERS
        ]
    ]
    for row in _story_table_rows(payload)[1:]:
        title, status, points, compliance, reopen = row
        story_rows.append(
            [
                Paragraph(_escape_pdf(title, ascii_only=ascii_only), cell_style),
                Paragraph(_escape_pdf(status, ascii_only=ascii_only), cell_style),
                Paragraph(_escape_pdf(points, ascii_only=ascii_only), cell_style),
                Paragraph(_escape_pdf(compliance, ascii_only=ascii_only), cell_style),
                Paragraph(_escape_pdf(reopen, ascii_only=ascii_only), cell_style),
            ]
        )
    width_fracs = (0.40, 0.14, 0.10, 0.18, 0.18)
    stories_table = Table(
        story_rows,
        colWidths=[usable_width * frac for frac in width_fracs],
        repeatRows=1,
    )
    stories_table.setStyle(_pdf_table_style(font, "#7FB536"))
    elements.extend(
        [
            Paragraph("<b>Historial</b>", body_style),
            Spacer(1, 6),
            stories_table,
        ]
    )
    doc.build(elements)
    return buffer.getvalue()


def parse_format(value: str | None) -> ReportFormat:
    normalized = (value or "json").strip().lower()
    if normalized not in ("json", "csv", "xlsx", "pdf"):
        raise HTTPException(
            status_code=400,
            detail="Formato invalido. Use json, csv, xlsx o pdf.",
        )
    return normalized  # type: ignore[return-value]