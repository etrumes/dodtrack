# -*- coding: utf-8 -*-
import time
from pathlib import Path
from typing import Literal

from fastapi import Body, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .db import get_conn, init_db, new_id, rows_to_list
from .security import (
    create_session,
    current_user,
    delete_session,
    hash_password,
    require_roles,
    security,
    verify_password,
)
from .report_export import build_report_payload, export_report_response, parse_format
from .report_history import (
    get_history_payload,
    list_report_history,
    save_report_history,
    search_project_sprints,
)
from .sprint_meta import next_sprint_sequence, parse_sprint_number
from .seed import seed_demo_data, sync_demo_report_history, sync_demo_sprint_scenarios
from .services import (
    assert_can_close,
    get_project_or_404,
    get_sprint_or_404,
    get_story_or_404,
    pending_items,
    project_board_bundle,
    project_id_for_story,
    require_project_access,
    role_board,
    sprint_detail_bundle,
    sprint_metrics,
    story_checklist,
    story_compliance,
    story_dod_compliance,
    utc_now,
    verification_map,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "web"
ALLOWED_ROLES = {"admin", "scrum_master", "developer", "product_owner"}
PROJECT_ROLES = {"scrum_master", "developer", "product_owner"}

app = FastAPI(title="DoDTrack", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginBody(BaseModel):
    email: str
    password: str


class UserBody(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    email: str
    password: str = Field(min_length=6, max_length=80)
    role: str


class MemberBody(BaseModel):
    user_id: str
    role: str


class ProjectBody(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    members: list[MemberBody] = Field(default_factory=list)


class DodItemBody(BaseModel):
    description: str
    mandatory: bool = True
    iso_characteristic: str


class DodListBody(BaseModel):
    items: list[DodItemBody]


class SprintBody(BaseModel):
    name: str = Field(min_length=3, max_length=120)


class StoryBody(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    points: int = 3
    acceptance_criteria: list[str] = Field(default_factory=list)


class VerifyBody(BaseModel):
    target_type: Literal["dod", "acceptance"]
    target_id: str
    result: bool
    evidence: str = Field(min_length=3, max_length=500)


class ReopenBody(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    hours: float = 1.0


@app.on_event("startup")
def startup():
    init_db()
    seed_demo_data()
    sync_demo_sprint_scenarios()
    sync_demo_report_history()


@app.get("/api/health")
def health():
    return {"ok": True, "service": "DoDTrack"}


@app.post("/api/auth/login")
def login(body: LoginBody):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (body.email,)).fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            raise HTTPException(status_code=401, detail="Credenciales inválidas")
        user = dict(row)
        token = create_session(user["id"])
    public = {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }
    return {"token": token, "user": public, "board": role_board(user["role"])}


@app.post("/api/auth/logout")
def logout(credentials=Depends(security)):
    token = credentials.credentials if credentials else None
    delete_session(token)
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    with get_conn() as conn:
        if user["role"] == "admin":
            projects = rows_to_list(conn.execute("SELECT id, name, status FROM projects ORDER BY name").fetchall())
            for project in projects:
                project["project_role"] = "admin"
        else:
            projects = rows_to_list(
                conn.execute(
                    """
                    SELECT p.id, p.name, p.status, pm.role AS project_role
                    FROM projects p
                    JOIN project_members pm ON pm.project_id = p.id
                    WHERE pm.user_id = ?
                    ORDER BY p.name
                    """,
                    (user["id"],),
                ).fetchall()
            )
    return {"user": user, "projects": projects, "board": role_board(user["role"])}


@app.get("/api/users")
def list_users(user=Depends(require_roles("scrum_master", "admin"))):
    with get_conn() as conn:
        rows = rows_to_list(
            conn.execute("SELECT id, name, email, role FROM users ORDER BY name").fetchall()
        )
    return rows


@app.post("/api/users")
def create_user(body: UserBody, user=Depends(require_roles("admin"))):
    if body.role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Rol no válido")
    user_id = new_id()
    with get_conn() as conn:
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (body.email,)).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="El correo ya está registrado")
        conn.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, body.name, body.email, hash_password(body.password), body.role),
        )
    return {"id": user_id, "name": body.name, "email": body.email, "role": body.role}


@app.get("/api/projects")
def list_projects(user=Depends(current_user)):
    with get_conn() as conn:
        if user["role"] == "admin":
            rows = rows_to_list(conn.execute("SELECT * FROM projects ORDER BY name").fetchall())
        else:
            rows = rows_to_list(
                conn.execute(
                    """
                    SELECT p.* FROM projects p
                    JOIN project_members pm ON pm.project_id = p.id
                    WHERE pm.user_id = ?
                    ORDER BY p.name
                    """,
                    (user["id"],),
                ).fetchall()
            )
    return rows


@app.post("/api/projects")
def create_project(body: ProjectBody, user=Depends(require_roles("scrum_master", "admin"))):
    members = list(body.members)
    if user["role"] == "scrum_master" and not any(item.user_id == user["id"] for item in members):
        members.append(MemberBody(user_id=user["id"], role="scrum_master"))
    roles = {item.role for item in members}
    if not PROJECT_ROLES.issubset(roles):
        raise HTTPException(
            status_code=400,
            detail="El proyecto debe asignar Scrum Master, desarrollador y Product Owner",
        )
    project_id = new_id()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO projects (id, name, status) VALUES (?, ?, 'active')",
            (project_id, body.name),
        )
        seen = set()
        for member in members:
            if member.role not in PROJECT_ROLES:
                raise HTTPException(status_code=400, detail="Rol de proyecto no válido")
            if member.user_id in seen:
                continue
            seen.add(member.user_id)
            exists = conn.execute("SELECT id FROM users WHERE id = ?", (member.user_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Usuario no encontrado")
            conn.execute(
                """
                INSERT INTO project_members (project_id, user_id, role)
                VALUES (?, ?, ?)
                """,
                (project_id, member.user_id, member.role),
            )
    return {"id": project_id, "name": body.name}


@app.get("/api/projects/{project_id}")
def project_detail(project_id: str, user=Depends(current_user)):
    with get_conn() as conn:
        project = get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        dod = rows_to_list(
            conn.execute(
                "SELECT * FROM dod_criteria WHERE project_id = ? ORDER BY description",
                (project_id,),
            ).fetchall()
        )
        sprints = rows_to_list(
            conn.execute(
                """
                SELECT * FROM sprints
                WHERE project_id = ?
                ORDER BY sequence_number ASC, name ASC
                """,
                (project_id,),
            ).fetchall()
        )
        members = rows_to_list(
            conn.execute(
                """
                SELECT u.id, u.name, u.email, pm.role AS project_role
                FROM project_members pm
                JOIN users u ON u.id = pm.user_id
                WHERE pm.project_id = ?
                ORDER BY u.name
                """,
                (project_id,),
            ).fetchall()
        )
    return {"project": project, "dod": dod, "sprints": sprints, "members": members}


@app.put("/api/projects/{project_id}/dod")
def define_dod(
    project_id: str,
    body: DodListBody,
    user=Depends(require_roles("scrum_master", "admin")),
):
    if len(body.items) < 1:
        raise HTTPException(status_code=400, detail="La DoD debe tener al menos un ítem")
    with get_conn() as conn:
        get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        conn.execute("DELETE FROM dod_criteria WHERE project_id = ?", (project_id,))
        created = []
        for item in body.items:
            if not item.iso_characteristic.strip():
                raise HTTPException(status_code=400, detail="Cada ítem de DoD requiere característica ISO")
            cid = new_id()
            conn.execute(
                """
                INSERT INTO dod_criteria
                (id, project_id, description, mandatory, iso_characteristic)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    project_id,
                    item.description,
                    1 if item.mandatory else 0,
                    item.iso_characteristic,
                ),
            )
            created.append(cid)
    return {"project_id": project_id, "created": len(created)}


@app.post("/api/projects/{project_id}/sprints")
def create_sprint(
    project_id: str,
    body: SprintBody,
    user=Depends(require_roles("scrum_master", "admin")),
):
    sprint_id = new_id()
    with get_conn() as conn:
        get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        seq = parse_sprint_number(body.name) or next_sprint_sequence(conn, project_id)
        conn.execute(
            """
            INSERT INTO sprints
            (id, project_id, name, status, sequence_number, created_at, created_by_user_id)
            VALUES (?, ?, ?, 'open', ?, ?, ?)
            """,
            (sprint_id, project_id, body.name, seq, utc_now(), user["id"]),
        )
    return {"id": sprint_id, "name": body.name, "sequence_number": seq}


@app.get("/api/sprints/{sprint_id}")
def sprint_detail(sprint_id: str, user=Depends(current_user)):
    with get_conn() as conn:
        sprint = get_sprint_or_404(conn, sprint_id)
        require_project_access(conn, user, sprint["project_id"])
        return sprint_detail_bundle(conn, sprint_id)


@app.get("/api/projects/{project_id}/board")
def project_board(
    project_id: str,
    older_page: int = Query(1, ge=1),
    older_limit: int = Query(1, ge=1, le=10),
    older_sprint_id: str | None = Query(None),
    user=Depends(current_user),
):
    with get_conn() as conn:
        get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        return project_board_bundle(
            conn,
            project_id,
            older_page=older_page,
            older_limit=older_limit,
            older_sprint_id=older_sprint_id,
        )


@app.post("/api/sprints/{sprint_id}/stories")
def create_story(
    sprint_id: str,
    body: StoryBody,
    user=Depends(require_roles("developer", "scrum_master", "admin")),
):
    story_id = new_id()
    with get_conn() as conn:
        sprint = get_sprint_or_404(conn, sprint_id)
        require_project_access(conn, user, sprint["project_id"])
        if sprint["status"] != "open":
            raise HTTPException(status_code=409, detail="El sprint no está abierto")
        conn.execute(
            """
            INSERT INTO stories (id, sprint_id, title, points, status, reopen_count, ever_closed)
            VALUES (?, ?, ?, ?, 'in_progress', 0, 0)
            """,
            (story_id, sprint_id, body.title, body.points),
        )
        for text in body.acceptance_criteria or [f"Criterio funcional para {body.title}"]:
            conn.execute(
                """
                INSERT INTO acceptance_criteria (id, story_id, description, mandatory)
                VALUES (?, ?, ?, 1)
                """,
                (new_id(), story_id, text),
            )
    return {"id": story_id}


@app.post("/api/stories/{story_id}/acceptance")
def add_acceptance(
    story_id: str,
    description: str = Body(..., embed=True),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    with get_conn() as conn:
        get_story_or_404(conn, story_id)
        require_project_access(conn, user, project_id_for_story(conn, story_id))
        cid = new_id()
        conn.execute(
            """
            INSERT INTO acceptance_criteria (id, story_id, description, mandatory)
            VALUES (?, ?, ?, 1)
            """,
            (cid, story_id, description),
        )
    return {"id": cid}


@app.post("/api/stories/{story_id}/verify")
def verify_item(
    story_id: str,
    body: VerifyBody,
    user=Depends(require_roles("developer", "scrum_master", "admin")),
):
    started = time.perf_counter()
    with get_conn() as conn:
        story = get_story_or_404(conn, story_id)
        require_project_access(conn, user, project_id_for_story(conn, story_id))
        if story["status"] == "closed":
            raise HTTPException(status_code=409, detail="La historia cerrada no admite verificación")
        if body.target_type == "dod":
            row = conn.execute(
                "SELECT id FROM dod_criteria WHERE id = ?", (body.target_id,)
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT id FROM acceptance_criteria WHERE id = ? AND story_id = ?",
                (body.target_id, story_id),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ítem no encontrado")
        latency_ms = int((time.perf_counter() - started) * 1000)
        vid = new_id()
        conn.execute(
            """
            INSERT INTO verifications
            (id, story_id, target_type, target_id, result, evidence, created_at, latency_ms)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(story_id, target_type, target_id) DO UPDATE SET
                result = excluded.result,
                evidence = excluded.evidence,
                created_at = excluded.created_at,
                latency_ms = excluded.latency_ms
            """,
            (
                vid,
                story_id,
                body.target_type,
                body.target_id,
                1 if body.result else 0,
                body.evidence.strip(),
                utc_now(),
                latency_ms,
            ),
        )
        compliance = story_dod_compliance(conn, story_id)
    return {"story_id": story_id, "latency_ms": latency_ms, "compliance": compliance}


@app.post("/api/stories/{story_id}/close")
def close_story(
    story_id: str,
    user=Depends(require_roles("developer", "scrum_master", "admin")),
):
    with get_conn() as conn:
        story = get_story_or_404(conn, story_id)
        require_project_access(conn, user, project_id_for_story(conn, story_id))
        assert_can_close(conn, story_id)
        conn.execute(
            "UPDATE stories SET status = 'closed', ever_closed = 1, work_registered = 1 WHERE id = ?",
            (story_id,),
        )
        sprint = get_sprint_or_404(conn, story["sprint_id"])
        payload = build_report_payload(conn, story["sprint_id"])
        save_report_history(
            conn,
            project_id=sprint["project_id"],
            sprint_id=story["sprint_id"],
            user_id=user["id"],
            fmt="json",
            payload=payload,
            source="auto_close",
        )
        metrics = sprint_metrics(conn, story["sprint_id"])
    return {"story_id": story_id, "status": "closed", "metrics": metrics}


@app.post("/api/stories/{story_id}/register-work")
def register_work(
    story_id: str,
    user=Depends(require_roles("developer", "scrum_master", "admin")),
):
    with get_conn() as conn:
        story = get_story_or_404(conn, story_id)
        project_id = project_id_for_story(conn, story_id)
        require_project_access(conn, user, project_id)
        if story["status"] == "closed":
            raise HTTPException(status_code=409, detail="La historia ya está cerrada")
        conn.execute(
            "UPDATE stories SET work_registered = 1 WHERE id = ?",
            (story_id,),
        )
        sprint = get_sprint_or_404(conn, story["sprint_id"])
        payload = build_report_payload(conn, story["sprint_id"])
        history_id = save_report_history(
            conn,
            project_id=project_id,
            sprint_id=story["sprint_id"],
            user_id=user["id"],
            fmt="json",
            payload=payload,
            source="register_work",
        )
        metrics = sprint_metrics(conn, story["sprint_id"])
    return {
        "story_id": story_id,
        "history_id": history_id,
        "work_registered": True,
        "metrics": metrics,
    }


@app.post("/api/stories/{story_id}/reopen")
def reopen_story(
    story_id: str,
    body: ReopenBody,
    user=Depends(require_roles("developer", "scrum_master", "admin")),
):
    with get_conn() as conn:
        story = get_story_or_404(conn, story_id)
        require_project_access(conn, user, project_id_for_story(conn, story_id))
        if story["status"] != "closed":
            raise HTTPException(status_code=409, detail="La historia no está cerrada")
        conn.execute(
            """
            UPDATE stories
            SET status = 'in_progress', reopen_count = reopen_count + 1, ever_closed = 1
            WHERE id = ?
            """,
            (story_id,),
        )
        conn.execute(
            """
            INSERT INTO rework_events (id, story_id, reason, hours, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (new_id(), story_id, body.reason, body.hours, utc_now()),
        )
        metrics = sprint_metrics(conn, story["sprint_id"])
    return {"story_id": story_id, "status": "in_progress", "metrics": metrics}


@app.get("/api/sprints/{sprint_id}/metrics")
def metrics(sprint_id: str, user=Depends(current_user)):
    with get_conn() as conn:
        sprint = get_sprint_or_404(conn, sprint_id)
        require_project_access(conn, user, sprint["project_id"])
        data = sprint_metrics(conn, sprint_id)
    return data


@app.get("/api/sprints/{sprint_id}/report")
def export_report(
    sprint_id: str,
    format: str = Query("json", description="json, csv, xlsx o pdf"),
    archive: bool = Query(True, description="Guardar copia en el historial del proyecto"),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    fmt = parse_format(format)
    with get_conn() as conn:
        sprint = get_sprint_or_404(conn, sprint_id)
        require_project_access(conn, user, sprint["project_id"])
        payload = build_report_payload(conn, sprint_id)
        if archive:
            save_report_history(
                conn,
                project_id=sprint["project_id"],
                sprint_id=sprint_id,
                user_id=user["id"],
                fmt=fmt,
                payload=payload,
                source="export",
            )
    return export_report_response(payload, fmt)


@app.post("/api/sprints/{sprint_id}/report/archive")
def archive_report(
    sprint_id: str,
    format: str = Query("json", description="json, csv, xlsx o pdf"),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    fmt = parse_format(format)
    with get_conn() as conn:
        sprint = get_sprint_or_404(conn, sprint_id)
        require_project_access(conn, user, sprint["project_id"])
        payload = build_report_payload(conn, sprint_id)
        history_id = save_report_history(
            conn,
            project_id=sprint["project_id"],
            sprint_id=sprint_id,
            user_id=user["id"],
            fmt=fmt,
            payload=payload,
            source="manual",
        )
    return {"id": history_id, "sprint_id": sprint_id, "format": fmt}


@app.get("/api/projects/{project_id}/report-history")
def project_report_history(
    project_id: str,
    sprint_id: str | None = Query(None),
    sprint_number: int | None = Query(None, ge=1, description="Número de sprint, p. ej. 210"),
    q: str | None = Query(None, description="Nombre, número, palabra clave o formato"),
    date_from: str | None = Query(None, description="Fecha inicial (YYYY-MM-DD)"),
    date_to: str | None = Query(None, description="Fecha final (YYYY-MM-DD)"),
    user_q: str | None = Query(None, description="Usuario del reporte o creador del sprint"),
    sprint_status: str | None = Query(
        None,
        description="Filtrar por sprint abierto (open) o cerrado (closed)",
    ),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    status_filter = sprint_status if sprint_status in ("open", "closed") else None
    with get_conn() as conn:
        get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        return list_report_history(
            conn,
            project_id,
            sprint_id=sprint_id,
            sprint_number=sprint_number,
            q=q,
            date_from=date_from,
            date_to=date_to,
            user_q=user_q,
            sprint_status=status_filter,
            page=page,
            limit=limit,
        )


@app.get("/api/projects/{project_id}/sprints/search")
def search_sprints(
    project_id: str,
    sprint_number: int | None = Query(None, ge=1),
    q: str | None = Query(None, min_length=1),
    limit: int = Query(25, ge=1, le=50),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    if sprint_number is None and not q:
        raise HTTPException(status_code=400, detail="Indique q o sprint_number")
    with get_conn() as conn:
        get_project_or_404(conn, project_id)
        require_project_access(conn, user, project_id)
        items = search_project_sprints(
            conn,
            project_id,
            q=q,
            sprint_number=sprint_number,
            limit=limit,
        )
    return {"project_id": project_id, "sprints": items}


@app.get("/api/report-history/{history_id}/download")
def download_report_history(
    history_id: str,
    format: str | None = Query(None, description="Sobrescribe el formato archivado"),
    user=Depends(require_roles("product_owner", "scrum_master", "admin")),
):
    with get_conn() as conn:
        payload = get_history_payload(conn, history_id)
        row = conn.execute(
            "SELECT project_id, format FROM report_history WHERE id = ?",
            (history_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Entrada de historial no encontrada")
        require_project_access(conn, user, row["project_id"])
        fmt = parse_format(format or row["format"])
    return export_report_response(payload, fmt)


BUILD_LABEL = "2026-12-30-segunda-entrega"


@app.get("/api/build")
def build_info():
    return {"label": BUILD_LABEL, "app": app.version}


@app.get("/")
def index():
    return FileResponse(
        FRONTEND_DIR / "index.html",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )


app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")
