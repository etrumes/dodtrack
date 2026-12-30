# -*- coding: utf-8 -*-
from .db import get_conn, init_db, new_id
from .security import hash_password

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

SPRINT_ONE = (
    "Registrar verificación de DoD",
    "Bloquear cierre incompleto",
    "Mostrar métricas del sprint",
    "Exportar reporte de calidad",
)

SPRINT_TWO = (
    "Autenticar usuarios por rol",
    "Crear proyecto con tres roles",
    "Definir la DoD del proyecto",
    "Registrar criterios de aceptación",
    "Consultar tablero de métricas",
    "Reabrir historia con retrabajo",
    "Negar DoD al desarrollador",
    "Medir tiempo de verificación",
)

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


def _insert_stories(conn, sprint_id: str, titles):
    for title in titles:
        story_id = new_id()
        conn.execute(
            """
            INSERT INTO stories (id, sprint_id, title, points, status, reopen_count, ever_closed)
            VALUES (?, ?, ?, ?, ?, 0, 0)
            """,
            (story_id, sprint_id, title, 3, "in_progress"),
        )
        conn.execute(
            """
            INSERT INTO acceptance_criteria (id, story_id, description, mandatory)
            VALUES (?, ?, ?, ?)
            """,
            (new_id(), story_id, f"Criterio funcional verificable para {title}", 1),
        )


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
            (project_id, "Portal interno DoDTrack", "active"),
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

        sprint_one = new_id()
        conn.execute(
            "INSERT INTO sprints (id, project_id, name, status) VALUES (?, ?, ?, ?)",
            (sprint_one, project_id, "Sprint piloto 1", "open"),
        )
        _insert_stories(conn, sprint_one, SPRINT_ONE)

        sprint_two = new_id()
        conn.execute(
            "INSERT INTO sprints (id, project_id, name, status) VALUES (?, ?, ?, ?)",
            (sprint_two, project_id, "Sprint piloto 2", "open"),
        )
        _insert_stories(conn, sprint_two, SPRINT_TWO)
