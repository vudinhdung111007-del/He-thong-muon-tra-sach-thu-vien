"""Chạy website thật ở một cổng trống và mở bằng trình duyệt thật (Playwright).

Dùng Chrome hoặc Edge đã có trên máy, không tải thêm trình duyệt. Thiếu Playwright hay trình duyệt thì bỏ qua.
"""

import os
import threading
import time
from functools import partial

import pytest
import uvicorn

from app.main import create_app
from tests.conftest import SECRET

playwright = pytest.importorskip("playwright.sync_api", reason="chưa cài playwright")

INSTALLED_BROWSERS = ["chrome", "msedge", None]  # None: bản Chromium của Playwright, nếu đã tải


@pytest.fixture(scope="session")
def browser():
    with playwright.sync_playwright() as tool:
        for channel in INSTALLED_BROWSERS:
            try:
                browser = tool.chromium.launch(channel=channel)
            except playwright.Error:
                continue
            yield browser
            browser.close()
            return
        if os.environ.get("CI"):  # trên GitHub mà lặng lẽ bỏ qua thì cả nhóm tưởng là đã thử
            pytest.fail("không tìm thấy Chrome hay Edge")
        pytest.skip("không tìm thấy Chrome hay Edge")


@pytest.fixture
def website(container):
    """Địa chỉ của website đang chạy với CSDL mẫu riêng cho test này."""
    app = create_app(container, secret_key=SECRET)
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture
def new_page(browser, website):
    """Hàm mở một cửa sổ riêng, như thêm một người ngồi ở máy khác. Trang nào lỗi JavaScript thì test đỏ."""
    contexts, broken = [], []

    def open_():
        context = browser.new_context(
            base_url=website, locale="vi-VN", viewport={"width": 1100, "height": 800}
        )
        context.set_default_timeout(5000)
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: broken.append(str(error)))
        page.on(
            "console",
            lambda line: broken.append(line.text) if "Content Security Policy" in line.text else None,
        )
        return page

    yield open_
    for context in contexts:
        context.close()
    assert broken == [], "JavaScript của trang bị lỗi"


@pytest.fixture
def page(new_page):
    return new_page()


def log_in(page, code: str, path: str = "/login") -> None:
    page.goto(path)
    page.get_by_label("Tên đăng nhập").fill(code)
    page.get_by_label("Mật khẩu").fill("thuvien123")
    page.get_by_role("button", name="Đăng nhập").click()
    page.wait_for_url(lambda address: "/login" not in address)  # mở trang khác sớm hơn là hủy việc này


@pytest.fixture
def log_in_on(page):
    return partial(log_in, page)
