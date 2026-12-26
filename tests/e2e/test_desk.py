"""Khâu quầy trên trình duyệt thật: đăng nhập, cho mượn theo WF-1, nhận trả theo WF-2."""

import re

import pytest

expect = pytest.importorskip("playwright.sync_api").expect


@pytest.fixture
def lend_page(page, log_in_on):
    log_in_on("TV001", "/lend")
    expect(page.locator("#who")).to_have_text("Ngô Mai Lan (CBTV)")
    return page


@pytest.fixture
def return_page(page, log_in_on):
    log_in_on("TV001", "/return")
    expect(page.locator("#who")).to_have_text("Ngô Mai Lan (CBTV)")
    return page


def scan(page, code):
    """Máy quét: gõ rất nhanh vào ô đang có con trỏ rồi tự nhấn Enter."""
    page.keyboard.type(code)
    page.keyboard.press("Enter")


def serve(page, code):
    """Quét thẻ của bạn đọc mượn được: phần thêm tài liệu hiện ra và con trỏ đã nằm sẵn ở ô Số ĐKCB."""
    scan(page, code)
    expect(page.get_by_label("Số ĐKCB")).to_be_focused()


def rows(page):
    return page.locator("#basket tbody tr")


# ---- UC-07: đăng nhập ----
def test_wrong_password_then_right_one(page):
    """UC-07 nhánh 2a rồi luồng chính."""
    page.goto("/login")
    page.get_by_label("Tên đăng nhập").fill("TV001")
    page.get_by_label("Mật khẩu").fill("sai")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_contain_text("Sai tên đăng nhập hoặc mật khẩu")
    expect(page.get_by_label("Mật khẩu")).to_be_focused()
    expect(page.get_by_label("Mật khẩu")).to_have_value("")

    page.keyboard.type("thuvien123")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("/lend$"))
    expect(page.locator("#who")).to_have_text("Ngô Mai Lan (CBTV)")


def test_logging_out_closes_the_desk(lend_page):
    """Đăng xuất rồi bấm Back cũng không thấy lại trang của quầy."""
    lend_page.get_by_role("button", name="Đăng xuất").click()
    expect(lend_page).to_have_url(re.compile("/login$"))
    lend_page.go_back()
    expect(lend_page).to_have_url(re.compile("/login"))


def test_logging_out_without_a_network_says_so(lend_page):
    """Chưa đăng xuất được mà trang im lặng thì người dùng tưởng đã an toàn."""
    lend_page.context.set_offline(True)
    lend_page.get_by_role("button", name="Đăng xuất").click()
    expect(lend_page.locator("#who")).to_contain_text("Chưa đăng xuất được")


def test_the_session_ends_in_the_middle_of_the_work(lend_page, log_in_on):
    """Hết phiên thì về trang đăng nhập, đăng nhập xong quay lại đúng trang đang làm."""
    lend_page.context.clear_cookies()
    scan(lend_page, "SV001")
    expect(lend_page).to_have_url(re.compile(r"/login\?next=/lend$"))
    expect(lend_page.get_by_role("alert")).to_contain_text("phiên làm việc đã hết hạn")
    log_in_on("TV001", lend_page.url)
    expect(lend_page).to_have_url(re.compile("/lend$"))


def test_an_outside_address_in_next_is_ignored(page, log_in_on):
    log_in_on("TV001", "/login?next=https://example.com/")
    expect(page).to_have_url(re.compile(r"127\.0\.0\.1:\d+/lend$"))


# ---- UC-01, UC-05: cho mượn ----
def test_the_scenario_of_wireframe_1(lend_page):
    """AC-09, AC-10, AC-14: đúng kịch bản WF-1, thêm hai cuốn được, cuốn thứ ba quá hạn mức, rồi ghi mượn."""
    serve(lend_page, "sv001 ")
    expect(lend_page.locator("#reader-summary")).to_have_text(
        "Nguyễn Hoàng An, sinh viên, Khoa Công nghệ thông tin. Thẻ hợp lệ đến 30/09/2027."
    )
    expect(lend_page.locator("#held")).to_have_text(
        "Đang giữ: TK000302 (hạn 29/12/2026), TK000305 (hạn 31/12/2026)"
    )

    for number in ["GT000106", "TK000308", "TK000303"]:
        scan(lend_page, number)
    expect(lend_page.locator("#copy-message")).to_contain_text("TK000303 chưa thêm được: ")
    expect(rows(lend_page)).to_have_count(2)
    expect(rows(lend_page).nth(0)).to_contain_text("24/05/2027")
    expect(rows(lend_page).nth(1)).to_contain_text("09/01/2027")
    expect(lend_page.locator(".count")).to_have_text(
        ["Giáo trình1 / 10", "Chuyên ngành0 / 5", "Tham khảo3 / 3"]
    )

    lend_page.get_by_role("button", name="Ghi mượn 2 tài liệu").click()
    done = lend_page.locator("#result")
    expect(done).to_contain_text("Đã ghi mượn 2 tài liệu cho Nguyễn Hoàng An")
    expect(done).to_contain_text("GT000106: hạn 24/05/2027")
    expect(done).to_contain_text("TK000308: hạn 09/01/2027")
    expect(lend_page.locator("#held")).to_contain_text("GT000106")
    expect(rows(lend_page)).to_have_count(0)
    expect(lend_page.get_by_label("Mã bạn đọc")).to_be_focused()


@pytest.mark.parametrize(("code", "why"), [("SV003", "30/06/2026"), ("SV004", "khóa"), ("SV999", "SV999")])
def test_a_card_that_cannot_borrow_stops_there(lend_page, code, why):
    """AC-07, AC-08, UC-01 nhánh 1a: nêu lý do và không hiện phần thêm tài liệu."""
    scan(lend_page, code)
    expect(lend_page.locator("#reader-message")).to_contain_text(why)
    expect(lend_page.locator("#desk")).to_be_hidden()


def test_taking_a_copy_off_the_list(lend_page):
    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    scan(lend_page, "TK000308")
    lend_page.get_by_role("button", name="Bỏ TK000308").click()
    expect(rows(lend_page)).to_have_count(1)
    expect(lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu")).to_be_visible()
    expect(lend_page.locator("#counts")).to_contain_text("Tham khảo2 / 3")


def test_the_reader_code_changes_without_a_new_check(lend_page):
    """Sửa mã mà quên bấm Kiểm tra thì phần ghi mượn biến mất, không ghi nhầm cho người trước."""
    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    expect(rows(lend_page)).to_have_count(1)
    lend_page.get_by_label("Mã bạn đọc").fill("SV002")
    expect(lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu")).to_be_hidden()

    lend_page.get_by_role("button", name="Kiểm tra").click()
    expect(lend_page.locator("#reader-summary")).to_contain_text("Trần Thu Bình")
    expect(rows(lend_page)).to_have_count(0)


def test_the_rule_gives_no_number_of_days(lend_page):
    """UC-05 nhánh 4b: thiếu hạn trả thì chưa ghi, chỉ đúng dòng thiếu; chọn không giới hạn thì ghi được."""
    serve(lend_page, "GV001")
    scan(lend_page, "GT000106")
    due = lend_page.get_by_label("Hạn trả của GT000106")
    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").click()
    expect(due).to_be_focused()
    expect(rows(lend_page)).to_contain_text("hạn trả")
    expect(rows(lend_page)).to_have_count(1)

    lend_page.get_by_label("Không giới hạn").check()
    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").click()
    expect(lend_page.locator("#result")).to_contain_text("GT000106: không giới hạn")


def test_a_date_typed_by_the_staff_is_kept(lend_page):
    """UC-05 nhánh 4a: thêm cuốn khác thì ngày đã nhập vẫn còn, ghi mượn đúng ngày đó."""
    serve(lend_page, "GV001")
    scan(lend_page, "GT000106")
    due = lend_page.get_by_label("Hạn trả của GT000106")
    expect(due).to_have_attribute("max", "9999-12-31")  # Chrome khỏi nhận năm có 5, 6 chữ số
    due.fill("2027-02-28")
    expect(rows(lend_page)).to_contain_text("ngày 28/02/2027")
    lend_page.get_by_label("Số ĐKCB").click()
    scan(lend_page, "TK000308")
    expect(rows(lend_page)).to_have_count(2)
    expect(due).to_have_value("2027-02-28")

    lend_page.get_by_role("button", name="Ghi mượn 2 tài liệu").click()
    expect(lend_page.locator("#result")).to_contain_text("GT000106: hạn 28/02/2027")


def test_pressing_lend_twice_makes_one_loan(lend_page):
    """Bấm đúp thì chỉ một lần gửi đi."""
    sent = []
    lend_page.on("request", lambda request: sent.append(request) if request.method == "POST" else None)
    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").dblclick()
    expect(lend_page.locator("#result")).to_contain_text("Đã ghi mượn 1 tài liệu")
    assert len(sent) == 1


def test_the_answer_is_lost_on_the_way(lend_page):
    """Máy chủ đã ghi nhưng mất mạng trước khi trả lời: bấm lại thì báo đã có, không ghi lần thứ hai."""

    def lose_the_answer(route):
        route.fetch()
        route.abort()

    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    lend_page.route("**/api/v1/loans", lose_the_answer, times=1)
    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").click()
    expect(lend_page.locator("#copy-message")).to_contain_text("Không kết nối được máy chủ")
    expect(rows(lend_page)).to_have_count(1)

    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").click()
    expect(lend_page.locator("#copy-message")).to_contain_text("đang giữ chính bản này rồi")
    expect(lend_page.locator("#held")).to_have_text(re.compile("^(?=.*GT000106)(?!.*GT000106.*GT000106)"))


def test_the_network_drops_right_after_the_loan_is_made(lend_page):
    """Đã ghi xong mà không đọc lại được số cuốn đang giữ: kết quả vẫn hiện, kèm lời báo mất kết nối."""
    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    expect(rows(lend_page)).to_have_count(1)
    lend_page.route("**/api/v1/readers/*", lambda route: route.abort())
    lend_page.get_by_role("button", name="Ghi mượn 1 tài liệu").click()
    expect(lend_page.locator("#reader-message")).to_contain_text("Không kết nối được máy chủ")
    expect(lend_page.locator("#result")).to_contain_text("GT000106: hạn 24/05/2027")


def test_another_desk_takes_the_copy_first(lend_page, desk):
    """AC-17: quầy khác vừa cho mượn mất bản đó, trang nêu lý do và vẫn ghi bản còn lại."""
    serve(lend_page, "SV001")
    scan(lend_page, "GT000106")
    scan(lend_page, "TK000308")
    expect(rows(lend_page)).to_have_count(2)
    desk.post("/api/v1/loans", json={"reader_code": "SV005", "items": [{"accession_no": "GT000106"}]})

    lend_page.get_by_role("button", name="Ghi mượn 2 tài liệu").click()
    expect(lend_page.locator("#result")).to_contain_text("Đã ghi mượn 1 tài liệu")
    expect(lend_page.locator("#copy-message")).to_contain_text("GT000106 không ghi được")


# ---- UC-06: nhận trả ----
def test_the_scenario_of_wireframe_2(return_page):
    """AC-15, UC-06 luồng chính rồi nhánh 1a: tìm, xem, xác nhận; tìm lại thì không còn lượt mượn nào."""
    scan(return_page, "tk000304")
    loan = return_page.locator("#loan")
    expect(loan).to_contain_text("Trần Thu Bình (SV002)")
    expect(loan).to_contain_text("Hư hỏng thì chưa xác nhận")
    return_page.get_by_role("button", name="Xác nhận nhận trả").click()
    expect(return_page.get_by_role("alert")).to_contain_text(
        "Đã nhận trả TK000304 của Trần Thu Bình (SV002), ngày 25/12/2026."
    )
    expect(loan).to_be_hidden()

    scan(return_page, "TK000304")
    expect(return_page.get_by_role("alert")).to_contain_text("TK000304")
    expect(loan).to_be_hidden()


def test_typing_another_number_hides_the_loan_found_before(return_page):
    """Đang hiện cuốn này mà gõ số cuốn khác thì không còn nút xác nhận, khỏi ghi trả nhầm."""
    scan(return_page, "TK000304")
    expect(return_page.locator("#loan")).to_be_visible()
    return_page.get_by_label("Số ĐKCB").fill("TK000302")
    expect(return_page.locator("#loan")).to_be_hidden()
