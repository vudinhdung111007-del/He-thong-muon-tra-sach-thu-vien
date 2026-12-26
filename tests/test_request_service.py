"""Request Service: mỗi nhánh rẽ của UC-03 và UC-04 có ít nhất một test. Không cần CSDL."""

from datetime import date, datetime

import pytest

from app.errors import NotFoundError, RefusedError
from app.request.models import ItemResult
from app.request.service import RequestService
from tests.builders import NOW, a_copy, a_reader, a_request, an_open_loan
from tests.in_memory import a_library

PICKED, NOT_FOUND = ItemResult.PICKED, ItemResult.NOT_FOUND


def counter(*, now=NOW, **library) -> RequestService:
    """Nơi nhận phiếu có đúng những thứ test cần."""
    return RequestService(**a_library(**library), now=lambda: now)


def refusal(service, reader, *numbers) -> dict[str, str]:
    """Gửi phiếu phải bị từ chối vì từng bản: trả về mã lý do của mỗi bản."""
    with pytest.raises(RefusedError) as error:
        service.submit(reader, list(numbers))
    assert error.value.problem.code == "REQUEST_REFUSED"
    return {number: problem.code for number, problem in error.value.fields.items()}


# ---- UC-03 bước 2: phiếu điền sẵn ----
def test_the_draft_is_filled_in_from_what_the_library_knows():
    """AC-03, UC-03 bước 2: hồ sơ bạn đọc và thông tin từng bản, theo thứ tự đã thêm."""
    an = a_reader()
    copies = [a_copy("GT000106"), a_copy("CN000203")]
    draft = counter(readers=[an], copies=copies).preview("SV001", ["GT000106", "CN000203"])
    assert draft.reader is an
    assert draft.copies == copies


def test_opening_the_draft_writes_nothing_and_skips_unknown_numbers():
    copy = a_copy("GT000106")
    service = counter(readers=[a_reader()], copies=[copy])
    assert service.preview("SV001", ["GT999999", "GT000106"]).copies == [copy]
    assert service.preview("SV001", []).copies == []
    assert (service.mine("SV001"), copy.status) == ([], "available")


def test_only_someone_with_a_reader_profile_can_ask_for_documents():
    """API chỉ cho vai trò bạn đọc vào đây, nên lọt tới đây mà không có hồ sơ là lỗi lập trình."""
    service = counter(copies=[a_copy("GT000106")])
    for ask in (service.preview, service.submit):
        with pytest.raises(RuntimeError, match="TV001"):
            ask("TV001", ["GT000106"])


# ---- UC-03 bước 3 đến 5: gửi phiếu ----
def test_a_sent_request_waits_in_the_queue_and_holds_nothing_yet():
    """AC-03, UC-03 bước 5 và hậu điều kiện: mỗi tài liệu "đang tìm", bản chưa bị giữ chỗ."""
    copies = [a_copy("GT000106"), a_copy("CN000203")]
    service = counter(readers=[a_reader()], copies=copies)
    request = service.submit("SV001", ["GT000106", "CN000203"])
    assert (request.reader_code, request.status, request.requested_at) == ("SV001", "processing", NOW)
    assert [(item.accession_no, item.result) for item in request.items] == [
        ("CN000203", "searching"),
        ("GT000106", "searching"),
    ]
    assert request.request_id is not None
    assert service.mine("SV001") == service.queue() == [request]
    assert [copy.status for copy in copies] == ["available", "available"]


@pytest.mark.parametrize(
    ("reader", "code"),
    [
        (a_reader(expires=date(2026, 12, 24)), "CARD_EXPIRED"),
        (a_reader(status="locked"), "CARD_LOCKED"),
    ],
    ids=["het_han", "bi_khoa"],
)
def test_a_bad_card_cannot_send_a_request(reader, code):
    """UC-03 nhánh 4a."""
    service = counter(readers=[reader], copies=[a_copy("GT000106")])
    with pytest.raises(RefusedError) as error:
        service.submit("SV001", ["GT000106"])
    assert error.value.problem.code == code
    assert service.mine("SV001") == []


def test_waiting_documents_count_against_the_limit():
    """AC-04, UC-03 nhánh 4b: đang mượn 2, một cuốn cùng loại đang chờ, gửi thêm một cuốn nữa thì quá 3/3."""
    an = a_reader()
    service = counter(
        readers=[an],
        loans=[an_open_loan(an, "TK000302"), an_open_loan(an, "TK000305")],
        requests=[a_request(an, request_id=4, status="processing", searching=[a_copy("TK000309")])],
        copies=[a_copy("TK000303"), a_copy("GT000106")],
    )
    with pytest.raises(RefusedError) as error:
        service.submit("SV001", ["TK000303", "GT000106"])
    assert list(error.value.fields) == ["TK000303"]
    assert "đủ 3/3 sách tham khảo thông thường, tính cả cuốn đang chờ" in error.value.fields["TK000303"]
    assert len(service.mine("SV001")) == 1
    assert service.submit("SV001", ["GT000106"]).status == "processing"


@pytest.mark.parametrize(
    ("status", "result", "accepted"),
    [
        ("processing", "searching", False),
        ("ready", "picked", False),
        ("ready", "not_found", True),
        ("closed", "picked", True),
        ("cancelled", "picked", True),
    ],
)
def test_only_documents_still_on_their_way_are_counted(status, result, accepted):
    """UC-03 nhánh 4b: "các phiếu chưa xong". Cuốn không tìm thấy thì sẽ không đến tay bạn đọc nữa."""
    an = a_reader()
    before = a_request(an, request_id=4, status=status, searching=[a_copy("TK000309")])
    before.items[0].result = result
    service = counter(
        readers=[an],
        loans=[an_open_loan(an, "TK000302"), an_open_loan(an, "TK000305")],
        requests=[before],
        copies=[a_copy("TK000303")],
    )
    if accepted:
        assert service.submit("SV001", ["TK000303"]).status == "processing"
    else:
        assert refusal(service, "SV001", "TK000303") == {"TK000303": "TYPE_LIMIT"}


def test_a_student_asks_for_at_most_five_documents_at_a_time():
    """UC-03 nhánh 4b, ngay tại ngưỡng: 5 thì được; 6 thì không lưu gì và chỉ ra cuốn thêm sau cùng."""
    numbers = ["GT000112", "GT000103", "GT000110", "GT000105", "GT000111", "GT000106"]
    service = counter(readers=[a_reader()], copies=[a_copy(number) for number in numbers])
    assert refusal(service, "SV001", *numbers) == {"GT000106": "LOAN_LIMIT"}
    assert len(service.submit("SV001", numbers[:5]).items) == 5


def test_the_group_total_counts_waiting_documents_too():
    """UC-03 nhánh 4b với nhóm tính chung mọi loại: 1 đang mượn, 1 đang chờ, phiếu mới có 2."""
    guest = a_reader("KH001", group="KHAC")
    service = counter(
        readers=[guest],
        loans=[an_open_loan(guest, "GT000102")],
        requests=[a_request(guest, a_copy("TK000309", "held"), request_id=4)],
        copies=[a_copy("CN000202"), a_copy("GT000106")],
    )
    with pytest.raises(RefusedError) as error:
        service.submit("KH001", ["CN000202", "GT000106"])
    assert list(error.value.fields) == ["GT000106"]
    assert "đủ 3/3 tài liệu, tính chung mọi loại, tính cả cuốn đang chờ" in error.value.fields["GT000106"]


@pytest.mark.parametrize(
    ("copy", "code"),
    [
        (a_copy("TK000301", status="on_loan"), "ON_LOAN"),
        (a_copy("CN000205", status="held"), "HELD_FOR_OTHER"),
        (a_copy("CN000204", red_label=True), "RED_LABEL"),
        (a_copy("BTC000401"), "READ_IN_LIBRARY"),
    ],
    ids=["4c_vua_bi_muon", "4c_vua_bi_giu", "1a_dau_do", "1a_tap_chi"],
)
def test_one_wrong_copy_stops_the_whole_request_and_is_named(copy, code):
    """UC-03 nhánh 1a, 4c: chỉ ra đúng bản phải bỏ; bản còn lại chưa được lưu thành phiếu."""
    service = counter(readers=[a_reader()], copies=[copy, a_copy("GT000106")])
    assert refusal(service, "SV001", "GT000106", copy.accession_no) == {copy.accession_no: code}
    assert service.mine("SV001") == []


def test_sending_the_same_request_again_is_refused():
    """Bấm đúp, hoặc mất mạng rồi gửi lại: không sinh phiếu trùng, và nói rõ bản đó đang ở phiếu nào."""
    service = counter(readers=[a_reader()], copies=[a_copy("GT000106"), a_copy("CN000203")])
    sent = service.submit("SV001", ["GT000106", "CN000203"])
    with pytest.raises(RefusedError) as error:
        service.submit("SV001", ["GT000106", "CN000203"])
    assert {p.code for p in error.value.fields.values()} == {"ALREADY_REQUESTED"}
    assert f"phiếu số {sent.request_id}" in error.value.fields["GT000106"]
    assert service.mine("SV001") == [sent]


def test_a_copy_can_be_asked_for_again_once_the_old_request_is_over():
    an = a_reader()
    old = a_request(an, request_id=2, status="closed", not_found=[a_copy("CN000209")])
    service = counter(readers=[an], requests=[old])
    assert service.submit("SV001", ["CN000209"]).request_id == 3


def test_a_number_sent_twice_is_one_document():
    service = counter(readers=[a_reader()], copies=[a_copy("GT000106")])
    assert len(service.submit("SV001", ["GT000106", "GT000106"]).items) == 1


def test_an_unknown_number_is_refused():
    service = counter(readers=[a_reader()], copies=[a_copy("GT000106")])
    assert refusal(service, "SV001", "GT000106", "GT999999") == {"GT999999": "COPY_NOT_FOUND"}


# ---- UC-03 bước 6: phiếu của tôi ----
def test_readers_see_only_their_own_requests_newest_first():
    """AC-05: hai kết quả của phiếu, không thấy phiếu của người khác."""
    linh, an = a_reader("SV005"), a_reader("SV001")
    old = a_request(linh, request_id=2, status="cancelled", at=datetime(2026, 12, 2, 15, 5))
    new = a_request(linh, a_copy("CN000205", "held"), request_id=3, not_found=[a_copy("CN000209")])
    other = a_request(an, request_id=4, status="processing", searching=[a_copy("TK000309")])
    service = counter(readers=[linh, an], requests=[old, new, other])
    assert service.mine("SV005") == [new, old]
    assert [item.result for item in service.mine("SV005")[0].items] == ["picked", "not_found"]


# ---- UC-04: vào kho tìm tài liệu ----
def test_the_queue_serves_the_earliest_request_first():
    """UC-04 bước 1: phiếu gửi trước đứng trước, kể cả khi số phiếu lớn hơn; phiếu đã xong không còn ở đây."""
    an = a_reader()
    late = a_request(an, request_id=5, status="processing", at=datetime(2026, 12, 25, 9, 0))
    early = a_request(an, request_id=6, status="processing", at=datetime(2026, 12, 25, 8, 0))
    ready = a_request(an, request_id=3, status="ready", at=datetime(2026, 12, 24, 14, 20))
    done = [a_request(an, request_id=1, status="closed"), a_request(an, request_id=2, status="cancelled")]
    assert counter(requests=[late, early, ready, *done]).queue() == [ready, early, late]


def in_progress(*copies, request_id=4):
    """Nơi nhận phiếu có một phiếu của SV001 đang tìm các bản này."""
    an = a_reader()
    request = a_request(an, request_id=request_id, status="processing", searching=copies)
    return counter(readers=[an], requests=[request]), request


def test_recording_the_results_makes_the_request_ready():
    """AC-06, UC-04 bước 3, 4: bản đã lấy chuyển sang giữ chỗ, phiếu sang "sẵn sàng nhận"."""
    found, missing = a_copy("CN000207"), a_copy("TK000309")
    service, _ = in_progress(found, missing)
    assert service.record(4, "CN000207", PICKED).status == "processing"
    assert service.record(4, "TK000309", NOT_FOUND).status == "ready"
    assert [item.result for item in service.find(4).items] == ["picked", "not_found"]
    assert (found.status, missing.status) == ("held", "available")


def test_a_request_with_nothing_found_closes_itself():
    """UC-04 nhánh 4a."""
    service, _ = in_progress(a_copy("TK000309"))
    assert service.record(4, "TK000309", NOT_FOUND).status == "closed"
    assert service.queue() == []


@pytest.mark.parametrize(
    ("status", "why"),
    [("on_loan", "vừa có người mượn"), ("held", "giữ chỗ cho phiếu khác")],
)
def test_a_copy_taken_meanwhile_is_recorded_as_not_found(status, why):
    """UC-04 nhánh 3a: phiếu chưa giữ chỗ, nên bản có thể đã đến tay người khác trước khi CBTV vào kho."""
    copy = a_copy("TK000309", status)
    service, request = in_progress(copy)
    with pytest.raises(RefusedError) as error:
        service.record(4, "TK000309", PICKED)
    assert error.value.problem.code == "COPY_TAKEN"
    assert why in error.value.problem
    assert "không tìm thấy" in error.value.problem
    assert (request.status, copy.status) == ("processing", status)
    service.record(4, "TK000309", NOT_FOUND)
    assert (request.status, copy.status) == ("closed", status)


def test_pressing_the_same_button_twice_changes_nothing_more():
    """PUT gửi lại lần nữa vẫn là 200: mất mạng rồi bấm lại không bị báo lỗi oan."""
    service, request = in_progress(a_copy("CN000207"), a_copy("TK000309"))
    service.record(4, "CN000207", PICKED)
    assert service.record(4, "CN000207", PICKED) is request
    assert request.status == "processing"


def test_a_recorded_result_cannot_be_turned_around():
    """SM-2 không có đường quay lại: đã giữ chỗ thì muốn bỏ phải hủy phiếu."""
    service, request = in_progress(a_copy("CN000207"), a_copy("TK000309"))
    service.record(4, "CN000207", PICKED)
    with pytest.raises(RefusedError) as error:
        service.record(4, "CN000207", NOT_FOUND)
    assert error.value.problem.code == "ALREADY_RECORDED"
    assert "đã lấy" in error.value.problem
    assert request.items[0].result == "picked"


def test_cancelling_frees_the_copies_nobody_came_for():
    """UC-04 nhánh 5a. Bấm hủy hai lần vẫn chỉ là một lần hủy."""
    copy = a_copy("CN000205", "held")
    service = counter(requests=[a_request(a_reader(), copy, request_id=3)])
    assert service.cancel(3).status == "cancelled"
    assert copy.status == "available"
    assert service.cancel(3).status == "cancelled"


@pytest.mark.parametrize(
    ("status", "hint"), [("processing", "Ghi kết quả"), ("closed", "đã đóng")], ids=["dang_tim", "da_dong"]
)
def test_only_a_ready_request_can_be_cancelled(status, hint):
    """SM-2: mũi tên hủy chỉ đi ra từ "sẵn sàng nhận"."""
    request = a_request(a_reader(), a_copy("CN000207", "held"), request_id=4, status=status)
    with pytest.raises(RefusedError) as error:
        counter(requests=[request]).cancel(4)
    assert error.value.problem.code == "REQUEST_NOT_READY"
    assert hint in error.value.problem
    assert request.status == status


def test_unknown_requests_and_documents_are_reported():
    service, _ = in_progress(a_copy("CN000207"))
    for work in (service.find, service.cancel, lambda number: service.record(number, "CN000207", PICKED)):
        with pytest.raises(NotFoundError) as error:
            work(99)
        assert error.value.problem.code == "REQUEST_NOT_FOUND"
    with pytest.raises(NotFoundError) as error:
        service.record(4, "GT000106", PICKED)
    assert error.value.problem.code == "ITEM_NOT_FOUND"
