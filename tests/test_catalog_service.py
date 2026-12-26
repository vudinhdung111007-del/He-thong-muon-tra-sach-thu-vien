"""Catalog Service: luồng chính và từng nhánh rẽ của UC-02. Không cần CSDL."""

import pytest

from app.catalog.models import SearchBy, Title
from app.catalog.service import CatalogService, TitleOnShelf
from app.errors import NotFoundError
from app.rules import LendingRules
from tests.builders import a_copy, a_title
from tests.in_memory import InMemoryCatalogRepository


def library(*copies) -> CatalogService:
    return CatalogService(InMemoryCatalogRepository(copies), LendingRules())


def names(result) -> list[str]:
    return [found.title.name for found in result.titles]


def uml() -> Title:
    return a_title(
        "The Unified Modeling Language",
        "CN",
        isbn="9780201571684",
        authors=["Grady Booch", "James Rumbaugh"],
        keywords=["hướng đối tượng"],
    )


def test_searching_by_course_finds_exactly_its_titles():
    """AC-01."""
    titles = [a_title(name, courses=["PTTK"]) for name in ("Hai", "Ba", "Một")]
    other = a_title("Sách khác", courses=["CNPM"], keywords=["PTTK"])
    result = library(*(a_copy(f"GT00000{i}", title=t) for i, t in enumerate([*titles, other]))).search(
        SearchBy.COURSE, " pttk "
    )
    assert result.total == 3
    assert names(result) == ["Ba", "Hai", "Một"]


@pytest.mark.parametrize(
    ("by", "typed"),
    [
        (SearchBy.KEYWORD, "huong doi tuong"),
        (SearchBy.KEYWORD, "  ĐỐI   TƯỢNG "),
        (SearchBy.AUTHOR, "Booch, Grady"),
        (SearchBy.NAME, "modeling unified"),
        (SearchBy.ISBN, "978-0-201-57168-4"),
        (SearchBy.ISBN, "978 0201 571684"),
        (SearchBy.DDC, " 005.1"),
    ],
)
def test_the_way_people_type_does_not_matter(by, typed):
    """UC-02 bước 1: thiếu dấu, thừa khoảng trắng, họ trước tên sau, ISBN có gạch đều ra."""
    assert names(library(a_copy("CN000203", title=uml())).search(by, typed)) == [
        "The Unified Modeling Language"
    ]


@pytest.mark.parametrize("typed", ["không có sách này", ",", " ; "])
@pytest.mark.parametrize("by", list(SearchBy))
def test_nothing_found_is_an_empty_answer(by, typed):
    """UC-02 nhánh 2a. Gõ mỗi dấu phẩy cũng là không tìm thấy, không phải liệt kê cả thư viện."""
    result = library(a_copy("CN000203", title=uml())).search(by, typed)
    assert (result.total, result.titles) == (0, [])


def test_only_the_first_fifty_titles_are_shown_with_the_real_total():
    copies = [a_copy(f"GT{i:06d}", title=a_title(f"Sách {i:02d}")) for i in range(60)]
    result = library(*copies).search(SearchBy.NAME, "sach")
    assert (result.total, len(result.titles)) == (60, 50)
    assert names(result)[0] == "Sách 00"


def shelf(*copies: dict, kind="CN") -> TitleOnShelf:
    """Một nhan đề có các bản như mô tả, nhìn từ trang tra cứu."""
    title = a_title("Nhan đề đang xét", kind)
    for i, copy in enumerate(copies):
        a_copy(f"{kind}00020{i}", title=title, **copy)
    return library(*title.copies).search(SearchBy.NAME, "nhan de").titles[0]


ON_LOAN, HELD, RED_LABEL = {"status": "on_loan"}, {"status": "held"}, {"red_label": True}


def test_a_title_without_any_copy_has_none_ready_and_is_not_read_only():
    """Thư viện đã ghi nhan đề nhưng chưa có bản nào: trang phải hiện "hết bản", không phải "đọc tại chỗ"."""
    empty = TitleOnShelf(uml(), copies=[])
    assert (empty.available, empty.read_only) == (0, False)


def test_available_counts_only_copies_that_can_be_borrowed_now():
    """UC-02 bước 2: bản dấu đỏ, đang giữ chỗ, đang mượn đều không phải bản mượn được."""
    found = shelf({}, RED_LABEL, HELD, ON_LOAN, {})
    assert (found.available, found.read_only) == (2, False)


@pytest.mark.parametrize(
    ("copies", "kind", "read_only"),
    [
        ([ON_LOAN], "CN", False),
        ([HELD, RED_LABEL], "CN", False),
        ([RED_LABEL], "CN", True),
        ([{}, {}], "BTC", True),
    ],
    ids=["4a_het_ban", "4a_con_moi_dau_do", "4b_dau_do", "4b_tap_chi"],
)
def test_out_of_copies_is_not_the_same_as_reading_only(copies, kind, read_only):
    """UC-02 nhánh 4a, 4b: hết bản thì chờ được, còn chỉ đọc tại chỗ thì chờ cũng không mượn được."""
    found = shelf(*copies, kind=kind)
    assert (found.available, found.read_only) == (0, read_only)


def test_opening_a_title_explains_every_copy():
    """UC-02 bước 4, nhánh 4b: từng bản có số ĐKCB, trạng thái, và lý do nếu không mượn được."""
    title = a_title("Clean Code")
    a_copy("TK000301", title=title, status="on_loan")
    a_copy("TK000302", title=title, red_label=True)
    a_copy("TK000303", title=title)
    found = library(*title.copies).open(title.title_id)
    assert found.title is title
    assert [(c.copy.accession_no, c.problem and c.problem.code) for c in found.copies] == [
        ("TK000301", "ON_LOAN"),
        ("TK000302", "RED_LABEL"),
        ("TK000303", None),
    ]


def test_opening_an_unknown_title_is_reported():
    with pytest.raises(NotFoundError) as error:
        library().open(99)
    assert error.value.problem.code == "TITLE_NOT_FOUND"
