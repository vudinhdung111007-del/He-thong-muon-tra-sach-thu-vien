"""Bảng hạn mức của quy trình 2020 (tr. 5, 6), mỗi ô một ca ngay tại ngưỡng.

Số dưới đây chép từ quy trình, còn website đọc từ CSDL, nên seed.sql sai một số là test này đỏ.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.account.models import Reader, UserAccount
from app.catalog.models import Copy, Title
from app.loan.models import Loan
from app.policy.models import LendingPolicy, ReaderGroup
from tests.builders import TODAY

TABLE = [  # nhóm bạn đọc, loại tài liệu, số cuốn, số ngày (None là quy định không nêu)
    ("SV", "GT", 10, 150),
    ("SV", "CN", 5, 90),
    ("SV", "TK", 3, 15),
    ("CBGV", "GT", 10, None),
    ("CBGV", "CN", 5, None),
    ("CBGV", "TK", 5, 15),
    ("NCV", "GT", 5, 150),
    ("NCV", "CN", 10, 30),
    ("NCV", "TK", 10, 15),
    ("KHAC", "GT", 3, 15),  # nhóm này tính chung ba loại, tổng cộng 3 cuốn
    ("KHAC", "CN", 3, 15),
    ("KHAC", "TK", 3, 15),
]
GROUPS = [  # nhóm bạn đọc, số tài liệu mỗi lần mượn, tổng số cuốn tính chung (None là quy định không nêu)
    ("SV", 5, None),
    ("CBGV", None, None),
    ("NCV", None, None),
    ("KHAC", None, 3),
]


def test_the_website_starts_with_the_numbers_of_the_process(db):
    """BR-02, BR-03, BR-05."""
    with db.transaction() as session:
        groups = session.scalars(select(ReaderGroup)).all()
        assert {(g.group_code, g.max_per_loan, g.max_total) for g in groups} == set(GROUPS)
        policies = session.scalars(select(LendingPolicy)).all()
        assert {(p.group_code, p.type_code, p.max_copies, p.loan_days) for p in policies} == set(TABLE)


@pytest.fixture
def two_copies_for(db):
    """Thêm một bạn đọc đang giữ `held` cuốn cùng loại; trả về số ĐKCB của hai bản cùng loại còn trên giá."""

    def add(group: str, kind: str, held: int) -> list[str]:
        numbers = [f"THU{n:06}" for n in range(held + 2)]
        with db.transaction() as session:
            session.add(UserAccount(user_code="THU", full_name="Người thử", password_hash="-"))
            session.add(Title(title_id=9999, name="Nhan đề thử", type_code=kind, ddc="000", cutter="T1"))
            session.flush()
            session.add(
                Reader(user_code="THU", group_code=group, unit="-", card_expires_on=date(2027, 12, 31))
            )
            for n, number in enumerate(numbers):
                session.add(
                    Copy(accession_no=number, title_id=9999, status="on_loan" if n < held else "available")
                )
            session.flush()
            for number in numbers[:held]:
                session.add(Loan(reader_code="THU", accession_no=number, borrowed_on=TODAY, lent_by="TV001"))
        return numbers[held:]

    return add


@pytest.mark.parametrize(("group", "kind", "most", "days"), TABLE, ids=[f"{g}_{k}" for g, k, *_ in TABLE])
def test_each_cell_at_its_boundary(container, two_copies_for, group, kind, most, days):
    """AC-09, AC-10, AC-12: đang giữ N-1 cuốn thì cuốn thứ N được nhận, cuốn sau đó bị từ chối vì đủ N/N."""
    numbers = two_copies_for(group, kind, held=most - 1)
    with container.loans() as desk:
        last_allowed, one_too_many = desk.preview("THU", numbers)
        assert last_allowed.problem is None
        assert last_allowed.due_by_hand is (days is None)
        assert f"đủ {most}/{most}" in one_too_many.problem
