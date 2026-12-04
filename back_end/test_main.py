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
    assert created["completed"] is False


def test_toggle_milestone():
    # Milestone 1 starts as completed=True
    response = client.patch("/api/milestones/1/toggle")
    assert response.status_code == 200
    assert response.json()["completed"] is False


def test_delete_milestone():
    delete_res = client.delete("/api/milestones/1")
    assert delete_res.status_code == 204

    list_res = client.get("/api/milestones")
    assert len(list_res.json()) == 1


def test_toggle_missing_milestone_returns_404():
    response = client.patch("/api/milestones/999/toggle")
    assert response.status_code == 404