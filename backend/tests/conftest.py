"""Pytest fixtures for in-memory SQLite database model testing."""

from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import get_db
from app.main import app


def _create_sqlite_engine() -> Engine:
    """Create a shared in-memory SQLite engine safe for multi-threaded TestClient."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@pytest.fixture
def sqlite_engine() -> Generator[Engine, None, None]:
    """Create an in-memory SQLite engine with foreign key enforcement enabled."""
    engine = _create_sqlite_engine()
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session, None, None]:
    """Provide a SQLAlchemy session bound to the in-memory SQLite engine."""
    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=sqlite_engine,
        class_=Session,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(sqlite_engine: Engine) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient with the DB dependency overridden to SQLite."""
    testing_session_local = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=sqlite_engine,
        class_=Session,
    )

    def _override_get_db() -> Generator[Session, None, None]:
        session = testing_session_local()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
