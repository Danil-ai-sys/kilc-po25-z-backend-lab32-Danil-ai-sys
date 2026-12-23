"""Dependencies shared by the routers."""
from typing import Annotated

from fastapi import Depends, HTTPException

from app.limits import action_limiter
from app.models import User
from app.security import CurrentUser


def limit_actions(user: CurrentUser) -> User:
    key = f"user:{user.id}"
    wait = action_limiter.wait(key)
    if wait:
        raise HTTPException(429, "Too many requests, slow down", headers={"Retry-After": str(wait)})
    action_limiter.hit(key)
    return user


LimitedUser = Annotated[User, Depends(limit_actions)]
