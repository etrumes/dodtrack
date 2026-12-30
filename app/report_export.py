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
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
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
    writer = csv.writer(buffer)
    writer.writerow(["DoDTrack — Reporte de sprint"])
    writer.writerow(["Proyecto", payload["project"]["name"]])
    writer.writerow(["Sprint", payload["sprint"]["name"]])
    writer.writerow(["Exportado", payload["exported_at"]])
    writer.writerow([])
    writer.writerow(["Métrica", "Valor"])
    metrics = payload["metrics"]
    writer.writerow(["Cumplimiento DoD (%)", metrics["cumplimientoDoD"]])
    writer.writerow(["Tasa de retrabajo (%)", metrics["tasaRetrabajo"]])
    writer.writerow(["Historias cerradas", metrics["historiasCerradas"]])
    writer.writerow(["Historias reabiertas", metrics["historiasReabiertas"]])
    writer.writerow(["Historias totales", metrics["historiasTotal"]])
    writer.writerow(["Tiempo verificación (ms)", metrics["tiempoVerificacionMs"]])
    writer.writerow([])
    writer.writerow(
        [
            "Historia",
            "Estado",
            "Puntos",
            "Cumplimiento DoD (%)",
            "Reaperturas",
        ]
    )
    for story in payload["stories"]:
        writer.writerow(
            [
                story["title"],
                story["status"],
                story.get("points", ""),
                story.get("compliance", 0),
                story.get("reopen_count", 0),
            ]
        )
    return buffer.getvalue()


def render_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    summary = wb.active
    summary.title = "Resumen"
    bold = Font(bold=True)
    summary["A1"] = "DoDTrack — Reporte de sprint"
    summary["A1"].font = bold
    summary["A3"] = "Proyecto"
    summary["B3"] = payload["project"]["name"]
    summary["A4"] = "Sprint"
    summary["B4"] = payload["sprint"]["name"]
    summary["A5"] = "Exportado"
    summary["B5"] = payload["exported_at"]
    summary["A7"] = "Métrica"
    summary["B7"] = "Valor"
    summary["A7"].font = bold
    summary["B7"].font = bold
    metrics = payload["metrics"]
    rows = [
        ("Cumplimiento DoD (%)", metrics["cumplimientoDoD"]),
        ("Tasa de retrabajo (%)", metrics["tasaRetrabajo"]),
        ("Historias cerradas", metrics["historiasCerradas"]),
        ("Historias reabiertas", metrics["historiasReabiertas"]),
        ("Historias totales", metrics["historiasTotal"]),
        ("Tiempo verificación (ms)", metrics["tiempoVerificacionMs"]),
    ]
    row_idx = 8
    for label, value in rows:
        summary[f"A{row_idx}"] = label
        summary[f"B{row_idx}"] = value
        row_idx += 1

    stories_sheet = wb.create_sheet("Historias")
    headers = [
        "Historia",
        "Estado",
        "Puntos",
        "Cumplimiento DoD (%)",
        "Reaperturas",
    ]
    for col, header in enumerate(headers, start=1):
        cell = stories_sheet.cell(row=1, column=col, value=header)
        cell.font = bold
    for idx, story in enumerate(payload["stories"], start=2):
        stories_sheet.cell(row=idx, column=1, value=story["title"])
        stories_sheet.cell(row=idx, column=2, value=story["status"])
        stories_sheet.cell(row=idx, column=3, value=story.get("points", 0))
        stories_sheet.cell(row=idx, column=4, value=story.get("compliance", 0))
        stories_sheet.cell(row=idx, column=5, value=story.get("reopen_count", 0))

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _register_pdf_font() -> str:
    candidates = (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    )
    for path in candidates:
        if path.exists():
            pdfmetrics.registerFont(TTFont("DoDTrack", str(path)))
            return "DoDTrack"
    return "Helvetica"


def render_pdf(payload: dict) -> bytes:
    font = _register_pdf_font()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="DoDTrack reporte")
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    title_style.fontName = font
    body_style = styles["Normal"]
    body_style.fontName = font

    elements = [
        Paragraph("DoDTrack — Reporte de sprint", title_style),
        Spacer(1, 8),
        Paragraph(f"<b>Proyecto:</b> {payload['project']['name']}", body_style),
        Paragraph(f"<b>Sprint:</b> {payload['sprint']['name']}", body_style),
        Paragraph(f"<b>Exportado:</b> {payload['exported_at']}", body_style),
        Spacer(1, 12),
    ]

    metrics = payload["metrics"]
    metric_data = [
        ["Métrica", "Valor"],
        ["Cumplimiento DoD (%)", str(metrics["cumplimientoDoD"])],
        ["Tasa de retrabajo (%)", str(metrics["tasaRetrabajo"])],
        ["Historias cerradas", str(metrics["historiasCerradas"])],
        ["Historias reabiertas", str(metrics["historiasReabiertas"])],
        ["Historias totales", str(metrics["historiasTotal"])],
        ["Tiempo verificación (ms)", str(metrics["tiempoVerificacionMs"])],
    ]
    metric_table = Table(metric_data, colWidths=[240, 120])
    metric_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#007332")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f8ec")]),
            ]
        )
    )
    elements.extend([metric_table, Spacer(1, 16)])

    story_rows = [
        ["Historia", "Estado", "Puntos", "DoD %", "Reap."],
    ]
    for story in payload["stories"]:
        title_text = story["title"] or ""
        if len(title_text) > 56:
            title_text = title_text[:53] + "..."
        story_rows.append(
            [
                title_text,
                story["status"],
                str(story.get("points", "")),
                str(story.get("compliance", 0)),
                str(story.get("reopen_count", 0)),
            ]
        )
    stories_table = Table(story_rows, colWidths=[240, 56, 48, 48, 48], repeatRows=1)
    stories_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#7FB536")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, -1), font),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f8ec")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    elements.append(stories_table)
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