"""Pydantic schemas for project and project membership APIs."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class ProjectCreateRequest(BaseModel):
    """Request schema for creating a project."""

    name: str = Field(min_length=1, max_length=255)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def validate_non_blank_name(cls, value: str) -> str:
        """Ensure project name is not blank whitespace."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("Project name must not be blank.")
        return stripped


class ProjectUpdateRequest(BaseModel):
    """Request schema for partially updating a project."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None

    @field_validator("name")
    @classmethod
    def validate_non_blank_name(cls, value: str | None) -> str | None:
        """Ensure provided project name is not blank whitespace."""
        if value is not None:
            stripped = value.strip()
            if not stripped:
                raise ValueError("Project name must not be blank.")
            return stripped
        return value

    @model_validator(mode="after")
    def validate_non_null_name_if_provided(self) -> "ProjectUpdateRequest":
        """Reject explicit null for required project name."""
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("Project name cannot be null.")
        return self


class ProjectResponse(BaseModel):
    """Public project representation."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    owner_id: UUID
    created_at: datetime
    updated_at: datetime


class ProjectMemberAddRequest(BaseModel):
    """Request schema for adding a member to a project by email."""

    email: EmailStr


class ProjectMemberResponse(BaseModel):
    """Public representation of a project membership."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    user_id: UUID
    user_name: str
    user_email: str
    joined_at: datetime


class ProjectDetailResponse(ProjectResponse):
    """Detailed project representation including explicit members."""

    members: list[ProjectMemberResponse]


class ProjectListResponse(BaseModel):
    """Paginated list of projects."""

    items: list[ProjectResponse]
    total: int
    skip: int
    limit: int
