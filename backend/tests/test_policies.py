"""Comprehensive tests for centralized PBAC authorization policies."""

import pytest
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import authorize_or_403
from app.core.security import hash_password
from app.models import Project, ProjectMember, Task, TaskStatus, User
from app.policies import AuthorizationError, authorize


def _make_user(db: Session, *, name: str, email: str) -> User:
    user = User(
        name=name,
        email=email,
        password_hash=hash_password("StrongPass123!"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_project(db: Session, *, owner: User, name: str = "TaskFlow") -> Project:
    project = Project(name=name, owner_id=owner.id)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def _add_member(db: Session, *, project: Project, user: User) -> ProjectMember:
    membership = ProjectMember(project_id=project.id, user_id=user.id)
    db.add(membership)
    db.commit()
    db.refresh(project)
    return membership


def _make_task(
    db: Session,
    *,
    project: Project,
    creator: User,
    assignee: User | None = None,
    title: str = "Implement PBAC",
    task_status: TaskStatus = TaskStatus.TODO,
) -> Task:
    task = Task(
        title=title,
        project_id=project.id,
        creator_id=creator.id,
        assignee_id=assignee.id if assignee else None,
        status=task_status,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


# ---------------------------------------------------------------------------
# POLICY 1: Project Visibility (view)
# ---------------------------------------------------------------------------


def test_project_visibility_member_allowed(db_session: Session) -> None:
    """Explicit project member can view the project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    member = _make_user(db_session, name="Member", email="member@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=member)

    assert authorize(member, "view", project) is True


def test_project_visibility_owner_allowed_implicitly(db_session: Session) -> None:
    """Project owner can view their own project without an explicit ProjectMember row."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)

    assert authorize(owner, "view", project) is True


def test_project_visibility_non_member_denied(db_session: Session) -> None:
    """Non-member cannot view the project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)

    with pytest.raises(AuthorizationError):
        authorize(outsider, "view", project)


# ---------------------------------------------------------------------------
# POLICY 2 & 3: Project Update & Project Deletion
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("action", ["update", "delete"])
def test_project_owner_can_update_and_delete(
    db_session: Session, action: str
) -> None:
    """Project owner can update and delete their project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)

    assert authorize(owner, action, project) is True


@pytest.mark.parametrize("action", ["update", "delete"])
def test_project_non_owner_cannot_update_or_delete(
    db_session: Session, action: str
) -> None:
    """Collaborator member and outsider cannot update or delete the project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    member = _make_user(db_session, name="Member", email="member@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=member)

    for actor in (member, outsider):
        with pytest.raises(AuthorizationError):
            authorize(actor, action, project)


# ---------------------------------------------------------------------------
# POLICY 4: Task Creation
# ---------------------------------------------------------------------------


def test_task_creation_member_and_owner_allowed(db_session: Session) -> None:
    """Project members (including owner) can create tasks in the project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    member = _make_user(db_session, name="Member", email="member@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=member)

    draft_by_member = Task(
        title="Member Task",
        project=project,
        project_id=project.id,
        creator_id=member.id,
    )
    draft_by_owner = Task(
        title="Owner Task",
        project=project,
        project_id=project.id,
        creator_id=owner.id,
    )

    assert authorize(member, "create", draft_by_member) is True
    assert authorize(owner, "create", draft_by_owner) is True


def test_task_creation_non_member_denied(db_session: Session) -> None:
    """Non-member cannot create tasks in the project."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)

    draft = Task(
        title="Unauthorized Task",
        project=project,
        project_id=project.id,
        creator_id=outsider.id,
    )
    with pytest.raises(AuthorizationError):
        authorize(outsider, "create", draft)


# ---------------------------------------------------------------------------
# POLICY 5: Task Update
# ---------------------------------------------------------------------------


def test_task_update_creator_and_assignee_allowed(db_session: Session) -> None:
    """Task creator and task assignee can update the task."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    creator = _make_user(db_session, name="Creator", email="creator@example.com")
    assignee = _make_user(db_session, name="Assignee", email="assignee@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=creator)
    _add_member(db_session, project=project, user=assignee)

    task = _make_task(
        db_session, project=project, creator=creator, assignee=assignee
    )

    assert authorize(creator, "update", task) is True
    assert authorize(assignee, "update", task) is True


def test_task_update_unrelated_member_owner_and_outsider_denied(
    db_session: Session,
) -> None:
    """Unrelated member, project owner (if not creator/assignee), and non-member cannot update."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    creator = _make_user(db_session, name="Creator", email="creator@example.com")
    other_member = _make_user(db_session, name="Other", email="other@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=creator)
    _add_member(db_session, project=project, user=other_member)

    task = _make_task(db_session, project=project, creator=creator, assignee=None)

    for actor in (owner, other_member, outsider):
        with pytest.raises(AuthorizationError):
            authorize(actor, "update", task)


# ---------------------------------------------------------------------------
# POLICY 6: Task Deletion
# ---------------------------------------------------------------------------


def test_task_delete_owner_todo_allowed(db_session: Session) -> None:
    """Project owner can delete a task whose status is Todo."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    creator = _make_user(db_session, name="Creator", email="creator@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=creator)

    task = _make_task(
        db_session,
        project=project,
        creator=creator,
        task_status=TaskStatus.TODO,
    )
    assert authorize(owner, "delete", task) is True


@pytest.mark.parametrize(
    "task_status",
    [TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED],
)
def test_task_delete_owner_non_todo_denied(
    db_session: Session, task_status: TaskStatus
) -> None:
    """Project owner cannot delete In Progress or Completed tasks."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)
    task = _make_task(
        db_session,
        project=project,
        creator=owner,
        assignee=owner,
        task_status=task_status,
    )

    with pytest.raises(AuthorizationError):
        authorize(owner, "delete", task)


def test_task_delete_non_owner_todo_denied(db_session: Session) -> None:
    """Non-owner (even task creator/assignee/member) cannot delete a Todo task."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    creator = _make_user(db_session, name="Creator", email="creator@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)
    _add_member(db_session, project=project, user=creator)

    task = _make_task(
        db_session,
        project=project,
        creator=creator,
        assignee=creator,
        task_status=TaskStatus.TODO,
    )

    for actor in (creator, outsider):
        with pytest.raises(AuthorizationError):
            authorize(actor, "delete", task)


# ---------------------------------------------------------------------------
# POLICY 7: Task Completion
# ---------------------------------------------------------------------------


def test_task_complete_with_assignee_and_required_fields_allowed(
    db_session: Session,
) -> None:
    """Task with assignee and required fields (even without description/due_date) can complete."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    assignee = _make_user(db_session, name="Assignee", email="assignee@example.com")
    project = _make_project(db_session, owner=owner)
    task = _make_task(
        db_session,
        project=project,
        creator=owner,
        assignee=assignee,
        title="Ready task",
    )
    assert task.description is None
    assert task.due_date is None

    assert authorize(assignee, "complete", task) is True


def test_task_complete_without_assignee_denied(db_session: Session) -> None:
    """Task without an assignee cannot be marked Completed."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)
    task = _make_task(
        db_session,
        project=project,
        creator=owner,
        assignee=None,
        title="Unassigned task",
    )

    with pytest.raises(AuthorizationError):
        authorize(owner, "complete", task)


@pytest.mark.parametrize("bad_title", ["", "   "])
def test_task_complete_with_incomplete_required_fields_denied(
    db_session: Session, bad_title: str
) -> None:
    """Task with blank/missing required title cannot be marked Completed."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)
    task = Task(
        title=bad_title,
        project_id=project.id,
        creator_id=owner.id,
        assignee_id=owner.id,
    )

    with pytest.raises(AuthorizationError):
        authorize(owner, "complete", task)


# ---------------------------------------------------------------------------
# Default-deny, Unknown Actions, Unsupported Resources & HTTP 403 Integration
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("unknown_action", ["archive", "admin", "", "create"])
def test_project_unknown_action_denied(
    db_session: Session, unknown_action: str
) -> None:
    """Unknown actions on Project are denied by default."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)

    with pytest.raises(AuthorizationError):
        authorize(owner, unknown_action, project)


@pytest.mark.parametrize("unknown_action", ["archive", "view", "", "own"])
def test_task_unknown_action_denied(
    db_session: Session, unknown_action: str
) -> None:
    """Unknown actions on Task are denied by default."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    project = _make_project(db_session, owner=owner)
    task = _make_task(db_session, project=project, creator=owner, assignee=owner)

    with pytest.raises(AuthorizationError):
        authorize(owner, unknown_action, task)


def test_unsupported_resource_denied(db_session: Session) -> None:
    """Unsupported resource types are denied by default."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")

    for resource in (owner, {"id": "fake"}, "not-a-resource", None):
        with pytest.raises(AuthorizationError):
            authorize(owner, "view", resource)


def test_authorize_or_403_raises_http_403_on_denial(db_session: Session) -> None:
    """authorize_or_403 translates AuthorizationError into HTTP 403 Forbidden."""
    owner = _make_user(db_session, name="Owner", email="owner@example.com")
    outsider = _make_user(db_session, name="Outsider", email="outsider@example.com")
    project = _make_project(db_session, owner=owner)

    authorize_or_403(owner, "view", project)

    with pytest.raises(HTTPException) as exc_info:
        authorize_or_403(outsider, "view", project)
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
