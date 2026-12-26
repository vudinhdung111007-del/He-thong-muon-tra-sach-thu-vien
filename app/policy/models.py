"""Quy định mượn. Số liệu nằm trong CSDL, lấy nguyên từ quy trình QT.03.TV.DV (tr. 5, 6)."""

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ReaderGroup(Base):
    """Nhóm bạn đọc: SV, CBGV, NCV, KHAC."""

    __tablename__ = "reader_group"
    __table_args__ = (
        CheckConstraint("max_per_loan >= 1", name="max_per_loan"),
        CheckConstraint("max_total >= 1", name="max_total"),
    )

    group_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    max_per_loan: Mapped[int | None] = mapped_column(SmallInteger)  # None: quy định không nêu
    max_total: Mapped[int | None] = mapped_column(SmallInteger)  # None: không tính chung mọi loại


class DocumentType(Base):
    """Loại tài liệu: GT, CN, TK, BTC."""

    __tablename__ = "document_type"

    type_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    can_borrow: Mapped[bool] = mapped_column(server_default=true())  # BR-04


class LendingPolicy(Base):
    """Hạn mức của một nhóm bạn đọc với một loại tài liệu (BR-03, BR-05)."""

    __tablename__ = "lending_policy"
    __table_args__ = (
        CheckConstraint("max_copies >= 1", name="max_copies"),
        CheckConstraint("loan_days >= 1", name="loan_days"),
    )

    group_code: Mapped[str] = mapped_column(String(10), ForeignKey(ReaderGroup.group_code), primary_key=True)
    type_code: Mapped[str] = mapped_column(String(10), ForeignKey(DocumentType.type_code), primary_key=True)
    max_copies: Mapped[int] = mapped_column(SmallInteger)
    loan_days: Mapped[int | None] = mapped_column(SmallInteger)  # None: quy định không nêu

    type: Mapped[DocumentType] = relationship()
