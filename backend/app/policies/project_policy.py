"""Project resource authorization policies.

Supported actions:
- ``view``: Project members (explicit ``ProjectMember`` or project owner).
- ``update``: Project owner only.
- ``delete``: Project owner only.
"""

from uuid import UUID

from app.models.project import Project
from app.models.user import User

_SUPPORTED_ACTIONS = frozenset({"view", "update", "delete"})


def _is_owner(user: User, project: Project) -> bool:
    """Return True if *user* is the owner of *project*."""
    return user.id == project.owner_id


def _has_explicit_membership(user_id: UUID, project: Project) -> bool:
    """Return True if *user_id* appears in ``project.members``."""
    return any(member.user_id == user_id for member in project.members)


def is_project_member(user: User, project: Project) -> bool:
    """Return True if *user* is an explicit member or the owner of *project*.

    The owner is treated as an implicit member so project visibility and
    task creation work without requiring a redundant ``ProjectMember`` row.
    """
    if _is_owner(user, project):
        return True
    return _has_explicit_membership(user.id, project)


def evaluate_project_policy(user: User, action: str, project: Project) -> bool:
    """Evaluate PBAC policies for a Project resource."""
    if action not in _SUPPORTED_ACTIONS:
        return False

    if action == "view":
        return is_project_member(user, project)

    if action in ("update", "delete"):
        return _is_owner(user, project)

    return False
