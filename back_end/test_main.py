import pytest
from fastapi.testclient import TestClient
import main

client = TestClient(main.app)


def register_and_login(username: str, password: str = "strongpassword123") -> dict:
    creds = {"username": username, "password": password}
    reg = client.post("/api/auth/register", json=creds)
    assert reg.status_code == 201

    login = client.post("/api/auth/login", json=creds)
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    """Give every test function a fresh, isolated SQLite database."""
    test_db = tmp_path / "test_legacies.db"
    monkeypatch.setattr(main, "DB_PATH", str(test_db))
    main.init_db()


@pytest.fixture
def auth_headers():
    """Register and log in a primary test user, returning Bearer headers."""
    return register_and_login("testbuilder")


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

    with main.get_db() as conn:
        row = conn.execute(
            "SELECT hashed_password FROM users WHERE username = ?", ("alice_cs",)
        ).fetchone()
        assert row["hashed_password"] != "secretpassword"
        assert row["hashed_password"].startswith("$2b$")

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


# --- Relational CRUD Tests ---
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


# --- Per-User Data Isolation & IDOR Protection Tests ---
def test_user_data_is_isolated_across_accounts():
    alice_headers = register_and_login("alice_iso")
    bob_headers = register_and_login("bob_iso")

    client.post(
        "/api/projects",
        json={"name": "Alice Kernel Module", "stack": "C · Linux"},
        headers=alice_headers,
    )
    client.post(
        "/api/milestones",
        json={"title": "Write char device driver", "category": "Systems"},
        headers=alice_headers,
    )
    client.post(
        "/api/notes",
        json={"text": "Alice private debug log"},
        headers=alice_headers,
    )

    bob_projects = [p["name"] for p in client.get("/api/projects", headers=bob_headers).json()]
    bob_milestones = [m["title"] for m in client.get("/api/milestones", headers=bob_headers).json()]
    bob_notes = [n["text"] for n in client.get("/api/notes", headers=bob_headers).json()]

    assert "Alice Kernel Module" not in bob_projects
    assert "Write char device driver" not in bob_milestones
    assert "Alice private debug log" not in bob_notes
    assert len(bob_projects) == 3
    assert len(bob_milestones) == 2
    assert len(bob_notes) == 1


def test_cross_user_mutation_and_deletion_returns_404():
    alice_headers = register_and_login("alice_guard")
    bob_headers = register_and_login("bob_guard")

    alice_proj = client.post(
        "/api/projects",
        json={"name": "Alice Secret Project", "stack": "Rust"},
        headers=alice_headers,
    ).json()
    alice_ms = client.post(
        "/api/milestones",
        json={"title": "Alice Secret Task", "category": "Backend"},
        headers=alice_headers,
    ).json()
    alice_note = client.post(
        "/api/notes",
        json={"text": "Alice Secret Note"},
        headers=alice_headers,
    ).json()

    # Bob cannot toggle, cycle, or delete any of Alice's records
    assert client.patch(f"/api/milestones/{alice_ms['id']}/toggle", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/milestones/{alice_ms['id']}", headers=bob_headers).status_code == 404
    assert client.patch(f"/api/projects/{alice_proj['id']}/status", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/projects/{alice_proj['id']}", headers=bob_headers).status_code == 404
    assert client.delete(f"/api/notes/{alice_note['id']}", headers=bob_headers).status_code == 404

    # Confirm Alice's records remain completely intact
    assert any(m["id"] == alice_ms["id"] for m in client.get("/api/milestones", headers=alice_headers).json())
    assert any(p["id"] == alice_proj["id"] for p in client.get("/api/projects", headers=alice_headers).json())
    assert any(n["id"] == alice_note["id"] for n in client.get("/api/notes", headers=alice_headers).json())


def test_cross_user_project_linking_idor_blocked():
    alice_headers = register_and_login("alice_idor")
    bob_headers = register_and_login("bob_idor")

    alice_proj = client.post(
        "/api/projects",
        json={"name": "Alice Private Repo", "stack": "Go"},
        headers=alice_headers,
    ).json()

    res = client.post(
        "/api/milestones",
        json={
            "title": "Hijack Alice project link",
            "category": "Backend",
            "project_id": alice_proj["id"],
        },
        headers=bob_headers,
    )
    assert res.status_code == 404