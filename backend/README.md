# TaskFlow Backend

Backend service for the **TaskFlow** Project Management Platform, built with FastAPI, SQLAlchemy 2.x, PostgreSQL, and Alembic.

## Prerequisites

- Python 3.11.x
- PostgreSQL

## Setup

1. Navigate to the `backend` directory:
   ```bash
   cd backend
   ```

2. Create and activate a Python 3.11 virtual environment:
   ```bash
   python -m venv .venv
   # Windows (PowerShell)
   .venv\Scripts\Activate.ps1
   # Linux/macOS
   source .venv/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements-dev.txt
   ```

4. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Update `.env` with your PostgreSQL connection string (`DATABASE_URL`) and a secure random `JWT_SECRET_KEY`.

## Running the Application

Start the development server from the `backend` directory:

```bash
uvicorn app.main:app --reload
```

- Health check: `GET http://127.0.0.1:8000/health`
- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

## Database Migrations

Alembic is configured to load `DATABASE_URL` from application settings (`app.core.config.get_settings()`):

```bash
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

## Testing & Linting

```bash
pytest
ruff check .
```

## Project Management APIs (PBAC)

All project endpoints require a valid Bearer JWT (`Authorization: Bearer <token>`). Authorization is enforced via the centralized PBAC engine (`authorize(user, action, resource)`):

| Method | Endpoint | Description | Authorization Rule |
|--------|----------|-------------|--------------------|
| `POST` | `/api/v1/projects` | Create project | Any authenticated user (becomes owner) |
| `GET` | `/api/v1/projects` | List accessible projects (`skip`, `limit`) | Owned or explicit member projects only |
| `GET` | `/api/v1/projects/{project_id}` | Get project details & members | `view` policy — project members (including owner) |
| `PATCH` | `/api/v1/projects/{project_id}` | Partial project update | `update` policy — project owner only |
| `DELETE` | `/api/v1/projects/{project_id}` | Delete project | `delete` policy — project owner only |
| `POST` | `/api/v1/projects/{project_id}/members` | Add member by email | `update` policy — project owner only |
| `DELETE` | `/api/v1/projects/{project_id}/members/{user_id}` | Remove member | `update` policy — project owner only (owner cannot be removed) |
