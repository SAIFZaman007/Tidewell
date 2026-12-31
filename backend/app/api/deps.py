"""Request dependencies: the signed-in user and role checks."""

from collections.abc import Callable

import jwt
from fastapi import Cookie, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import SESSION_COOKIE, decode_token
from app.models import Role, User


def current_user(
    token: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """The account behind the session cookie. The database, not the token, is the
    source of truth, so a disabled account or changed role takes effect at once."""
    try:
        claims = decode_token(token or "", settings)
        user = db.get(User, int(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        user = None
    if user is None or not user.is_active:
        raise HTTPException(401, "Please sign in.")
    return user


def require_role(*roles: Role) -> Callable[..., User]:
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this.")
        return user

    return check
