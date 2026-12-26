"""UC-01, UC-05, UC-06 qua REST API: đúng đường dẫn, đúng mã trả về, đúng JSON đã duyệt ở bước 4."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.catalog.models import Copy
from app.loan.models import Loan
from app.main import create_app
from app.request.models import BorrowRequest
from tests.conftest import SECRET

API = "/api/v1"


def lend(desk, reader, *items, request_id=None):
    items = [item if isinstance(item, dict) else {"accession_no": item} for item in items]
    return desk.post(f"{API}/loans", json={"reader_code": reader, "request_id": request_id, "items": items})


def error(answer) -> dict:
    return answer.json()["error"]


# ---- UC-01 ----
def test_checking_a_card_shows_what_the_desk_needs(desk):
    """UC-01 bước 3."""
    answer = desk.get(f"{API}/readers/SV001")
    assert answer.status_code == 200
    body = answer.json()
    assert body["full_name"] == "Nguyễn Hoàng An"
    assert (body["group_name"], body["unit"]) == ("Sinh viên", "Khoa Công nghệ thông tin")
    assert (body["card_expires_on"], body["card_problem"]) == ("2027-09-30", None)
    assert [(loan["accession_no"], loan["due_on"]) for loan in body["loans"]] == [
        ("TK000302", "2026-12-29"),
        ("TK000305", "2026-12-31"),
    ]
    assert {c["type_code"]: (c["held"], c["max_copies"]) for c in body["counts"]} == {
        "GT": (0, 10),
        "CN": (0, 5),
        "TK": (2, 3),
    }
    assert (body["max_per_loan"], body["max_total"]) == (5, None)


@pytest.mark.parametrize(("code", "problem"), [("SV003", "CARD_EXPIRED"), ("SV004", "CARD_LOCKED")])
def test_a_bad_card_is_still_an_answer(desk, code, problem):
    """AC-07, AC-08, UC-01 nhánh 2a, 2b: hỏi được là 200, lý do nằm trong card_problem."""
    answer = desk.get(f"{API}/readers/{code}")
    assert answer.status_code == 200
    assert answer.json()["card_problem"]["code"] == problem


def test_an_unknown_reader_is_404(desk):
    """UC-01 nhánh 1a."""
    answer = desk.get(f"{API}/readers/SV999")
    assert answer.status_code == 404
    assert error(answer)["code"] == "READER_NOT_FOUND"


@pytest.mark.parametrize("typed", ["sv001", " SV001 ", "sv001%20"])
def test_a_code_typed_carelessly_still_works(desk, typed):
    assert desk.get(f"{API}/readers/{typed}").json()["user_code"] == "SV001"


# ---- UC-05 ----
def test_preview_keeps_the_order_and_explains_each_refusal(desk):
    """UC-05 bước 3, 4, nhánh 3a, 3b, 3c: cả lời gọi vẫn là 200."""
    answer = desk.get(
        f"{API}/loans/preview",
        params={"reader": "SV001", "copy": ["gt000106", "TK000308", "TK000303", "CN000204", "GT000101"]},
    )
    assert answer.status_code == 200
    items = answer.json()["items"]
    assert [(i["accession_no"], i["due_on"], i["problem"] and i["problem"]["code"]) for i in items] == [
        ("GT000106", "2027-05-24", None),
        ("TK000308", "2027-01-09", None),
        ("TK000303", None, "TYPE_LIMIT"),
        ("CN000204", None, "RED_LABEL"),
        ("GT000101", None, "ON_LOAN"),
    ]
    assert items[0]["title"]
    assert items[0]["type_name"] == "Giáo trình"
    assert "3/3" in items[2]["problem"]["message"]


def test_lending_answers_exactly_as_designed(db, desk):
    """AC-17, UC-05 nhánh 6a: đúng ví dụ ở mục 4 của tab Kiến trúc và giao diện."""
    with db.transaction() as session:
        session.get(Copy, "GT000106").lend()  # quầy khác vừa ghi trước
    answer = lend(desk, "SV001", "TK000303", "GT000106")
    assert answer.status_code == 201
    body = answer.json()
    loan_id = body["lent"][0]["loan_id"]
    assert body == {
        "lent": [{"loan_id": loan_id, "accession_no": "TK000303", "due_on": "2027-01-09"}],
        "rejected": [
            {
                "accession_no": "GT000106",
                "code": "ON_LOAN",
                "message": "Bản này vừa có người mượn. Hãy lấy bản khác.",
            }
        ],
    }
    with db.transaction() as session:
        loan = session.get(Loan, loan_id)
        assert (loan.reader_code, loan.lent_by, loan.copy.status) == ("SV001", "TV001", "on_loan")


def test_sending_the_same_loan_twice_makes_one_loan(db, desk):
    """Bấm hai lần, hoặc mất mạng rồi gửi lại: lần sau được báo là bạn đọc đã giữ bản này."""
    assert lend(desk, "SV001", "GT000106").status_code == 201
    again = lend(desk, "SV001", "GT000106")
    assert again.status_code == 409
    assert error(again)["code"] == "NOTHING_LENT"
    assert "đang giữ chính bản này" in error(again)["fields"]["GT000106"]
    with db.transaction() as session:
        assert len(session.scalars(select(Loan).where(Loan.accession_no == "GT000106")).all()) == 1


def test_a_lecturer_needs_a_due_date_from_the_librarian(desk):
    """UC-05 nhánh 4a."""
    preview = desk.get(f"{API}/loans/preview", params={"reader": "GV001", "copy": "GT000106"})
    assert preview.json()["items"][0]["due_by_hand"] is True
    missing = lend(desk, "GV001", "GT000106")
    assert missing.status_code == 422
    assert error(missing)["code"] == "DUE_REQUIRED"
    assert list(error(missing)["fields"]) == ["GT000106"]
    done = lend(
        desk,
        "GV001",
        {"accession_no": "GT000106", "due_on": "2027-03-07"},
        {"accession_no": "GT000107", "unlimited": True},
    )
    assert [item["due_on"] for item in done.json()["lent"]] == ["2027-03-07", None]


def test_a_bad_card_cannot_borrow_even_by_calling_the_api(desk):
    """AC-07, UC-05 nhánh 1a: trang web chặn sớm, nhưng service mới là nơi quyết định."""
    answer = lend(desk, "SV003", "GT000106")
    assert (answer.status_code, error(answer)["code"]) == (409, "CARD_EXPIRED")


def test_lending_by_request_closes_it(db, desk):
    """UC-05 bước 6: phiếu 3 của SV005 đang giữ chỗ CN000205."""
    assert lend(desk, "SV005", "CN000205", request_id=3).status_code == 201
    with db.transaction() as session:
        assert session.get(BorrowRequest, 3).status == "closed"


ONE = [{"accession_no": "GT000106"}]


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        ({"items": ONE}, "reader_code", "Thiếu ô này."),
        ({"reader_code": " ", "items": ONE}, "reader_code", "Không được để trống."),
        ({"reader_code": "SV001", "items": []}, "items", "Cần ít nhất một tài liệu."),
        (
            {"reader_code": "SV001", "items": [{"accession_no": "GT000106", "due_on": "7/3/2027"}]},
            "items.0.due_on",
            "Ngày phải viết dạng năm-tháng-ngày, ví dụ 2027-01-09.",
        ),
        (
            {"reader_code": "SV001", "items": [{"accession_no": f"GT{i:06d}"} for i in range(31)]},
            "items",
            "Dài quá mức cho phép.",
        ),
    ],
    ids=["thieu_ma", "ma_trong", "khong_co_ban", "ngay_sai_dang", "qua_nhieu"],
)
def test_malformed_input_is_explained_in_vietnamese(desk, body, field, message):
    """NFR-05, mã 422: chỉ ra đúng ô sai."""
    answer = desk.post(f"{API}/loans", json=body)
    assert answer.status_code == 422
    assert error(answer)["code"] == "INVALID_INPUT"
    assert error(answer)["fields"] == {field: message}


def test_a_body_that_is_not_json_is_explained_too(desk):
    answer = desk.post(f"{API}/loans", content="{hỏng", headers={"content-type": "application/json"})
    assert (answer.status_code, error(answer)["code"]) == (422, "INVALID_INPUT")


# ---- UC-06 ----
def test_a_damaged_document_stays_on_loan_until_the_staff_confirms(db, desk):
    """UC-06 nhánh 3a: tìm ra lượt mượn mà không xác nhận thì chưa có gì đổi."""
    assert desk.get(f"{API}/copies/TK000304/loan").status_code == 200
    assert desk.get(f"{API}/copies/TK000304/loan").json()["returned_on"] is None
    with db.transaction() as session:
        assert session.get(Copy, "TK000304").status == "on_loan"


def test_taking_back_a_document(db, desk):
    """AC-15, UC-06: tìm bằng số ĐKCB, xác nhận, bản về sẵn sàng."""
    found = desk.get(f"{API}/copies/tk000304/loan")
    assert found.status_code == 200
    loan = found.json()
    assert (loan["reader_code"], loan["reader_name"]) == ("SV002", "Trần Thu Bình")
    assert (loan["borrowed_on"], loan["due_on"], loan["returned_on"]) == ("2026-12-11", "2026-12-26", None)
    done = desk.put(f"{API}/loans/{loan['loan_id']}/return")
    assert done.status_code == 200
    assert done.json()["returned_on"] == "2026-12-25"
    with db.transaction() as session:
        assert session.get(Copy, "TK000304").status == "available"
        assert session.get(Loan, loan["loan_id"]).received_by == "TV001"
    again = desk.put(f"{API}/loans/{loan['loan_id']}/return")
    assert (again.status_code, error(again)["code"]) == (409, "ALREADY_RETURNED")


@pytest.mark.parametrize(
    ("method", "path", "code"),
    [
        ("GET", "/copies/GT000106/loan", "NO_OPEN_LOAN"),
        ("GET", "/copies/GT999999/loan", "COPY_NOT_FOUND"),
        ("PUT", "/loans/999/return", "LOAN_NOT_FOUND"),
    ],
)
def test_nothing_to_take_back_is_404(desk, method, path, code):
    """UC-06 nhánh 1a."""
    answer = desk.request(method, API + path)
    assert (answer.status_code, error(answer)["code"]) == (404, code)


# ---- Sự cố ----
def test_the_loan_is_saved_before_the_answer_leaves(container, db, desk):
    """Chưa commit mà đã trả lời 201 thì mất điện là mất lượt mượn CBTV tưởng đã ghi."""
    seen = []

    def spying(app):
        async def wrapped(scope, receive, send):
            async def watch(message):
                if message["type"] == "http.response.start":
                    with db.transaction() as session:
                        seen.append(session.get(Copy, "GT000106").status)
                await send(message)

            await app(scope, receive, watch)

        return wrapped

    with TestClient(spying(create_app(container, secret_key=SECRET))) as other:
        other.cookies.set("session", desk.cookies["session"])
        assert lend(other, "SV001", "GT000106").status_code == 201
    assert seen == ["on_loan"]


@pytest.mark.parametrize(
    ("trouble", "status", "code"),
    [
        (IntegrityError("INSERT", {}, Exception("uq_loan_open")), 409, "CHANGED_BY_OTHER"),
        (OperationalError("SELECT", {}, Exception("can't connect")), 503, "DATABASE_DOWN"),
        (KeyError("chi-tiet-noi-bo"), 500, "SERVER_ERROR"),
    ],
    ids=["trung_du_lieu", "mat_ket_noi", "loi_lap_trinh"],
)
def test_technical_trouble_is_told_in_vietnamese_without_internals(
    container, desk, monkeypatch, trouble, status, code
):
    """NFR-05: nói chuyện gì xảy ra và làm gì tiếp, không lộ câu SQL hay tên bảng."""

    def broken():
        raise trouble

    app = create_app(container, secret_key=SECRET)
    with TestClient(app, raise_server_exceptions=False) as client:
        client.cookies.set("session", desk.cookies["session"])
        monkeypatch.setattr(container, "loans", broken)
        answer = client.get(f"{API}/readers/SV001")
    assert (answer.status_code, error(answer)["code"]) == (status, code)
    for secret in ("INSERT", "SELECT", "uq_loan_open", "chi-tiet-noi-bo"):
        assert secret not in answer.text


def test_an_unknown_api_address_answers_in_the_same_shape(desk):
    answer = desk.get(f"{API}/khong-co")
    assert (answer.status_code, error(answer)["code"]) == (404, "NO_SUCH_ADDRESS")
