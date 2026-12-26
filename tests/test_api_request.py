"""UC-03, UC-04 qua REST API: viết phiếu yêu cầu, phiếu của tôi, vào kho tìm tài liệu."""

import pytest
from sqlalchemy import event, func, select

from app.catalog.models import Copy
from app.request.models import BorrowRequest

API = "/api/v1"
MINE = f"{API}/me/requests"


@pytest.fixture
def an(log_in):
    """Bạn đọc SV001 Nguyễn Hoàng An: đang mượn 2 sách tham khảo, phiếu số 4 còn một cuốn đang chờ."""
    return log_in("SV001")


def error(answer) -> dict:
    return answer.json()["error"]


def put_result(desk, request_id, number, result):
    return desk.put(f"{API}/requests/{request_id}/items/{number}", json={"result": result})


# ---- UC-03 ----
def test_the_draft_comes_filled_in(an):
    """AC-03, UC-03 bước 2: bạn đọc không phải chép tay dòng nào của BM.01."""
    answer = an.get(f"{MINE}/preview", params={"copy": ["cn000203", "GT000106"]})
    assert answer.status_code == 200
    body = answer.json()
    assert {key: value for key, value in body.items() if key != "items"} == {
        "reader_code": "SV001",
        "reader_name": "Nguyễn Hoàng An",
        "group_name": "Sinh viên",
        "unit": "Khoa Công nghệ thông tin",
    }
    assert [item["accession_no"] for item in body["items"]] == ["CN000203", "GT000106"]
    assert body["items"][0] == {
        "accession_no": "CN000203",
        "title": "The Unified Modeling Language User Guide",
        "authors": ["Grady Booch", "Ivar Jacobson", "James Rumbaugh"],
        "ddc": "005.12",
        "cutter": "B724",
    }


def test_an_empty_draft_still_shows_who_is_asking(an):
    """UC-03 nhánh 3a: phiếu trống vẫn mở được, trang web khóa nút gửi."""
    answer = an.get(f"{MINE}/preview")
    assert (answer.status_code, answer.json()["items"]) == (200, [])


def test_sending_a_request(db, an):
    """AC-03, UC-03 bước 4, 5: có số phiếu, mỗi tài liệu "đang tìm", và đã nằm trong CSDL."""
    answer = an.post(MINE, json={"copies": ["GT000106", "CN000203"]})
    assert answer.status_code == 201
    body = answer.json()
    assert (body["reader_code"], body["reader_name"]) == ("SV001", "Nguyễn Hoàng An")
    assert (body["requested_at"], body["status"]) == ("2026-12-25T09:30:00", "processing")
    assert [(item["accession_no"], item["cutter"], item["result"]) for item in body["items"]] == [
        ("CN000203", "B724", "searching"),
        ("GT000106", body["items"][1]["cutter"], "searching"),
    ]
    with db.transaction() as session:
        saved = session.get(BorrowRequest, body["request_id"])
        assert [item.accession_no for item in saved.items] == ["CN000203", "GT000106"]
        assert session.get(Copy, "GT000106").status == "available"


def test_a_request_over_the_limit_is_refused_and_not_saved(db, an):
    """AC-04: đang mượn 2, chờ 1, gửi thêm 1 cuốn cùng loại thì quá 3/3. Bỏ cuốn đó ra là gửi được."""
    answer = an.post(MINE, json={"copies": ["TK000303", "GT000106"]})
    assert (answer.status_code, error(answer)["code"]) == (409, "REQUEST_REFUSED")
    assert list(error(answer)["fields"]) == ["TK000303"]
    assert "đủ 3/3" in error(answer)["fields"]["TK000303"]
    assert "tính cả cuốn đang chờ" in error(answer)["fields"]["TK000303"]
    with db.transaction() as session:
        assert session.scalar(select(func.count()).select_from(BorrowRequest)) == 4
    assert an.post(MINE, json={"copies": ["GT000106"]}).status_code == 201


def test_a_bad_card_cannot_send_a_request(log_in):
    """UC-03 nhánh 4a."""
    answer = log_in("SV003").post(MINE, json={"copies": ["GT000106"]})
    assert (answer.status_code, error(answer)["code"]) == (409, "CARD_EXPIRED")


def test_readers_see_only_their_own_requests(log_in):
    """AC-05, UC-03 bước 6: phiếu mới đứng trước, đủ hai kết quả, không có phiếu của người khác."""
    answer = log_in("SV005").get(MINE)
    assert answer.status_code == 200
    requests = answer.json()
    assert [(r["request_id"], r["status"]) for r in requests] == [(3, "ready"), (2, "cancelled")]
    assert [(i["accession_no"], i["result"]) for i in requests[0]["items"]] == [
        ("CN000205", "picked"),
        ("CN000209", "not_found"),
    ]
    assert log_in("GV001").get(MINE).json() == []


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"copies": []}, "copies"),
        ({}, "copies"),
        ({"copies": [" "]}, "copies.0"),
        ({"copies": [f"GT{i:06d}" for i in range(31)]}, "copies"),
    ],
    ids=["phieu_trong", "thieu_o", "so_trong", "qua_nhieu"],
)
def test_a_malformed_request_is_explained(an, body, field):
    answer = an.post(MINE, json=body)
    assert answer.status_code == 422
    assert list(error(answer)["fields"]) == [field]


# ---- UC-04 ----
def test_the_queue_shows_the_earliest_request_first(desk):
    """UC-04 bước 1: còn bao nhiêu cuốn phải tìm, bao nhiêu bản đang giữ chỗ."""
    answer = desk.get(f"{API}/requests")
    assert answer.status_code == 200
    assert answer.json() == [
        {
            "request_id": 3,
            "reader_code": "SV005",
            "reader_name": "Đỗ Khánh Linh",
            "requested_at": "2026-12-24T14:20:00",
            "status": "ready",
            "searching": 0,
            "picked": 1,
        },
        {
            "request_id": 4,
            "reader_code": "SV001",
            "reader_name": "Nguyễn Hoàng An",
            "requested_at": "2026-12-25T08:10:00",
            "status": "processing",
            "searching": 1,
            "picked": 1,
        },
    ]


def test_an_opened_request_says_where_each_copy_stands(desk):
    """UC-04 bước 2: ĐKCB, DDC, Cutter để vào kho lấy sách."""
    body = desk.get(f"{API}/requests/4").json()
    assert [(i["accession_no"], i["ddc"], i["cutter"], i["result"]) for i in body["items"]] == [
        ("CN000207", "005.1", "F787", "picked"),
        ("TK000309", "005.1", "K94", "searching"),
    ]


def test_from_the_reader_to_the_desk_and_home(db, log_in):
    """AC-06 rồi UC-05: gửi phiếu, lấy được một bản, đến nhận, phiếu đóng."""
    sent = log_in("SV005").post(MINE, json={"copies": ["GT000106", "TK000303"]}).json()["request_id"]
    desk = log_in("TV001")
    assert put_result(desk, sent, "gt000106", "picked").json()["status"] == "processing"
    done = put_result(desk, sent, "TK000303", "not_found")
    assert (done.status_code, done.json()["status"]) == (200, "ready")
    lent = desk.post(
        f"{API}/loans",
        json={"reader_code": "SV005", "request_id": sent, "items": [{"accession_no": "GT000106"}]},
    )
    assert lent.status_code == 201
    assert log_in("SV005").get(MINE).json()[0]["status"] == "closed"
    with db.transaction() as session:
        assert session.get(Copy, "GT000106").status == "on_loan"
        assert session.get(Copy, "TK000303").status == "available"


def test_a_copy_lent_meanwhile_cannot_be_picked(desk):
    """UC-04 nhánh 3a: gửi phiếu chưa giữ chỗ nên bản có thể vừa được ghi mượn thẳng ở quầy."""
    lent = {"reader_code": "NC001", "items": [{"accession_no": "TK000309"}]}
    assert desk.post(f"{API}/loans", json=lent).status_code == 201
    answer = put_result(desk, 4, "TK000309", "picked")
    assert (answer.status_code, error(answer)["code"]) == (409, "COPY_TAKEN")
    assert put_result(desk, 4, "TK000309", "not_found").json()["status"] == "ready"


def test_cancelling_a_request_nobody_came_for(db, desk):
    """UC-04 nhánh 5a: bản về "sẵn sàng", phiếu vẫn còn trong lịch sử (NFR-07)."""
    answer = desk.put(f"{API}/requests/3/cancel")
    assert (answer.status_code, answer.json()["status"]) == (200, "cancelled")
    assert desk.put(f"{API}/requests/3/cancel").status_code == 200
    with db.transaction() as session:
        assert session.get(Copy, "CN000205").status == "available"
        assert session.get(BorrowRequest, 3).status == "cancelled"


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/requests/99", 404, "REQUEST_NOT_FOUND"),
        ("PUT", "/requests/99/cancel", 404, "REQUEST_NOT_FOUND"),
        ("PUT", "/requests/99/items/GT000106", 404, "REQUEST_NOT_FOUND"),
        ("PUT", "/requests/4/items/GT000106", 404, "ITEM_NOT_FOUND"),
        ("PUT", "/requests/4/items/CN000207", 409, "ALREADY_RECORDED"),
        ("PUT", "/requests/4/cancel", 409, "REQUEST_NOT_READY"),
        ("PUT", "/requests/1/cancel", 409, "REQUEST_NOT_READY"),
    ],
)
def test_what_cannot_be_done_is_told_apart(desk, method, path, status, code):
    answer = desk.request(method, API + path, json={"result": "not_found"} if "items" in path else None)
    assert (answer.status_code, error(answer)["code"]) == (status, code)


@pytest.mark.parametrize(
    "body", [{"result": "searching"}, {"result": ""}, {}], ids=["dang_tim", "trong", "thieu"]
)
def test_only_the_two_results_are_accepted(desk, body):
    answer = desk.put(f"{API}/requests/4/items/TK000309", json=body)
    assert (answer.status_code, list(error(answer)["fields"])) == (422, ["result"])


# ---- Phi chức năng ----
def test_a_longer_list_does_not_cost_more_queries(db, log_in):
    """Danh sách dài thêm một phiếu mà tốn thêm câu SQL thì trang càng dùng càng chậm."""
    statements = []
    event.listen(db.engine, "before_cursor_execute", lambda *call: statements.append(call[2]))

    def cost(code, path) -> int:
        client = log_in(code)
        statements.clear()
        assert client.get(API + path).json()
        return len(statements)

    before = [cost("SV005", "/me/requests"), cost("TV001", "/requests")]
    assert log_in("SV005").post(MINE, json={"copies": ["GT000106", "TK000303"]}).status_code == 201
    assert [cost("SV005", "/me/requests"), cost("TV001", "/requests")] == before
