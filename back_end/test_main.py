import pytest
from fastapi.testclient import TestClient
import main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Give every test function a fresh, isolated SQLite database."""
    test_db = tmp_path / "test_legacies.db"
    monkeypatch.setattr(main, "DB_PATH", str(test_db))
    main.init_db()


@pytest.fixture
def auth_headers():
    """Register and log in a test user, returning Bearer headers."""
    creds = {"username": "testbuilder", "password": "strongpassword123"}
    reg = client.post("/api/auth/register", json=creds)
    assert reg.status_code == 201

    login = client.post("/api/auth/login", json=creds)
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# --- Security & Authentication Tests ---
def test_unauthenticated_access_returns_401():
    assert client.get("/api/milestones").status_code == 401
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/notes").status_code == 401


def test_register_hashes_password_and_blocks_duplicates():
    creds = {"username": "alice_cs", "password": "secretpassword"}
    res1 = client.post("/api/auth/register", json=creds)
    assert res1.status_code == 201
    assert res1.json()["username"] == "alice_cs"
    assert "password" not in res1.json()

    # Verify SQLite stores a salted bcrypt hash, never plaintext
    with main.get_db() as conn:
        row = conn.execute(
            "SELECT hashed_password FROM users WHERE username = ?", ("alice_cs",)
        ).fetchone()
        assert row["hashed_password"] != "secretpassword"
        assert row["hashed_password"].startswith("$2b$")

    # Duplicate username must fail with 400
    res2 = client.post("/api/auth/register", json=creds)
    assert res2.status_code == 400


def test_login_returns_jwt_and_rejects_bad_password():
    client.post("/api/auth/register", json={"username": "bob_cs", "password": "correcthorse"})

    bad_res = client.post("/api/auth/login", json={"username": "bob_cs", "password": "wrongpassword"})
    assert bad_res.status_code == 401

    ok_res = client.post("/api/auth/login", json={"username": "bob_cs", "password": "correcthorse"})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["token_type"] == "bearer"
    assert len(body["access_token"].split(".")) == 3


def test_get_current_user_and_reject_tampered_token(auth_headers):
    me_res = client.get("/api/auth/me", headers=auth_headers)
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "testbuilder"

    tampered = {"Authorization": auth_headers["Authorization"] + "tampered"}
    assert client.get("/api/auth/me", headers=tampered).status_code == 401


# --- Protected Relational CRUD Tests ---
def test_get_seeded_milestones(auth_headers):
    response = client.get("/api/milestones", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["title"] == "Set up FastAPI and SQLite in VS Code"
    assert data[0]["project_name"] == "Radijeje Legacies"


def test_create_milestone(auth_headers):
    payload = {
        "title": "Write automated pytest suite",
        "category": "Backend",
        "completed": False,
    }
    response = client.post("/api/milestones", json=payload, headers=auth_headers)
    assert response.status_code == 201
    created = response.json()
    assert created["id"] == 3
    assert created["title"] == "Write automated pytest suite"
    assert created["project_id"] is None


def test_toggle_milestone(auth_headers):
    response = client.patch("/api/milestones/1/toggle", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["completed"] is False


def test_delete_milestone(auth_headers):
    delete_res = client.delete("/api/milestones/1", headers=auth_headers)
    assert delete_res.status_code == 204
    assert len(client.get("/api/milestones", headers=auth_headers).json()) == 1


def test_toggle_missing_milestone_returns_404(auth_headers):
    response = client.patch("/api/milestones/999/toggle", headers=auth_headers)
    assert response.status_code == 404


def test_create_and_cycle_project_status(auth_headers):
    res = client.post(
        "/api/projects",
        json={"name": "Packet Sniffer", "stack": "Python · Scapy"},
        headers=auth_headers,
    )
    assert res.status_code == 201
    project = res.json()
    assert project["status"] == "Idea"

    cycle_res = client.patch(f"/api/projects/{project['id']}/status", headers=auth_headers)
    assert cycle_res.status_code == 200
    assert cycle_res.json()["status"] == "In Progress"


def test_milestone_foreign_key_join_and_on_delete_set_null(auth_headers):
    create_res = client.post(
        "/api/milestones",
        json={
            "title": "Parse syslog timestamps",
            "category": "Systems",
            "project_id": 2,
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    milestone = create_res.json()
    assert milestone["project_name"] == "Linux Log Analyzer CLI"

    del_res = client.delete("/api/projects/2", headers=auth_headers)
    assert del_res.status_code == 204

    milestones = client.get("/api/milestones", headers=auth_headers).json()
    linked = next(m for m in milestones if m["id"] == milestone["id"])
    assert linked["project_id"] is None
    assert linked["project_name"] is None


def test_create_milestone_with_invalid_project_returns_404(auth_headers):
    res = client.post(
        "/api/milestones",
        json={"title": "Orphan task", "category": "Backend", "project_id": 999},
        headers=auth_headers,
    )
    assert res.status_code == 404


def test_create_and_delete_note(auth_headers):
    create_res = client.post(
        "/api/notes",
        json={"text": "Mastered JWT authentication in FastAPI"},
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    note = create_res.json()
    assert note["text"] == "Mastered JWT authentication in FastAPI"

    del_res = client.delete(f"/api/notes/{note['id']}", headers=auth_headers)
    assert del_res.status_code == 204