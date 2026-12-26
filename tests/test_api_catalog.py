"""UC-02 qua REST API: ai cũng tra cứu được, không cần đăng nhập."""

import pytest
from sqlalchemy import event

API = "/api/v1"


def search(client, by, q):
    return client.get(f"{API}/titles", params={"by": by, "q": q})


def test_a_stranger_finds_the_three_titles_of_a_course(client):
    """AC-01, UC-02 bước 2: mỗi nhan đề kèm tác giả, loại tài liệu và số bản sẵn sàng."""
    answer = search(client, "course", "pttk")
    assert answer.status_code == 200
    body = answer.json()
    assert body["total"] == 3
    assert [(t["title_id"], t["type_code"], t["available"]) for t in body["titles"]] == [
        (4, "CN", 1),
        (10, "TK", 0),
        (5, "CN", 1),
    ]
    assert body["titles"][1] == {
        "title_id": 10,
        "name": "Extreme Programming Explained: Embrace Change",
        "authors": ["Cynthia Andres", "Kent Beck"],
        "type_code": "TK",
        "type_name": "Sách tham khảo thông thường",
        "available": 0,
        "read_only": False,
    }


def test_nothing_found_is_still_an_answer(client):
    """UC-02 nhánh 2a."""
    answer = search(client, "name", "không có sách này")
    assert (answer.status_code, answer.json()) == (200, {"total": 0, "titles": []})


def test_opening_a_title_shows_where_it_stands_and_every_copy(client):
    """UC-02 bước 4, nhánh 4b: thông tin xuất bản, DDC, Cutter, từng bản với số ĐKCB và trạng thái."""
    answer = client.get(f"{API}/titles/5")
    assert answer.status_code == 200
    assert answer.json() == {
        "title_id": 5,
        "name": "The Unified Modeling Language User Guide",
        "authors": ["Grady Booch", "Ivar Jacobson", "James Rumbaugh"],
        "type_code": "CN",
        "type_name": "Tài liệu tham khảo chuyên ngành",
        "available": 1,
        "read_only": False,
        "publisher": "Addison-Wesley",
        "publish_place": "Reading",
        "publish_year": 1999,
        "isbn": "9780201571684",
        "ddc": "005.12",
        "cutter": "B724",
        "copies": [
            {"accession_no": "CN000203", "status": "available", "problem": None},
            {
                "accession_no": "CN000204",
                "status": "available",
                "problem": {
                    "code": "RED_LABEL",
                    "message": "Tài liệu dán dấu đỏ chỉ đọc tại chỗ, không được mượn về nhà.",
                },
            },
        ],
    }


def test_a_magazine_is_for_reading_in_the_library(client):
    """UC-02 nhánh 4b: tạp chí mẫu không có tác giả, nhà xuất bản, năm, ISBN."""
    found = client.get(f"{API}/titles/12").json()
    assert (found["available"], found["read_only"]) == (0, True)
    assert (found["authors"], found["publisher"], found["publish_year"], found["isbn"]) == (
        [],
        None,
        None,
        None,
    )


def test_lending_a_copy_leaves_one_less_on_the_search_page(client, log_in):
    """AC-02: còn 2 bản, CBTV ghi mượn 1 bản thì trang tra cứu hiện còn 1."""

    def available() -> int:
        return search(client, "name", "NoSQL").json()["titles"][0]["available"]

    assert available() == 2
    lent = log_in("TV001").post(
        f"{API}/loans", json={"reader_code": "SV001", "items": [{"accession_no": "CN000209"}]}
    )
    assert lent.status_code == 201
    assert available() == 1


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"by": "name", "q": "  "}, "q"),
        ({"by": "name"}, "q"),
        ({"by": "name", "q": "x" * 121}, "q"),
        ({"by": "publisher", "q": "pearson"}, "by"),
    ],
    ids=["de_trong", "thieu_tu", "qua_dai", "tieu_chi_la"],
)
def test_a_malformed_search_is_explained(client, params, field):
    answer = client.get(f"{API}/titles", params=params)
    assert answer.status_code == 422
    assert list(answer.json()["error"]["fields"]) == [field]


def test_an_unknown_title_is_404(client):
    answer = client.get(f"{API}/titles/99")
    assert (answer.status_code, answer.json()["error"]["code"]) == (404, "TITLE_NOT_FOUND")


def test_a_longer_result_does_not_cost_more_queries(client, db):
    """NFR-01: mỗi nhan đề kéo thêm một câu SQL thì kho lớn lên là trang chậm hẳn đi."""
    statements = []
    event.listen(db.engine, "before_cursor_execute", lambda *call: statements.append(call[2]))

    def cost(q) -> int:
        statements.clear()
        assert search(client, "ddc", q).json()["titles"]
        return len(statements)

    assert cost("005.7") == cost("005")
