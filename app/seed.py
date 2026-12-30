# -*- coding: utf-8 -*-
from __future__ import annotations

from .db import get_app_meta, get_conn, init_db, new_id, set_app_meta
from .security import hash_password
from .services import utc_now
from .sprint_meta import parse_sprint_number

DEMO_PROJECT_NAME = "Portal interno DoDTrack"

DOD_ITEMS = [
    ("La historia cumple sus criterios de aceptación", "Adecuación funcional", 1),
    ("Existen pruebas y el resultado está registrado", "Fiabilidad", 1),
    ("Otro desarrollador revisó el cambio", "Mantenibilidad", 1),
    ("No quedan defectos críticos abiertos", "Fiabilidad", 1),
    ("Se revisaron permisos y datos sensibles", "Seguridad", 1),
    ("La documentación de la historia está actualizada", "Mantenibilidad", 1),
    ("El cambio se integró en la rama acordada", "Compatibilidad", 0),
    ("El tiempo de la operación principal está medido", "Eficiencia de desempeño", 0),
]

# Cuentas demo: docente como Scrum Master; integrantes como desarrollador y PO.
DEMO_USERS = [
    ("Administrador del sistema", "admin@dodtrack.local", "admin123", "admin"),
    ("María Eugenia Soler Huertas", "scrum@dodtrack.local", "scrum123", "scrum_master"),
    ("María Daniela Morales Gutiérrez", "dev@dodtrack.local", "dev123", "developer"),
    ("Edwin Alonso Trujillo Mesa", "po@dodtrack.local", "po123", "product_owner"),
]

DEMO_PROFILES = {
    email: {"name": name, "role": role}
    for name, email, _password, role in DEMO_USERS
}

# Escenario demo: cumplimiento DoD medio por sprint ≈ 95.8 %, 75 %, 50 %, 47.2 % (~48 %).
# mandatory_dod_pass: ítems obligatorios de DoD verificados como cumplidos (de 6).
DEMO_SPRINT_SCENARIOS = [
    {
        "name": "Sprint 1 · Foundation & MVP",
        "status": "closed",
        "stories": [
            ("Autenticación por rol y sesión segura", 6, True, 0),
            ("Alta de proyecto y membresía Scrum", 6, True, 0),
            ("Catálogo de criterios DoD del proyecto", 6, True, 0),
            ("Onboarding y ayuda contextual", 5, False, 0),
        ],
    },
    {
        "name": "Sprint 2 · Definition of Done & quality gates",
        "status": "closed",
        "stories": [
            ("Checklist DoD por historia con evidencia", 6, True, 0),
            ("Bloqueo de cierre sin DoD completa", 6, True, 1),
            ("Verificación con latencia medible", 3, False, 0),
            ("Registro de criterios de aceptación", 3, False, 0),
        ],
    },
    {
        "name": "Sprint 3 · Metrics & flow efficiency",
        "status": "open",
        "stories": [
            ("Tablero de cumplimiento por sprint", 3, False, 0),
            ("Indicadores de retrabajo y reapertura", 3, False, 0),
            ("Velocidad y burn-down operativo", 3, False, 0),
            ("Alertas de historias estancadas", 3, False, 0),
        ],
    },
    {
        "name": "Sprint 4 · Release readiness & reporting",
        "status": "open",
        "stories": [
            ("Exportación de reporte ejecutivo (JSON/CSV)", 3, False, 0),
            ("Plantillas Excel y PDF para auditoría", 3, False, 0),
            ("Integración CI con validación DoD", 3, False, 0),
            ("Despliegue gestionado en entorno cloud", 3, False, 0),
            ("Hardening de secretos y variables", 3, False, 0),
            ("Runbook de rollback y monitoreo", 3, False, 0),
            ("Pruebas de humo post-despliegue", 3, False, 0),
            ("Capacitación del equipo en DoDTrack", 2, False, 0),
        ],
    },
]

# Primer sprint con historias de demo (tests de aceptación).
DEMO_SPRINT_WORKFLOW_NAME = DEMO_SPRINT_SCENARIOS[3]["name"]

# Versión del catálogo demo en PostgreSQL/SQLite; solo se re-siembra al subir esta versión.
DEMO_SPRINT_CATALOG_VERSION = "4"
APP_META_DEMO_SPRINT_CATALOG = "demo_sprint_catalog_version"
APP_META_DEMO_REPORT_HISTORY = "demo_report_history_seeded"


def _optional_dod_ids(conn, project_id: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT id FROM dod_criteria
        WHERE project_id = ? AND mandatory = 0
        ORDER BY description
        """,
        (project_id,),
    ).fetchall()
    return [row["id"] for row in rows]


def _mandatory_dod_ids(conn, project_id: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT id FROM dod_criteria
        WHERE project_id = ? AND mandatory = 1
        ORDER BY description
        """,
        (project_id,),
    ).fetchall()
    return [row["id"] for row in rows]


def _insert_story_bundle(
    conn,
    *,
    sprint_id: str,
    project_id: str,
    title: str,
    mandatory_dod_pass: int,
    closed: bool,
    reopen_count: int,
) -> None:
    story_id = new_id()
    ever_closed = 1 if closed or reopen_count > 0 else 0
    status = "closed" if closed else "in_progress"
    conn.execute(
        """
        INSERT INTO stories (id, sprint_id, title, points, status, reopen_count, ever_closed)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (story_id, sprint_id, title, 5, status, reopen_count, ever_closed),
    )
    acceptance_id = new_id()
    conn.execute(
        """
        INSERT INTO acceptance_criteria (id, story_id, description, mandatory)
        VALUES (?, ?, ?, ?)
        """,
        (acceptance_id, story_id, f"Criterio de aceptación verificable: {title}", 1),
    )

    dod_ids = _mandatory_dod_ids(conn, project_id)
    cap = min(max(mandatory_dod_pass, 0), len(dod_ids))
    now_ms = 120

    for index, dod_id in enumerate(dod_ids):
        if index < cap:
            conn.execute(
                """
                INSERT INTO verifications (
                    id, story_id, target_type, target_id, result, evidence,
                    created_at, latency_ms
                )
                VALUES (?, ?, 'dod', ?, 1, ?, ?, ?)
                """,
                (
                    new_id(),
                    story_id,
                    dod_id,
                    "Evidencia demo registrada en DoDTrack",
                    utc_now(),
                    now_ms,
                ),
            )

    if closed:
        for optional_id in _optional_dod_ids(conn, project_id):
            conn.execute(
                """
                INSERT INTO verifications (
                    id, story_id, target_type, target_id, result, evidence,
                    created_at, latency_ms
                )
                VALUES (?, ?, 'dod', ?, 1, ?, ?, ?)
                """,
                (
                    new_id(),
                    story_id,
                    optional_id,
                    "Ítem opcional verificado en revisión de cierre",
                    utc_now(),
                    now_ms,
                ),
            )
        conn.execute(
            """
            INSERT INTO verifications (
                id, story_id, target_type, target_id, result, evidence,
                created_at, latency_ms
            )
            VALUES (?, ?, 'acceptance', ?, 1, ?, ?, ?)
            """,
            (
                new_id(),
                story_id,
                acceptance_id,
                "Aceptación validada en entorno de prueba",
                utc_now(),
                now_ms,
            ),
        )

    if reopen_count > 0:
        for _ in range(reopen_count):
            conn.execute(
                """
                INSERT INTO rework_events (id, story_id, reason, hours, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    story_id,
                    "Reapertura por incumplimiento de DoD detectado en revisión",
                    1.5,
                    utc_now(),
                ),
            )


def _seed_demo_sprints(conn, project_id: str, creator_user_id: str | None = None) -> None:
    for scenario in DEMO_SPRINT_SCENARIOS:
        sprint_id = new_id()
        sequence = parse_sprint_number(scenario["name"])
        conn.execute(
            """
            INSERT INTO sprints
            (id, project_id, name, status, sequence_number, created_at, created_by_user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sprint_id,
                project_id,
                scenario["name"],
                scenario["status"],
                sequence,
                utc_now(),
                creator_user_id,
            ),
        )
        for title, dod_pass, closed, reopen_count in scenario["stories"]:
            _insert_story_bundle(
                conn,
                sprint_id=sprint_id,
                project_id=project_id,
                title=title,
                mandatory_dod_pass=dod_pass,
                closed=closed,
                reopen_count=reopen_count,
            )


def _delete_project_sprints(conn, project_id: str) -> None:
    conn.execute("DELETE FROM report_history WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM sprints WHERE project_id = ?", (project_id,))


def _seed_demo_report_history(conn, project_id: str, po_user_id: str) -> None:
    from .report_export import build_report_payload
    from .report_history import save_report_history

    conn.execute("DELETE FROM report_history WHERE project_id = ?", (project_id,))
    for scenario in DEMO_SPRINT_SCENARIOS:
        sprint = conn.execute(
            "SELECT id FROM sprints WHERE project_id = ? AND name = ?",
            (project_id, scenario["name"]),
        ).fetchone()
        if not sprint:
            continue
        payload = build_report_payload(conn, sprint["id"])
        save_report_history(
            conn,
            project_id=project_id,
            sprint_id=sprint["id"],
            user_id=po_user_id,
            fmt="pdf",
            payload=payload,
            source="diligencia_demo",
        )


def _expected_sprint_names() -> list[str]:
    return [item["name"] for item in DEMO_SPRINT_SCENARIOS]


def _list_demo_sprint_names(conn, project_id: str) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sprints WHERE project_id = ? ORDER BY name",
        (project_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def _mark_demo_sprint_catalog(conn) -> None:
    set_app_meta(conn, APP_META_DEMO_SPRINT_CATALOG, DEMO_SPRINT_CATALOG_VERSION)


def sync_demo_sprint_scenarios() -> None:
    """Aplica una sola vez el catálogo demo; luego persiste en la base relacional."""
    with get_conn() as conn:
        project = conn.execute(
            "SELECT id FROM projects WHERE name = ?",
            (DEMO_PROJECT_NAME,),
        ).fetchone()
        if not project:
            return
        project_id = project["id"]
        catalog_version = get_app_meta(conn, APP_META_DEMO_SPRINT_CATALOG)
        if catalog_version == DEMO_SPRINT_CATALOG_VERSION:
            return

        existing = _list_demo_sprint_names(conn, project_id)
        expected = _expected_sprint_names()
        if catalog_version is None and existing == expected:
            _mark_demo_sprint_catalog(conn)
            po = conn.execute(
                "SELECT id FROM users WHERE email = ?",
                ("po@dodtrack.local",),
            ).fetchone()
            if po and get_app_meta(conn, APP_META_DEMO_REPORT_HISTORY) != "1":
                _seed_demo_report_history(conn, project_id, po["id"])
                set_app_meta(conn, APP_META_DEMO_REPORT_HISTORY, "1")
            return

        dev = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("dev@dodtrack.local",),
        ).fetchone()
        if not dev:
            return

        po = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("po@dodtrack.local",),
        ).fetchone()
        scrum = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("scrum@dodtrack.local",),
        ).fetchone()
        _delete_project_sprints(conn, project_id)
        _seed_demo_sprints(conn, project_id, scrum["id"] if scrum else None)
        _mark_demo_sprint_catalog(conn)
        if po:
            _seed_demo_report_history(conn, project_id, po["id"])
            set_app_meta(conn, APP_META_DEMO_REPORT_HISTORY, "1")


def sync_demo_report_history() -> None:
    """Genera los cuatro reportes archivados del demo si aún no existen."""
    with get_conn() as conn:
        if get_app_meta(conn, APP_META_DEMO_REPORT_HISTORY) == "1":
            return
        project = conn.execute(
            "SELECT id FROM projects WHERE name = ?",
            (DEMO_PROJECT_NAME,),
        ).fetchone()
        if not project:
            return
        project_id = project["id"]
        if _list_demo_sprint_names(conn, project_id) != _expected_sprint_names():
            return
        po = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("po@dodtrack.local",),
        ).fetchone()
        if not po:
            return
        _seed_demo_report_history(conn, project_id, po["id"])
        set_app_meta(conn, APP_META_DEMO_REPORT_HISTORY, "1")


def sync_demo_user_names():
    """Actualiza nombre y rol de cuentas demo en bases ya sembradas."""
    with get_conn() as conn:
        for email, profile in DEMO_PROFILES.items():
            conn.execute(
                "UPDATE users SET name = ?, role = ? WHERE email = ?",
                (profile["name"], profile["role"], email),
            )
        conn.commit()


def seed_demo_data():
    init_db()
    sync_demo_user_names()
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
        if count:
            return

        user_ids = {}
        for name, email, password, role in DEMO_USERS:
            uid = new_id()
            user_ids[email] = uid
            conn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                (uid, name, email, hash_password(password), role),
            )

        project_id = new_id()
        conn.execute(
            "INSERT INTO projects (id, name, status) VALUES (?, ?, ?)",
            (project_id, DEMO_PROJECT_NAME, "active"),
        )
        member_map = {
            "scrum@dodtrack.local": "scrum_master",
            "dev@dodtrack.local": "developer",
            "po@dodtrack.local": "product_owner",
        }
        for email, role in member_map.items():
            conn.execute(
                """
                INSERT INTO project_members (project_id, user_id, role)
                VALUES (?, ?, ?)
                """,
                (project_id, user_ids[email], role),
            )

        for desc, iso, mandatory in DOD_ITEMS:
            conn.execute(
                """
                INSERT INTO dod_criteria (id, project_id, description, mandatory, iso_characteristic)
                VALUES (?, ?, ?, ?, ?)
                """,
                (new_id(), project_id, desc, mandatory, iso),
            )

        _seed_demo_sprints(conn, project_id, user_ids.get("scrum@dodtrack.local"))
        _mark_demo_sprint_catalog(conn)
        po_user = user_ids.get("po@dodtrack.local")
        if po_user:
            _seed_demo_report_history(conn, project_id, po_user)
            set_app_meta(conn, APP_META_DEMO_REPORT_HISTORY, "1")