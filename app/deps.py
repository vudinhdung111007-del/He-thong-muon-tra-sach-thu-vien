"""Ai đang gọi API, và người đó có được phép không (FR-13)."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Path, Request
from pydantic import StringConstraints

from app.account.service import Role, User
from app.container import Container
from app.errors import ForbiddenError, NotLoggedInError, Problem

# Mã ghi trên thẻ, số ĐKCB: người gõ hay máy quét có thể thừa khoảng trắng, viết thường.
Code = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=20)]

MAX_ID = 2**31 - 1  # INT của MySQL
RowId = Annotated[int, Path(alias="id", ge=1, le=MAX_ID)]  # {id} trong đường dẫn
MAX_ITEMS = 30  # chặn danh sách quá dài; nhóm được mượn nhiều nhất là NCV, tổng 25 cuốn


def get_container(request: Request) -> Container:
    return request.app.state.container


Services = Annotated[Container, Depends(get_container)]


def find_user(request: Request, services: Services) -> User | None:
    """Cookie chỉ giữ mã người dùng. Vai trò đọc lại từ CSDL ở mỗi lời gọi, đổi là có hiệu lực ngay."""
    code = request.session.get("user")
    if code is None:
        return None
    with services.auth() as auth:
        return auth.who_is(code)


MaybeUser = Annotated[User | None, Depends(find_user)]


def require_user(user: MaybeUser) -> User:
    if user is None:
        raise NotLoggedInError(
            Problem("NOT_LOGGED_IN", "Chưa đăng nhập, hoặc phiên làm việc đã hết hạn. Hãy đăng nhập lại.")
        )
    return user


LoggedInUser = Annotated[User, Depends(require_user)]


def only(role: Role, refusal: Problem) -> Callable[[User], User]:
    """Dependency chỉ cho người có vai trò này đi tiếp."""

    def check(user: LoggedInUser) -> User:
        if role not in user.roles:
            raise ForbiddenError(refusal)
        return user

    return check


READER_ONLY = Problem(
    "READER_ONLY", "Chức năng này chỉ dành cho bạn đọc. Đăng nhập bằng tài khoản bạn đọc để dùng."
)
STAFF_ONLY = Problem(
    "STAFF_ONLY", "Chức năng này chỉ dành cho cán bộ thư viện. Đăng nhập bằng tài khoản cán bộ để dùng."
)

ReaderUser = Annotated[User, Depends(only(Role.READER, READER_ONLY))]
StaffUser = Annotated[User, Depends(only(Role.STAFF, STAFF_ONLY))]
