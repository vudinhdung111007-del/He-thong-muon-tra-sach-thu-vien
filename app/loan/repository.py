"""Chỗ duy nhất đọc và ghi bảng loan."""

from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.loan.models import Loan


class LoanRepository(ABC):
    @abstractmethod
    def open_of(self, reader: str) -> list[Loan]:
        """Các lượt bạn đọc này đang mượn, lượt mượn trước đứng trước."""

    @abstractmethod
    def open_for(self, copy_no: str) -> Loan | None:
        """Lượt mượn đang mở của một bản tài liệu."""

    @abstractmethod
    def get(self, loan_id: int, *, lock: bool = False) -> Loan | None: ...

    @abstractmethod
    def add(self, loan: Loan) -> None:
        """Lưu lượt mượn mới và điền loan_id cho nó."""


class SqlLoanRepository(LoanRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def open_of(self, reader: str) -> list[Loan]:
        query = (
            select(Loan)
            .where(Loan.reader_code == reader, Loan.returned_on.is_(None))
            .order_by(Loan.borrowed_on, Loan.loan_id)
        )
        return list(self._session.scalars(query))

    def open_for(self, copy_no: str) -> Loan | None:
        query = select(Loan).where(Loan.accession_no == copy_no, Loan.returned_on.is_(None))
        return self._session.scalars(query).one_or_none()

    def get(self, loan_id: int, *, lock: bool = False) -> Loan | None:
        return self._session.get(Loan, loan_id, with_for_update=lock)

    def add(self, loan: Loan) -> None:
        self._session.add(loan)
        self._session.flush()  # gửi INSERT ngay để có loan_id, và để uq_loan_open lên tiếng ngay nếu trùng
