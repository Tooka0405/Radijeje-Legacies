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


def test_get_seeded_milestones():
    response = client.get("/api/milestones")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["title"] == "Set up FastAPI and SQLite in VS Code"
    assert data[0]["project_name"] == "Radijeje Legacies"


def test_create_milestone():
    payload = {
        "title": "Write automated pytest suite",
        "category": "Backend",
        "completed": False,
    }
    response = client.post("/api/milestones", json=payload)
    assert response.status_code == 201
    created = response.json()
    assert created["id"] == 3
    assert created["title"] == "Write automated pytest suite"
    assert created["project_id"] is None


def test_toggle_milestone():
    response = client.patch("/api/milestones/1/toggle")
    assert response.status_code == 200
    assert response.json()["completed"] is False


def test_delete_milestone():
    delete_res = client.delete("/api/milestones/1")
    assert delete_res.status_code == 204
    assert len(client.get("/api/milestones").json()) == 1


def test_toggle_missing_milestone_returns_404():
    response = client.patch("/api/milestones/999/toggle")
    assert response.status_code == 404


def test_create_and_cycle_project_status():
    res = client.post(
        "/api/projects",
        json={"name": "Packet Sniffer", "stack": "Python · Scapy"},
    )
    assert res.status_code == 201
    project = res.json()
    assert project["status"] == "Idea"

    cycle_res = client.patch(f"/api/projects/{project['id']}/status")
    assert cycle_res.status_code == 200
    assert cycle_res.json()["status"] == "In Progress"


def test_milestone_foreign_key_join_and_on_delete_set_null():
    # Link a new milestone to seeded project #2 ("Linux Log Analyzer CLI")
    create_res = client.post(
        "/api/milestones",
        json={
            "title": "Parse syslog timestamps",
            "category": "Systems",
            "project_id": 2,
        },
    )
    assert create_res.status_code == 201
    milestone = create_res.json()
    assert milestone["project_name"] == "Linux Log Analyzer CLI"

    # Deleting project #2 should keep the milestone but nullify project_id
    del_res = client.delete("/api/projects/2")
    assert del_res.status_code == 204

    milestones = client.get("/api/milestones").json()
    linked = next(m for m in milestones if m["id"] == milestone["id"])
    assert linked["project_id"] is None
    assert linked["project_name"] is None


def test_create_milestone_with_invalid_project_returns_404():
    res = client.post(
        "/api/milestones",
        json={"title": "Orphan task", "category": "Backend", "project_id": 999},
    )
    assert res.status_code == 404


def test_create_and_delete_note():
    create_res = client.post("/api/notes", json={"text": "Mastered SQLite FOREIGN KEY constraints"})
    assert create_res.status_code == 201
    note = create_res.json()
    assert note["text"] == "Mastered SQLite FOREIGN KEY constraints"

    del_res = client.delete(f"/api/notes/{note['id']}")
    assert del_res.status_code == 204