"""Người dùng. Một người có thể vừa là bạn đọc, vừa là cán bộ thư viện."""

from datetime import date
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.policy.models import ReaderGroup


class CardStatus(StrEnum):
    ACTIVE = "active"
    LOCKED = "locked"


class UserAccount(Base):
    __tablename__ = "user_account"

    user_code: Mapped[str] = mapped_column(String(20), primary_key=True)  # mã ghi trên thẻ
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))  # NFR-03


class Reader(Base):
    __tablename__ = "reader"
    __table_args__ = (CheckConstraint("card_status IN ('active', 'locked')", name="card_status"),)

    user_code: Mapped[str] = mapped_column(String(20), ForeignKey(UserAccount.user_code), primary_key=True)
    group_code: Mapped[str] = mapped_column(String(10), ForeignKey(ReaderGroup.group_code))
    unit: Mapped[str] = mapped_column(String(120))  # lớp, khoa hoặc đơn vị
    card_expires_on: Mapped[date]  # ngày cuối cùng thẻ còn hiệu lực
    card_status: Mapped[str] = mapped_column(String(10), server_default=CardStatus.ACTIVE)

    account: Mapped[UserAccount] = relationship()
    group: Mapped[ReaderGroup] = relationship()

    def card_valid(self, today: date) -> bool:
        return self.card_status == CardStatus.ACTIVE and today <= self.card_expires_on


class Staff(Base):
    __tablename__ = "staff"

    user_code: Mapped[str] = mapped_column(String(20), ForeignKey(UserAccount.user_code), primary_key=True)
