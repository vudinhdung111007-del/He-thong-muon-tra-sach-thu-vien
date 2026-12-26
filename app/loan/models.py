"""Lượt mượn: một bạn đọc giữ một bản tài liệu trong một khoảng thời gian."""

from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.account.models import Reader, Staff
from app.catalog.models import Copy
from app.database import Base


class Loan(Base):
    """Không bao giờ bị xóa, chỉ đóng lại khi nhận trả (NFR-07)."""

    __tablename__ = "loan"
    __table_args__ = (
        CheckConstraint("due_on >= borrowed_on", name="due_on"),
        CheckConstraint("returned_on >= borrowed_on", name="returned_on"),
        CheckConstraint("(returned_on IS NULL) = (received_by IS NULL)", name="closed"),
        # Mỗi bản chỉ có một lượt mượn đang mở (NFR-02): chốt chặn cuối cùng, nằm ngay trong CSDL.
        Index("uq_loan_open", text("(CASE WHEN returned_on IS NULL THEN accession_no END)"), unique=True),
    )

    loan_id: Mapped[int] = mapped_column(primary_key=True)
    reader_code: Mapped[str] = mapped_column(String(20), ForeignKey(Reader.user_code))
    accession_no: Mapped[str] = mapped_column(String(20), ForeignKey(Copy.accession_no))
    borrowed_on: Mapped[date]
    due_on: Mapped[date | None]  # None: không giới hạn
    returned_on: Mapped[date | None]  # None: đang mượn
    lent_by: Mapped[str] = mapped_column(String(20), ForeignKey(Staff.user_code))
    received_by: Mapped[str | None] = mapped_column(String(20), ForeignKey(Staff.user_code))

    reader: Mapped[Reader] = relationship()
    copy: Mapped[Copy] = relationship()

    def close(self, on: date, staff: str) -> None:
        if self.returned_on is not None:
            raise RuntimeError(f"{self.accession_no}: lượt mượn {self.loan_id} đã đóng từ {self.returned_on}")
        self.returned_on = on
        self.received_by = staff
