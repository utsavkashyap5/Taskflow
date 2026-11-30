"""Project and project membership API endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, authorize_or_403
from app.db.session import get_db
from app.models.project import Project
from app.models.project_member import ProjectMember
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectListResponse,
    ProjectMemberAddRequest,
    ProjectMemberResponse,
    ProjectResponse,
    ProjectUpdateRequest,
)
from app.services.project import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"])


def _get_project_or_404(service: ProjectService, project_id: UUID) -> Project:
    """Return the project or raise HTTP 404."""
    project = service.get_project_by_id(project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    return project


def _serialize_member(member: ProjectMember) -> ProjectMemberResponse:
    """Serialize a ProjectMember ORM object with user details."""
    return ProjectMemberResponse(
        id=member.id,
        project_id=member.project_id,
        user_id=member.user_id,
        user_name=member.user.name,
        user_email=member.user.email,
        joined_at=member.joined_at,
    )


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    data: ProjectCreateRequest,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ProjectResponse:
    """Create a new project owned by the authenticated user."""
    service = ProjectService(db)
    project = service.create_project(current_user, data)
    return ProjectResponse.model_validate(project)


@router.get("", response_model=ProjectListResponse)
def list_my_projects(
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> ProjectListResponse:
    """List projects owned by or shared with the authenticated user."""
    service = ProjectService(db)
    projects, total = service.list_accessible_projects(
        current_user,
        skip=skip,
        limit=limit,
    )
    return ProjectListResponse(
        items=[ProjectResponse.model_validate(project) for project in projects],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project_details(
    project_id: UUID,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ProjectDetailResponse:
    """Return project details if the user is authorized to view the project."""
    service = ProjectService(db)
    project = _get_project_or_404(service, project_id)
    authorize_or_403(current_user, "view", project)

    return ProjectDetailResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        owner_id=project.owner_id,
        created_at=project.created_at,
        updated_at=project.updated_at,
        members=[_serialize_member(member) for member in project.members],
    )


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: UUID,
    data: ProjectUpdateRequest,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ProjectResponse:
    """Partially update a project (project owner only)."""
    service = ProjectService(db)
    project = _get_project_or_404(service, project_id)
    authorize_or_403(current_user, "update", project)

    updated = service.update_project(project, data)
    return ProjectResponse.model_validate(updated)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_project(
    project_id: UUID,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Delete a project (project owner only)."""
    service = ProjectService(db)
    project = _get_project_or_404(service, project_id)
    authorize_or_403(current_user, "delete", project)

    service.delete_project(project)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_project_member(
    project_id: UUID,
    data: ProjectMemberAddRequest,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> ProjectMemberResponse:
    """Add an existing user to a project by email (project owner only)."""
    service = ProjectService(db)
    project = _get_project_or_404(service, project_id)
    authorize_or_403(current_user, "update", project)

    target_user = service.get_user_by_email(data.email)
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User with this email was not found.",
        )

    if target_user.id == project.owner_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Project owner is already an implicit member of this project.",
        )

    existing = service.get_membership(project.id, target_user.id)
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User is already a member of this project.",
        )

    membership = service.add_member(project, target_user)
    return _serialize_member(membership)


@router.delete(
    "/{project_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_project_member(
    project_id: UUID,
    user_id: UUID,
    current_user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    """Remove a member from a project (project owner only)."""
    service = ProjectService(db)
    project = _get_project_or_404(service, project_id)
    authorize_or_403(current_user, "update", project)

    if user_id == project.owner_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove the project owner from the project.",
        )

    membership = service.get_membership(project.id, user_id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project membership not found.",
        )

    service.remove_member(membership)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
