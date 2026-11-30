"""Authentication business service."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import UserRegisterRequest


class AuthService:
    """Handles registration, credential verification, and token creation."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_user_by_email(self, email: str) -> User | None:
        """Return a user matching the given email, or None."""
        stmt = select(User).where(User.email == email)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_user_by_id(self, user_id: UUID) -> User | None:
        """Return a user matching the given id, or None."""
        return self.db.get(User, user_id)

    def register(self, data: UserRegisterRequest) -> User:
        """Create a new user with hashed password and persist it."""
        user = User(
            name=data.name,
            email=data.email,
            password_hash=hash_password(data.password),
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def authenticate(self, email: str, password: str) -> User | None:
        """Verify credentials and return the user, or None on failure."""
        user = self.get_user_by_email(email)
        if user is None:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    @staticmethod
    def create_token(user: User) -> str:
        """Create a JWT access token for the given user."""
        return create_access_token(subject=str(user.id))
