"""Loan Service: mỗi nhánh rẽ của UC-01, UC-05, UC-06 có ít nhất một test. Không cần CSDL.

Chữ đầu mỗi docstring là mã nhánh hoặc mã AC mà test đó chứng minh.
"""

from datetime import date

import pytest

from app.errors import InvalidInputError, NotFoundError, RefusedError
from app.loan.service import LoanLine, LoanService
from tests.builders import TODAY, a_copy, a_reader, a_request, an_open_loan
from tests.in_memory import a_library


def desk(*, today=TODAY, **library) -> LoanService:
    """Một quầy có đúng những thứ test cần."""
    return LoanService(**a_library(**library), today=lambda: today)


def scan(*numbers: str) -> list[LoanLine]:
    return [LoanLine(number) for number in numbers]


def verdicts(lines: list[LoanLine]) -> list[tuple[str, str | None]]:
    """Từng số ĐKCB kèm mã lý do từ chối, None là được nhận."""
    return [(line.accession_no, line.problem and line.problem.code) for line in lines]


# ---- UC-01, kiểm tra thẻ ----
def test_check_reader_shows_what_is_held_against_the_limits():
    """UC-01 bước 3: hồ sơ, tài liệu đang giữ kèm hạn trả, số cuốn từng loại so với hạn mức."""
    an = a_reader("SV001")
    loans = [
        an_open_loan(an, "TK000302", due=date(2026, 12, 29)),
        an_open_loan(an, "TK000305", due=date(2026, 12, 31)),
    ]
    status = desk(readers=[an], loans=loans).check_reader("SV001")
    assert status.reader is an
    assert status.card_problem is None
    assert [(loan.accession_no, f"{loan.due_on:%d/%m/%Y}") for loan in status.loans] == [
        ("TK000302", "29/12/2026"),
        ("TK000305", "31/12/2026"),
    ]
    assert {c.type_code: (c.held, c.max_copies) for c in status.counts} == {
        "GT": (0, 10),
        "CN": (0, 5),
        "TK": (2, 3),
    }


def test_unknown_reader_code_is_reported():
    """UC-01 nhánh 1a."""
    with pytest.raises(NotFoundError) as error:
        desk().check_reader("SV999")
    assert error.value.problem.code == "READER_NOT_FOUND"
    assert "SV999" in error.value.problem


@pytest.mark.parametrize(
    ("reader", "code"),
    [
        (a_reader(expires=date(2026, 12, 24)), "CARD_EXPIRED"),
        (a_reader(status="locked"), "CARD_LOCKED"),
    ],
    ids=["AC-07_het_han", "AC-08_bi_khoa"],
)
def test_bad_card_is_explained_and_nothing_can_be_lent(reader, code):
    """UC-01 nhánh 2a, 2b; UC-05 nhánh 1a: báo lý do, không cho ghi mượn."""
    copy = a_copy("GT000106")
    service = desk(readers=[reader], copies=[copy])
    assert service.check_reader("SV001").card_problem.code == code
    with pytest.raises(RefusedError) as seen_early:
        service.preview("SV001", ["GT000106"])
    with pytest.raises(RefusedError) as seen_late:
        service.lend("SV001", scan("GT000106"), "TV001")
    assert seen_early.value.problem.code == seen_late.value.problem.code == code
    assert copy.status == "available"


def test_an_overdue_loan_does_not_block_the_card():
    """UC-01 hậu điều kiện: đang giữ tài liệu quá hạn vẫn mượn thêm được trong hạn mức."""
    an = a_reader()
    late = an_open_loan(an, "TK000302", due=date(2026, 12, 14))
    service = desk(readers=[an], copies=[a_copy("GT000106")], loans=[late])
    assert service.check_reader("SV001").card_problem is None
    assert verdicts(service.preview("SV001", ["GT000106"])) == [("GT000106", None)]


# ---- UC-05 bước 3, 4: kiểm tra từng tài liệu, chưa ghi gì ----
def test_preview_shows_each_document_with_its_due_date():
    """UC-05 bước 4: hiện nhan đề, loại, hạn trả theo đúng thứ tự gửi lên."""
    service = desk(readers=[a_reader()], copies=[a_copy("TK000308"), a_copy("GT000106")])
    book, reference = service.preview("SV001", ["GT000106", "TK000308"])
    assert (book.accession_no, book.title, book.type_name, book.due_on, book.due_by_hand) == (
        "GT000106",
        "Nhan đề GT000106",
        "Giáo trình",
        date(2027, 5, 24),
        False,
    )
    assert (reference.accession_no, reference.due_on) == ("TK000308", date(2027, 1, 9))


def test_preview_writes_nothing():
    """UC-05 bước 3: xem trước thì không được giữ hay ghi bản nào."""
    copy = a_copy("GT000106")
    service = desk(readers=[a_reader()], copies=[copy])
    service.preview("SV001", ["GT000106"])
    assert copy.status == "available"
    assert service.check_reader("SV001").loans == []


def test_type_limit_counts_documents_already_accepted_in_this_loan():
    """AC-09, AC-10, UC-05 nhánh 3a: đang giữ 2/3, thêm một cuốn thì được, cuốn nữa thì không."""
    an = a_reader()
    loans = [an_open_loan(an, "TK000302"), an_open_loan(an, "TK000305")]
    copies = [a_copy("TK000303"), a_copy("TK000308"), a_copy("GT000106")]
    lines = desk(readers=[an], copies=copies, loans=loans).preview(
        "SV001", ["TK000308", "TK000303", "GT000106"]
    )
    assert verdicts(lines) == [("TK000308", None), ("TK000303", "TYPE_LIMIT"), ("GT000106", None)]
    assert "đủ 3/3" in lines[1].problem


def test_a_refused_document_does_not_use_up_the_limit():
    """UC-05 nhánh 3a: tài liệu khác vẫn ghi được."""
    an = a_reader()
    loans = [an_open_loan(an, "TK000302"), an_open_loan(an, "TK000305")]
    copies = [a_copy("TK000301", status="on_loan"), a_copy("TK000303")]
    lines = desk(readers=[an], copies=copies, loans=loans).preview("SV001", ["TK000301", "TK000303"])
    assert verdicts(lines) == [("TK000301", "ON_LOAN"), ("TK000303", None)]


def test_a_student_takes_at_most_five_documents_at_a_time():
    """AC-11: nhận 5 cuốn đầu theo thứ tự nhập, từ chối cuốn thứ 6."""
    numbers = ["GT000112", "GT000103", "GT000110", "GT000105", "GT000111", "GT000106"]
    service = desk(readers=[a_reader()], copies=[a_copy(number) for number in numbers])
    lines = service.preview("SV001", numbers)
    assert verdicts(lines) == [*((number, None) for number in numbers[:5]), ("GT000106", "LOAN_LIMIT")]


def test_the_group_total_covers_every_type():
    """AC-12: nhóm đối tượng khác giữ 2 giáo trình và 1 sách tham khảo là đã đủ 3/3."""
    guest = a_reader("KH001", group="KHAC")
    loans = [an_open_loan(guest, number) for number in ("GT000102", "GT000109", "TK000306")]
    lines = desk(readers=[guest], copies=[a_copy("CN000202")], loans=loans).preview("KH001", ["CN000202"])
    assert verdicts(lines) == [("CN000202", "TOTAL_LIMIT")]


@pytest.mark.parametrize(
    ("copy", "code"),
    [
        (a_copy("CN000204", red_label=True), "RED_LABEL"),
        (a_copy("BTC000401"), "READ_IN_LIBRARY"),
        (a_copy("TK000301", status="on_loan"), "ON_LOAN"),
    ],
    ids=["AC-13_dau_do", "3b_tap_chi", "3c_dang_muon"],
)
@pytest.mark.parametrize("group", ["SV", "CBGV", "KHAC"])
def test_copies_that_cannot_leave_are_refused_for_every_group(copy, code, group):
    """AC-13, UC-05 nhánh 3b, 3c."""
    lines = desk(readers=[a_reader(group=group)], copies=[copy]).preview("SV001", [copy.accession_no])
    assert verdicts(lines) == [(copy.accession_no, code)]
    assert lines[0].title == copy.title.name


def test_unknown_number_and_repeated_number_are_refused():
    """UC-05 nhánh 3c: gõ nhầm số, hoặc quét một cuốn hai lần."""
    service = desk(readers=[a_reader()], copies=[a_copy("GT000106")])
    lines = service.preview("SV001", ["GT999999", "GT000106", "GT000106"])
    assert verdicts(lines) == [
        ("GT999999", "COPY_NOT_FOUND"),
        ("GT000106", None),
        ("GT000106", "DUPLICATE"),
    ]
    assert "GT999999" in lines[0].problem


def test_a_held_copy_goes_only_to_the_reader_who_asked_for_it():
    """UC-05 bước 3 và nhánh 3c: giữ chỗ cho ai thì người đó mượn được."""
    an, binh = a_reader("SV001"), a_reader("SV002")
    copy = a_copy("CN000205", status="held")
    service = desk(readers=[an, binh], copies=[copy], requests=[a_request(an, copy)])
    assert verdicts(service.preview("SV001", ["CN000205"])) == [("CN000205", None)]
    assert verdicts(service.preview("SV002", ["CN000205"])) == [("CN000205", "HELD_FOR_OTHER")]


def test_a_document_this_reader_already_has_is_said_so():
    """UC-05 nhánh 3c: mất mạng rồi gửi lại thì CBTV biết là lần trước đã ghi xong."""
    an = a_reader()
    loan = an_open_loan(an, "TK000302", due=date(2026, 12, 29))
    line = desk(readers=[an], loans=[loan]).preview("SV001", ["TK000302"])[0]
    assert line.problem.code == "ALREADY_BORROWED"
    assert "29/12/2026" in line.problem


def test_due_dates_follow_the_policy_of_the_reader_group():
    """AC-14."""
    due = {"GT": "05/03/2027", "CN": "04/01/2027", "TK": "21/10/2026"}
    numbers = {kind: f"{kind}000500" for kind in due}
    copies = [a_copy(number) for number in numbers.values()]
    service = desk(readers=[a_reader()], copies=copies, today=date(2026, 10, 6))
    lines = service.preview("SV001", list(numbers.values()))
    assert {line.type_code: f"{line.due_on:%d/%m/%Y}" for line in lines} == due


def test_policy_without_days_asks_the_librarian_for_a_date():
    """UC-05 nhánh 4a: quy định không nêu số ngày thì hệ thống không đoán."""
    lecturer = a_reader("GV001", group="CBGV")
    service = desk(readers=[lecturer], copies=[a_copy("GT000106"), a_copy("TK000303")])
    book, reference = service.preview("GV001", ["GT000106", "TK000303"])
    assert (book.due_by_hand, book.due_on) == (True, None)
    assert (reference.due_by_hand, reference.due_on) == (False, date(2027, 1, 9))


# ---- UC-05 bước 6: ghi mượn ----
def test_lending_records_the_loan_and_moves_the_copy():
    """AC-02: lượt mượn có đủ bạn đọc, số ĐKCB, ngày mượn, hạn trả, CBTV; bản chuyển sang đang mượn."""
    copy = a_copy("GT000106")
    service = desk(readers=[a_reader()], copies=[copy])
    result = service.lend("SV001", scan("GT000106"), "TV001")
    loan = result.lent[0]
    assert (loan.reader_code, loan.accession_no, loan.borrowed_on, loan.due_on, loan.lent_by) == (
        "SV001",
        "GT000106",
        TODAY,
        date(2027, 5, 24),
        "TV001",
    )
    assert loan.returned_on is None
    assert loan.loan_id is not None
    assert copy.status == "on_loan"
    assert result.rejected == []
    assert [held.accession_no for held in service.check_reader("SV001").loans] == ["GT000106"]


def test_a_copy_taken_at_the_other_desk_is_skipped_and_the_rest_is_lent():
    """AC-17, UC-05 nhánh 6a: lúc xem trước còn trống, lúc ghi thì quầy khác đã lấy."""
    taken, free = a_copy("GT000106"), a_copy("TK000303")
    service = desk(readers=[a_reader()], copies=[taken, free])
    assert verdicts(service.preview("SV001", ["GT000106", "TK000303"])) == [
        ("GT000106", None),
        ("TK000303", None),
    ]
    taken.lend()
    result = service.lend("SV001", scan("GT000106", "TK000303"), "TV001")
    assert [loan.accession_no for loan in result.lent] == ["TK000303"]
    assert verdicts(result.rejected) == [("GT000106", "ON_LOAN")]
    assert "vừa có người mượn" in result.rejected[0].problem


def test_when_nothing_can_be_lent_nothing_changes():
    """AC-10: đang giữ 3/3 thì từ chối, nêu lý do từng cuốn, không tạo lượt mượn nào."""
    binh = a_reader("SV002")
    loans = [an_open_loan(binh, number) for number in ("TK000301", "TK000304", "TK000307")]
    copy = a_copy("TK000303")
    service = desk(readers=[binh], copies=[copy], loans=loans)
    with pytest.raises(RefusedError) as error:
        service.lend("SV002", scan("TK000303"), "TV001")
    assert error.value.problem.code == "NOTHING_LENT"
    assert "đủ 3/3" in error.value.fields["TK000303"]
    assert copy.status == "available"
    assert len(service.check_reader("SV002").loans) == 3


def test_a_date_sent_from_the_page_cannot_replace_the_policy():
    """UC-05 bước 4: quy định có số ngày thì service tự tính, không tin số trang web gửi lên."""
    service = desk(readers=[a_reader()], copies=[a_copy("TK000303"), a_copy("TK000308")])
    lines = [
        LoanLine("TK000303", due_on=date(2030, 1, 1)),
        LoanLine("TK000308", unlimited=True),
    ]
    assert [loan.due_on for loan in service.lend("SV001", lines, "TV001").lent] == [date(2027, 1, 9)] * 2


@pytest.mark.parametrize(
    ("line", "due"),
    [
        (LoanLine("GT000106", due_on=date(2027, 6, 30)), date(2027, 6, 30)),
        (LoanLine("GT000106", due_on=date(2027, 3, 7)), date(2027, 3, 7)),
        (LoanLine("GT000106", due_on=TODAY), TODAY),
        (LoanLine("GT000106", unlimited=True), None),
    ],
    ids=["nhap_ngay", "chu_nhat_giu_nguyen", "dung_hom_nay", "khong_gioi_han"],
)
def test_the_librarian_sets_the_due_date_when_the_policy_has_none(line, due):
    """UC-05 nhánh 4a: nhập hạn trả hoặc chọn không giới hạn; ngày đã nhập giữ nguyên."""
    service = desk(readers=[a_reader("GV001", group="CBGV")], copies=[a_copy("GT000106")])
    assert service.lend("GV001", [line], "TV001").lent[0].due_on == due


@pytest.mark.parametrize("due", [None, date(2026, 12, 24)], ids=["bo_trong", "truoc_hom_nay"])
def test_nothing_is_lent_while_a_due_date_is_missing(due):
    """UC-05 nhánh 4a, tiền điều kiện của lend(): chỉ ra đúng cuốn còn thiếu, chưa ghi cuốn nào."""
    book, reference = a_copy("GT000106"), a_copy("TK000303")
    service = desk(readers=[a_reader("GV001", group="CBGV")], copies=[book, reference])
    with pytest.raises(InvalidInputError) as error:
        service.lend("GV001", [LoanLine("TK000303"), LoanLine("GT000106", due_on=due)], "TV001")
    assert error.value.problem.code == "DUE_REQUIRED"
    assert list(error.value.fields) == ["GT000106"]
    assert [book.status, reference.status] == ["available", "available"]


# ---- UC-05 bước 6: mượn theo phiếu ----
def test_lending_by_request_closes_it_and_releases_the_rest():
    """UC-05 bước 6, SM-2: đóng phiếu, hủy giữ bản không ghi được."""
    an = a_reader()
    taken, left = a_copy("CN000205", "held"), a_copy("GT000106", "held")
    request = a_request(an, taken, left, request_id=3)
    service = desk(readers=[an], copies=[taken, left], requests=[request])
    service.lend("SV001", scan("CN000205"), "TV001", request_id=3)
    assert request.status == "closed"
    assert [taken.status, left.status] == ["on_loan", "available"]


def test_a_refused_loan_leaves_the_request_open():
    """UC-05 bước 6: chưa ghi được bản nào thì phiếu vẫn sẵn sàng nhận."""
    an = a_reader()
    copy = a_copy("TK000303", "held")
    loans = [an_open_loan(an, number) for number in ("TK000301", "TK000304", "TK000307")]
    request = a_request(an, copy, request_id=3)
    service = desk(readers=[an], copies=[copy], loans=loans, requests=[request])
    with pytest.raises(RefusedError):
        service.lend("SV001", scan("TK000303"), "TV001", request_id=3)
    assert (request.status, copy.status) == ("ready", "held")


def test_lending_a_held_copy_closes_its_request_even_without_opening_it():
    """SM-2: CBTV gõ tay số ĐKCB của bản đang giữ chỗ thì phiếu vẫn đóng, bản còn lại được hủy giữ."""
    an = a_reader()
    taken, left = a_copy("CN000205", "held"), a_copy("GT000106", "held")
    request = a_request(an, taken, left)
    service = desk(readers=[an], copies=[taken, left], requests=[request])
    service.lend("SV001", scan("CN000205"), "TV001")
    assert request.status == "closed"
    assert [taken.status, left.status] == ["on_loan", "available"]


def test_a_copy_of_an_unfinished_request_has_to_wait():
    """SM-2: phiếu còn đang xử lý thì chưa ghi mượn theo phiếu được, báo rõ là phiếu nào."""
    an = a_reader()
    copy = a_copy("CN000207", "held")
    request = a_request(an, copy, request_id=4, status="processing")
    line = desk(readers=[an], copies=[copy], requests=[request]).preview("SV001", ["CN000207"])[0]
    assert line.problem.code == "REQUEST_NOT_READY"
    assert "phiếu số 4" in line.problem


@pytest.mark.parametrize(
    ("owner", "status", "error", "code"),
    [
        ("SV002", "ready", RefusedError, "REQUEST_OF_OTHER"),
        ("SV001", "processing", RefusedError, "REQUEST_NOT_READY"),
        ("SV001", "closed", RefusedError, "REQUEST_NOT_READY"),
        (None, None, NotFoundError, "REQUEST_NOT_FOUND"),
    ],
    ids=["phieu_nguoi_khac", "chua_tim_xong", "da_dong", "khong_co_phieu"],
)
def test_a_wrong_request_stops_the_loan(owner, status, error, code):
    """Tiền điều kiện của lend(): phiếu phải của bạn đọc này và đang sẵn sàng nhận."""
    copy = a_copy("GT000106")
    requests = [a_request(a_reader(owner), request_id=3, status=status)] if owner else []
    service = desk(readers=[a_reader("SV001")], copies=[copy], requests=requests)
    with pytest.raises(error) as caught:
        service.lend("SV001", scan("GT000106"), "TV001", request_id=3)
    assert caught.value.problem.code == code
    assert copy.status == "available"


# ---- UC-06, ghi nhận trả ----
def test_open_loan_is_found_by_the_number_on_the_document():
    """UC-06 bước 2."""
    binh = a_reader("SV002")
    loan = an_open_loan(binh, "TK000304")
    assert desk(readers=[binh], loans=[loan]).open_loan("TK000304") is loan


@pytest.mark.parametrize(
    ("number", "code"), [("GT000106", "NO_OPEN_LOAN"), ("GT999999", "COPY_NOT_FOUND")], ids=["1a", "go_nham"]
)
def test_a_copy_nobody_borrowed_has_no_open_loan(number, code):
    """UC-06 nhánh 1a; NFR-05: báo lý do kèm việc cần làm tiếp."""
    with pytest.raises(NotFoundError) as error:
        desk(copies=[a_copy("GT000106")]).open_loan(number)
    assert error.value.problem.code == code
    assert "Kiểm tra lại số dán trên tài liệu" in error.value.problem
    assert number in error.value.problem


@pytest.mark.parametrize("due", [date(2026, 12, 28), date(2026, 12, 14)], ids=["con_han", "2a_qua_han"])
def test_taking_back_closes_the_loan_and_frees_the_copy(due):
    """AC-15, UC-06 bước 4 và nhánh 2a: từ 3/3 còn 2/3, trả muộn vẫn nhận."""
    binh = a_reader("SV002")
    loans = [
        an_open_loan(binh, "TK000304", due=due),
        an_open_loan(binh, "TK000301"),
        an_open_loan(binh, "TK000307"),
    ]
    service = desk(readers=[binh], loans=loans)
    loan = service.take_back(loans[0].loan_id, "TV002")
    assert (loan.returned_on, loan.received_by, loan.copy.status) == (TODAY, "TV002", "available")
    assert {c.type_code: c.held for c in service.check_reader("SV002").counts}["TK"] == 2
    assert verdicts(service.preview("SV002", ["TK000304"])) == [("TK000304", None)]


def test_a_loan_is_taken_back_only_once():
    """UC-06: hai quầy cùng bấm nhận trả thì ngày trả và người nhận không bị ghi đè."""
    binh = a_reader("SV002")
    service = desk(readers=[binh], loans=[an_open_loan(binh, "TK000304")])
    service.take_back(1, "TV001")
    with pytest.raises(RefusedError) as error:
        service.take_back(1, "TV002")
    assert error.value.problem.code == "ALREADY_RETURNED"


def test_taking_back_an_unknown_loan_is_reported():
    with pytest.raises(NotFoundError) as error:
        desk().take_back(99, "TV001")
    assert error.value.problem.code == "LOAN_NOT_FOUND"
