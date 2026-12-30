# -*- coding: utf-8 -*-
from tests.conftest import login

DOD_ITEMS = [
    ("La historia cumple sus criterios de aceptación", "Adecuación funcional", True),
    ("Existen pruebas y el resultado está registrado", "Fiabilidad", True),
    ("Otro desarrollador revisó el cambio", "Mantenibilidad", True),
    ("No quedan defectos críticos abiertos", "Fiabilidad", True),
    ("Se revisaron permisos y datos sensibles", "Seguridad", True),
    ("La documentación de la historia está actualizada", "Mantenibilidad", True),
    ("El cambio se integró en la rama acordada", "Compatibilidad", False),
    ("El tiempo de la operación principal está medido", "Eficiencia de desempeño", False),
]


def auth_header(session: dict) -> dict:
    return {"Authorization": session["Authorization"]}


def test_ca00_demo_sprint_catalog_persists_with_target_compliance(client):
    from app.db import get_app_meta, get_conn
    from app.seed import (
        APP_META_DEMO_SPRINT_CATALOG,
        DEMO_PROJECT_NAME,
        DEMO_SPRINT_CATALOG_VERSION,
        DEMO_SPRINT_SCENARIOS,
    )

    with get_conn() as conn:
        stored = get_app_meta(conn, APP_META_DEMO_SPRINT_CATALOG)
        assert stored == DEMO_SPRINT_CATALOG_VERSION

    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    projects = client.get("/api/projects", headers=auth_header(scrum)).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    project = client.get(f"/api/projects/{project_id}", headers=auth_header(scrum)).json()
    sprint_names = {item["name"] for item in project["sprints"]}
    for scenario in DEMO_SPRINT_SCENARIOS:
        assert scenario["name"] in sprint_names

    targets = (95.83, 75.0, 50.0, 47.92)
    for scenario, expected in zip(DEMO_SPRINT_SCENARIOS, targets, strict=True):
        sprint_id = next(s["id"] for s in project["sprints"] if s["name"] == scenario["name"])
        metrics = client.get(f"/api/sprints/{sprint_id}/metrics", headers=auth_header(scrum)).json()
        assert metrics["cumplimientoDoD"] == expected


def test_ca01_login_opens_role_board(client):
    session = login(client, "scrum@dodtrack.local", "scrum123")
    me = client.get("/api/me", headers=auth_header(session))
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["role"] == "scrum_master"
    assert body["user"]["name"] == "María Eugenia Soler Huertas"
    assert body["board"]["title"]
    assert "dod" in body["board"]["actions"]


def test_demo_integrants_match_roles(client):
    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    users = client.get("/api/users", headers=auth_header(scrum)).json()
    by_email = {row["email"]: row for row in users}
    assert by_email["dev@dodtrack.local"]["name"] == "María Daniela Morales Gutiérrez"
    assert by_email["dev@dodtrack.local"]["role"] == "developer"
    assert by_email["po@dodtrack.local"]["name"] == "Edwin Alonso Trujillo Mesa"
    assert by_email["po@dodtrack.local"]["role"] == "product_owner"


def test_ca02_rejects_wrong_password(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "scrum@dodtrack.local", "password": "incorrecta"},
    )
    assert response.status_code == 401


def test_ca03_create_project_visible_to_three_roles(client):
    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    users = client.get("/api/users", headers=auth_header(scrum)).json()
    by_email = {row["email"]: row for row in users}
    created = client.post(
        "/api/projects",
        headers=auth_header(scrum),
        json={
            "name": "Proyecto aceptación CA-03",
            "members": [
                {"user_id": by_email["scrum@dodtrack.local"]["id"], "role": "scrum_master"},
                {"user_id": by_email["dev@dodtrack.local"]["id"], "role": "developer"},
                {"user_id": by_email["po@dodtrack.local"]["id"], "role": "product_owner"},
            ],
        },
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["id"]
    for email, password in (
        ("scrum@dodtrack.local", "scrum123"),
        ("dev@dodtrack.local", "dev123"),
        ("po@dodtrack.local", "po123"),
    ):
        session = login(client, email, password)
        projects = client.get("/api/projects", headers=auth_header(session)).json()
        assert any(item["id"] == project_id for item in projects)


def test_ca04_register_dod_eight_items_six_mandatory(client):
    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    projects = client.get("/api/projects", headers=auth_header(scrum)).json()
    project_id = next(
        item["id"] for item in projects if item["name"] == "Proyecto aceptación CA-03"
    )
    items = [
        {"description": desc, "iso_characteristic": iso, "mandatory": mandatory}
        for desc, iso, mandatory in DOD_ITEMS
    ]
    saved = client.put(
        f"/api/projects/{project_id}/dod",
        headers=auth_header(scrum),
        json={"items": items},
    )
    assert saved.status_code == 200, saved.text
    detail = client.get(f"/api/projects/{project_id}", headers=auth_header(scrum)).json()
    assert len(detail["dod"]) == 8
    assert sum(1 for item in detail["dod"] if item["mandatory"]) == 6


def test_ca05_create_sprint_and_four_stories(client):
    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    developer = login(client, "dev@dodtrack.local", "dev123")
    projects = client.get("/api/projects", headers=auth_header(scrum)).json()
    project_id = next(item["id"] for item in projects if item["name"] == "Portal interno DoDTrack")
    sprint = client.post(
        f"/api/projects/{project_id}/sprints",
        headers=auth_header(scrum),
        json={"name": "Sprint aceptación CA-05"},
    )
    assert sprint.status_code == 200, sprint.text
    sprint_id = sprint.json()["id"]
    for index in range(4):
        created = client.post(
            f"/api/sprints/{sprint_id}/stories",
            headers=auth_header(developer),
            json={
                "title": f"Historia CA-05 {index + 1}",
                "points": 2,
                "acceptance_criteria": [f"Criterio {index + 1}"],
            },
        )
        assert created.status_code == 200, created.text
    detail = client.get(f"/api/sprints/{sprint_id}", headers=auth_header(developer)).json()
    assert len(detail["stories"]) == 4


def _pilot_story(client, headers):
    from app.seed import DEMO_SPRINT_WORKFLOW_NAME, DEMO_PROJECT_NAME

    projects = client.get("/api/projects", headers=headers).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    project = client.get(f"/api/projects/{project_id}", headers=headers).json()
    sprint_id = next(
        item["id"] for item in project["sprints"] if item["name"] == DEMO_SPRINT_WORKFLOW_NAME
    )
    sprint = client.get(f"/api/sprints/{sprint_id}", headers=headers).json()
    story = next(item for item in sprint["stories"] if item["status"] != "closed")
    return sprint_id, story


def test_ca06_close_blocked_without_verification(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    _sprint_id, story = _pilot_story(client, auth_header(developer))
    closed = client.post(f"/api/stories/{story['id']}/close", headers=auth_header(developer))
    assert closed.status_code == 409


def test_ca07_verify_mandatory_and_close(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    _sprint_id, story = _pilot_story(client, auth_header(developer))
    for item in story["checklist"]:
        if not item.get("mandatory", True):
            continue
        verified = client.post(
            f"/api/stories/{story['id']}/verify",
            headers=auth_header(developer),
            json={
                "target_type": item["target_type"],
                "target_id": item["target_id"],
                "result": True,
                "evidence": "Evidencia CA-07",
            },
        )
        assert verified.status_code == 200, verified.text
        assert verified.json()["latency_ms"] <= 2000
    closed = client.post(f"/api/stories/{story['id']}/close", headers=auth_header(developer))
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"


def test_ca08_reopen_creates_rework(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    projects = client.get("/api/projects", headers=auth_header(developer)).json()
    project_id = next(item["id"] for item in projects if item["name"] == "Portal interno DoDTrack")
    project = client.get(f"/api/projects/{project_id}", headers=auth_header(developer)).json()
    from app.seed import DEMO_SPRINT_SCENARIOS

    sprint_two_name = DEMO_SPRINT_SCENARIOS[1]["name"]
    sprint_id = next(item["id"] for item in project["sprints"] if item["name"] == sprint_two_name)
    sprint = client.get(f"/api/sprints/{sprint_id}", headers=auth_header(developer)).json()
    story = next(item for item in sprint["stories"] if item["status"] == "closed")
    reopened = client.post(
        f"/api/stories/{story['id']}/reopen",
        headers=auth_header(developer),
        json={"reason": "No cumplía la DoD", "hours": 1.5},
    )
    assert reopened.status_code == 200, reopened.text
    metrics = client.get(f"/api/sprints/{sprint_id}/metrics", headers=auth_header(developer)).json()
    assert metrics["historiasReabiertas"] >= 1
    assert metrics["tasaRetrabajo"] > 0


def test_ca09_metrics_show_compliance_and_rework(client):
    scrum = login(client, "scrum@dodtrack.local", "scrum123")
    po = login(client, "po@dodtrack.local", "po123")
    projects = client.get("/api/projects", headers=auth_header(scrum)).json()
    project_id = next(item["id"] for item in projects if item["name"] == "Portal interno DoDTrack")
    project = client.get(f"/api/projects/{project_id}", headers=auth_header(scrum)).json()
    sprint_id = project["sprints"][0]["id"]
    for session in (scrum, po):
        metrics = client.get(f"/api/sprints/{sprint_id}/metrics", headers=auth_header(session))
        assert metrics.status_code == 200
        body = metrics.json()
        assert "cumplimientoDoD" in body
        assert "tasaRetrabajo" in body


def _pilot_sprint_id(client, session):
    projects = client.get("/api/projects", headers=auth_header(session)).json()
    project_id = next(item["id"] for item in projects if item["name"] == "Portal interno DoDTrack")
    project = client.get(f"/api/projects/{project_id}", headers=auth_header(session)).json()
    return project["sprints"][0]["id"]


def test_ca10_export_contains_both_metrics(client):
    po = login(client, "po@dodtrack.local", "po123")
    sprint_id = _pilot_sprint_id(client, po)
    report = client.get(f"/api/sprints/{sprint_id}/report", headers=auth_header(po))
    assert report.status_code == 200
    body = report.json()
    assert "cumplimientoDoD" in body["metrics"]
    assert "tasaRetrabajo" in body["metrics"]
    assert "project" in body


def test_demo_report_history_has_four_archived_sprints(client):
    from app.seed import DEMO_PROJECT_NAME, DEMO_SPRINT_SCENARIOS

    po = login(client, "po@dodtrack.local", "po123")
    projects = client.get("/api/projects", headers=auth_header(po)).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    history = client.get(
        f"/api/projects/{project_id}/report-history",
        headers=auth_header(po),
    )
    assert history.status_code == 200, history.text
    body = history.json()
    assert body["total"] >= len(DEMO_SPRINT_SCENARIOS)
    sprint_names = {entry["sprint_name"] for entry in body["entries"]}
    for scenario in DEMO_SPRINT_SCENARIOS:
        assert scenario["name"] in sprint_names

    filtered = client.get(
        f"/api/projects/{project_id}/report-history?sprint_number=1",
        headers=auth_header(po),
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] >= 1


def test_export_report_csv_xlsx_and_pdf(client):
    po = login(client, "po@dodtrack.local", "po123")
    sprint_id = _pilot_sprint_id(client, po)
    headers = auth_header(po)

    csv_resp = client.get(f"/api/sprints/{sprint_id}/report?format=csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers.get("content-type", "")
    assert "Cumplimiento DoD (%)" in csv_resp.text
    assert "En curso" in csv_resp.text or "Historias" in csv_resp.text

    xlsx_resp = client.get(f"/api/sprints/{sprint_id}/report?format=xlsx", headers=headers)
    assert xlsx_resp.status_code == 200
    assert xlsx_resp.content[:2] == b"PK"

    pdf_resp = client.get(f"/api/sprints/{sprint_id}/report?format=pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")


def test_ca11_developer_cannot_define_dod(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    projects = client.get("/api/projects", headers=auth_header(developer)).json()
    project_id = projects[0]["id"]
    denied = client.put(
        f"/api/projects/{project_id}/dod",
        headers=auth_header(developer),
        json={"items": [{"description": "x", "iso_characteristic": "Fiabilidad", "mandatory": True}]},
    )
    assert denied.status_code == 403


def test_ca12_verification_under_two_seconds(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    _sprint_id, story = _pilot_story(client, auth_header(developer))
    item = story["checklist"][0]
    verified = client.post(
        f"/api/stories/{story['id']}/verify",
        headers=auth_header(developer),
        json={
            "target_type": item["target_type"],
            "target_id": item["target_id"],
            "result": True,
            "evidence": "Evidencia CA-12",
        },
    )
    assert verified.status_code == 200
    assert verified.json()["latency_ms"] <= 2000


def test_admin_manages_users(client):
    admin = login(client, "admin@dodtrack.local", "admin123")
    created = client.post(
        "/api/users",
        headers=auth_header(admin),
        json={
            "name": "Nuevo Dev",
            "email": "nuevo.dev@dodtrack.local",
            "password": "nuevo123",
            "role": "developer",
        },
    )
    assert created.status_code == 200, created.text
    users = client.get("/api/users", headers=auth_header(admin)).json()
    assert any(row["email"] == "nuevo.dev@dodtrack.local" for row in users)


def test_product_owner_defines_acceptance(client):
    po = login(client, "po@dodtrack.local", "po123")
    developer = login(client, "dev@dodtrack.local", "dev123")
    _sprint_id, story = _pilot_story(client, auth_header(developer))
    added = client.post(
        f"/api/stories/{story['id']}/acceptance",
        headers=auth_header(po),
        json={"description": "El PO acepta el flujo principal"},
    )
    assert added.status_code == 200, added.text


def test_developer_cannot_create_sprint(client):
    developer = login(client, "dev@dodtrack.local", "dev123")
    projects = client.get("/api/projects", headers=auth_header(developer)).json()
    project_id = next(item["id"] for item in projects if item["name"] == "Portal interno DoDTrack")
    denied = client.post(
        f"/api/projects/{project_id}/sprints",
        headers=auth_header(developer),
        json={"name": "Sprint no autorizado"},
    )
    assert denied.status_code == 403


def test_project_board_shows_curated_main_sprints(client):
    from app.seed import DEMO_PROJECT_NAME
    from app.services import MAIN_BOARD_SPRINT_NAMES, MAIN_BOARD_STORY_TITLE

    developer = login(client, "dev@dodtrack.local", "dev123")
    projects = client.get("/api/projects", headers=auth_header(developer)).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    resp = client.get(f"/api/projects/{project_id}/board", headers=auth_header(developer))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["priority_story"]["title"] == MAIN_BOARD_STORY_TITLE
    assert len(body["main_sprints"]) == len(MAIN_BOARD_SPRINT_NAMES)
    names = [item["sprint"]["name"] for item in body["main_sprints"]]
    assert names == list(MAIN_BOARD_SPRINT_NAMES)


def test_priority_story_closes_when_mandatory_items_verified(client):
    from app.services import MAIN_BOARD_STORY_TITLE

    developer = login(client, "dev@dodtrack.local", "dev123")
    story = _story_by_title(client, developer, MAIN_BOARD_STORY_TITLE)
    assert story["status"] != "closed"
    for item in story["checklist"]:
        if item["verified"]:
            continue
        if item["target_type"] == "dod" and not item["mandatory"]:
            continue
        client.post(
            f"/api/stories/{story['id']}/verify",
            headers=auth_header(developer),
            json={
                "target_type": item["target_type"],
                "target_id": item["target_id"],
                "result": True,
                "evidence": "Evidencia de prueba CA",
            },
        )
    closed = client.post(
        f"/api/stories/{story['id']}/close",
        headers=auth_header(developer),
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"


def _story_by_title(client, token_user, title: str) -> dict:
    projects = client.get("/api/projects", headers=auth_header(token_user)).json()
    project_id = projects[0]["id"]
    board = client.get(
        f"/api/projects/{project_id}/board",
        headers=auth_header(token_user),
    ).json()
    if board.get("priority_story", {}).get("title") == title:
        return board["priority_story"]
    for block in board.get("main_sprints", []):
        for story in block.get("stories", []):
            if story["title"] == title:
                return story
    raise AssertionError(f"Story not found: {title}")


def test_report_history_filters_by_sprint_status(client):
    from app.seed import DEMO_PROJECT_NAME

    po = login(client, "po@dodtrack.local", "po123")
    projects = client.get("/api/projects", headers=auth_header(po)).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    closed = client.get(
        f"/api/projects/{project_id}/report-history?limit=50&sprint_status=closed",
        headers=auth_header(po),
    ).json()
    opened = client.get(
        f"/api/projects/{project_id}/report-history?limit=50&sprint_status=open",
        headers=auth_header(po),
    ).json()
    for entry in closed["entries"]:
        assert entry.get("sprint_status") == "closed"
    for entry in opened["entries"]:
        assert entry.get("sprint_status") == "open"


def test_register_work_archives_history_entry(client):
    from app.seed import DEMO_PROJECT_NAME

    developer = login(client, "dev@dodtrack.local", "dev123")
    po = login(client, "po@dodtrack.local", "po123")
    _sprint_id, story = _pilot_story(client, auth_header(developer))
    registered = client.post(
        f"/api/stories/{story['id']}/register-work",
        headers=auth_header(developer),
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["work_registered"] is True
    projects = client.get("/api/projects", headers=auth_header(po)).json()
    project_id = next(item["id"] for item in projects if item["name"] == DEMO_PROJECT_NAME)
    history = client.get(
        f"/api/projects/{project_id}/report-history?limit=50",
        headers=auth_header(po),
    ).json()
    sources = {entry.get("source") for entry in history["entries"]}
    assert "register_work" in sources
