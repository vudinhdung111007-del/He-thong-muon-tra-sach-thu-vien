"""Lending Rules: bốn luật mượn trả, mỗi luật viết đúng một lần. Loan Service và Request Service cùng dùng."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from app.account.models import CardStatus, Reader
from app.catalog.models import Copy, CopyStatus
from app.errors import Problem
from app.policy.models import LendingPolicy


@dataclass(frozen=True)
class Limit:
    """Các mức trần cho tài liệu đang xét. None là quy định không nêu."""

    type_name: str
    per_type: int
    total: int | None
    per_loan: int | None

    @classmethod
    def of(cls, reader: Reader, policy: LendingPolicy) -> "Limit":
        group = reader.group
        return cls(policy.type.name, policy.max_copies, group.max_total, group.max_per_loan)


@dataclass(frozen=True)
class Held:
    """Số tài liệu đã có trước tài liệu đang xét."""

    of_type: int
    total: int
    this_loan: int
    waiting: int = 0  # phần của total đang nằm trong phiếu yêu cầu, chưa mượn


class Basket:
    """Số cuốn đã tính vào hạn mức, cộng dần những cuốn vừa được nhận trong lần này."""

    def __init__(self, borrowed: Iterable[str], waiting: Iterable[str] = ()) -> None:
        """Mã loại của từng cuốn đang mượn, và của từng cuốn đang chờ trong phiếu yêu cầu."""
        asked = Counter(waiting)
        self._by_type = Counter(borrowed) + asked
        self._waiting = asked.total()
        self._this_loan = 0

    def held(self, type_code: str) -> Held:
        return Held(self._by_type[type_code], self._by_type.total(), self._this_loan, self._waiting)

    def add(self, type_code: str) -> None:
        self._by_type[type_code] += 1
        self._this_loan += 1


def copy_not_found(number: str) -> Problem:
    return Problem("COPY_NOT_FOUND", f"Không có số ĐKCB {number}. Kiểm tra lại số dán trên tài liệu.")


def request_not_found(request_id: int) -> Problem:
    return Problem("REQUEST_NOT_FOUND", f"Không có phiếu số {request_id}. Kiểm tra lại số phiếu.")


class LendingRules:
    """Mỗi phép kiểm tra trả về None khi không có gì sai, hoặc lý do từ chối."""

    def card_problem(self, reader: Reader, today: date) -> Problem | None:
        if reader.card_valid(today):
            return None
        if reader.card_status == CardStatus.LOCKED:
            return Problem("CARD_LOCKED", "Thẻ đang bị khóa. Mở khóa thẻ rồi mới mượn được.")
        return Problem(
            "CARD_EXPIRED",
            f"Thẻ hết hạn ngày {reader.card_expires_on:%d/%m/%Y}. Gia hạn thẻ rồi mới mượn được.",
        )

    def copy_problem(self, copy: Copy, reader: str = "") -> Problem | None:
        """Không nêu bạn đọc thì bản đang giữ chỗ coi như giữ cho người khác."""
        if copy.red_label:
            return Problem("RED_LABEL", "Tài liệu dán dấu đỏ chỉ đọc tại chỗ, không được mượn về nhà.")
        if not copy.title.type.can_borrow:
            name = copy.title.type.name
            return Problem("READ_IN_LIBRARY", f"{name} chỉ đọc tại chỗ, không được mượn về nhà.")
        if copy.status == CopyStatus.ON_LOAN:
            return Problem("ON_LOAN", "Bản này đang có người mượn. Hãy lấy bản khác.")
        if copy.status == CopyStatus.HELD and copy.held_for != reader:
            return Problem("HELD_FOR_OTHER", "Bản này đang giữ chỗ cho bạn đọc khác. Hãy lấy bản khác.")
        return None

    def limit_problem(self, limit: Limit, held: Held) -> Problem | None:
        name = limit.type_name[0].lower() + limit.type_name[1:]
        counted = ", tính cả cuốn đang chờ" if held.waiting else ""
        if limit.total is not None and held.total >= limit.total:
            return Problem(
                "TOTAL_LIMIT",
                f"Đã đủ {held.total}/{limit.total} tài liệu, tính chung mọi loại{counted}. "
                "Bỏ bớt một cuốn khác, hoặc trả một cuốn trước.",
            )
        if held.of_type >= limit.per_type:
            return Problem(
                "TYPE_LIMIT",
                f"Đã đủ {held.of_type}/{limit.per_type} {name}{counted}. "
                "Bỏ bớt một cuốn cùng loại, hoặc trả một cuốn trước.",
            )
        if limit.per_loan is not None and held.this_loan >= limit.per_loan:
            return Problem(
                "LOAN_LIMIT",
                f"Mỗi lần mượn tối đa {limit.per_loan:02d} tài liệu. "
                "Muốn lấy cuốn này thì bỏ bớt một cuốn khác.",
            )
        return None

    def due_date(self, start: date, days: int) -> date:
        """BR-05: ngày mượn cộng đúng số ngày trong quy trình."""
        return start + timedelta(days=days)
