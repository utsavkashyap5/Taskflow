"""Project and project membership business service."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.project import Project
from app.models.project_member import ProjectMember
from app.models.user import User
from app.schemas.project import ProjectCreateRequest, ProjectUpdateRequest


class ProjectService:
    """Handles database operations for projects and project memberships."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_project(self, owner: User, data: ProjectCreateRequest) -> Project:
        """Create a new project owned by *owner*."""
        project = Project(
            name=data.name,
            description=data.description,
            owner_id=owner.id,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def list_accessible_projects(
        self,
        user: User,
        *,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[Project], int]:
        """Return paginated projects the user owns or is an explicit member of."""
        member_project_ids = select(ProjectMember.project_id).where(
            ProjectMember.user_id == user.id
        )
        visibility_filter = or_(
            Project.owner_id == user.id,
            Project.id.in_(member_project_ids),
        )

        total_stmt = select(func.count()).select_from(Project).where(visibility_filter)
        total = self.db.execute(total_stmt).scalar_one()

        items_stmt = (
            select(Project)
            .where(visibility_filter)
            .order_by(Project.created_at.desc(), Project.id)
            .offset(skip)
            .limit(limit)
        )
        items = list(self.db.execute(items_stmt).scalars().all())
        return items, total

    def get_project_by_id(self, project_id: UUID) -> Project | None:
        """Fetch a project by UUID with its members and their user records loaded."""
        stmt = (
            select(Project)
            .options(selectinload(Project.members).selectinload(ProjectMember.user))
            .where(Project.id == project_id)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def update_project(
        self,
        project: Project,
        data: ProjectUpdateRequest,
    ) -> Project:
        """Apply partial updates to an existing project."""
        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(project, field, value)
        self.db.commit()
        self.db.refresh(project)
        return project

    def delete_project(self, project: Project) -> None:
        """Delete a project (cascading memberships and tasks)."""
        self.db.delete(project)
        self.db.commit()

    def get_user_by_email(self, email: str) -> User | None:
        """Find a user by email address."""
        stmt = select(User).where(User.email == email)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_membership(
        self,
        project_id: UUID,
        user_id: UUID,
    ) -> ProjectMember | None:
        """Fetch an explicit ProjectMember record for (project_id, user_id)."""
        stmt = select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def add_member(self, project: Project, user: User) -> ProjectMember:
        """Create a new explicit membership for *user* on *project*."""
        membership = ProjectMember(project_id=project.id, user_id=user.id)
        self.db.add(membership)
        self.db.commit()
        self.db.refresh(membership)
        return membership

    def remove_member(self, membership: ProjectMember) -> None:
        """Remove an explicit membership from a project."""
        self.db.delete(membership)
        self.db.commit()
