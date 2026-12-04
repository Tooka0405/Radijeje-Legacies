import sqlite3
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="Radijeje Legacies API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PATH = "legacies.db"


@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM milestones").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO milestones (title, category, completed) VALUES (?, ?, ?)",
                [
                    ("Set up FastAPI and SQLite in VS Code", "Backend", 1),
                    ("Connect Radijeje Legacies frontend to Python API", "Full-Stack", 0),
                ],
            )


init_db()


class MilestoneCreate(BaseModel):
    title: str
    category: str
    completed: bool = False


class MilestoneOut(BaseModel):
    id: int
    title: str
    category: str
    completed: bool


def row_to_milestone(row: sqlite3.Row) -> MilestoneOut:
    return MilestoneOut(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        completed=bool(row["completed"]),
    )


@app.get("/api/milestones", response_model=list[MilestoneOut])
def get_milestones():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM milestones ORDER BY id ASC").fetchall()
        return [row_to_milestone(r) for r in rows]


@app.post("/api/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(milestone: MilestoneCreate):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO milestones (title, category, completed) VALUES (?, ?, ?)",
            (milestone.title, milestone.category, int(milestone.completed)),
        )
        row = conn.execute(
            "SELECT * FROM milestones WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return row_to_milestone(row)


@app.patch("/api/milestones/{milestone_id}/toggle", response_model=MilestoneOut)
def toggle_milestone(milestone_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM milestones WHERE id = ?", (milestone_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Milestone not found")
        new_status = 0 if row["completed"] else 1
        conn.execute(
            "UPDATE milestones SET completed = ? WHERE id = ?",
            (new_status, milestone_id),
        )
        updated = conn.execute(
            "SELECT * FROM milestones WHERE id = ?", (milestone_id,)
        ).fetchone()
        return row_to_milestone(updated)


@app.delete("/api/milestones/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: int):
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM milestones WHERE id = ?", (milestone_id,))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Milestone not found")