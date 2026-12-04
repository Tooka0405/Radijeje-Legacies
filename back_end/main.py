import os
import sqlite3
from datetime import date
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "legacies.db")

app = FastAPI(title="Radijeje Legacies API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                stack TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Idea'
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT 0,
                project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL
            )
        """)

        # Safe migration for an existing milestones table created before project_id existed
        cols = [row["name"] for row in conn.execute("PRAGMA table_info(milestones)").fetchall()]
        if "project_id" not in cols:
            conn.execute(
                "ALTER TABLE milestones ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL"
            )

        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        # Seed Projects
        if conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO projects (name, stack, status) VALUES (?, ?, ?)",
                [
                    ("Radijeje Legacies", "FastAPI · SQLite · Tailwind", "In Progress"),
                    ("Linux Log Analyzer CLI", "Python · pytest · Ruff", "Idea"),
                    ("Dockerized Study Tracker", "Python · PostgreSQL · Docker", "Idea"),
                ],
            )

        # Seed Milestones
        if conn.execute("SELECT COUNT(*) FROM milestones").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO milestones (title, category, completed, project_id) VALUES (?, ?, ?, ?)",
                [
                    ("Set up FastAPI and SQLite in VS Code", "Backend", 1, 1),
                    ("Connect frontend roadmap to REST API", "Full-Stack", 0, 1),
                ],
            )

        # Seed Notes
        if conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0:
            conn.execute(
                "INSERT INTO notes (text, created_at) VALUES (?, ?)",
                ("Connected FastAPI + SQLite relational schema!", date.today().isoformat()),
            )


@app.on_event("startup")
def startup_event():
    init_db()


# --- Pydantic Schemas ---
class ProjectCreate(BaseModel):
    name: str
    stack: str
    status: str = "Idea"


class ProjectOut(BaseModel):
    id: int
    name: str
    stack: str
    status: str


class MilestoneCreate(BaseModel):
    title: str
    category: str
    completed: bool = False
    project_id: Optional[int] = None


class MilestoneOut(BaseModel):
    id: int
    title: str
    category: str
    completed: bool
    project_id: Optional[int] = None
    project_name: Optional[str] = None


class NoteCreate(BaseModel):
    text: str


class NoteOut(BaseModel):
    id: int
    text: str
    created_at: str


MILESTONE_SELECT = """
    SELECT
        m.id,
        m.title,
        m.category,
        m.completed,
        m.project_id,
        p.name AS project_name
    FROM milestones m
    LEFT JOIN projects p ON m.project_id = p.id
"""


# --- Project Endpoints ---
@app.get("/api/projects", response_model=List[ProjectOut])
def get_projects():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY id ASC").fetchall()
        return [dict(row) for row in rows]


@app.post("/api/projects", response_model=ProjectOut, status_code=201)
def create_project(project: ProjectCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO projects (name, stack, status) VALUES (?, ?, ?)",
            (project.name, project.stack, project.status),
        )
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


@app.patch("/api/projects/{project_id}/status", response_model=ProjectOut)
def cycle_project_status(project_id: int):
    order = ["Idea", "In Progress", "Shipped"]
    with get_db() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found")
        current = row["status"]
        next_status = order[(order.index(current) + 1) % len(order)] if current in order else "Idea"
        conn.execute("UPDATE projects SET status = ? WHERE id = ?", (next_status, project_id))
        updated = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return dict(updated)


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Project not found")


# --- Milestone Endpoints ---
@app.get("/api/milestones", response_model=List[MilestoneOut])
def get_milestones():
    with get_db() as conn:
        rows = conn.execute(f"{MILESTONE_SELECT} ORDER BY m.id ASC").fetchall()
        return [dict(row) for row in rows]


@app.post("/api/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(milestone: MilestoneCreate):
    with get_db() as conn:
        if milestone.project_id is not None:
            proj = conn.execute("SELECT id FROM projects WHERE id = ?", (milestone.project_id,)).fetchone()
            if not proj:
                raise HTTPException(status_code=404, detail="Linked project not found")
        cur = conn.execute(
            "INSERT INTO milestones (title, category, completed, project_id) VALUES (?, ?, ?, ?)",
            (milestone.title, milestone.category, int(milestone.completed), milestone.project_id),
        )
        row = conn.execute(f"{MILESTONE_SELECT} WHERE m.id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


@app.patch("/api/milestones/{milestone_id}/toggle", response_model=MilestoneOut)
def toggle_milestone(milestone_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT completed FROM milestones WHERE id = ?", (milestone_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Milestone not found")
        new_val = 0 if row["completed"] else 1
        conn.execute("UPDATE milestones SET completed = ? WHERE id = ?", (new_val, milestone_id))
        updated = conn.execute(f"{MILESTONE_SELECT} WHERE m.id = ?", (milestone_id,)).fetchone()
        return dict(updated)


@app.delete("/api/milestones/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM milestones WHERE id = ?", (milestone_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Milestone not found")


# --- Note Endpoints ---
@app.get("/api/notes", response_model=List[NoteOut])
def get_notes():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
        return [dict(row) for row in rows]


@app.post("/api/notes", response_model=NoteOut, status_code=201)
def create_note(note: NoteCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO notes (text, created_at) VALUES (?, ?)",
            (note.text, date.today().isoformat()),
        )
        row = conn.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Note not found")