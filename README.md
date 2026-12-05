# Radijeje Legacies — Year 3 CS Command Center

![Backend CI](https://github.com/Tooka0405/Radijeje-Legacies/actions/workflows/ci.yml/badge.svg)

A full-stack productivity and engineering tracker built with **FastAPI**, **SQLite**, **Tailwind CSS**, and **Vanilla JavaScript**. Designed around production backend fundamentals, the application enforces salted password hashing, stateless JWT authentication, relational foreign-key integrity, and strict per-user data isolation backed by a 16-test automated `pytest` suite.

---

## Architecture & Engineering Highlights

* **Authentication & Cryptography:** Implements user registration and login using salted **bcrypt** password hashes (`$2b$`) and signed **HS256 JSON Web Tokens (JWT)** injected into protected routes via FastAPI's `OAuth2PasswordBearer` and `Depends()`.
* **Multi-Tenant Data Isolation (IDOR Protection):** Every `projects`, `milestones`, and `notes` record is bound to an owner via `user_id` foreign keys (`ON DELETE CASCADE`). All `SELECT`, `PATCH`, and `DELETE` queries filter by `current_user["id"]`, returning `404 Not Found` on cross-user access or project-linking attempts.
* **Relational SQLite Schema:** Enforces referential integrity at connection time with `PRAGMA foreign_keys = ON;`. Deleting a project automatically preserves linked milestones by setting `project_id` to `NULL` (`ON DELETE SET NULL`), while `LEFT JOIN` queries dynamically resolve project names.
* **Reactive Frontend & Resilience:** Single-page interface built with Tailwind CSS and ES6+ JavaScript featuring a Sign In / Register modal, automatic `Bearer` token attachment, XSS-safe DOM escaping (`escapeHTML`), dark/light mode, a Pomodoro focus timer, and automatic `localStorage` fallback when the API is offline.
* **Automated Testing & CI:** Verified by **16 isolated `pytest` integration tests** (using temporary SQLite databases via `tmp_path` and `monkeypatch`) executed automatically on Ubuntu Linux on every push via **GitHub Actions**.

---

## API Reference

All `/api/projects`, `/api/milestones`, and `/api/notes` routes require an `Authorization: Bearer <token>` header.

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/auth/register` | Public | Register a new user (`bcrypt` hash) and seed starter workspace |
| `POST` | `/api/auth/login` | Public | Authenticate credentials and issue a 60-minute JWT |
| `GET` | `/api/auth/me` | JWT | Return the currently authenticated user profile |
| `GET` / `POST` | `/api/projects` | JWT | List user projects or create a new project |
| `PATCH` | `/api/projects/{id}/status` | JWT | Cycle project status (`Idea` → `In Progress` → `Shipped`) |
| `DELETE` | `/api/projects/{id}` | JWT | Delete a project (`ON DELETE SET NULL` on linked milestones) |
| `GET` / `POST` | `/api/milestones` | JWT | List milestones (`LEFT JOIN` project names) or create a milestone |
| `PATCH` | `/api/milestones/{id}/toggle` | JWT | Toggle milestone completion status and update XP |
| `DELETE` | `/api/milestones/{id}` | JWT | Delete a milestone |
| `GET` / `POST` | `/api/notes` | JWT | List user notes or save a new engineering note |
| `DELETE` | `/api/notes/{id}` | JWT | Delete a note |

---

## Project Structure

```text
Radijeje_Legacies/
├── .github/
│   └── workflows/
│       └── ci.yml          # GitHub Actions Ubuntu CI running pytest on push/PR
├── back_end/
│   ├── main.py             # FastAPI app, SQLite schema, bcrypt/JWT auth, scoped CRUD
│   ├── test_main.py        # 16 automated pytest tests (auth, FK joins, IDOR isolation)
│   └── requirements.txt    # Pinned Python dependencies
├── front_end/
│   └── index.html          # Tailwind CSS + Vanilla JS SPA with JWT auth modal
├── .gitignore
└── README.md
```

---

## Local Development Setup (Windows PowerShell)

### 1. Start the FastAPI Backend (`port 8000`)
```powershell
cd back_end
python -m venv ..\venv
..\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload
```
Interactive Swagger API docs are available at `http://127.0.0.1:8000/docs`.

### 2. Start the Frontend Static Server (`port 5500`)
In a second terminal from the repository root:
```powershell
python -m http.server 5500 --bind 127.0.0.1
```
Open **`http://127.0.0.1:5500/front_end/`** in your browser and register an account to begin.

### 3. Run the Automated Test Suite
```powershell
cd back_end
pytest -v
```
