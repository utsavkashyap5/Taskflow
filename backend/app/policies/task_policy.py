"""Task resource authorization policies.

Supported actions:
- ``create``: Project members only.
- ``update``: Task creator or task assignee only.
- ``delete``: Project owner only, and only when task status is ``Todo``.
- ``complete``: Permitted only when task has an assignee and all required
  fields (``title``, ``project_id``/``project``, ``creator_id``/``creator``)
  are complete. Optional fields (``description``, ``due_date``) are not
  required.
"""

from app.models.task import Task, TaskStatus
from app.models.user import User
from app.policies.project_policy import is_project_member

_SUPPORTED_ACTIONS = frozenset({"create", "update", "delete", "complete"})


def _can_create(user: User, task: Task) -> bool:
    """POLICY 4: Only project members can create tasks inside a project."""
    if task.project is None:
        return False
    return is_project_member(user, task.project)


def _can_update(user: User, task: Task) -> bool:
    """POLICY 5: Only the task creator or the task assignee may update."""
    if user.id == task.creator_id:
        return True
    if task.assignee_id is not None and user.id == task.assignee_id:
        return True
    return False


def _can_delete(user: User, task: Task) -> bool:
    """POLICY 6: Only the project owner may delete, and only when status is Todo."""
    if task.status != TaskStatus.TODO:
        return False
    if task.project is None:
        return False
    return user.id == task.project.owner_id


def _can_complete(task: Task) -> bool:
    """POLICY 7: Task must have an assignee and all required fields complete."""
    has_assignee = task.assignee_id is not None or task.assignee is not None
    if not has_assignee:
        return False
    if not task.title or not task.title.strip():
        return False
    has_project = task.project_id is not None or task.project is not None
    has_creator = task.creator_id is not None or task.creator is not None
    return has_project and has_creator


def evaluate_task_policy(user: User, action: str, task: Task) -> bool:
    """Evaluate PBAC policies for a Task resource."""
    if action not in _SUPPORTED_ACTIONS:
        return False

    if action == "create":
        return _can_create(user, task)

    if action == "update":
        return _can_update(user, task)

    if action == "delete":
        return _can_delete(user, task)

    if action == "complete":
        return _can_complete(task)

    return False
