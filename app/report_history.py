# -*- coding: utf-8 -*-
import json
import math

from fastapi import HTTPException

from .db import dump_json, new_id, rows_to_list, use_postgres
from .sprint_meta import parse_sprint_number
from .services import utc_now


def _history_row_dict(row: dict) -> dict:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "sprint_id": row["sprint_id"],
        "format": row["format"],
        "sprint_name": row["sprint_name"],
        "sprint_sequence": row.get("sprint_sequence"),
        "cumplimientoDoD": row["cumplimiento_dod"],
        "tasaRetrabajo": row["tasa_retrabajo"],
        "source": row["source"],
        "created_at": row["created_at"],
        "user_name": row["user_name"],
        "sprint_status": row.get("sprint_status"),
    }


def _sprint_sequence(conn, sprint_id: str, sprint_name: str) -> int | None:
    row = conn.execute(
        "SELECT sequence_number FROM sprints WHERE id = ?",
        (sprint_id,),
    ).fetchone()
    if row and row["sequence_number"] is not None:
        return int(row["sequence_number"])
    return parse_sprint_number(sprint_name)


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
    sprint_name = payload["sprint"].get("name", "Sprint")
    sprint_sequence = _sprint_sequence(conn, sprint_id, sprint_name)
    conn.execute(
        """
        INSERT INTO report_history (
            id, project_id, sprint_id, user_id, format, sprint_name,
            cumplimiento_dod, tasa_retrabajo, payload_json, source,
            sprint_sequence, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            history_id,
            project_id,
            sprint_id,
            user_id,
            fmt,
            sprint_name,
            metrics.get("cumplimientoDoD", 0),
            metrics.get("tasaRetrabajo", 0),
            dump_json(payload),
            source,
            sprint_sequence,
            utc_now(),
        ),
    )
    return history_id


def _date_start_iso(value: str) -> str:
    return f"{value.strip()[:10]}T00:00:00+00:00"


def _date_end_exclusive_iso(value: str) -> str:
    from datetime import date, datetime, timedelta, timezone

    parsed = date.fromisoformat(value.strip()[:10])
    end = datetime.combine(parsed + timedelta(days=1), datetime.min.time(), timezone.utc)
    return end.isoformat()


def list_report_history(
    conn,
    project_id: str,
    *,
    sprint_id: str | None = None,
    sprint_number: int | None = None,
    q: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    user_q: str | None = None,
    sprint_status: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> dict:
    page = max(page, 1)
    limit = min(max(limit, 1), 100)
    where = ["h.project_id = ?"]
    params: list = [project_id]

    if sprint_id:
        where.append("h.sprint_id = ?")
        params.append(sprint_id)
    if sprint_number is not None:
        where.append("h.sprint_sequence = ?")
        params.append(sprint_number)
    if q:
        term = f"%{q.strip()}%"
        where.append(
            """(
                h.sprint_name LIKE ?
                OR CAST(h.sprint_sequence AS TEXT) LIKE ?
                OR h.sprint_id LIKE ?
                OR h.source LIKE ?
                OR h.format LIKE ?
            )"""
        )
        params.extend([term, term, term, term, term])
    if date_from:
        where.append("h.created_at >= ?")
        params.append(_date_start_iso(date_from))
    if date_to:
        where.append("h.created_at < ?")
        params.append(_date_end_exclusive_iso(date_to))
    if user_q:
        user_term = f"%{user_q.strip()}%"
        where.append("(u.name LIKE ? OR creator.name LIKE ?)")
        params.extend([user_term, user_term])
    if sprint_status in ("open", "closed"):
        where.append("sp.status = ?")
        params.append(sprint_status)

    where_sql = " AND ".join(where)
    total_row = conn.execute(
        f"""
        SELECT COUNT(*) AS c
        FROM report_history h
        JOIN users u ON u.id = h.user_id
        LEFT JOIN sprints sp ON sp.id = h.sprint_id
        LEFT JOIN users creator ON creator.id = sp.created_by_user_id
        WHERE {where_sql}
        """,
        tuple(params),
    ).fetchone()
    total = int(total_row["c"])
    offset = (page - 1) * limit
    history_order = (
        "h.sprint_sequence DESC NULLS LAST, h.created_at DESC, h.sprint_name ASC"
        if use_postgres()
        else "h.sprint_sequence IS NULL, h.sprint_sequence DESC, h.created_at DESC, h.sprint_name ASC"
    )

    rows = rows_to_list(
        conn.execute(
            f"""
            SELECT
                h.id,
                h.project_id,
                h.sprint_id,
                h.format,
                h.sprint_name,
                h.sprint_sequence,
                h.cumplimiento_dod,
                h.tasa_retrabajo,
                h.source,
                h.created_at,
                u.name AS user_name,
                sp.status AS sprint_status
            FROM report_history h
            JOIN users u ON u.id = h.user_id
            LEFT JOIN sprints sp ON sp.id = h.sprint_id
            LEFT JOIN users creator ON creator.id = sp.created_by_user_id
            WHERE {where_sql}
            ORDER BY {history_order}
            LIMIT ? OFFSET ?
            """,
            tuple([*params, limit, offset]),
        ).fetchall()
    )
    pages = max(1, math.ceil(total / limit)) if total else 1
    return {
        "project_id": project_id,
        "entries": [_history_row_dict(row) for row in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


def search_project_sprints(
    conn,
    project_id: str,
    *,
    q: str | None = None,
    sprint_number: int | None = None,
    limit: int = 25,
) -> list[dict]:
    limit = min(max(limit, 1), 50)
    where = ["project_id = ?"]
    params: list = [project_id]
    if sprint_number is not None:
        where.append("sequence_number = ?")
        params.append(sprint_number)
    elif q:
        term = f"%{q.strip()}%"
        where.append("(name LIKE ? OR CAST(sequence_number AS TEXT) LIKE ?)")
        params.extend([term, term])
    sprint_order = (
        "sequence_number ASC NULLS LAST, name ASC"
        if use_postgres()
        else "sequence_number IS NULL, sequence_number ASC, name ASC"
    )
    rows = rows_to_list(
        conn.execute(
            f"""
            SELECT id, name, status, sequence_number
            FROM sprints
            WHERE {" AND ".join(where)}
            ORDER BY {sprint_order}
            LIMIT ?
            """,
            tuple([*params, limit]),
        ).fetchall()
    )
    return [
        {
            "id": row["id"],
            "name": row["name"],
            "status": row["status"],
            "sequence_number": row.get("sequence_number"),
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