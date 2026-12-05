import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "legacies.db"))

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-secret-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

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
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                hashed_password TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                stack TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Idea',
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                completed BOOLEAN NOT NULL DEFAULT 0,
                project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL,
                user_id INTEGER REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # Safe schema migrations for existing local SQLite databases
        milestone_cols = [row["name"] for row in conn.execute("PRAGMA table_info(milestones)").fetchall()]
        if "project_id" not in milestone_cols:
            conn.execute(
                "ALTER TABLE milestones ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL"
            )

        for table in ("projects", "milestones", "notes"):
            cols = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if "user_id" not in cols:
                conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
                )


def seed_user_workspace(conn: sqlite3.Connection, user_id: int):
    """Create starter projects, milestones, and a note owned by the newly registered user."""
    cur = conn.execute(
        "INSERT INTO projects (name, stack, status, user_id) VALUES (?, ?, ?, ?)",
        ("Radijeje Legacies", "FastAPI · SQLite · Tailwind", "In Progress", user_id),
    )
    primary_project_id = cur.lastrowid

    conn.executemany(
        "INSERT INTO projects (name, stack, status, user_id) VALUES (?, ?, ?, ?)",
        [
            ("Linux Log Analyzer CLI", "Python · pytest · Ruff", "Idea", user_id),
            ("System Telemetry Monitor", "Python · SQLite · AsyncIO", "Idea", user_id),
        ],
    )

    conn.executemany(
        "INSERT INTO milestones (title, category, completed, project_id, user_id) VALUES (?, ?, ?, ?, ?)",
        [
            ("Set up FastAPI and SQLite in VS Code", "Backend", 1, primary_project_id, user_id),
            ("Connect frontend roadmap to REST API", "Full-Stack", 0, primary_project_id, user_id),
        ],
    )

    conn.execute(
        "INSERT INTO notes (text, created_at, user_id) VALUES (?, ?, ?)",
        ("Connected FastAPI + SQLite relational schema!", date.today().isoformat(), user_id),
    )


@app.on_event("startup")
def startup_event():
    init_db()


# --- Password & JWT Helpers ---
def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": username, "exp": int(expire.timestamp())}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: Optional[str] = payload.get("sub")
        if username is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception

    with get_db() as conn:
        user = conn.execute(
            "SELECT id, username FROM users WHERE username = ?", (username,)
        ).fetchone()
        if user is None:
            raise credentials_exception
        return dict(user)


# --- Pydantic Schemas ---
class UserAuth(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6, max_length=72)


class UserOut(BaseModel):
    id: int
    username: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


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
    LEFT JOIN projects p ON m.project_id = p.id AND p.user_id = m.user_id
"""


# --- Auth Endpoints ---
@app.post("/api/auth/register", response_model=UserOut, status_code=201)
def register_user(user: UserAuth):
    clean_username = user.username.strip()
    hashed = hash_password(user.password)
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, hashed_password) VALUES (?, ?)",
                (clean_username, hashed),
            )
            user_id = cur.lastrowid
            seed_user_workspace(conn, user_id)
            return {"id": user_id, "username": clean_username}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already registered")


@app.post("/api/auth/login", response_model=TokenOut)
def login_user(user: UserAuth):
    with get_db() as conn:
        row = conn.execute(
            "SELECT username, hashed_password FROM users WHERE username = ?",
            (user.username.strip(),),
        ).fetchone()
        if not row or not verify_password(user.password, row["hashed_password"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password",
            )
        token = create_access_token(row["username"])
        return {"access_token": token, "token_type": "bearer", "username": row["username"]}


@app.get("/api/auth/me", response_model=UserOut)
def read_current_user(current_user: dict = Depends(get_current_user)):
    return current_user


# --- User-Scoped Project Endpoints ---
@app.get("/api/projects", response_model=List[ProjectOut])
def get_projects(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, stack, status FROM projects WHERE user_id = ? ORDER BY id ASC",
            (current_user["id"],),
        ).fetchall()
        return [dict(row) for row in rows]


@app.post("/api/projects", response_model=ProjectOut, status_code=201)
def create_project(project: ProjectCreate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO projects (name, stack, status, user_id) VALUES (?, ?, ?, ?)",
            (project.name, project.stack, project.status, current_user["id"]),
        )
        row = conn.execute(
            "SELECT id, name, stack, status FROM projects WHERE id = ? AND user_id = ?",
            (cur.lastrowid, current_user["id"]),
        ).fetchone()
        return dict(row)


@app.patch("/api/projects/{project_id}/status", response_model=ProjectOut)
def cycle_project_status(project_id: int, current_user: dict = Depends(get_current_user)):
    order = ["Idea", "In Progress", "Shipped"]
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, name, stack, status FROM projects WHERE id = ? AND user_id = ?",
            (project_id, current_user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Project not found")
        current = row["status"]
        next_status = order[(order.index(current) + 1) % len(order)] if current in order else "Idea"
        conn.execute(
            "UPDATE projects SET status = ? WHERE id = ? AND user_id = ?",
            (next_status, project_id, current_user["id"]),
        )
        updated = conn.execute(
            "SELECT id, name, stack, status FROM projects WHERE id = ? AND user_id = ?",
            (project_id, current_user["id"]),
        ).fetchone()
        return dict(updated)


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM projects WHERE id = ? AND user_id = ?",
            (project_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Project not found")


# --- User-Scoped Milestone Endpoints ---
@app.get("/api/milestones", response_model=List[MilestoneOut])
def get_milestones(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            f"{MILESTONE_SELECT} WHERE m.user_id = ? ORDER BY m.id ASC",
            (current_user["id"],),
        ).fetchall()
        return [dict(row) for row in rows]


@app.post("/api/milestones", response_model=MilestoneOut, status_code=201)
def create_milestone(milestone: MilestoneCreate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        if milestone.project_id is not None:
            proj = conn.execute(
                "SELECT id FROM projects WHERE id = ? AND user_id = ?",
                (milestone.project_id, current_user["id"]),
            ).fetchone()
            if not proj:
                raise HTTPException(status_code=404, detail="Linked project not found")
        cur = conn.execute(
            "INSERT INTO milestones (title, category, completed, project_id, user_id) VALUES (?, ?, ?, ?, ?)",
            (
                milestone.title,
                milestone.category,
                int(milestone.completed),
                milestone.project_id,
                current_user["id"],
            ),
        )
        row = conn.execute(
            f"{MILESTONE_SELECT} WHERE m.id = ? AND m.user_id = ?",
            (cur.lastrowid, current_user["id"]),
        ).fetchone()
        return dict(row)


@app.patch("/api/milestones/{milestone_id}/toggle", response_model=MilestoneOut)
def toggle_milestone(milestone_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT completed FROM milestones WHERE id = ? AND user_id = ?",
            (milestone_id, current_user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Milestone not found")
        new_val = 0 if row["completed"] else 1
        conn.execute(
            "UPDATE milestones SET completed = ? WHERE id = ? AND user_id = ?",
            (new_val, milestone_id, current_user["id"]),
        )
        updated = conn.execute(
            f"{MILESTONE_SELECT} WHERE m.id = ? AND m.user_id = ?",
            (milestone_id, current_user["id"]),
        ).fetchone()
        return dict(updated)


@app.delete("/api/milestones/{milestone_id}", status_code=204)
def delete_milestone(milestone_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM milestones WHERE id = ? AND user_id = ?",
            (milestone_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Milestone not found")


# --- User-Scoped Note Endpoints ---
@app.get("/api/notes", response_model=List[NoteOut])
def get_notes(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, text, created_at FROM notes WHERE user_id = ? ORDER BY id DESC",
            (current_user["id"],),
        ).fetchall()
        return [dict(row) for row in rows]


@app.post("/api/notes", response_model=NoteOut, status_code=201)
def create_note(note: NoteCreate, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO notes (text, created_at, user_id) VALUES (?, ?, ?)",
            (note.text, date.today().isoformat(), current_user["id"]),
        )
        row = conn.execute(
            "SELECT id, text, created_at FROM notes WHERE id = ? AND user_id = ?",
            (cur.lastrowid, current_user["id"]),
        ).fetchone()
        return dict(row)


@app.delete("/api/notes/{note_id}", status_code=204)
def delete_note(note_id: int, current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM notes WHERE id = ? AND user_id = ?",
            (note_id, current_user["id"]),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Note not found")