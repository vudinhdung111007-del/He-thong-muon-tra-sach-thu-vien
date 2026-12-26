"""Nhan đề, từ tra cứu và từng bản tài liệu."""

from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, SmallInteger, String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.policy.models import DocumentType
from app.text import fold


class SearchBy(StrEnum):
    """Sáu tiêu chí tra cứu (FR-01). Ba tiêu chí cuối cũng là giá trị của cột search_term.kind."""

    NAME = "name"
    ISBN = "isbn"
    DDC = "ddc"  # kí hiệu phân loại
    AUTHOR = "author"
    KEYWORD = "keyword"
    COURSE = "course"  # mã học phần


class CopyStatus(StrEnum):
    AVAILABLE = "available"  # sẵn sàng
    HELD = "held"  # giữ chỗ cho người gửi phiếu
    ON_LOAN = "on_loan"  # đang mượn


class Title(Base):
    """Một nhan đề có thể có nhiều bản."""

    __tablename__ = "title"

    title_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    type_code: Mapped[str] = mapped_column(String(10), ForeignKey(DocumentType.type_code))
    publisher: Mapped[str | None] = mapped_column(String(160))
    publish_place: Mapped[str | None] = mapped_column(String(80))
    publish_year: Mapped[int | None] = mapped_column(SmallInteger)
    isbn: Mapped[str | None] = mapped_column(String(20), unique=True)
    ddc: Mapped[str] = mapped_column(String(20))
    cutter: Mapped[str] = mapped_column(String(20))

    type: Mapped[DocumentType] = relationship()
    terms: Mapped[list["SearchTerm"]] = relationship()
    copies: Mapped[list["Copy"]] = relationship(back_populates="title", order_by="Copy.accession_no")

    @property
    def authors(self) -> list[str]:
        """Theo bảng chữ cái: search_term không lưu ai là tác giả thứ nhất."""
        return sorted((term.value for term in self.terms if term.kind == SearchBy.AUTHOR), key=fold)


class SearchTerm(Base):
    """Mỗi dòng đúng một tác giả, một từ khóa hoặc một mã học phần (1NF)."""

    __tablename__ = "search_term"
    __table_args__ = (
        CheckConstraint("kind IN ('author', 'keyword', 'course')", name="kind"),
        Index("ix_term", "kind", "value"),
    )

    title_id: Mapped[int] = mapped_column(ForeignKey(Title.title_id), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), primary_key=True)
    value: Mapped[str] = mapped_column(String(160), primary_key=True)


class Copy(Base):
    """Một cuốn cụ thể, có số ĐKCB riêng. Chuyển trạng thái đúng theo SM-1."""

    __tablename__ = "copy"
    __table_args__ = (CheckConstraint("status IN ('available', 'held', 'on_loan')", name="status"),)

    accession_no: Mapped[str] = mapped_column(String(20), primary_key=True)
    title_id: Mapped[int] = mapped_column(ForeignKey(Title.title_id))
    red_label: Mapped[bool] = mapped_column(server_default=false())  # BR-04
    status: Mapped[str] = mapped_column(String(10), server_default=CopyStatus.AVAILABLE)

    title: Mapped[Title] = relationship(back_populates="copies")

    # Không phải cột: mã bạn đọc đang được giữ chỗ, service điền từ phiếu yêu cầu.
    held_for = None  # type: str | None

    def hold(self) -> None:
        self._move({CopyStatus.AVAILABLE}, CopyStatus.HELD)

    def release(self) -> None:
        self._move({CopyStatus.HELD}, CopyStatus.AVAILABLE)

    def lend(self) -> None:
        self._move({CopyStatus.AVAILABLE, CopyStatus.HELD}, CopyStatus.ON_LOAN)

    def take_back(self) -> None:
        self._move({CopyStatus.ON_LOAN}, CopyStatus.AVAILABLE)

    def _move(self, allowed: set[CopyStatus], after: CopyStatus) -> None:
        if self.status not in allowed:
            raise RuntimeError(f"{self.accession_no}: SM-1 không cho đi từ {self.status} sang {after}")
        self.status = after
