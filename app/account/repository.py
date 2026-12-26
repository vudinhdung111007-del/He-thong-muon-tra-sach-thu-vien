"""Chỗ duy nhất đọc bảng user_account, reader, staff."""

from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from app.account.models import Reader, Staff, UserAccount


class AccountRepository(ABC):
    """Không có mã đó thì trả về None."""

    @abstractmethod
    def account(self, user_code: str) -> UserAccount | None: ...

    @abstractmethod
    def reader(self, user_code: str, *, lock: bool = False) -> Reader | None:
        """lock=True thì giữ dòng này đến hết transaction, quầy khác muốn đụng vào phải chờ."""

    @abstractmethod
    def staff(self, user_code: str) -> Staff | None: ...


class SqlAccountRepository(AccountRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def account(self, user_code: str) -> UserAccount | None:
        return self._session.get(UserAccount, user_code)

    def reader(self, user_code: str, *, lock: bool = False) -> Reader | None:
        return self._session.get(Reader, user_code, with_for_update=lock)

    def staff(self, user_code: str) -> Staff | None:
        return self._session.get(Staff, user_code)
