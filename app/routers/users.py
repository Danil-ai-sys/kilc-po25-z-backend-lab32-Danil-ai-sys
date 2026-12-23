from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Notification, RefreshToken, User
from app.schemas import NotificationOut, PasswordIn, ProfilePatch, RoleIn, UserIn, UserOut
from app.security import AdminUser, CurrentUser, check_password, get_current_user, hash_password
from app.tasks import make_thumbnail, small_path

router = APIRouter(tags=["users"])

# The first bytes of a file say what it really is. The name and content_type are only what the client says.
KINDS = {b"\x89PNG\r\n\x1a\n": ".png", b"\xff\xd8\xff": ".jpg"}


def avatar_dir() -> Path:
    folder = Path(settings.upload_dir) / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


@router.post("/users", status_code=201, response_model=UserOut, responses={409: {"description": "This name is already taken"}})
def register(body: UserIn, db: Session = Depends(get_db)):
    """Sign up. Anyone can; the name must be free."""
    user = User(
        name=body.name,
        password_hash=hash_password(body.password),
        display_name=body.display_name or body.name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/users/me", response_model=UserOut, responses={401: {"description": "Missing, wrong or expired access token"}})
def me(user: User = Depends(get_current_user)):
    """Your own profile."""
    return user


@router.get("/users/me/notifications", response_model=list[NotificationOut], responses={401: {"description": "Missing, wrong or expired access token"}})
def my_notifications(user: CurrentUser, db: Session = Depends(get_db)):
    """Your notifications, newest first."""
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.id.desc())
    return db.scalars(stmt).all()


@router.patch("/users/me", response_model=UserOut, responses={401: {"description": "Missing, wrong or expired access token"}})
def change_me(payload: ProfilePatch, user: CurrentUser, db: Session = Depends(get_db)):
    """Change your display name or bio; send only the fields that change."""
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/me/password", status_code=204, responses={401: {"description": "Missing, wrong or expired access token"}, 403: {"description": "Old password is wrong"}})
def change_password(payload: PasswordIn, user: CurrentUser, db: Session = Depends(get_db)) -> None:
    """Change your password. All your refresh tokens stop working, so log in again."""
    if not check_password(payload.old_password, user.password_hash):
        raise HTTPException(403, "Old password is wrong")
    user.password_hash = hash_password(payload.new_password)
    # Every device logged in with the old password must log in again.
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.commit()


@router.post("/users/me/avatar", response_model=UserOut, responses={401: {"description": "Missing, wrong or expired access token"}, 413: {"description": "File is too large"}, 415: {"description": "Not a PNG or JPEG image"}})
def upload_avatar(file: UploadFile, user: CurrentUser, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Upload your avatar: a PNG or JPEG file."""
    data = file.file.read(settings.avatar_max_bytes + 1)      # one byte more than allowed is enough to know
    if len(data) > settings.avatar_max_bytes:
        raise HTTPException(413, f"File is larger than {settings.avatar_max_bytes} bytes")
    ext = next((ext for start, ext in KINDS.items() if data.startswith(start)), None)
    if ext is None:
        raise HTTPException(415, "Only PNG or JPEG images")

    name = uuid4().hex + ext                 # our name, never the client's file.filename
    (avatar_dir() / name).write_bytes(data)
    if user.avatar:
        (avatar_dir() / user.avatar).unlink(missing_ok=True)
        small_path(avatar_dir() / user.avatar).unlink(missing_ok=True)
    user.avatar = name
    tasks.add_task(make_thumbnail, avatar_dir() / name)     # runs after the answer is sent
    db.commit()
    db.refresh(user)
    return user


@router.get("/users/{user_id}/avatar", responses={401: {"description": "Missing, wrong or expired access token"}, 404: {"description": "No such user or no avatar"}})
def get_avatar(
    user_id: int,
    viewer: CurrentUser,
    size: Literal["full", "small"] = "full",
    db: Session = Depends(get_db),
):
    """A user's avatar, for logged-in users. `size=small` gives a 64 x 64 copy."""
    owner = db.get(User, user_id)
    if owner is None or not owner.avatar:
        raise HTTPException(404, "No avatar")
    path = avatar_dir() / owner.avatar
    if size == "small" and small_path(path).exists():      # not made yet: give the full one
        path = small_path(path)
    return FileResponse(path)


@router.get("/users", response_model=list[UserOut], responses={401: {"description": "Missing, wrong or expired access token"}, 403: {"description": "Admins only"}})
def list_users(admin: AdminUser, db: Session = Depends(get_db)):
    """All users. Admins only."""
    return db.scalars(select(User).order_by(User.id)).all()


@router.patch("/users/{user_id}/role", response_model=UserOut, responses={401: {"description": "Missing, wrong or expired access token"}, 403: {"description": "Admins only"}, 404: {"description": "No user with this id"}})
def set_role(user_id: int, payload: RoleIn, admin: AdminUser, db: Session = Depends(get_db)):
    """Make a user an admin or a regular user. Admins only."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, f"User {user_id} not found")
    user.role = payload.role
    db.commit()
    db.refresh(user)
    return user
