"""Sign in, sign out and who am I. The session is an httpOnly SameSite=Strict cookie."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import client_ip, limiter
from app.core.security import SESSION_COOKIE, create_token
from app.models import User
from app.schemas.auth import Credentials, UserOut
from app.services.users import authenticate

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(
    body: Credentials,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    limiter.check(f"login:{client_ip(request)}", 5, 60)
    limiter.check("login:all", 30, 60)
    user = authenticate(db, body.username, body.password)
    if user is None:
        raise HTTPException(401, "Wrong username or password.")
    response.set_cookie(
        SESSION_COOKIE,
        create_token(user.id, user.role, settings),
        max_age=settings.jwt_ttl_minutes * 60,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
    )
    return user


@router.post("/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> User:
    return user
