"""Auth Service: đăng nhập (UC-07) và vai trò của từng người (FR-13)."""

from dataclasses import dataclass
from enum import StrEnum

from app.account.models import UserAccount
from app.account.passwords import hash_password, password_matches
from app.account.repository import AccountRepository
from app.errors import NotLoggedInError, Problem

# Một câu chung, không nói sai phần nào (nhánh 2a), để người lạ không dò được mã nào có thật.
WRONG_LOGIN = Problem(
    "WRONG_LOGIN", "Sai tên đăng nhập hoặc mật khẩu. Nhập lại, hoặc hỏi quầy ở phòng 104 nhà A4."
)
NOBODY = hash_password("không ai dùng mật khẩu này")


class Role(StrEnum):
    READER = "reader"
    STAFF = "staff"  # CBTV


@dataclass(frozen=True)
class User:
    user_code: str
    full_name: str
    roles: frozenset[Role]


class AuthService:
    def __init__(self, accounts: AccountRepository) -> None:
        self._accounts = accounts

    def log_in(self, user_code: str, password: str) -> User:
        account = self._accounts.account(user_code)
        # Mã không có thật vẫn băm một lần, để thời gian trả lời không tố cáo điều đó.
        matches = password_matches(password, account.password_hash if account else NOBODY)
        if account is None or not matches:
            raise NotLoggedInError(WRONG_LOGIN)
        return self._with_roles(account)

    def who_is(self, user_code: str) -> User | None:
        account = self._accounts.account(user_code)
        return self._with_roles(account) if account else None

    def _with_roles(self, account: UserAccount) -> User:
        """Vai trò suy ra từ việc có hồ sơ bạn đọc, hồ sơ cán bộ hay cả hai."""
        roles = set()
        if self._accounts.reader(account.user_code):
            roles.add(Role.READER)
        if self._accounts.staff(account.user_code):
            roles.add(Role.STAFF)
        return User(account.user_code, account.full_name, frozenset(roles))
