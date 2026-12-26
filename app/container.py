"""Chỗ duy nhất nối service với bản cài đặt Sql của repository.

Mỗi khối `with` là một transaction: ra khỏi khối là đã commit, có lỗi thì mọi thay đổi bị bỏ.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime

from sqlalchemy.orm import Session

from app.account.repository import SqlAccountRepository
from app.account.service import AuthService
from app.catalog.repository import SqlCatalogRepository
from app.catalog.service import CatalogService
from app.database import Database
from app.loan.repository import SqlLoanRepository
from app.loan.service import LoanService
from app.policy.repository import SqlPolicyRepository
from app.request.repository import SqlRequestRepository
from app.request.service import RequestService
from app.rules import LendingRules


class Container:
    def __init__(self, database: Database, now: Callable[[], datetime]) -> None:
        self._database = database
        self._now = now

    def _today(self) -> date:
        return self._now().date()

    @contextmanager
    def auth(self) -> Iterator[AuthService]:
        with self._database.transaction() as session:
            yield AuthService(SqlAccountRepository(session))

    @contextmanager
    def catalog(self) -> Iterator[CatalogService]:
        with self._database.transaction() as session:
            yield CatalogService(SqlCatalogRepository(session), LendingRules())

    @contextmanager
    def loans(self) -> Iterator[LoanService]:
        with self._database.transaction() as session:
            yield LoanService(**_whole_library(session), today=self._today)

    @contextmanager
    def requests(self) -> Iterator[RequestService]:
        with self._database.transaction() as session:
            yield RequestService(**_whole_library(session), now=self._now)


def _whole_library(session: Session) -> dict:
    """Cho mượn và gửi phiếu đều phải xét đủ cả năm cụm dữ liệu, theo cùng một bộ luật."""
    return {
        "accounts": SqlAccountRepository(session),
        "catalog": SqlCatalogRepository(session),
        "policies": SqlPolicyRepository(session),
        "loans": SqlLoanRepository(session),
        "requests": SqlRequestRepository(session),
        "rules": LendingRules(),
    }
