"""Database model, relationship, constraint, and referential integrity tests."""

from datetime import datetime, timezone
import uuid

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models import (
    Project,
    ProjectMember,
    Task,
    TaskPriority,
    TaskStatus,
    User,
)


def _create_user(
    db: Session,
    *,
    name: str = "Alice",
    email: str = "alice@example.com",
    password: str = "StrongPass123!",
) -> User:
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# 1. Database Table Creation & Schema Inspection
# ---------------------------------------------------------------------------


def test_tables_created(sqlite_engine: Engine) -> None:
    """All four core tables should be created in the database."""
    inspector = inspect(sqlite_engine)
    tables = set(inspector.get_table_names())
    assert {"users", "projects", "project_members", "tasks"}.issubset(tables)


def test_expected_indexes_and_constraints_exist(sqlite_engine: Engine) -> None:
    """Expected indexes, foreign keys, and unique constraints should exist."""
    inspector = inspect(sqlite_engine)

    user_indexes = {idx["name"]: idx for idx in inspector.get_indexes("users")}
    assert any("email" in idx["column_names"] for idx in user_indexes.values())

    project_fks = inspector.get_foreign_keys("projects")
    assert any(
        fk["constrained_columns"] == ["owner_id"] and fk["referred_table"] == "users"
        for fk in project_fks
    )
    project_indexes = {idx["name"]: idx for idx in inspector.get_indexes("projects")}
    assert any("owner_id" in idx["column_names"] for idx in project_indexes.values())

    pm_fks = inspector.get_foreign_keys("project_members")
    assert any(
        fk["constrained_columns"] == ["project_id"] and fk["referred_table"] == "projects"
        for fk in pm_fks
    )
    assert any(
        fk["constrained_columns"] == ["user_id"] and fk["referred_table"] == "users"
        for fk in pm_fks
    )
    pm_uniques = inspector.get_unique_constraints("project_members")
    assert any(
        set(uc["column_names"]) == {"project_id", "user_id"} for uc in pm_uniques
    )
    pm_indexes = {idx["name"]: idx for idx in inspector.get_indexes("project_members")}
    assert any("project_id" in idx["column_names"] for idx in pm_indexes.values())
    assert any("user_id" in idx["column_names"] for idx in pm_indexes.values())

    task_fks = inspector.get_foreign_keys("tasks")
    assert any(
        fk["constrained_columns"] == ["project_id"] and fk["referred_table"] == "projects"
        for fk in task_fks
    )
    assert any(
        fk["constrained_columns"] == ["creator_id"] and fk["referred_table"] == "users"
        for fk in task_fks
    )
    assert any(
        fk["constrained_columns"] == ["assignee_id"] and fk["referred_table"] == "users"
        for fk in task_fks
    )
    task_indexes = {idx["name"]: idx for idx in inspector.get_indexes("tasks")}
    for col in ("project_id", "status", "priority", "assignee_id"):
        assert any(col in idx["column_names"] for idx in task_indexes.values())


# ---------------------------------------------------------------------------
# 2. User Model
# ---------------------------------------------------------------------------


def test_user_creation_and_timestamps(db_session: Session) -> None:
    """User should be created with UUID primary key, password hash, and timestamps."""
    user = _create_user(db_session)

    assert isinstance(user.id, uuid.UUID)
    assert user.name == "Alice"
    assert user.email == "alice@example.com"
    assert user.password_hash != "StrongPass123!"
    assert verify_password("StrongPass123!", user.password_hash)
    assert user.created_at is not None
    assert user.updated_at is not None


def test_user_unique_email_constraint(db_session: Session) -> None:
    """Duplicate user email should be rejected by unique constraint."""
    _create_user(db_session, email="dup@example.com")

    duplicate = User(
        name="Bob",
        email="dup@example.com",
        password_hash=hash_password("AnotherPass123!"),
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize(
    "missing_field",
    ["name", "email", "password_hash"],
)
def test_user_required_fields(db_session: Session, missing_field: str) -> None:
    """User creation should fail when required fields are null."""
    data: dict[str, str | None] = {
        "name": "Alice",
        "email": "alice@example.com",
        "password_hash": hash_password("Secret123!"),
    }
    data[missing_field] = None

    user = User(**data)  # type: ignore[arg-type]
    db_session.add(user)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# 3. Project Model
# ---------------------------------------------------------------------------


def test_project_creation_and_optional_description(db_session: Session) -> None:
    """Project should be created with an owner and optional description."""
    owner = _create_user(db_session)

    project_no_desc = Project(name="Alpha", owner_id=owner.id)
    project_with_desc = Project(
        name="Beta",
        description="Second project",
        owner_id=owner.id,
    )
    db_session.add_all([project_no_desc, project_with_desc])
    db_session.commit()
    db_session.refresh(owner)

    assert isinstance(project_no_desc.id, uuid.UUID)
    assert project_no_desc.description is None
    assert project_with_desc.description == "Second project"
    assert project_no_desc.owner.id == owner.id
    assert len(owner.owned_projects) == 2


def test_project_requires_valid_owner(db_session: Session) -> None:
    """Project with nonexistent owner_id should fail foreign-key constraint."""
    project = Project(name="Orphan", owner_id=uuid.uuid4())
    db_session.add(project)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# 4. ProjectMember Model
# ---------------------------------------------------------------------------


def test_project_member_creation_and_uniqueness(db_session: Session) -> None:
    """User can join a project once; duplicate membership is rejected."""
    owner = _create_user(db_session, name="Owner", email="owner@example.com")
    member_user = _create_user(db_session, name="Member", email="member@example.com")
    project = Project(name="TaskFlow", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    membership = ProjectMember(project_id=project.id, user_id=member_user.id)
    db_session.add(membership)
    db_session.commit()
    db_session.refresh(membership)

    assert isinstance(membership.id, uuid.UUID)
    assert membership.joined_at is not None
    assert membership.project.id == project.id
    assert membership.user.id == member_user.id

    duplicate = ProjectMember(project_id=project.id, user_id=member_user.id)
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# 5. Task Model
# ---------------------------------------------------------------------------


def test_task_defaults_and_optional_fields(db_session: Session) -> None:
    """Task should default to Todo/Medium and allow nullable assignee and due_date."""
    creator = _create_user(db_session)
    project = Project(name="Core", owner_id=creator.id)
    db_session.add(project)
    db_session.commit()

    task = Task(
        title="Setup DB",
        project_id=project.id,
        creator_id=creator.id,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    assert isinstance(task.id, uuid.UUID)
    assert task.status == TaskStatus.TODO
    assert task.priority == TaskPriority.MEDIUM
    assert task.assignee_id is None
    assert task.assignee is None
    assert task.due_date is None


@pytest.mark.parametrize("status", list(TaskStatus))
@pytest.mark.parametrize("priority", list(TaskPriority))
def test_task_valid_enums_and_due_date(
    db_session: Session,
    status: TaskStatus,
    priority: TaskPriority,
) -> None:
    """Task should accept all valid TaskStatus and TaskPriority enum values."""
    creator = _create_user(
        db_session,
        email=f"{status.name.lower()}_{priority.name.lower()}@example.com",
    )
    project = Project(name="EnumProject", owner_id=creator.id)
    db_session.add(project)
    db_session.commit()

    due = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
    task = Task(
        title="Enum task",
        project_id=project.id,
        creator_id=creator.id,
        status=status,
        priority=priority,
        due_date=due,
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    assert task.status == status
    assert task.priority == priority
    assert task.due_date is not None


def test_task_rejects_invalid_enum_value(db_session: Session) -> None:
    """Task should reject invalid status enum values."""
    creator = _create_user(db_session)
    project = Project(name="Core", owner_id=creator.id)
    db_session.add(project)
    db_session.commit()

    task = Task(
        title="Bad Status",
        project_id=project.id,
        creator_id=creator.id,
        status="InvalidStatus",  # type: ignore[arg-type]
    )
    db_session.add(task)
    with pytest.raises((LookupError, StatementError)):
        db_session.commit()
    db_session.rollback()


# ---------------------------------------------------------------------------
# 6. Bidirectional Relationships
# ---------------------------------------------------------------------------


def test_bidirectional_relationships(db_session: Session) -> None:
    """All bidirectional relationships should resolve from both sides."""
    owner = _create_user(db_session, name="Owner", email="owner@example.com")
    assignee = _create_user(db_session, name="Assignee", email="assignee@example.com")

    project = Project(name="Platform", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    membership = ProjectMember(project_id=project.id, user_id=assignee.id)
    task = Task(
        title="Build models",
        project_id=project.id,
        creator_id=owner.id,
        assignee_id=assignee.id,
    )
    db_session.add_all([membership, task])
    db_session.commit()

    db_session.refresh(owner)
    db_session.refresh(assignee)
    db_session.refresh(project)
    db_session.refresh(task)

    assert project in owner.owned_projects
    assert project.owner == owner
    assert membership in project.members
    assert membership in assignee.project_memberships
    assert task in project.tasks
    assert task.project == project
    assert task in owner.created_tasks
    assert task.creator == owner
    assert task in assignee.assigned_tasks
    assert task.assignee == assignee


# ---------------------------------------------------------------------------
# 7. Referential Integrity & Deletion Behavior
# ---------------------------------------------------------------------------


def test_invalid_foreign_keys_rejected(db_session: Session) -> None:
    """Invalid foreign-key references on ProjectMember and Task should be rejected."""
    owner = _create_user(db_session)
    project = Project(name="ValidProject", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    bad_member = ProjectMember(project_id=uuid.uuid4(), user_id=owner.id)
    db_session.add(bad_member)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    bad_task = Task(
        title="Bad Task",
        project_id=project.id,
        creator_id=uuid.uuid4(),
    )
    db_session.add(bad_task)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delete_user_restricted_when_owning_project(db_session: Session) -> None:
    """Deleting a user who owns a project should be rejected (RESTRICT)."""
    owner = _create_user(db_session)
    project = Project(name="Owned", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    db_session.delete(owner)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_delete_assignee_sets_task_assignee_to_null(db_session: Session) -> None:
    """Deleting an assigned user should set task.assignee_id to NULL (SET NULL)."""
    owner = _create_user(db_session, name="Owner", email="owner@example.com")
    assignee = _create_user(db_session, name="Assignee", email="assignee@example.com")
    project = Project(name="Core", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    task = Task(
        title="Assigned task",
        project_id=project.id,
        creator_id=owner.id,
        assignee_id=assignee.id,
    )
    db_session.add(task)
    db_session.commit()
    task_id = task.id

    db_session.delete(assignee)
    db_session.commit()

    refreshed_task = db_session.execute(
        select(Task).where(Task.id == task_id)
    ).scalar_one()
    assert refreshed_task.assignee_id is None


def test_delete_project_cascades_members_and_tasks(db_session: Session) -> None:
    """Deleting a project should cascade delete its memberships and tasks."""
    owner = _create_user(db_session, name="Owner", email="owner@example.com")
    member = _create_user(db_session, name="Member", email="member@example.com")
    project = Project(name="CascadeProj", owner_id=owner.id)
    db_session.add(project)
    db_session.commit()

    pm = ProjectMember(project_id=project.id, user_id=member.id)
    task = Task(title="CascadeTask", project_id=project.id, creator_id=owner.id)
    db_session.add_all([pm, task])
    db_session.commit()

    db_session.delete(project)
    db_session.commit()

    assert db_session.execute(select(ProjectMember)).scalars().all() == []
    assert db_session.execute(select(Task)).scalars().all() == []
