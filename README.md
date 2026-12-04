# Radijeje Legacies — Full-Stack CS Command Center

A full-stack productivity and roadmap tracker built with **Python (FastAPI)**, **SQLite**, **Tailwind CSS**, and **vanilla JavaScript**, backed by an automated **pytest** suite and **GitHub Actions** CI.

## Architecture & Features
- **Relational SQLite Persistence:** Stores projects, milestones, and 
otes with enforced foreign-key constraints (PRAGMA foreign_keys = ON), ON DELETE SET NULL cascading rules, and LEFT JOIN queries.
- **RESTful FastAPI Backend:** Full CRUD endpoints with Pydantic validation, automatic OpenAPI/Swagger docs (/docs), and CORS middleware.
- **Resilient Frontend:** Live API health indicator with automatic localStorage fallback when offline, Deep Focus Pomodoro timer, XP leveling system, and XSS-safe DOM rendering.
- **Automated Testing & CI:** Isolated pytest suite using temporary SQLite fixtures (	mp_path + monkeypatch), triggered automatically via GitHub Actions on every push to main.

## Project Structure
~~~text
Radijeje_Legacies/
├── .github/workflows/ci.yml   # GitHub Actions Linux test runner
├── back_end/
│   ├── main.py                # FastAPI app & relational SQLite schema
│   ├── test_main.py           # Automated API & foreign-key test suite
│   └── requirements.txt       # Locked Python dependencies
└── front_end/
    └── index.html             # Single-page Tailwind + JS dashboard
~~~

## Quick Start (Local Development)

### 1. Start the FastAPI Backend
~~~bash
cd back_end
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1 | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
~~~
API docs will be live at http://127.0.0.1:8000/docs.

### 2. Serve the Frontend
From the project root, start a static file server (or use VS Code Live Server):
~~~bash
python -m http.server 5500
~~~
Open http://127.0.0.1:5500/front_end/ in your browser.

### 3. Run Automated Tests
~~~bash
cd back_end
pytest -v
~~~
