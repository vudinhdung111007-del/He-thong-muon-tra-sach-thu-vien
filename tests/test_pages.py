"""Bảy trang web: ai mở được trang nào, và trang gửi ra có an toàn không."""

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"

# Sáu trang của UF-1. TV002 vừa là bạn đọc, vừa là CBTV.
READERS, STAFF = {"SV001", "TV002"}, {"TV001", "TV002"}
ANYONE = READERS | STAFF
WHO_MAY_OPEN = {
    "/search": ("Tra cứu tài liệu • Thư viện", ANYONE),
    "/login": ("Đăng nhập • Thư viện", ANYONE),
    "/mine": ("Phiếu yêu cầu của tôi", READERS),
    "/lend": ("Làm thủ tục cho mượn • Quầy phòng 104 nhà A4", STAFF),
    "/return": ("Trả tài liệu • Quầy phòng 104 nhà A4", STAFF),
    "/queue": ("Vào kho tìm tài liệu • Quầy phòng 104 nhà A4", STAFF),
}


@pytest.mark.parametrize("path", WHO_MAY_OPEN)
def test_a_stranger_can_search_and_is_sent_to_log_in_for_the_rest(client, path):
    """FR-13, FR-01: tra cứu không cần đăng nhập. Trang khác thì đăng nhập xong quay lại đúng trang."""
    answer = client.get(path, follow_redirects=False)
    if path in ("/search", "/login"):
        assert answer.status_code == 200
    else:
        assert answer.status_code == 303
        assert answer.headers["location"] == f"/login?next={path}"


@pytest.mark.parametrize("code", sorted(ANYONE))
def test_each_account_opens_only_its_own_pages(log_in, code):
    """AC-16: mở thẳng địa chỉ trang của vai trò khác thì bị từ chối, không hiện dữ liệu."""
    for path, (heading, allowed) in WHO_MAY_OPEN.items():
        answer = log_in(code).get(path)
        if code in allowed:
            assert (answer.status_code, f"<h1>{heading}</h1>" in answer.text) == (200, True), path
        else:
            assert answer.status_code == 403, path
            assert "không dành cho tài khoản đang đăng nhập" in answer.text
            assert "<script" not in answer.text


def test_the_way_back_keeps_what_was_being_opened(client):
    """Hết phiên lúc mở trang Làm thủ tục cho mượn theo phiếu 3: đăng nhập xong vẫn là phiếu 3."""
    answer = client.get("/lend?request=3", follow_redirects=False)
    assert answer.headers["location"] == "/login?next=/lend%3Frequest%3D3"


@pytest.mark.parametrize(
    ("code", "first"),
    [(None, "/search"), ("SV001", "/search"), ("TV001", "/lend"), ("TV002", "/lend")],
)
def test_the_front_door_leads_to_the_right_page(client, log_in, code, first):
    """UF-1: bắt đầu ở Tra cứu tài liệu; CBTV vào Làm thủ tục cho mượn."""
    if code:
        log_in(code)
    assert client.get("/", follow_redirects=False).headers["location"] == first


def test_an_unknown_address_shows_a_page_not_json(client):
    answer = client.get("/khong-co")
    assert answer.status_code == 404
    assert answer.headers["content-type"].startswith("text/html")


@pytest.mark.parametrize(
    ("trouble", "status"),
    [(OperationalError("SELECT", {}, Exception("mất MySQL")), 503), (KeyError("nội bộ"), 500)],
)
def test_a_page_that_fails_shows_a_page_not_json(container, desk, monkeypatch, trouble, status):
    """MySQL tắt giữa chừng mà người dùng mở trang thì phải thấy lời giải thích, không phải một dòng JSON."""

    def broken():
        raise trouble

    monkeypatch.setattr(container, "auth", broken)
    with TestClient(desk.app, raise_server_exceptions=False, cookies=desk.cookies) as other:
        answer = other.get("/lend")
    assert answer.status_code == status
    assert answer.headers["content-type"].startswith("text/html")
    assert "tải lại trang" in answer.text
    assert str(trouble) not in answer.text


def test_an_updated_script_is_used_at_once(client):
    """Cập nhật website xong thì trình duyệt phải hỏi lại, không chạy tiếp JavaScript cũ nó đang cất."""
    first = client.get("/static/lend.js")
    assert first.headers["cache-control"] == "no-cache"
    again = client.get("/static/lend.js", headers={"If-None-Match": first.headers["etag"]})
    assert (again.status_code, again.headers["cache-control"]) == (304, "no-cache")


def test_pages_are_never_kept_and_only_run_our_own_code(client):
    """Bấm Back sau khi đăng xuất không được thấy trang cũ; mã lạ chèn vào trang không chạy được."""
    headers = client.get("/login").headers
    assert headers["cache-control"] == "no-store"
    assert "default-src 'self'" in headers["content-security-policy"]


@pytest.mark.parametrize("path", ["/login", "/static/common.js", "/static/style.css"])
def test_the_browser_must_not_guess_the_type(client, path):
    """Đoán kiểu file là một đường để dữ liệu bị đem ra chạy như mã."""
    assert client.get(path).headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("page", sorted(STATIC.glob("*.html")), ids=lambda page: page.name)
def test_pages_have_no_inline_code(page):
    """Content-Security-Policy chặn mã viết thẳng trong HTML, nên lỡ viết vào là trang hỏng."""
    html = page.read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)|<style|\sstyle=|\son\w+=", html)
    for path in re.findall(r'(?:src|href)="/static/([^"]+)"', html):
        assert (STATIC / path).is_file(), path


@pytest.mark.parametrize(("file", "kind"), [("common.js", "text/javascript"), ("style.css", "text/css")])
def test_static_files_have_the_right_type(client, file, kind):
    """Có máy Windows khai .js là text/plain, khi đó trình duyệt không chịu chạy module."""
    assert client.get(f"/static/{file}").headers["content-type"].startswith(kind)
