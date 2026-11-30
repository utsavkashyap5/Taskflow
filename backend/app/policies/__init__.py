"""Policy-Based Access Control (PBAC) policies."""

from app.policies.authorization import AuthorizationError, authorize

__all__ = ["AuthorizationError", "authorize"]
