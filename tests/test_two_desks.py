"""Hai người cùng ghi (AC-17, NFR-02), thử trên CSDL thật với hai kết nối riêng.

Bên A ghi xong nhưng chưa commit thì bên B bắt đầu. B phải chờ A, rồi đọc thấy số liệu mới của A.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event, func, select

from app.catalog.models import Copy
from app.errors import RefusedError
from app.loan.models import Loan
from app.loan.service import LoanLine
from app.request.models import BorrowRequest, ItemResult

PICKED, NOT_FOUND = ItemResult.PICKED, ItemResult.NOT_FOUND


def lend(reader, *numbers, request_id=None):
    """Công việc ở quầy cho mượn: trả về các bản ghi được."""

    def work(desk) -> list[str]:
        result = desk.lend(reader, [LoanLine(n) for n in numbers], "TV001", request_id)
        return [loan.accession_no for loan in result.lent]

    return work


def attempt(transaction, work):
    """Làm trong một transaction riêng: kết quả, hoặc lời từ chối."""
    try:
        with transaction() as service:
            return work(service)
    except RefusedError as error:
        return error


def second_waits_for_first(first, second):
    """Mỗi bên là (transaction, công việc). Trả về kết quả của B, và bảo đảm B thật sự phải chờ A commit."""
    started = threading.Event()

    def b():
        started.set()
        return attempt(*second)

    with ThreadPoolExecutor(max_workers=1) as pool:
        transaction, work = first
        with transaction() as service:
            work(service)
            waiting = pool.submit(b)
            started.wait()
            time.sleep(0.4)
            assert not waiting.done(), "bên B không chờ bên A"
        return waiting.result(timeout=20)


def open_loans(db, column, value) -> int:
    with db.transaction() as session:
        query = select(func.count()).select_from(Loan).where(column == value, Loan.returned_on.is_(None))
        return session.scalar(query)


def state_of(db, request_id, *numbers) -> tuple[str, ...]:
    """Trạng thái của phiếu, rồi của từng bản."""
    with db.transaction() as session:
        copies = [session.get(Copy, number).status for number in numbers]
        return (session.get(BorrowRequest, request_id).status, *copies)


def send(container, reader, *numbers) -> int:
    with container.requests() as service:
        return service.submit(reader, list(numbers)).request_id


# ---- Hai quầy cho mượn ----
def test_the_same_copy_goes_to_only_one_of_two_readers(db, container):
    """AC-17, UC-05 nhánh 6a: một người được, người kia được báo bản này vừa có người mượn."""
    late = second_waits_for_first(
        (container.loans, lend("SV001", "GT000106")), (container.loans, lend("SV005", "GT000106"))
    )
    assert "vừa có người mượn" in late.fields["GT000106"]
    assert open_loans(db, Loan.accession_no, "GT000106") == 1


def test_two_desks_cannot_push_one_reader_over_the_limit(db, container):
    """NFR-02: SV001 còn đúng một suất sách tham khảo, hai quầy ghi hai cuốn khác nhau cùng lúc."""
    late = second_waits_for_first(
        (container.loans, lend("SV001", "TK000303")), (container.loans, lend("SV001", "TK000308"))
    )
    assert "đủ 3/3" in late.fields["TK000308"]
    assert open_loans(db, Loan.reader_code, "SV001") == 3


def test_scanning_in_opposite_orders_does_not_deadlock(db, container):
    """Khóa các bản theo thứ tự số ĐKCB, nên hai quầy quét ngược nhau vẫn chỉ chờ chứ không kẹt."""
    pairs = [("GT000105", "GT000106"), ("GT000107", "GT000108"), ("GT000110", "GT000111")]
    for low, high in pairs:
        together = threading.Barrier(2)

        def desk(reader, *numbers, together=together):
            together.wait()
            return attempt(container.loans, lend(reader, *numbers))

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(desk, "SV001", low, high)
            b = pool.submit(desk, "SV005", high, low)
            results = [a.result(timeout=20), b.result(timeout=20)]
        winners = [r for r in results if isinstance(r, list)]
        assert len(winners) == 1, results
        assert set(winners[0]) == {low, high}


# ---- Cho mượn theo phiếu trong lúc người khác đụng vào phiếu hoặc bản của phiếu ----
def test_a_request_being_collected_cannot_be_cancelled(db, container):
    """SM-2: quầy A ghi mượn theo phiếu 3 thì quầy B hủy sau phải được báo là phiếu đã đóng."""
    late = second_waits_for_first(
        (container.loans, lend("SV005", "CN000205", request_id=3)),
        (container.requests, lambda service: service.cancel(3).status),
    )
    assert late.problem.code == "REQUEST_NOT_READY"
    assert state_of(db, 3, "CN000205") == ("closed", "on_loan")


def test_a_request_being_cancelled_cannot_be_collected(db, container):
    """Ngược lại: đã hủy trước thì người đến nhận được báo, không có bản nào vừa trả về giá vừa ghi mượn."""
    late = second_waits_for_first(
        (container.requests, lambda service: service.cancel(3)),
        (container.loans, lend("SV005", "CN000205", request_id=3)),
    )
    assert late.problem.code == "REQUEST_NOT_READY"
    assert state_of(db, 3, "CN000205") == ("cancelled", "available")


def test_a_copy_left_at_the_desk_goes_back_without_a_deadlock(db, container):
    """Bạn đọc chỉ lấy GT000106 trong hai bản giữ chỗ. Bản kia về "sẵn sàng", quầy B ghi mượn được ngay."""
    request = send(container, "SV005", "GT000105", "GT000106")
    with container.requests() as service:
        service.record(request, "GT000105", PICKED)
        service.record(request, "GT000106", PICKED)
    late = second_waits_for_first(
        (container.loans, lend("SV005", "GT000106", request_id=request)),
        (container.loans, lend("SV001", "GT000105", "GT000106")),
    )
    assert late == ["GT000105"]
    assert state_of(db, request, "GT000105", "GT000106") == ("closed", "on_loan", "on_loan")


# ---- Hai cán bộ cùng xử lý phiếu ----
def test_the_last_two_results_recorded_together_make_the_request_ready(db, container):
    """UC-04 bước 4: mỗi người ghi một cuốn, ai cũng tưởng cuốn kia còn đang tìm thì phiếu sẽ kẹt mãi."""
    request = send(container, "SV005", "GT000106", "TK000303")
    late = second_waits_for_first(
        (container.requests, lambda service: service.record(request, "GT000106", PICKED)),
        (container.requests, lambda service: service.record(request, "TK000303", NOT_FOUND).status),
    )
    assert late == "ready"
    assert state_of(db, request, "GT000106", "TK000303") == ("ready", "held", "available")


def test_one_copy_is_held_for_only_one_request(db, container):
    """UC-04 nhánh 3a: hai phiếu cùng xin một bản, vì gửi phiếu chưa giữ chỗ."""
    first, second = send(container, "SV005", "GT000106"), send(container, "SV001", "GT000106")
    late = second_waits_for_first(
        (container.requests, lambda service: service.record(first, "GT000106", PICKED)),
        (container.requests, lambda service: service.record(second, "GT000106", PICKED).status),
    )
    assert late.problem.code == "COPY_TAKEN"
    assert state_of(db, first, "GT000106") == ("ready", "held")
    assert state_of(db, second) == ("processing",)


# ---- Bạn đọc gửi phiếu ----
def test_pressing_send_twice_makes_one_request(db, container):
    late = second_waits_for_first(
        (container.requests, lambda service: service.submit("SV005", ["GT000106"])),
        (container.requests, lambda service: service.submit("SV005", ["GT000106"]).request_id),
    )
    assert "đã có trong phiếu số 5" in late.fields["GT000106"]


def test_two_requests_cannot_share_the_last_place(db, container):
    """AC-04 khi gửi cùng lúc: SV001 đang chờ 4 cuốn chuyên ngành, chỉ còn một suất."""
    send(container, "SV001", "CN000202", "CN000203", "CN000206")
    late = second_waits_for_first(
        (container.requests, lambda service: service.submit("SV001", ["CN000208"])),
        (container.requests, lambda service: service.submit("SV001", ["CN000209"]).request_id),
    )
    assert "đủ 5/5" in late.fields["CN000209"]


def test_a_loan_made_meanwhile_counts_against_the_request(db, container):
    """NFR-02: SV001 đang chờ một cuốn chuyên ngành. Quầy vừa ghi mượn thêm bốn cuốn thì phiếu gửi cùng lúc
    phải thấy là đã hết suất."""
    late = second_waits_for_first(
        (container.loans, lend("SV001", "CN000202", "CN000203", "CN000206", "CN000208")),
        (container.requests, lambda service: service.submit("SV001", ["CN000209"]).request_id),
    )
    assert "đủ 5/5" in late.fields["CN000209"]


# ---- Quy tắc chung cho mọi lệnh ghi ----
@pytest.mark.parametrize(
    ("open_service", "work"),
    [
        ("loans", lend("SV005", "GT000106", "CN000205", request_id=3)),
        ("loans", lambda service: service.take_back(9, "TV001")),
        ("requests", lambda service: service.submit("SV005", ["GT000106"])),
        ("requests", lambda service: service.record(4, "TK000309", PICKED)),
        ("requests", lambda service: service.cancel(3)),
    ],
    ids=["cho_muon", "nhan_tra", "gui_phieu", "ghi_ket_qua", "huy_phieu"],
)
def test_every_lock_comes_before_the_first_plain_read(db, container, open_service, work):
    """MySQL chụp số liệu ở lệnh đọc thường đầu tiên. Khóa sau lệnh đó thì có chờ cũng vẫn thấy số liệu cũ."""
    if db.engine.dialect.name != "mysql":
        pytest.skip("SQLite khóa cả file ngay từ BEGIN IMMEDIATE")
    reads = []

    def watch(connection, cursor, statement, *more) -> None:
        if statement.startswith("SELECT"):
            reads.append("FOR UPDATE" in statement)

    event.listen(db.engine, "before_cursor_execute", watch)
    try:
        with getattr(container, open_service)() as service:
            work(service)
    finally:
        event.remove(db.engine, "before_cursor_execute", watch)
    assert reads[0], "lệnh đọc đầu tiên phải là lệnh khóa"
    assert reads == sorted(reads, reverse=True), "có lệnh khóa đứng sau lệnh đọc thường"
