from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class UserIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",                             # a body with "role" gets 422
        json_schema_extra={"examples": [{"name": "aida", "password": "kilc-2026-pass", "display_name": "Aida"}]},
    )
    name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = None


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    display_name: str
    role: str
    bio: str | None = None
    avatar_url: str | None = None


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")       # name, role and password cannot change here

    display_name: Annotated[str, Field(min_length=1, max_length=64)] | None = None
    bio: Annotated[str, Field(max_length=200)] | None = None


class PasswordIn(BaseModel):
    old_password: str
    new_password: Annotated[str, Field(min_length=8, max_length=128)]


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str


class RefreshIn(BaseModel):
    refresh_token: str


class RoleIn(BaseModel):
    role: Literal["user", "admin"]


class LotIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"title": "Old bike", "start_price": 5000}]})

    title: str = Field(min_length=1, max_length=200)
    start_price: int = Field(ge=0)


class LotPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    start_price: int | None = Field(default=None, ge=0)


class LotOut(BaseModel):
    id: int
    title: str
    start_price: int
    owner: str


class BidIn(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"amount": 6000}]})

    amount: int = Field(gt=0)


class BidOut(BaseModel):
    type: str
    id: int
    author: str
    amount: int


def lot_out(lot) -> dict:
    return {"id": lot.id, "title": lot.title, "start_price": lot.start_price, "owner": lot.owner.name}


def bid_out(bid) -> dict:
    return {"type": "bid", "id": bid.id, "author": bid.user.name, "amount": bid.amount}
