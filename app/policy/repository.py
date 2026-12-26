"""Chỗ duy nhất đọc bảng lending_policy. Số liệu của quy trình nạp sẵn, website không ghi vào đây."""

from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.policy.models import LendingPolicy


class PolicyRepository(ABC):
    @abstractmethod
    def policies_of(self, group_code: str) -> dict[str, LendingPolicy]:
        """Hạn mức của một nhóm bạn đọc, tra theo mã loại tài liệu."""


class SqlPolicyRepository(PolicyRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def policies_of(self, group_code: str) -> dict[str, LendingPolicy]:
        query = select(LendingPolicy).where(LendingPolicy.group_code == group_code)
        in_order = query.order_by(LendingPolicy.type_code)
        return {policy.type_code: policy for policy in self._session.scalars(in_order)}
