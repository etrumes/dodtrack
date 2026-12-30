# -*- coding: utf-8 -*-
import os
import tempfile
from pathlib import Path

fd, db_path = tempfile.mkstemp(suffix=".sqlite3")
os.close(fd)
os.environ["DODTRACK_SQLITE"] = db_path
os.environ.pop("DATABASE_URL", None)

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
    Path(db_path).unlink(missing_ok=True)


def login(client: TestClient, email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    payload = response.json()
    return {"Authorization": f"Bearer {payload['token']}", "user": payload["user"]}
