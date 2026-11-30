"""Centralized Policy-Based Access Control (PBAC) authorization engine.

Provides ``authorize(user, action, resource)`` as the single entry point
for evaluating access policies across TaskFlow resources.  Access is
denied by default whenever no policy explicitly permits the action.

Ownership and Membership Interpretation
---------------------------------------
``ProjectMember`` stores explicit collaborator memberships.  A project's
owner (``Project.owner_id``) is not automatically duplicated into
``project_members``.  Because a project owner must be able to view and
create tasks in their own project, ``project_policy.is_project_member``
treats the owner as an implicit member alongside explicit
``ProjectMember`` rows.
"""

from typing import Any

from app.models.project import Project
from app.models.task import Task
from app.models.user import User
from app.policies.project_policy import evaluate_project_policy
from app.policies.task_policy import evaluate_task_policy


class AuthorizationError(Exception):
    """Raised when a PBAC policy denies an action (maps to HTTP 403)."""

    def __init__(
        self,
        message: str = "You do not have permission to perform this action.",
    ) -> None:
        self.message = message
        super().__init__(self.message)


def authorize(user: User, action: str, resource: Any) -> bool:
    """Evaluate the PBAC policy for *action* on *resource* by *user*.

    Returns ``True`` when permitted. Raises :class:`AuthorizationError`
    when denied, including for unknown actions or unsupported resources.
    """
    if user is None or not isinstance(action, str):
        raise AuthorizationError()

    if isinstance(resource, Project):
        permitted = evaluate_project_policy(user, action, resource)
    elif isinstance(resource, Task):
        permitted = evaluate_task_policy(user, action, resource)
    else:
        permitted = False

    if not permitted:
        raise AuthorizationError()

    return True
