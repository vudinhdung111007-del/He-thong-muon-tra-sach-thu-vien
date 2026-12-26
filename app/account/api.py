"""Auth API: ba endpoint /session (UC-07)."""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints

from app.account.service import User
from app.api_errors import errors
from app.deps import Code, LoggedInUser, Services

router = APIRouter(prefix="/session", tags=["Đăng nhập"])


class LoginIn(BaseModel):
    username: Code
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class UserOut(BaseModel):
    user_code: str
    full_name: str
    roles: list[str]

    @classmethod
    def of(cls, user: User) -> "UserOut":
        return cls(user_code=user.user_code, full_name=user.full_name, roles=sorted(user.roles))


class MessageOut(BaseModel):
    message: str


@router.post("", summary="Đăng nhập", responses=errors(401, 422))
def log_in(body: LoginIn, request: Request, services: Services) -> UserOut:
    with services.auth() as auth:
        user = auth.log_in(body.username, body.password)
    request.session.clear()
    request.session["user"] = user.user_code  # cookie chỉ giữ mã, không giữ tên hay vai trò
    return UserOut.of(user)


@router.get("", summary="Ai đang đăng nhập, vai trò gì", responses=errors(401))
def who_am_i(user: LoggedInUser) -> UserOut:
    return UserOut.of(user)


@router.delete("", summary="Đăng xuất", responses=errors(401))
def log_out(user: LoggedInUser, request: Request) -> MessageOut:
    request.session.clear()
    return MessageOut(message="Đã đăng xuất.")
