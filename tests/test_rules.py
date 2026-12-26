"""Bốn luật của Lending Rules, thử ngay tại ngưỡng (boundary value analysis, ch. 10)."""

from datetime import date

import pytest

from app.rules import Basket, Held, LendingRules, Limit
from tests.builders import TODAY, a_copy, a_reader

rules = LendingRules()


# ---- Thẻ (UC-01) ----
def test_card_is_valid_on_its_last_day():
    """AC-07, sát ngưỡng: ngày ghi trên thẻ là ngày cuối cùng còn dùng được."""
    assert rules.card_problem(a_reader(expires=TODAY), TODAY) is None


def test_card_that_expired_yesterday_is_refused_with_the_date():
    """AC-07, UC-01 nhánh 2a."""
    problem = rules.card_problem(a_reader(expires=date(2026, 12, 24)), TODAY)
    assert problem.code == "CARD_EXPIRED"
    assert "24/12/2026" in problem


def test_locked_card_is_refused():
    """AC-08, UC-01 nhánh 2b."""
    assert rules.card_problem(a_reader(status="locked"), TODAY).code == "CARD_LOCKED"


# ---- Bản tài liệu (UC-05, nhánh 3b, 3c) ----
def test_available_copy_can_be_lent():
    assert rules.copy_problem(a_copy(), "SV001") is None


def test_copy_on_loan_is_refused():
    """UC-05 nhánh 3c."""
    assert rules.copy_problem(a_copy(status="on_loan"), "SV001").code == "ON_LOAN"


def test_held_copy_is_only_for_the_reader_it_is_held_for():
    """UC-05 bước 3 và nhánh 3c."""
    copy = a_copy(status="held")
    copy.held_for = "SV005"
    assert rules.copy_problem(copy, "SV005") is None
    assert rules.copy_problem(copy, "SV001").code == "HELD_FOR_OTHER"


def test_red_label_copy_is_refused():
    """AC-13, UC-05 nhánh 3b."""
    problem = rules.copy_problem(a_copy("CN000204", red_label=True), "SV001")
    assert problem.code == "RED_LABEL"
    assert "không được mượn về nhà" in problem


def test_magazine_is_refused():
    """UC-05 nhánh 3b: báo, tạp chí không cho mượn về dù không dán dấu đỏ."""
    assert rules.copy_problem(a_copy("BTC000401"), "SV001").code == "READ_IN_LIBRARY"


# ---- Hạn mức (UC-05, nhánh 3a) ----
STUDENT_TK = Limit(type_name="Sách tham khảo thông thường", per_type=3, total=None, per_loan=5)
STUDENT_GT = Limit(type_name="Giáo trình", per_type=10, total=None, per_loan=5)
OTHER_GT = Limit(type_name="Giáo trình", per_type=3, total=3, per_loan=None)
LECTURER_GT = Limit(type_name="Giáo trình", per_type=10, total=None, per_loan=None)


@pytest.mark.parametrize(
    ("limit", "held", "code"),
    [
        (STUDENT_TK, Held(of_type=2, total=2, this_loan=0), None),
        (STUDENT_TK, Held(of_type=3, total=3, this_loan=0), "TYPE_LIMIT"),
        (STUDENT_GT, Held(of_type=4, total=4, this_loan=4), None),
        (STUDENT_GT, Held(of_type=5, total=5, this_loan=5), "LOAN_LIMIT"),
        (OTHER_GT, Held(of_type=1, total=2, this_loan=0), None),
        (OTHER_GT, Held(of_type=2, total=3, this_loan=0), "TOTAL_LIMIT"),
        (LECTURER_GT, Held(of_type=9, total=30, this_loan=9), None),
    ],
    ids=["AC-09_2/3", "AC-10_3/3", "AC-11_cuon_5", "AC-11_cuon_6", "AC-12_2/3", "AC-12_3/3", "khong_neu"],
)
def test_limits_at_their_boundaries(limit, held, code):
    problem = rules.limit_problem(limit, held)
    assert (problem and problem.code) == code


@pytest.mark.parametrize(
    ("limit", "held", "level"),
    [
        (STUDENT_TK, Held(of_type=3, total=3, this_loan=0), "đủ 3/3 sách tham khảo thông thường"),
        (OTHER_GT, Held(of_type=2, total=3, this_loan=0), "đủ 3/3 tài liệu, tính chung mọi loại"),
        (STUDENT_GT, Held(of_type=5, total=5, this_loan=5), "tối đa 05 tài liệu"),
    ],
    ids=["theo_loai", "tinh_chung", "moi_lan"],
)
def test_refusal_states_the_level(limit, held, level):
    """FR-08: từ chối thì phải nói rõ đang ở mức nào."""
    assert level in rules.limit_problem(limit, held)


@pytest.mark.parametrize(
    ("limit", "held", "level"),
    [
        (STUDENT_TK, Held(3, 3, 0, waiting=1), "đủ 3/3 sách tham khảo thông thường, tính cả cuốn đang chờ."),
        (OTHER_GT, Held(2, 3, 0, waiting=1), "đủ 3/3 tài liệu, tính chung mọi loại, tính cả cuốn đang chờ."),
    ],
    ids=["theo_loai", "tinh_chung"],
)
def test_refusal_says_when_waiting_documents_are_counted(limit, held, level):
    """AC-04: không nói rõ thì bạn đọc đang mượn 2 cuốn sẽ không hiểu vì sao lại là 3/3."""
    assert level in rules.limit_problem(limit, held)


def test_the_basket_adds_up_what_is_borrowed_waiting_and_just_accepted():
    basket = Basket(["TK", "TK", "GT"], waiting=["TK"])
    basket.add("GT")
    assert basket.held("TK") == Held(of_type=3, total=5, this_loan=1, waiting=1)
    assert basket.held("GT") == Held(of_type=2, total=5, this_loan=1, waiting=1)


# ---- Hạn trả (UC-05 bước 4) ----
@pytest.mark.parametrize(
    ("days", "due"),
    [(150, date(2027, 3, 5)), (90, date(2027, 1, 4)), (15, date(2026, 10, 21))],
    ids=["GT", "CN", "TK"],
)
def test_due_date_is_the_day_of_borrowing_plus_the_days_of_the_policy(days, due):
    """AC-14."""
    assert rules.due_date(date(2026, 10, 6), days) == due


def test_due_date_adds_nothing_else():
    """Quy trình chỉ nêu số ngày, nên hạn trả rơi vào thứ 7 cũng giữ nguyên."""
    assert rules.due_date(date(2026, 10, 9), 15) == date(2026, 10, 24)
