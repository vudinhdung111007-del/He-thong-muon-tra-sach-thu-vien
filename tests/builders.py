"""Dựng nhanh bạn đọc, tài liệu, lượt mượn cho test. Số liệu là hạn mức của quy trình 2020."""

from datetime import date, datetime
from itertools import count

from app.account.models import Reader, UserAccount
from app.catalog.models import Copy, SearchTerm, Title
from app.loan.models import Loan
from app.policy.models import DocumentType, LendingPolicy, ReaderGroup
from app.request.models import BorrowRequest, RequestItem

TODAY = date(2026, 12, 25)  # thứ 6
NOW = datetime(2026, 12, 25, 9, 30)

GROUPS = {
    "SV": ReaderGroup(group_code="SV", name="Sinh viên", max_per_loan=5, max_total=None),
    "CBGV": ReaderGroup(group_code="CBGV", name="Cán bộ, giảng viên", max_per_loan=None, max_total=None),
    "KHAC": ReaderGroup(group_code="KHAC", name="Đối tượng khác", max_per_loan=None, max_total=3),
}
TYPES = {
    "GT": DocumentType(type_code="GT", name="Giáo trình", can_borrow=True),
    "CN": DocumentType(type_code="CN", name="Tài liệu tham khảo chuyên ngành", can_borrow=True),
    "TK": DocumentType(type_code="TK", name="Sách tham khảo thông thường", can_borrow=True),
    "BTC": DocumentType(type_code="BTC", name="Báo, tạp chí", can_borrow=False),
}
MAX_COPIES_AND_DAYS = {
    ("SV", "GT"): (10, 150),
    ("SV", "CN"): (5, 90),
    ("SV", "TK"): (3, 15),
    ("CBGV", "GT"): (10, None),
    ("CBGV", "CN"): (5, None),
    ("CBGV", "TK"): (5, 15),
    ("KHAC", "GT"): (3, 15),
    ("KHAC", "CN"): (3, 15),
    ("KHAC", "TK"): (3, 15),
}


def a_reader(code="SV001", group="SV", expires=date(2027, 9, 30), status="active") -> Reader:
    return Reader(
        user_code=code,
        group_code=group,
        unit="Khoa Công nghệ thông tin",
        card_expires_on=expires,
        card_status=status,
        account=UserAccount(user_code=code, full_name=f"Bạn đọc {code}", password_hash="-"),
        group=GROUPS[group],
    )


next_title_id = count(1).__next__


def a_title(name, kind="GT", isbn=None, ddc="005.1", authors=(), keywords=(), courses=()) -> Title:
    words = {"author": authors, "keyword": keywords, "course": courses}
    return Title(
        title_id=next_title_id(),
        name=name,
        type_code=kind,
        type=TYPES[kind],
        isbn=isbn,
        ddc=ddc,
        cutter="A1",
        terms=[SearchTerm(kind=kind, value=value) for kind, values in words.items() for value in values],
    )


def a_copy(number="TK000303", status="available", red_label=False, title=None) -> Copy:
    """Hai hoặc ba chữ cái đầu của số ĐKCB cho biết loại tài liệu."""
    title = title or a_title(f"Nhan đề {number}", number.rstrip("0123456789"))
    return Copy(accession_no=number, title=title, red_label=red_label, status=status)


def policies() -> list[LendingPolicy]:
    return [
        LendingPolicy(group_code=g, type_code=t, max_copies=n, loan_days=days, type=TYPES[t])
        for (g, t), (n, days) in MAX_COPIES_AND_DAYS.items()
    ]


def an_open_loan(reader: Reader, number: str, due: date | None = date(2027, 1, 4)) -> Loan:
    """Một lượt mượn đang mở; hạn trả mặc định còn xa, không ảnh hưởng tới test."""
    copy = a_copy(number, status="on_loan")
    return Loan(
        reader_code=reader.user_code,
        accession_no=number,
        reader=reader,
        copy=copy,
        borrowed_on=date(2026, 12, 11),
        due_on=due,
        lent_by="TV001",
    )


def a_request(
    reader: Reader, *picked: Copy, request_id=1, status="ready", not_found=(), searching=(), at=NOW
) -> BorrowRequest:
    """Phiếu có các bản đã lấy (đang giữ chỗ), không tìm thấy, và đang tìm."""
    results = {"picked": picked, "not_found": not_found, "searching": searching}
    return BorrowRequest(
        request_id=request_id,
        reader_code=reader.user_code,
        reader=reader,
        requested_at=at,
        status=status,
        items=[
            RequestItem(request_id=request_id, accession_no=copy.accession_no, copy=copy, result=result)
            for result, copies in results.items()
            for copy in copies
        ],
    )
