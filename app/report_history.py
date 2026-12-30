# -*- coding: utf-8 -*-
import json

from fastapi import HTTPException

from .db import dump_json, new_id, rows_to_list
from .services import utc_now


def save_report_history(
    conn,
    *,
    project_id: str,
    sprint_id: str,
    user_id: str,
    fmt: str,
    payload: dict,
    source: str = "export",
) -> str:
    history_id = new_id()
    metrics = payload.get("metrics") or {}
    conn.execute(
        """
        INSERT INTO report_history (
            id, project_id, sprint_id, user_id, format, sprint_name,
            cumplimiento_dod, tasa_retrabajo, payload_json, source, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            history_id,
            project_id,
            sprint_id,
            user_id,
            fmt,
            payload["sprint"].get("name", "Sprint"),
            metrics.get("cumplimientoDoD", 0),
            metrics.get("tasaRetrabajo", 0),
            dump_json(payload),
            source,
            utc_now(),
        ),
    )
    return history_id


def list_report_history(conn, project_id: str) -> list[dict]:
    rows = rows_to_list(
        conn.execute(
            """
            SELECT
                h.id,
                h.project_id,
                h.sprint_id,
                h.format,
                h.sprint_name,
                h.cumplimiento_dod,
                h.tasa_retrabajo,
                h.source,
                h.created_at,
                u.name AS user_name
            FROM report_history h
            JOIN users u ON u.id = h.user_id
            WHERE h.project_id = ?
            ORDER BY h.created_at DESC, h.sprint_name ASC
            """,
            (project_id,),
        ).fetchall()
    )
    return [
        {
            "id": row["id"],
            "project_id": row["project_id"],
            "sprint_id": row["sprint_id"],
            "format": row["format"],
            "sprint_name": row["sprint_name"],
            "cumplimientoDoD": row["cumplimiento_dod"],
            "tasaRetrabajo": row["tasa_retrabajo"],
            "source": row["source"],
            "created_at": row["created_at"],
            "user_name": row["user_name"],
        }
        for row in rows
    ]


def history_count_for_project(conn, project_id: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM report_history WHERE project_id = ?",
        (project_id,),
    ).fetchone()
    return int(row["c"])


def get_history_payload(conn, history_id: str) -> dict:
    row = conn.execute(
        "SELECT payload_json, project_id FROM report_history WHERE id = ?",
        (history_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Entrada de historial no encontrada")
    return json.loads(row["payload_json"])