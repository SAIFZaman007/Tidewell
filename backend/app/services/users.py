"""Dashboard accounts: sign-in and account creation."""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import utcnow
from app.core.security import hash_password, verify_password
from app.models import Role, User

log = logging.getLogger("tidewell.users")

# Documented in the README. Created only when SEED_DEMO=true.
DEMO_ACCOUNTS = [
    {"username": "admin", "password": "Tidewell-Demo-2026", "full_name": "Demo Admin"},
]


def authenticate(db: Session, username: str, password: str) -> User | None:
    """The user if the password matches and the account is active, otherwise None."""
    user = db.scalar(select(User).where(User.username == username.strip().lower()))
    if not verify_password(password, user.password_hash if user else None):
        return None
    if not user.is_active:
        return None
    user.last_login_at = utcnow()
    db.commit()
    return user


def ensure_user(db: Session, username: str, password: str, full_name: str, role: Role) -> bool:
    """Create the account if the username is free. Never overwrites an existing one."""
    username = username.strip().lower()
    if db.scalar(select(User.id).where(User.username == username)):
        return False
    db.add(
        User(
            username=username,
            full_name=full_name,
            password_hash=hash_password(password),
            role=role,
        )
    )
    db.commit()
    return True


def bootstrap_users(db: Session, settings: Settings) -> None:
    """Startup: optional first admin from the environment, then demo accounts if enabled."""
    if settings.admin_username and settings.admin_password:
        ensure_user(
            db,
            settings.admin_username,
            settings.admin_password.get_secret_value(),
            "Administrator",
            Role.ADMIN,
        )
    if settings.seed_demo:
        log.warning("SEED_DEMO is on: demo accounts with public passwords exist.")
        for account in DEMO_ACCOUNTS:
            ensure_user(db, role=Role.ADMIN, **account)
