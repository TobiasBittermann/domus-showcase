import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth import auth_service as auth
from app.core.config import get_settings
from app.core.db import SessionLocal, get_db
from app.household import household_service as household
from app.household.household_models import HouseholdMember, User

DB = Annotated[Session, Depends(get_db)]


def get_session_token(request: Request) -> str | None:
    return request.cookies.get(get_settings().session_cookie_name)


SessionToken = Annotated[str | None, Depends(get_session_token)]


def get_optional_user(db: DB, token: SessionToken) -> User | None:
    return auth.get_session_user(db, token) if token else None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUser) -> User:
    """The logged-in account. Always requires a session, even with AUTH_ENABLED=false."""
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_household_choice(request: Request) -> uuid.UUID | None:
    """Household chosen in this browser (cookie), if any."""
    value = request.cookies.get(get_settings().household_cookie_name)
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


HouseholdChoice = Annotated[uuid.UUID | None, Depends(get_household_choice)]


def get_current_member(db: DB, user: OptionalUser, choice: HouseholdChoice) -> HouseholdMember:
    """The household member the request acts as, in the household chosen in this
    browser (or the oldest one).

    With AUTH_ENABLED=false there is no login: the oldest member of the household
    is used.
    """
    if get_settings().auth_enabled and user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    member = household.current_member(db, user, choice)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No household yet")
    return member


CurrentMember = Annotated[HouseholdMember, Depends(get_current_member)]


def resolve_household_id(request: Request) -> uuid.UUID:
    """The household the request acts in, like CurrentMember, but with its own
    short database session: long responses (event streams) must not hold a
    database connection while they are open. Blocking; run it in a thread."""
    settings = get_settings()
    with SessionLocal() as db:
        token = request.cookies.get(settings.session_cookie_name)
        user = auth.get_session_user(db, token) if token else None
        if settings.auth_enabled and user is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
        member = household.current_member(db, user, get_household_choice(request))
        if member is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No household yet")
        return member.household_id
