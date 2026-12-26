"""Các lớp nghiệp vụ tự giữ trạng thái của mình (SM-1, SM-2, UC-06)."""

from datetime import date

import pytest

from app.catalog.models import Copy
from app.loan.models import Loan
from app.request.models import BorrowRequest, ItemResult
from tests.builders import TODAY, a_copy, a_reader, a_request

# SM-1: (trạng thái đầu, việc, trạng thái sau)
MOVES = [
    ("available", "hold", "held"),
    ("held", "release", "available"),
    ("available", "lend", "on_loan"),
    ("held", "lend", "on_loan"),
    ("on_loan", "take_back", "available"),
]


@pytest.mark.parametrize(("before", "action", "after"), MOVES)
def test_copy_follows_its_state_machine(before, action, after):
    copy = a_copy(status=before)
    getattr(copy, action)()
    assert copy.status == after


@pytest.mark.parametrize(
    ("before", "action"),
    [
        (before, action)
        for before in ("available", "held", "on_loan")
        for action in ("hold", "release", "lend", "take_back")
        if (before, action) not in {(b, a) for b, a, _ in MOVES}
    ],
)
def test_copy_refuses_any_other_move(before, action):
    """Gọi sai trình tự là lỗi lập trình, phải báo to chứ không lặng lẽ bỏ qua (ch. 9, slide 27)."""
    copy = a_copy(status=before)
    with pytest.raises(RuntimeError, match=copy.accession_no):
        getattr(copy, action)()
    assert copy.status == before


def test_closing_a_loan_records_the_day_and_the_staff():
    """AC-15, UC-06 bước 4."""
    loan = Loan(reader_code="SV002", accession_no="TK000304", borrowed_on=date(2026, 12, 11), lent_by="TV001")
    loan.close(TODAY, "TV002")
    assert (loan.returned_on, loan.received_by) == (TODAY, "TV002")


def test_a_closed_loan_cannot_be_closed_again():
    loan = Loan(reader_code="SV002", accession_no="TK000304", borrowed_on=date(2026, 12, 11), lent_by="TV001")
    loan.close(TODAY, "TV002")
    with pytest.raises(RuntimeError, match="TK000304"):
        loan.close(TODAY, "TV001")
    assert loan.received_by == "TV002"


# ---- SM-2: phiếu yêu cầu ----
def two_to_search() -> tuple[BorrowRequest, Copy, Copy]:
    first, second = a_copy("CN000207"), a_copy("TK000309")
    return a_request(a_reader(), status="processing", searching=[first, second]), first, second


def test_picking_a_copy_holds_it_and_the_request_goes_on():
    """SM-2: ghi "đã lấy" mà còn tài liệu đang tìm thì phiếu vẫn đang xử lý."""
    request, first, second = two_to_search()
    request.record("CN000207", ItemResult.PICKED)
    assert (request.status, first.status, second.status) == ("processing", "held", "available")


@pytest.mark.parametrize(
    ("first", "last", "status"),
    [
        (ItemResult.PICKED, ItemResult.NOT_FOUND, "ready"),
        (ItemResult.NOT_FOUND, ItemResult.PICKED, "ready"),
        (ItemResult.PICKED, ItemResult.PICKED, "ready"),
        (ItemResult.NOT_FOUND, ItemResult.NOT_FOUND, "closed"),
    ],
    ids=["AC-06", "nguoc_lai", "du_ca_hai", "UC-04_4a"],
)
def test_the_last_result_decides_where_the_request_goes(first, last, status):
    """AC-06, UC-04 bước 4 và nhánh 4a: lấy được ít nhất một bản thì mời đến nhận, không thì tự đóng."""
    request, *copies = two_to_search()
    request.record("CN000207", first)
    request.record("TK000309", last)
    assert request.status == status
    assert [copy.status == "held" for copy in copies] == [r == ItemResult.PICKED for r in (first, last)]


def test_a_result_is_written_only_once():
    request, first, _ = two_to_search()
    request.record("CN000207", ItemResult.PICKED)
    with pytest.raises(RuntimeError, match="CN000207"):
        request.record("CN000207", ItemResult.NOT_FOUND)
    assert first.status == "held"


def test_closing_a_request_releases_the_copies_nobody_took():
    """SM-2: ghi mượn xong thì đóng phiếu và hủy giữ các bản không được ghi."""
    taken, left, missing = a_copy("GT000106", "held"), a_copy("CN000205", "held"), a_copy("CN000209")
    request = a_request(a_reader(), taken, left, not_found=[missing])
    taken.lend()
    request.close()
    assert request.status == "closed"
    assert [taken.status, left.status, missing.status] == ["on_loan", "available", "available"]


def test_cancelling_a_request_releases_everything_it_held():
    """UC-04 nhánh 5a. Bản không tìm thấy có thể đang ở tay người khác, không được đụng tới."""
    first, second, missing = (
        a_copy("GT000106", "held"),
        a_copy("CN000205", "held"),
        a_copy("CN000209", "held"),
    )
    request = a_request(a_reader(), first, second, not_found=[missing])
    request.cancel()
    assert request.status == "cancelled"
    assert [first.status, second.status, missing.status] == ["available", "available", "held"]


@pytest.mark.parametrize("action", ["close", "cancel"])
@pytest.mark.parametrize("status", ["processing", "closed", "cancelled"])
def test_only_a_ready_request_can_be_finished(status, action):
    copy = a_copy(status="held")
    request = a_request(a_reader(), copy, request_id=7, status=status)
    with pytest.raises(RuntimeError, match="phiếu 7"):
        getattr(request, action)()
    assert (request.status, copy.status) == (status, "held")
