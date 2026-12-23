"""Work that runs after the answer has gone to the client (BackgroundTasks)."""
from pathlib import Path

from PIL import Image

from app.database import SessionLocal
from app.models import Notification

SMALL = (64, 64)


def small_path(path: Path) -> Path:
    """uploads/avatars/abc.png -> uploads/avatars/abc-small.png"""
    return path.with_name(f"{path.stem}-small{path.suffix}")


def make_thumbnail(path: Path) -> None:
    try:
        with Image.open(path) as image:
            image.thumbnail(SMALL)          # keeps the shape: 300 x 200 becomes 64 x 43
            image.save(small_path(path))
    except OSError:
        # Starts like a picture, but the rest is broken. The client got 200 long ago,
        # so there is nobody to tell: no small copy, ?size=small gives the full file.
        print(f"thumbnail failed: {path.name}")


def notify(user_id: int, text: str) -> None:
    # The request's session is already closed when this runs: open a new one.
    with SessionLocal() as session:
        session.add(Notification(user_id=user_id, text=text))
        session.commit()
