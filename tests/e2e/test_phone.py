"""Màn hình điện thoại, rộng 390 px: trang nào cũng vừa bề ngang, không phải kéo sang bên mới thấy nút."""

import pytest

from tests.e2e.conftest import log_in

expect = pytest.importorskip("playwright.sync_api").expect


@pytest.mark.parametrize(
    ("code", "path", "last_drawn"),
    [
        (None, "/login", "#login button"),
        (None, "/search?by=course&q=pttk", "#titles button"),
        ("SV005", "/mine", ".request"),
        ("TV001", "/lend?request=3", "#basket button"),
        ("TV001", "/return", "#find-loan button"),
        ("TV001", "/queue", "#waiting table button"),
    ],
)
def test_the_page_fits_the_width_of_a_phone(page, code, path, last_drawn):
    page.set_viewport_size({"width": 390, "height": 760})
    if code:
        log_in(page, code, path)
    page.goto(path)
    expect(page.locator(last_drawn).first).to_be_visible()
    if page.locator("#titles").count():
        page.get_by_role("button", name="Xem The Unified").click()
        page.get_by_role("button", name="Thêm vào phiếu CN000203").click()
    hidden = page.locator("main").evaluate("main => main.scrollWidth - main.clientWidth")
    assert hidden <= 0, f"còn {hidden} px nằm ngoài màn hình"
