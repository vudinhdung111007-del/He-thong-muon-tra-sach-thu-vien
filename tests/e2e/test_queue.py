"""Trang Vào kho tìm tài liệu trên trình duyệt thật (WF-4), rồi ghi mượn theo phiếu."""

import re

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

NO_REQUEST = re.compile("/lend$")


@pytest.fixture
def queue(page, log_in_on):
    """CBTV TV001 đang ở trang Vào kho tìm tài liệu: phiếu 4 đang chờ lấy, phiếu 3 đang chờ bạn đọc."""
    log_in_on("TV001", "/queue")
    expect(waiting(page).locator("h2")).to_have_text("Đang chờ lấy: 1 phiếu")
    return page


def waiting(page):
    return page.locator("#waiting")


def ready(page):
    return page.locator("#ready")


def message(page):
    return page.locator("#message")


def click(page, name):
    page.get_by_role("button", name=name, exact=True).click()


def scan(page, code):
    """Máy quét: gõ rất nhanh vào ô đang có con trỏ rồi tự nhấn Enter."""
    page.keyboard.type(code)
    page.keyboard.press("Enter")


# ---- WF-4 ----
def test_the_scenario_of_wireframe_4_for_the_staff(queue):
    """AC-06: ghi "đã lấy" cho cuốn cuối cùng thì phiếu tự chuyển sang sẵn sàng nhận."""
    expect(waiting(queue).locator("h3")).to_have_text(["Phiếu 4, Nguyễn Hoàng An, gửi 25/12/2026 08:10"])
    lines = waiting(queue).locator("tbody tr")
    expect(lines.nth(0)).to_contain_text("CN000207")
    expect(lines.nth(0)).to_contain_text("005.1, F787")
    expect(lines.nth(0)).to_contain_text("đã lấy")
    expect(lines.nth(1)).to_contain_text("TK000309")
    expect(lines.nth(1)).to_contain_text("005.1, K94")
    expect(ready(queue).locator("h2")).to_have_text("Sẵn sàng nhận: 1 phiếu")
    expect(ready(queue).locator("h3")).to_have_text(["Phiếu 3, Đỗ Khánh Linh, 1 bản đang giữ chỗ"])

    click(queue, "Đã lấy TK000309")
    expect(message(queue)).to_have_text(
        "Phiếu 4 đã sẵn sàng nhận, 2 bản đang giữ chỗ cho Nguyễn Hoàng An. Cất ở quầy chờ bạn đọc đến."
    )
    expect(waiting(queue).locator("h2")).to_have_text("Đang chờ lấy: không có phiếu nào")
    expect(ready(queue).locator("h2")).to_have_text("Sẵn sàng nhận: 2 phiếu")
    expect(ready(queue).locator("h3").nth(1)).to_have_text("Phiếu 4, Nguyễn Hoàng An, 2 bản đang giữ chỗ")


def test_a_request_with_nothing_picked_closes_itself(page, log_in, log_in_on):
    """UC-04 nhánh 3a, 4a."""
    log_in("SV005").post("/api/v1/me/requests", json={"copies": ["CN000203"]})
    log_in_on("TV001", "/queue")
    click(page, "Mở phiếu 5")
    click(page, "Không tìm thấy CN000203")
    expect(message(page)).to_have_text("Phiếu 5 đã đóng vì không lấy được bản nào.")
    expect(waiting(page).locator("h3")).to_have_count(1)
    expect(ready(page).locator("h3")).to_have_count(1)


def test_the_first_request_is_open_and_the_others_open_one_at_a_time(page, log_in, log_in_on):
    """UC-04 bước 1, 2: phiếu gửi trước đứng trước và mở sẵn; ghi kết quả xong vẫn ở phiếu đang làm."""
    log_in("SV005").post("/api/v1/me/requests", json={"copies": ["GT000106", "CN000203"]})
    log_in_on("TV001", "/queue")
    requests = waiting(page).locator(".request")
    expect(requests.locator("h3")).to_have_text([re.compile("^Phiếu 4,"), re.compile("^Phiếu 5,")])
    expect(requests.nth(0).locator("tbody tr")).to_have_count(2)
    expect(requests.nth(1).locator("table")).to_have_count(0)

    click(page, "Mở phiếu 5")
    expect(requests.nth(0).locator("table")).to_have_count(0)
    expect(requests.nth(1).locator("tbody tr")).to_have_count(2)
    click(page, "Đã lấy CN000203")
    expect(requests.nth(1).locator("tbody tr").nth(0)).to_contain_text("đã lấy")
    expect(message(page)).to_be_empty()

    # Quét nhầm một mã vạch ở trang này thì phím Enter của máy quét không được bấm hộ nút nào.
    scan(page, "GT000107")
    expect(page.get_by_role("button", name="Đã lấy GT000106")).to_be_visible()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Đã lấy GT000106")).to_be_focused()


def test_a_stray_second_click_does_not_reach_the_next_request(page, log_in, log_in_on):
    """Kết quả đã ghi thì không sửa được, nên xong phiếu này không tự mở phiếu kế ngay dưới con trỏ chuột."""
    log_in("SV005").post("/api/v1/me/requests", json={"copies": ["CN000203"]})
    log_in_on("TV001", "/queue")
    spot = page.get_by_role("button", name="Đã lấy TK000309").bounding_box()
    for _ in range(2):
        page.mouse.click(spot["x"] + 5, spot["y"] + 5)
        expect(message(page)).to_contain_text("Phiếu 4 đã sẵn sàng nhận")
    expect(waiting(page).locator("h3")).to_have_text([re.compile("^Phiếu 5,")])
    click(page, "Mở phiếu 5")
    expect(page.get_by_role("button", name="Đã lấy CN000203")).to_be_visible()


def test_the_copy_was_lent_to_someone_else_meanwhile(queue, desk):
    """UC-04 nhánh 3a: bấm "đã lấy" thì báo lý do, dòng đó vẫn chờ CBTV ghi "không tìm thấy"."""
    desk.post("/api/v1/loans", json={"reader_code": "SV005", "items": [{"accession_no": "TK000309"}]})
    click(queue, "Đã lấy TK000309")
    expect(message(queue)).to_contain_text("Bản này vừa có người mượn")
    click(queue, "Không tìm thấy TK000309")
    expect(message(queue)).to_contain_text("Phiếu 4 đã sẵn sàng nhận, 1 bản đang giữ chỗ")


def test_another_desk_already_recorded_it(queue, desk):
    """Trang mở từ lâu: báo lý do rồi tự hiện tình trạng mới nhất."""
    desk.put("/api/v1/requests/4/items/TK000309", json={"result": "not_found"})
    click(queue, "Đã lấy TK000309")
    expect(message(queue)).to_contain_text("đã được ghi “không tìm thấy” trước đó")
    expect(waiting(queue).locator("h2")).to_have_text("Đang chờ lấy: không có phiếu nào")
    expect(ready(queue).locator("h2")).to_have_text("Sẵn sàng nhận: 2 phiếu")


# ---- Hủy phiếu ----
def test_cancelling_asks_once(queue, desk):
    """UC-04 nhánh 5a: hỏi lại một lần, đổi ý được; hủy rồi thì bản giữ chỗ trở về sẵn sàng."""
    question = queue.get_by_role("dialog")
    click(queue, "Hủy phiếu 3")
    expect(question).to_contain_text("Hủy phiếu 3 của Đỗ Khánh Linh?")
    expect(question.get_by_role("button", name="Giữ lại phiếu")).to_be_focused()
    queue.keyboard.press("Enter")
    expect(question).to_be_hidden()
    click(queue, "Hủy phiếu 3")
    queue.keyboard.press("Escape")
    expect(question).to_be_hidden()
    assert desk.get("/api/v1/requests/3").json()["status"] == "ready"

    click(queue, "Hủy phiếu 3")
    question.get_by_role("button", name="Hủy phiếu").click()
    expect(message(queue)).to_have_text("Đã hủy phiếu 3 của Đỗ Khánh Linh. Cất CN000205 về kho.")
    expect(ready(queue).locator("h2")).to_have_text("Sẵn sàng nhận: không có phiếu nào")
    assert desk.get("/api/v1/requests/3").json()["status"] == "cancelled"


# ---- UC-04 bước 5: ghi mượn theo phiếu ----
def test_lending_what_the_request_holds(queue, desk):
    """UC-05 bước 2, 6: bản giữ chỗ được điền sẵn, ghi mượn xong thì phiếu đóng, địa chỉ trang như cũ."""
    queue.get_by_role("link", name="Ghi mượn phiếu 3").click()
    expect(queue.locator("#reader-summary")).to_contain_text("Đỗ Khánh Linh, sinh viên")
    expect(queue.get_by_label("Mã bạn đọc")).to_have_value("SV005")
    expect(queue.locator("#by-request")).to_contain_text("Ghi mượn theo phiếu 3")
    expect(queue.locator("#basket tbody tr")).to_have_count(1)
    expect(queue.locator("#basket tbody tr")).to_contain_text("CN000205")

    click(queue, "Ghi mượn 1 tài liệu")
    expect(queue.locator("#result")).to_contain_text("Đã ghi mượn 1 tài liệu cho Đỗ Khánh Linh")
    expect(queue.locator("#result")).to_contain_text("Phiếu 3 đã đóng.")
    expect(queue.locator("#by-request")).to_be_empty()
    expect(queue).to_have_url(NO_REQUEST)
    assert desk.get("/api/v1/requests/3").json()["status"] == "closed"


def test_the_reader_takes_only_one_of_two_copies(queue):
    """Bản không lấy thì hết giữ chỗ, và CBTV được nhắc cất về kho."""
    click(queue, "Đã lấy TK000309")
    queue.get_by_role("link", name="Ghi mượn phiếu 4").click()
    expect(queue.locator("#basket tbody tr")).to_have_count(2)
    click(queue, "Bỏ CN000207")
    click(queue, "Ghi mượn 1 tài liệu")
    expect(queue.locator("#result")).to_contain_text("Phiếu 4 đã đóng. Cất CN000207 về kho.")


def test_the_next_reader_does_not_inherit_the_request(queue, desk):
    """Đang ghi mượn theo phiếu 3 mà quét thẻ người khác: phiếu 3 không dính vào lượt mượn của người đó."""
    queue.get_by_role("link", name="Ghi mượn phiếu 3").click()
    expect(queue.locator("#basket tbody tr")).to_have_count(1)
    scan(queue, "SV001")
    expect(queue.locator("#reader-summary")).to_contain_text("Nguyễn Hoàng An")
    expect(queue.locator("#by-request")).to_be_empty()
    expect(queue).to_have_url(NO_REQUEST)
    scan(queue, "GT000106")
    click(queue, "Ghi mượn 1 tài liệu")
    expect(queue.locator("#result")).to_contain_text("Đã ghi mượn 1 tài liệu cho Nguyễn Hoàng An")
    assert desk.get("/api/v1/requests/3").json()["status"] == "ready"


def test_scanning_the_card_of_the_same_reader_keeps_the_request(queue):
    """B1 lùi xuống lúc đến nhận: mở phiếu xong con trỏ nằm sẵn ở ô mã, quét thẻ thì danh sách còn nguyên."""
    queue.get_by_role("link", name="Ghi mượn phiếu 3").click()
    expect(queue.locator("#basket tbody tr")).to_have_count(1)
    scan(queue, "SV005")
    expect(queue.get_by_label("Số ĐKCB")).to_be_focused()
    expect(queue.locator("#by-request")).to_contain_text("Ghi mượn theo phiếu 3")
    expect(queue.locator("#basket tbody tr")).to_have_count(1)


@pytest.mark.parametrize(
    ("number", "why"),
    [
        ("4", "Phiếu 4 không ở trạng thái sẵn sàng nhận"),
        ("1", "Phiếu 1 không ở trạng thái sẵn sàng nhận"),
        ("99", "Không có phiếu số 99"),
        ("abc", "sai dạng"),
    ],
)
def test_a_request_that_cannot_be_collected_leaves_an_empty_page(page, log_in_on, number, why):
    log_in_on("TV001", f"/lend?request={number}")
    expect(page.locator("#reader-message")).to_contain_text(why)
    expect(page.locator("#desk")).to_be_hidden()
    expect(page.get_by_label("Mã bạn đọc")).to_have_value("")


def test_the_session_ends_while_a_request_is_being_opened(page, log_in_on):
    """Đăng nhập lại xong vẫn là phiếu 3."""
    page.goto("/lend?request=3")
    expect(page).to_have_url(re.compile("/login"))
    log_in_on("TV001", page.url)
    expect(page.locator("#by-request")).to_contain_text("Ghi mượn theo phiếu 3")
    expect(page.locator("#basket tbody tr")).to_have_count(1)
