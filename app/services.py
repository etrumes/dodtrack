# -*- coding: utf-8 -*-
import math
from datetime import datetime, timezone

from fastapi import HTTPException, status

from .db import row_to_dict, rows_to_list, use_postgres

ONBOARDING_STORY_TITLE = "Onboarding y ayuda contextual"

ROLE_BOARDS = {
    "admin": {
        "title": "Tablero de administración",
        "actions": ["users", "projects", "metrics", "report", "history"],
    },
    "scrum_master": {
        "title": "Tablero del Scrum Master",
        "actions": ["projects", "dod", "sprints", "metrics", "report", "history"],
    },
    "developer": {
        "title": "Tablero del desarrollador",
        "actions": ["stories", "verify", "close", "rework"],
    },
    "product_owner": {
        "title": "Tablero del Product Owner",
        "actions": ["acceptance", "metrics", "report", "history"],
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def role_board(role: str) -> dict:
    return ROLE_BOARDS.get(role, {"title": "Tablero", "actions": []})


def user_in_project(conn, project_id: str, user_id: str):
    return conn.execute(
        "SELECT * FROM project_members WHERE project_id = ? AND user_id = ?",
        (project_id, user_id),
    ).fetchone()


def require_project_access(conn, user, project_id: str):
    if user["role"] == "admin":
        return
    if not user_in_project(conn, project_id, user["id"]):
        raise HTTPException(status_code=403, detail="Permiso denegado")


def get_project_or_404(conn, project_id: str):
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return dict(row)


def get_sprint_or_404(conn, sprint_id: str):
    row = conn.execute("SELECT * FROM sprints WHERE id = ?", (sprint_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Sprint no encontrado")
    return dict(row)


def get_story_or_404(conn, story_id: str):
    row = conn.execute("SELECT * FROM stories WHERE id = ?", (story_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Historia no encontrada")
    return dict(row)


def project_id_for_story(conn, story_id: str) -> str:
    story = get_story_or_404(conn, story_id)
    sprint = get_sprint_or_404(conn, story["sprint_id"])
    return sprint["project_id"]


def dod_items(conn, project_id: str, mandatory_only: bool = False):
    sql = """
        SELECT id, description, mandatory, iso_characteristic
        FROM dod_criteria
        WHERE project_id = ?
    """
    params = [project_id]
    if mandatory_only:
        sql += " AND mandatory = 1"
    sql += " ORDER BY description"
    return rows_to_list(conn.execute(sql, tuple(params)).fetchall())


def acceptance_items(conn, story_id: str, mandatory_only: bool = False):
    sql = """
        SELECT id, description, mandatory
        FROM acceptance_criteria
        WHERE story_id = ?
    """
    if mandatory_only:
        sql += " AND mandatory = 1"
    return rows_to_list(conn.execute(sql, (story_id,)).fetchall())


def mandatory_targets(conn, story_id: str):
    story = get_story_or_404(conn, story_id)
    sprint = get_sprint_or_404(conn, story["sprint_id"])
    return (
        dod_items(conn, sprint["project_id"], mandatory_only=True),
        acceptance_items(conn, story_id, mandatory_only=True),
    )


def verification_map(conn, story_id: str):
    rows = conn.execute(
        "SELECT * FROM verifications WHERE story_id = ?",
        (story_id,),
    ).fetchall()
    out = {}
    for row in rows:
        item = dict(row)
        out[(item["target_type"], item["target_id"])] = item
    return out


def _ratio(ok: int, total: int) -> float:
    if total == 0:
        return 100.0
    return round((ok / total) * 100, 2)


def story_dod_compliance(conn, story_id: str) -> float:
    dod, _acceptance = mandatory_targets(conn, story_id)
    verified = verification_map(conn, story_id)
    ok = 0
    for item in dod:
        key = ("dod", item["id"])
        if key in verified and verified[key]["result"] == 1:
            ok += 1
    return _ratio(ok, len(dod))


def story_compliance(conn, story_id: str) -> float:
    dod, acceptance = mandatory_targets(conn, story_id)
    verified = verification_map(conn, story_id)
    ok = 0
    for item in dod:
        key = ("dod", item["id"])
        if key in verified and verified[key]["result"] == 1:
            ok += 1
    for item in acceptance:
        key = ("acceptance", item["id"])
        if key in verified and verified[key]["result"] == 1:
            ok += 1
    return _ratio(ok, len(dod) + len(acceptance))


def story_checklist(conn, story_id: str):
    story = get_story_or_404(conn, story_id)
    sprint = get_sprint_or_404(conn, story["sprint_id"])
    verified = verification_map(conn, story_id)
    items = []
    for item in dod_items(conn, sprint["project_id"], mandatory_only=False):
        key = ("dod", item["id"])
        record = verified.get(key)
        items.append(
            {
                "target_type": "dod",
                "target_id": item["id"],
                "description": item["description"],
                "iso_characteristic": item["iso_characteristic"],
                "mandatory": bool(item["mandatory"]),
                "verified": bool(record and record["result"] == 1),
                "result": None if not record else bool(record["result"]),
                "evidence": record["evidence"] if record else "",
            }
        )
    for item in acceptance_items(conn, story_id, mandatory_only=False):
        key = ("acceptance", item["id"])
        record = verified.get(key)
        items.append(
            {
                "target_type": "acceptance",
                "target_id": item["id"],
                "description": item["description"],
                "mandatory": bool(item["mandatory"]),
                "verified": bool(record and record["result"] == 1),
                "result": None if not record else bool(record["result"]),
                "evidence": record["evidence"] if record else "",
            }
        )
    return items


def pending_items(conn, story_id: str):
    dod, acceptance = mandatory_targets(conn, story_id)
    verified = verification_map(conn, story_id)
    pending = []
    for item in dod:
        key = ("dod", item["id"])
        if key not in verified or verified[key]["result"] != 1:
            pending.append(
                {
                    "target_type": "dod",
                    "target_id": item["id"],
                    "description": item["description"],
                }
            )
    for item in acceptance:
        key = ("acceptance", item["id"])
        if key not in verified or verified[key]["result"] != 1:
            pending.append(
                {
                    "target_type": "acceptance",
                    "target_id": item["id"],
                    "description": item["description"],
                }
            )
    return pending


def sprint_metrics(conn, sprint_id: str):
    stories = rows_to_list(
        conn.execute("SELECT * FROM stories WHERE sprint_id = ?", (sprint_id,)).fetchall()
    )
    closed_now = [s for s in stories if s["status"] == "closed"]
    closed_ever = [
        s for s in stories if s.get("ever_closed") or s["status"] == "closed" or s["reopen_count"] > 0
    ]
    reopened = [s for s in stories if s["reopen_count"] > 0]
    compliance_values = [story_dod_compliance(conn, s["id"]) for s in stories] if stories else [0]
    avg_compliance = round(sum(compliance_values) / len(compliance_values), 2) if stories else 0
    rework_rate = round((len(reopened) / len(closed_ever)) * 100, 2) if closed_ever else 0
    latencies = rows_to_list(
        conn.execute(
            """
            SELECT v.latency_ms
            FROM verifications v
            JOIN stories st ON st.id = v.story_id
            WHERE st.sprint_id = ?
            """,
            (sprint_id,),
        ).fetchall()
    )
    max_latency = max((item["latency_ms"] for item in latencies), default=0)
    return {
        "sprint_id": sprint_id,
        "cumplimientoDoD": avg_compliance,
        "tasaRetrabajo": rework_rate,
        "historiasCerradas": len(closed_now),
        "historiasCerradasAlgunaVez": len(closed_ever),
        "historiasTotal": len(stories),
        "historiasReabiertas": len(reopened),
        "tiempoVerificacionMs": max_latency,
    }


def _sprint_chronological_desc():
    if use_postgres():
        return "sequence_number DESC NULLS LAST, created_at DESC, name DESC"
    return "sequence_number DESC, created_at DESC, name DESC"


def enrich_story_row(conn, story: dict) -> dict:
    data = dict(story)
    data["compliance"] = story_dod_compliance(conn, data["id"])
    data["close_compliance"] = story_compliance(conn, data["id"])
    data["pending"] = pending_items(conn, data["id"])
    data["checklist"] = story_checklist(conn, data["id"])
    data["work_registered"] = bool(data.get("work_registered"))
    return data


def sprint_detail_bundle(conn, sprint_id: str) -> dict:
    sprint = get_sprint_or_404(conn, sprint_id)
    stories = rows_to_list(
        conn.execute(
            "SELECT * FROM stories WHERE sprint_id = ? ORDER BY title",
            (sprint_id,),
        ).fetchall()
    )
    stories = [enrich_story_row(conn, story) for story in stories]
    metrics = sprint_metrics(conn, sprint_id)
    return {"sprint": sprint, "stories": stories, "metrics": metrics}


def find_onboarding_story(conn, project_id: str) -> dict | None:
    row = conn.execute(
        """
        SELECT s.*
        FROM stories s
        JOIN sprints sp ON sp.id = s.sprint_id
        WHERE sp.project_id = ? AND s.title = ?
        LIMIT 1
        """,
        (project_id, ONBOARDING_STORY_TITLE),
    ).fetchone()
    if not row:
        return None
    return enrich_story_row(conn, row_to_dict(row))


def list_project_sprints_chronological(conn, project_id: str) -> list[dict]:
    order = _sprint_chronological_desc()
    return rows_to_list(
        conn.execute(
            f"""
            SELECT id, project_id, name, status, sequence_number, created_at, created_by_user_id
            FROM sprints
            WHERE project_id = ?
            ORDER BY {order}
            """,
            (project_id,),
        ).fetchall()
    )


def project_board_bundle(
    conn,
    project_id: str,
    *,
    older_page: int = 1,
    older_limit: int = 1,
    older_sprint_id: str | None = None,
) -> dict:
    onboarding = find_onboarding_story(conn, project_id)
    ordered = list_project_sprints_chronological(conn, project_id)
    recent_rows = ordered[:2]
    recent_sprints = [sprint_detail_bundle(conn, row["id"]) for row in recent_rows]

    older_rows = ordered[2:]
    older_total = len(older_rows)
    older_limit = min(max(older_limit, 1), 10)
    older_pages = max(1, math.ceil(older_total / older_limit) if older_total else 1)
    older_page = min(max(older_page, 1), older_pages)
    offset = (older_page - 1) * older_limit
    page_rows = older_rows[offset : offset + older_limit]

    chosen_id = older_sprint_id
    older_detail = None
    if page_rows:
        valid_ids = {row["id"] for row in page_rows}
        if not chosen_id or chosen_id not in valid_ids:
            chosen_id = page_rows[0]["id"]
        older_detail = sprint_detail_bundle(conn, chosen_id)

    return {
        "onboarding_story": onboarding,
        "recent_sprints": recent_sprints,
        "older_sprints": [
            {
                "id": row["id"],
                "name": row["name"],
                "status": row["status"],
                "sequence_number": row.get("sequence_number"),
                "created_at": row.get("created_at"),
            }
            for row in page_rows
        ],
        "older_sprint_detail": older_detail,
        "older_meta": {
            "total": older_total,
            "page": older_page,
            "pages": older_pages,
            "limit": older_limit,
            "selected_id": chosen_id,
        },
    }


def assert_can_close(conn, story_id: str):
    pending = pending_items(conn, story_id)
    if pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": "Cierre bloqueado: faltan ítems obligatorios por verificar",
                "pending": pending,
            },
        )


def public_user(row) -> dict:
    data = dict(row)
    data.pop("password_hash", None)
    return data
