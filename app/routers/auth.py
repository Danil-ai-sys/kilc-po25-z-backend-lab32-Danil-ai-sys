from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.limits import login_limiter
from app.logs import log
from app.models import RefreshToken, User
from app.schemas import RefreshIn, Token
from app.security import (
    CurrentUser,
    check_password,
    create_access_token,
    create_refresh_token,
    read_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def new_pair(db: Session, user: User) -> Token:
    """A new access token and a new refresh token. The refresh token gets its own row."""
    jti = uuid4().hex
    db.add(RefreshToken(jti=jti, user_id=user.id))
    db.commit()
    return Token(
        access_token=create_access_token(user.name),
        refresh_token=create_refresh_token(user.name, jti),
        token_type="bearer",
    )


def find_refresh_token(db: Session, token: str) -> RefreshToken:
    try:
        payload = read_token(token, "refresh")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid refresh token")
    stored = db.get(RefreshToken, payload.get("jti", ""))
    if stored is None:
        raise HTTPException(401, "Invalid refresh token")
    return stored


def close_all(db: Session, user_id: int) -> None:
    """Mark every refresh token of this user as used."""
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id).values(used=True))
    db.commit()


@router.post("/token", response_model=Token, responses={401: {"description": "Wrong name or password"}, 429: {"description": "Too many failed logins, wait Retry-After seconds"}})
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Session = Depends(get_db),
):
    """Log in with name and password, get an access and a refresh token."""
    key = f"{request.client.host}:{form.username}"      # one address trying one name
    wait = login_limiter.wait(key)
    if wait:
        raise HTTPException(429, f"Too many failed logins, try again in {wait} s", headers={"Retry-After": str(wait)})
    user = db.scalar(select(User).where(User.name == form.username))
    if user is None or not check_password(form.password, user.password_hash):
        login_limiter.hit(key)                          # only failed logins count
        log.warning("failed login for %s", form.username)   # the name, never the password
        raise HTTPException(401, "Wrong name or password", headers={"WWW-Authenticate": "Bearer"})
    login_limiter.reset(key)
    return new_pair(db, user)


@router.post("/refresh", response_model=Token, responses={401: {"description": "Invalid or already used refresh token"}})
def refresh(payload: RefreshIn, db: Session = Depends(get_db)):
    """Trade a refresh token for a new pair. Each refresh token works once."""
    stored = find_refresh_token(db, payload.refresh_token)
    if stored.used:
        # A used token came back: someone has a copy. Close every refresh token of this user.
        close_all(db, stored.user_id)
        raise HTTPException(401, "Refresh token reused, log in again")
    stored.used = True
    return new_pair(db, db.get(User, stored.user_id))       # commits both rows


@router.post("/logout", status_code=204, responses={401: {"description": "Invalid refresh token"}})
def logout(payload: RefreshIn, db: Session = Depends(get_db)) -> None:
    """Log out: close this refresh token."""
    stored = find_refresh_token(db, payload.refresh_token)
    stored.used = True
    db.commit()


@router.post("/logout-all", status_code=204, responses={401: {"description": "Missing, wrong or expired access token"}})
def logout_all(user: CurrentUser, db: Session = Depends(get_db)) -> None:
    """Log out on every device."""
    close_all(db, user.id)
