"""Một cuốn sách đi trọn các bước của quy trình, đúng từng bước của mục "Thử trong mười phút" trong README."""

import re

import pytest

from tests.e2e.conftest import log_in

expect = pytest.importorskip("playwright.sync_api").expect

UML = "The Unified Modeling Language User Guide"


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def search(page, by, words):
    page.get_by_label("Tìm theo").select_option(by)
    page.get_by_label("Từ cần tìm").fill(words)
    page.keyboard.press("Enter")
    expect(page.locator("#count")).to_contain_text("nhan đề")


def test_one_book_through_the_whole_process(new_page):
    """Đủ 7 use case, mỗi người một cửa sổ: bạn đọc và CBTV."""
    reader, staff = new_page(), new_page()

    # 1. Khách tra cứu (UC-02), soạn phiếu với hai cuốn
    reader.goto("/")
    search(reader, "Mã học phần", "PTTK")
    expect(reader.locator("#count")).to_have_text("3 nhan đề")
    click(reader, f"Xem {UML}")
    expect(reader.get_by_role("button", name="Không mượn về CN000204")).to_be_disabled()
    click(reader, "Thêm vào phiếu CN000203")
    search(reader, "Nhan đề", "clean code")
    reader.get_by_role("button", name="Xem Clean Code").click()
    click(reader, "Thêm vào phiếu TK000303")

    # 2. Gửi thì phải đăng nhập (UC-07), phiếu còn nguyên
    click(reader, "Gửi phiếu")
    expect(reader).to_have_url(re.compile("/login"))
    reader.get_by_label("Tên đăng nhập").fill("SV001")
    reader.get_by_label("Mật khẩu").fill("thuvien123")
    click(reader, "Đăng nhập")
    expect(reader.locator("#draft-items li")).to_have_count(2)

    # 3. Quá hạn mức thì chỉ đúng cuốn (UC-03), bỏ ra rồi gửi được
    click(reader, "Gửi phiếu")
    expect(reader.locator("#draft-items .wrong")).to_contain_text("Đã đủ 3/3")
    click(reader, "Bỏ TK000303")
    click(reader, "Gửi phiếu")
    expect(reader.locator("#message")).to_contain_text("Đã gửi phiếu số 5")

    # 4. CBTV vào kho tìm tài liệu của hai phiếu (UC-04)
    log_in(staff, "TV001", "/queue")
    click(staff, "Đã lấy TK000309")
    expect(staff.locator("#message")).to_contain_text("Phiếu 4 đã sẵn sàng nhận")
    click(staff, "Mở phiếu 5")
    click(staff, "Đã lấy CN000203")
    expect(staff.locator("#message")).to_contain_text("Phiếu 5 đã sẵn sàng nhận")
    reader.reload()
    expect(reader.locator("#requests .request").first).to_contain_text("Mời mang thẻ đến phòng 104")

    # 5. Phiếu 3 không ai đến nhận thì hủy, có hỏi lại
    click(staff, "Hủy phiếu 3")
    staff.get_by_role("dialog").get_by_role("button", name="Hủy phiếu").click()
    expect(staff.locator("#message")).to_contain_text("Cất CN000205 về kho")

    # 6. Bạn đọc xuất trình thẻ (UC-01), CBTV làm thủ tục cho mượn (UC-05), phiếu tự đóng
    staff.get_by_role("link", name="Ghi mượn phiếu 5").click()
    expect(staff.locator("#basket tbody tr")).to_have_count(1)
    staff.get_by_label("Mã bạn đọc").fill("SV001")
    click(staff, "Kiểm tra")
    expect(staff.locator("#basket tbody tr")).to_contain_text("CN000203")
    click(staff, "Ghi mượn 1 tài liệu")
    expect(staff.locator("#result")).to_contain_text("Phiếu 5 đã đóng")

    # 7. Trả tài liệu (UC-06)
    staff.get_by_role("link", name="Trả tài liệu").click()
    staff.get_by_label("Số ĐKCB").fill("CN000203")
    staff.keyboard.press("Enter")
    expect(staff.locator("main")).to_contain_text("Nguyễn Hoàng An")
    staff.get_by_role("button", name="Xác nhận").click()
    expect(staff.locator("main")).to_contain_text("Đã nhận trả")
