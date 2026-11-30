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
