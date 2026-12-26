"""NFR-05: câu từ chối nói cả lý do lẫn việc phải làm tiếp.

Ở đây là các câu gặp khi hai người cùng làm một việc, gõ nhầm số phiếu, hoặc đổi tài khoản ở tab khác.
Câu về thẻ, hạn mức và trạng thái bản tài liệu nằm ở tests/test_rules.py.
"""

import pytest

API = "/api/v1"


def lend_for_request(client, request_id):
    items = [{"accession_no": "GT000106"}]
    return client.post(
        f"{API}/loans", json={"reader_code": "SV001", "request_id": request_id, "items": items}
    )


@pytest.mark.parametrize(
    ("who", "ask", "why", "next_step"),
    [
        (
            "TV001",
            lambda c: lend_for_request(c, 4),
            "Phiếu số 4 không ở trạng thái sẵn sàng nhận",
            "Vào kho tìm tài liệu",
        ),
        ("TV001", lambda c: c.get(f"{API}/requests/99"), "Không có phiếu số 99", "Kiểm tra lại số phiếu"),
        ("TV001", lambda c: c.put(f"{API}/loans/1/return"), "đã được nhận trả ngày", "Không phải ghi lại"),
        ("TV001", lambda c: c.get(f"{API}/me/requests"), "chỉ dành cho bạn đọc", "Đăng nhập"),
        ("SV001", lambda c: c.get(f"{API}/requests"), "chỉ dành cho cán bộ thư viện", "Đăng nhập"),
    ],
)
def test_a_refusal_says_what_to_do_next(log_in, who, ask, why, next_step):
    """NFR-05."""
    answer = ask(log_in(who))
    message = answer.json()["error"]["message"]
    assert why in message
    assert next_step in message


def test_a_document_the_reader_already_holds_points_to_the_return_page(log_in):
    """NFR-05, UC-05 nhánh 3c: quét nhầm cuốn bạn đọc đang mượn, thường là vì họ mang trả."""
    answer = log_in("TV001").get(f"{API}/loans/preview", params={"reader": "SV001", "copy": "TK000302"})
    message = answer.json()["items"][0]["problem"]["message"]
    assert message.startswith("Bạn đọc này đang giữ chính bản này rồi, hạn trả 29/12/2026.")
    assert "trang Trả tài liệu" in message
