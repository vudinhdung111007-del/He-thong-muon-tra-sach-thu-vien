"""Phần của bạn đọc trên trình duyệt thật: tra cứu, soạn và gửi phiếu theo WF-3, phiếu của tôi theo WF-4."""

import re

import pytest

expect = pytest.importorskip("playwright.sync_api").expect

UML = "The Unified Modeling Language User Guide"


def search(page, by, words):
    page.get_by_label("Tìm theo").select_option(by)
    page.get_by_label("Từ cần tìm").fill(words)
    page.keyboard.press("Enter")
    expect(page.locator("#count")).to_contain_text("nhan đề")


def titles(page):
    return page.locator("#titles tbody tr.title")


def add(page, title, number):
    """Tìm theo nhan đề, mở ra, thêm một bản vào phiếu."""
    search(page, "Nhan đề", title)
    page.get_by_role("button", name=f"Xem {title}").click()
    page.get_by_role("button", name=f"Thêm vào phiếu {number}").click()
    expect(page.locator("#draft-items")).to_contain_text(number)


@pytest.fixture
def search_page(page, log_in_on):
    """Bạn đọc SV001 đã đăng nhập, đang ở trang Tra cứu."""
    log_in_on("SV001")
    expect(page).to_have_url(re.compile("/search$"))
    expect(page.locator("#who")).to_have_text("Nguyễn Hoàng An")
    return page


# ---- WF-3 ----
def test_the_scenario_of_wireframe_3(page):
    """AC-01, AC-03, UF-1: khách tìm và soạn phiếu, bấm gửi mới phải đăng nhập, phiếu vẫn còn nguyên."""
    page.goto("/")
    expect(page).to_have_url(re.compile("/search$"))
    search(page, "Mã học phần", "pttk")
    expect(page.locator("#count")).to_have_text("3 nhan đề")
    expect(titles(page)).to_have_count(3)
    expect(titles(page).nth(0)).to_contain_text("Design Patterns")
    expect(titles(page).nth(0)).to_contain_text("Chuyên ngành")
    expect(titles(page).nth(0)).to_contain_text("1 bản")
    expect(titles(page).nth(1)).to_contain_text("hết bản")

    page.get_by_role("button", name=f"Xem {UML}").click()
    opened = page.locator("#titles .opened")
    expect(opened).to_contain_text("Addison-Wesley, 1999. DDC 005.12, Cutter B724")
    expect(opened).to_contain_text("dấu đỏ, chỉ đọc tại chỗ")
    expect(page.get_by_role("button", name="Không mượn về CN000204")).to_be_disabled()
    page.get_by_role("button", name="Thêm vào phiếu CN000203").click()
    expect(page.get_by_role("button", name="Đã thêm vào phiếu CN000203")).to_be_disabled()
    expect(page.locator("#draft h2")).to_have_text("Phiếu yêu cầu đang soạn: 1 tài liệu")

    page.get_by_role("button", name="Gửi phiếu").click()
    expect(page).to_have_url(re.compile("/login"))
    expect(page.locator("#message")).to_contain_text("Phiếu đang soạn vẫn còn")
    page.get_by_label("Tên đăng nhập").fill("SV001")
    page.get_by_label("Mật khẩu").fill("thuvien123")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"/search\?by=course&q=pttk$"))
    expect(page.locator("#count")).to_have_text("3 nhan đề")
    expect(page.locator("#draft-reader")).to_have_text(
        "SV001, Nguyễn Hoàng An, sinh viên, Khoa Công nghệ thông tin"
    )
    expect(page.locator("#draft-items li")).to_have_count(1)
    expect(page.locator("#draft-items li")).to_contain_text(f"CN000203 {UML}, Grady Booch")
    expect(page.locator("#draft-items li")).to_contain_text("DDC 005.12, Cutter B724")

    page.get_by_role("button", name="Gửi phiếu").click()
    expect(page).to_have_url(re.compile("/mine$"))
    expect(page.locator("#message")).to_contain_text("Đã gửi phiếu số 5")
    expect(page.locator("#message")).to_contain_text("phòng 104 nhà A4")
    newest = page.locator("#requests .request").first
    expect(newest.locator("h2")).to_have_text("Phiếu 5, gửi 25/12/2026 09:30")
    expect(newest).to_contain_text("đang xử lý")
    expect(newest).to_contain_text("đang tìm")

    page.get_by_role("link", name="Tra cứu").click()
    expect(page.locator("#draft h2")).to_have_text("Phiếu yêu cầu đang soạn: chưa có tài liệu")


def test_going_back_from_the_login_page_leaves_a_working_button(page):
    """Khách bấm Gửi phiếu rồi đổi ý bấm Back: phiếu còn nguyên và nút vẫn bấm được."""
    page.goto("/")
    add(page, UML, "CN000203")
    page.get_by_role("button", name="Gửi phiếu").click()
    expect(page).to_have_url(re.compile("/login"))
    page.go_back()
    expect(page.locator("#draft-items li")).to_have_count(1)
    expect(page.get_by_role("button", name="Gửi phiếu")).to_be_enabled()


def test_nothing_found_says_what_to_try(page):
    """UC-02 nhánh 2a."""
    page.goto("/search?by=isbn&q=000")
    expect(page.locator("#count")).to_contain_text("Không có nhan đề nào khớp")
    expect(page.locator("#count")).to_contain_text("đổi tiêu chí")
    expect(page.locator("#titles")).to_be_hidden()


def test_a_title_without_a_free_copy_cannot_be_added(page):
    """UC-02 nhánh 4a: nói rõ từng bản đang ở đâu, không có nút thêm nào bấm được."""
    page.goto("/search?by=name&q=extreme")
    page.get_by_role("button", name="Xem Extreme").click()
    opened = page.locator("#titles .opened")
    expect(opened).to_contain_text("đang có người mượn")
    expect(opened).to_contain_text("Hết bản sẵn sàng")
    expect(opened.get_by_role("button", name="Thêm vào phiếu")).to_have_count(0)
    page.get_by_role("button", name="Đóng Extreme").click()
    expect(opened).to_have_count(0)


def test_a_magazine_is_read_in_the_library(page):
    """UC-02 nhánh 4b."""
    page.goto("/search?by=name&q=tap+chi")
    expect(titles(page)).to_contain_text("đọc tại chỗ")
    page.get_by_role("button", name="Xem Tạp chí").click()
    expect(page.locator("#titles .opened")).to_contain_text("DDC 004, Cutter T164")
    expect(page.get_by_role("button", name="Không mượn về BTC000401")).to_be_disabled()


def test_what_the_user_typed_is_only_text(page):
    """Chữ người dùng gõ nằm trong địa chỉ: phải hiện lại nguyên văn, không chạy như mã HTML."""
    page.goto("/search")
    page.get_by_label("Từ cần tìm").fill("<b>C++ & UML</b>")
    page.keyboard.press("Enter")
    expect(page.locator("#count")).to_contain_text("Không có nhan đề nào khớp")
    expect(page.get_by_label("Từ cần tìm")).to_have_value("<b>C++ & UML</b>")
    expect(page.locator("main b")).to_have_count(0)


# ---- Soạn và gửi phiếu ----
def test_an_empty_draft_cannot_be_sent(search_page):
    """UC-03 nhánh 3a, kể cả sau khi bỏ hết tài liệu ra."""
    send = search_page.get_by_role("button", name="Gửi phiếu")
    expect(send).to_be_disabled()
    add(search_page, UML, "CN000203")
    expect(send).to_be_enabled()
    search_page.get_by_role("button", name="Bỏ CN000203").click()
    expect(send).to_be_disabled()
    expect(search_page.get_by_role("button", name="Thêm vào phiếu CN000203")).to_be_enabled()


def test_the_document_over_the_limit_is_pointed_out(search_page):
    """AC-04, UC-03 nhánh 4b: phiếu còn nguyên, bỏ đúng cuốn được chỉ ra rồi gửi lại."""
    add(search_page, "Clean Code", "TK000303")
    add(search_page, UML, "CN000203")
    search_page.get_by_role("button", name="Gửi phiếu").click()
    expect(search_page.locator("#draft-message")).to_have_text(
        "Chưa gửi được phiếu. Bỏ những bản bị từ chối rồi gửi lại."
    )
    wrong = search_page.locator("#draft-items li", has_text="TK000303")
    reason = "đủ 3/3 sách tham khảo thông thường, tính cả cuốn đang chờ"
    expect(wrong.locator(".wrong")).to_contain_text(reason)
    expect(search_page.locator("#draft-items .wrong")).to_have_count(1)

    search_page.get_by_role("button", name="Bỏ TK000303").click()
    expect(search_page.locator("#draft-message")).to_be_empty()
    search_page.get_by_role("button", name="Gửi phiếu").click()
    expect(search_page).to_have_url(re.compile("/mine$"))


def test_a_copy_taken_meanwhile_is_named(search_page, desk):
    """UC-03 nhánh 4c: lúc thêm còn trống, lúc gửi thì quầy vừa ghi mượn cho người khác."""
    add(search_page, UML, "CN000203")
    desk.post("/api/v1/loans", json={"reader_code": "SV005", "items": [{"accession_no": "CN000203"}]})
    search_page.get_by_role("button", name="Gửi phiếu").click()
    expect(search_page.locator("#draft-items .wrong")).to_contain_text("đang có người mượn")


def test_an_expired_card_is_told_before_anything_is_saved(page, log_in_on):
    """UC-03 nhánh 4a."""
    log_in_on("SV003")
    add(page, UML, "CN000203")
    page.get_by_role("button", name="Gửi phiếu").click()
    expect(page.locator("#draft-message")).to_contain_text("Thẻ hết hạn ngày 30/06/2026")
    expect(page.locator("#draft-items li")).to_have_count(1)


def test_pressing_send_twice_makes_one_request(search_page):
    sent = []
    search_page.on("request", lambda request: sent.append(request) if request.method == "POST" else None)
    add(search_page, UML, "CN000203")
    search_page.get_by_role("button", name="Gửi phiếu").dblclick()
    expect(search_page.locator("#message")).to_contain_text("Đã gửi phiếu số 5")
    assert len(sent) == 1


def test_the_answer_is_lost_on_the_way(search_page):
    """Máy chủ đã lưu phiếu nhưng mất mạng trước khi trả lời: bấm lại thì được chỉ ra phiếu đã gửi."""

    def lose_the_answer(route):
        route.fetch()
        route.abort()

    add(search_page, UML, "CN000203")
    search_page.route("**/api/v1/me/requests", lose_the_answer, times=1)
    search_page.get_by_role("button", name="Gửi phiếu").click()
    expect(search_page.locator("#draft-message")).to_contain_text("Không kết nối được máy chủ")
    search_page.get_by_role("button", name="Gửi phiếu").click()
    expect(search_page.locator("#draft-items .wrong")).to_contain_text("đã có trong phiếu số 5 của bạn")


def test_the_draft_survives_a_new_search_but_not_logging_out(search_page):
    """Máy dùng chung ở thư viện: người sau không thấy phiếu người trước đang soạn."""
    add(search_page, UML, "CN000203")
    search(search_page, "Nhan đề", "software")
    expect(search_page.locator("#draft-items li")).to_have_count(1)
    search_page.get_by_role("button", name="Đăng xuất").click()
    expect(search_page).to_have_url(re.compile("/login$"))
    search_page.get_by_role("link", name="Tra cứu tài liệu").click()
    expect(search_page.locator("#draft-items li")).to_have_count(0)


def test_the_staff_only_look(page, log_in_on):
    """Người không phải bạn đọc thì tra cứu được nhưng không có phiếu để soạn."""
    log_in_on("TV001")
    page.goto("/search?by=course&q=pttk")
    page.get_by_role("button", name=f"Xem {UML}").click()
    expect(page.locator("#titles .opened")).to_contain_text("sẵn sàng")
    expect(page.get_by_role("button", name="Thêm vào phiếu")).to_have_count(0)
    expect(page.locator("#draft")).to_be_hidden()


# ---- WF-4: phiếu của tôi ----
def test_the_scenario_of_wireframe_4_for_the_reader(page, log_in_on):
    """AC-05: hai kết quả của phiếu 3, lời mời đến nhận, và phiếu 2 đã hủy; không có phiếu của người khác."""
    log_in_on("SV005", "/mine")
    expect(page.locator("h1")).to_have_text("Phiếu yêu cầu của tôi • Đỗ Khánh Linh")
    requests = page.locator("#requests .request")
    expect(requests).to_have_count(2)
    ready, cancelled = requests.nth(0), requests.nth(1)
    expect(ready.locator("h2")).to_have_text("Phiếu 3, gửi 24/12/2026 14:20")
    expect(ready.locator(".state")).to_have_text("sẵn sàng nhận")
    expect(ready.locator("tr").nth(0)).to_contain_text("đã lấy")
    expect(ready.locator("tr").nth(1)).to_contain_text("không tìm thấy")
    expect(ready.locator(".note")).to_have_text(
        "Mời mang thẻ đến phòng 104 nhà A4 để nhận. Cuốn không tìm thấy: tra cứu lại, chọn bản khác."
    )
    expect(cancelled.locator("h2")).to_have_text("Phiếu 2, gửi 02/12/2026 15:05")
    expect(cancelled.locator(".state")).to_have_text("đã hủy")
    expect(cancelled.locator(".note")).to_have_count(0)


def test_a_request_with_nothing_found_says_what_to_do_next(page, log_in_on, desk):
    """UC-04 nhánh 4a nhìn từ phía bạn đọc."""
    log_in_on("SV005")
    add(page, UML, "CN000203")
    page.get_by_role("button", name="Gửi phiếu").click()
    expect(page.locator("#message")).to_contain_text("Đã gửi phiếu số 5")
    desk.put("/api/v1/requests/5/items/CN000203", json={"result": "not_found"})
    page.reload()
    first = page.locator("#requests .request").first
    expect(first.locator(".state")).to_have_text("đã đóng")
    expect(first.locator(".note")).to_contain_text("Không tìm thấy cuốn nào")


def test_a_reader_without_requests_is_shown_where_to_start(page, log_in_on):
    log_in_on("GV001", "/mine")
    expect(page.locator("#requests")).to_contain_text("Bạn chưa gửi phiếu nào")
    page.locator("#requests").get_by_role("link", name="Tra cứu").click()
    expect(page).to_have_url(re.compile("/search$"))


# ---- Menu theo vai trò (UF-1) ----
STAFF_MENU = ["Vào kho tìm tài liệu", "Làm thủ tục cho mượn", "Trả tài liệu"]


@pytest.mark.parametrize(
    ("code", "links", "who"),
    [
        ("SV001", ["Tra cứu tài liệu", "Phiếu yêu cầu của tôi"], "Nguyễn Hoàng An"),
        ("TV001", STAFF_MENU, "Ngô Mai Lan (CBTV)"),
        (
            "TV002",
            ["Tra cứu tài liệu", "Phiếu yêu cầu của tôi", *STAFF_MENU],
            "Đặng Quốc Minh (CBTV)",
        ),
    ],
)
def test_the_menu_shows_only_pages_that_open(page, log_in_on, code, links, who):
    log_in_on(code)
    expect(page.locator("#who")).to_have_text(who)
    expect(page.locator("nav a")).to_have_text(links)
    for name in links:
        page.locator("nav").get_by_role("link", name=name, exact=True).click()
        expect(page.locator("nav [aria-current=page]")).to_have_text(name)
        expect(page.locator("h1")).to_contain_text(name)


def test_a_reader_sent_to_a_desk_page_lands_on_their_own(page, log_in_on):
    """Phiên của CBTV hết hạn ở trang quầy, rồi một bạn đọc đăng nhập trên cùng máy."""
    log_in_on("SV001", "/login?next=/lend")
    expect(page).to_have_url(re.compile("/search$"))


def test_the_staff_leaving_the_search_page_go_to_the_desk(page, log_in_on):
    """UF-1: từ Tra cứu tài liệu bấm Đăng nhập, bạn đọc thì quay lại, CBTV thì vào Làm thủ tục cho mượn."""
    page.goto("/search?by=course&q=pttk")
    page.get_by_role("link", name="Đăng nhập").click()
    expect(page).to_have_url(re.compile("/login"))
    log_in_on("TV001", page.url)
    expect(page).to_have_url(re.compile("/lend$"))
