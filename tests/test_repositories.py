"""Một bộ test chạy cho cả hai bản cài đặt của năm repository: InMemory và Sql.

Hai bản cùng qua bộ này thì thay được cho nhau (Hình 7.13), nên test của service với bản InMemory
mới đáng tin.
Cả hai đều chứa đúng dữ liệu mẫu trong csdl/seed.sql.
"""

from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text

from app.account.models import Reader, Staff, UserAccount
from app.account.repository import SqlAccountRepository
from app.catalog.models import Copy, SearchBy
from app.catalog.repository import SqlCatalogRepository
from app.loan.models import Loan
from app.loan.repository import SqlLoanRepository
from app.policy.models import LendingPolicy
from app.policy.repository import SqlPolicyRepository
from app.request.models import BorrowRequest, RequestItem
from app.request.repository import SqlRequestRepository
from tests.builders import NOW, TODAY
from tests.in_memory import (
    InMemoryAccountRepository,
    InMemoryCatalogRepository,
    InMemoryLoanRepository,
    InMemoryPolicyRepository,
    InMemoryRequestRepository,
)


def sql_version(session) -> SimpleNamespace:
    return SimpleNamespace(
        accounts=SqlAccountRepository(session),
        catalog=SqlCatalogRepository(session),
        policies=SqlPolicyRepository(session),
        loans=SqlLoanRepository(session),
        requests=SqlRequestRepository(session),
    )


def in_memory_version(session) -> SimpleNamespace:
    """Chép mọi dòng của dữ liệu mẫu vào bộ nhớ; từ đó trở đi không hỏi CSDL nữa."""

    def every(entity):
        return session.scalars(select(entity)).all()

    return SimpleNamespace(
        accounts=InMemoryAccountRepository(every(Reader), every(Staff), every(UserAccount)),
        catalog=InMemoryCatalogRepository(every(Copy)),
        policies=InMemoryPolicyRepository(every(LendingPolicy)),
        loans=InMemoryLoanRepository(every(Loan)),
        requests=InMemoryRequestRepository(every(BorrowRequest)),
    )


@pytest.fixture(params=[in_memory_version, sql_version], ids=["bo_nho", "sql"])
def repos(request, db):
    with db.transaction() as session:
        yield request.param(session)


def test_accounts_and_roles_come_from_the_tables(repos):
    assert repos.accounts.account("TV001").full_name == "Ngô Mai Lan"
    assert repos.accounts.account("SV999") is None
    assert repos.accounts.reader("SV001").group.name == "Sinh viên"
    assert repos.accounts.reader("TV001") is None  # là CBTV, không phải bạn đọc
    assert repos.accounts.staff("TV001").user_code == "TV001"
    assert repos.accounts.staff("SV001") is None
    assert (
        repos.accounts.reader("TV002").user_code == repos.accounts.staff("TV002").user_code
    )  # vừa là cả hai


@pytest.mark.parametrize("lock", [False, True])
def test_copies_are_found_by_their_numbers(repos, lock):
    found = repos.catalog.copies(["TK000303", "CN000204", "GT999999"], lock=lock)
    assert set(found) == {"TK000303", "CN000204"}
    assert found["CN000204"].red_label
    assert found["TK000303"].title.type.type_code == "TK"
    assert repos.catalog.copies([], lock=lock) == {}


@pytest.mark.parametrize(
    ("by", "words", "found"),
    [
        (SearchBy.NAME, ["engineering", "software"], [1, 2]),
        (SearchBy.NAME, ["reusable", "object-oriented"], [4]),
        (SearchBy.AUTHOR, ["martin"], [9, 8, 7]),
        (SearchBy.AUTHOR, ["martin", "robert"], [9]),
        (SearchBy.AUTHOR, ["fowler", "sadalage"], []),
        (SearchBy.KEYWORD, ["huong", "doi", "tuong"], [4, 5]),
        (SearchBy.KEYWORD, ["sql"], [3, 8]),
        (SearchBy.ISBN, ["9780201633610"], [4]),
        (SearchBy.ISBN, ["978020163361"], []),
        (SearchBy.DDC, ["005.12"], [6, 4, 5]),
        (SearchBy.DDC, ["12"], []),
        (SearchBy.COURSE, ["pttk"], [4, 10, 5]),
        (SearchBy.COURSE, ["ptt"], []),
        (SearchBy.COURSE, ["uml"], []),
        (SearchBy.NAME, ["%"], []),
        (SearchBy.NAME, ["_"], []),
        (SearchBy.DDC, ["%"], []),
    ],
    ids=[
        "nhan_de_dao_thu_tu",
        "nhan_de_co_gach_noi",
        "tac_gia",
        "mot_tac_gia_du_hai_tu",
        "hai_tac_gia_khac_nhau",
        "tu_khoa_khong_dau",
        "tu_khoa_mot_phan",
        "isbn",
        "isbn_thieu_so",
        "ddc_phan_dau",
        "ddc_phan_duoi",
        "ma_hoc_phan",
        "ma_hoc_phan_thieu",
        "tu_khoa_khong_phai_ma",
        "phan_tram",
        "gach_duoi",
        "ddc_phan_tram",
    ],
)
def test_titles_are_found_by_each_criterion_in_name_order(repos, by, words, found):
    """UC-02 bước 1, 2. Hai bản cài đặt phải ra cùng kết quả, cùng thứ tự, trên cả hai CSDL."""
    total, titles = repos.catalog.search(by, words, limit=50)
    assert [title.title_id for title in titles] == found
    assert total == len(found)


def test_a_long_result_is_cut_but_still_counted(repos):
    total, titles = repos.catalog.search(SearchBy.DDC, ["005"], limit=3)
    assert total == 11
    assert [title.title_id for title in titles] == [6, 9, 4]


def test_a_title_brings_its_copies_and_authors(repos):
    """search_term không lưu thứ tự tác giả, nên tên xếp theo bảng chữ cái."""
    title = repos.catalog.title(5)
    assert title.name == "The Unified Modeling Language User Guide"
    assert title.authors == ["Grady Booch", "Ivar Jacobson", "James Rumbaugh"]
    assert [copy.accession_no for copy in title.copies] == ["CN000203", "CN000204"]
    assert repos.catalog.title(99) is None


def test_policies_of_a_group_are_keyed_by_document_type(repos):
    student = repos.policies.policies_of("SV")
    assert {code: (p.max_copies, p.loan_days) for code, p in student.items()} == {
        "GT": (10, 150),
        "CN": (5, 90),
        "TK": (3, 15),
    }
    assert repos.policies.policies_of("CBGV")["GT"].loan_days is None
    assert repos.policies.policies_of("XX") == {}


def test_only_open_loans_are_listed_oldest_first(repos):
    """TK000308 của SV002 đã trả ngày 04/12 nên không được đếm."""
    assert [loan.accession_no for loan in repos.loans.open_of("SV002")] == [
        "TK000301",
        "TK000304",
        "TK000307",
        "GT000101",
    ]
    assert repos.loans.open_of("SV005") == []


def test_the_open_loan_of_a_copy(repos):
    assert repos.loans.open_for("TK000304").reader.account.full_name == "Trần Thu Bình"
    assert repos.loans.open_for("TK000308") is None  # ba lượt cũ đều đã trả


@pytest.mark.parametrize("lock", [False, True])
def test_a_loan_is_found_by_its_id(repos, lock):
    loan = repos.loans.open_for("TK000304")
    assert repos.loans.get(loan.loan_id, lock=lock) is loan
    assert repos.loans.get(999, lock=lock) is None


def test_a_new_loan_gets_an_id_and_becomes_the_open_loan(repos):
    copy = repos.catalog.copies(["GT000106"])["GT000106"]
    reader = repos.accounts.reader("SV005")
    loan = Loan(
        reader_code="SV005",
        accession_no="GT000106",
        reader=reader,
        copy=copy,
        borrowed_on=TODAY,
        due_on=date(2027, 5, 24),
        lent_by="TV001",
    )
    repos.loans.add(loan)
    assert loan.loan_id is not None
    assert repos.loans.get(loan.loan_id) is loan
    assert repos.loans.open_for("GT000106") is loan
    assert repos.loans.open_of("SV005") == [loan]


def test_a_request_is_found_by_its_id_or_by_the_copy_it_holds(repos):
    ready = repos.requests.get(3)
    assert (ready.reader_code, ready.status) == ("SV005", "ready")
    assert [item.accession_no for item in ready.items] == ["CN000205", "CN000209"]
    assert repos.requests.get(99) is None
    assert repos.requests.holding("CN000205") is ready
    assert repos.requests.holding("CN000207").request_id == 4


@pytest.mark.parametrize("lock", [False, True])
def test_unfinished_requests_are_listed_earliest_first(repos, lock):
    """UC-04 bước 1. Phiếu 1 đã đóng, phiếu 2 đã hủy nên không còn ở đây."""

    def numbers(*reader) -> list[int]:
        return [request.request_id for request in repos.requests.unfinished(*reader, lock=lock)]

    assert numbers() == [3, 4]
    assert (numbers("SV001"), numbers("SV005"), numbers("SV002")) == ([4], [3], [])
    assert {i.accession_no: i.result for i in repos.requests.unfinished("SV001", lock=lock)[0].items} == {
        "CN000207": "picked",
        "TK000309": "searching",
    }


def test_the_requests_of_one_reader_are_listed_newest_first(repos):
    """UC-03 bước 6: đủ cả phiếu cũ."""
    assert [request.request_id for request in repos.requests.of_reader("SV005")] == [3, 2]
    assert repos.requests.of_reader("SV002") == []


@pytest.mark.parametrize("lock", [False, True])
def test_a_request_can_be_locked_while_it_is_changed(repos, lock):
    request = repos.requests.get(4, lock=lock)
    assert [item.accession_no for item in request.items] == ["CN000207", "TK000309"]
    assert repos.requests.get(99, lock=lock) is None


def test_locking_reads_the_newest_values_again(db):
    """Session đã đọc một bản, một phiếu trước khi khóa thì cũng không được dùng lại số liệu cũ."""
    with db.transaction() as session:
        repos = sql_version(session)
        copy, request = repos.catalog.copies(["CN000205"])["CN000205"], repos.requests.get(3)
        session.execute(text("UPDATE copy SET status = 'on_loan' WHERE accession_no = 'CN000205'"))
        session.execute(text("UPDATE borrow_request SET status = 'closed' WHERE request_id = 3"))
        repos.catalog.copies(["CN000205"], lock=True)
        repos.requests.get(3, lock=True)
        assert (copy.status, request.status) == ("on_loan", "closed")


def test_a_new_request_gets_an_id_and_joins_the_queue(repos):
    copies = repos.catalog.copies(["GT000106", "CN000203"])
    request = BorrowRequest(
        reader_code="SV002",
        reader=repos.accounts.reader("SV002"),
        requested_at=NOW,
        status="processing",
        items=[RequestItem(accession_no=n, copy=copies[n], result="searching") for n in sorted(copies)],
    )
    repos.requests.add(request)
    assert request.request_id is not None
    assert [item.request_id for item in request.items] == [request.request_id] * 2
    assert repos.requests.get(request.request_id) is request
    assert repos.requests.unfinished()[-1] is request
    assert repos.requests.of_reader("SV002") == [request]


@pytest.mark.parametrize("number", ["CN000201", "CN000209", "TK000309", "GT000106"])
def test_a_finished_request_holds_nothing(repos, number):
    """Phiếu đã đóng, đã hủy, tài liệu không tìm thấy hoặc còn đang tìm đều không giữ chỗ bản nào."""
    assert repos.requests.holding(number) is None
