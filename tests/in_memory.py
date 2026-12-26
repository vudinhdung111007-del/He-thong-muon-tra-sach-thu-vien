"""Năm repository chỉ giữ dữ liệu trong bộ nhớ (Fake, ch. 10): thử quy tắc mượn trả mà không cần CSDL.

tests/test_repositories.py chạy cùng một bộ test cho bản này và bản Sql, để bản giả không lệch bản thật.
"""

from collections.abc import Iterable

from app.account.models import Reader, Staff, UserAccount
from app.account.repository import AccountRepository
from app.catalog.models import Copy, SearchBy, Title
from app.catalog.repository import CatalogRepository
from app.loan.models import Loan
from app.loan.repository import LoanRepository
from app.policy.models import LendingPolicy
from app.policy.repository import PolicyRepository
from app.request.models import UNFINISHED, BorrowRequest
from app.request.repository import RequestRepository
from app.rules import LendingRules
from app.text import fold
from tests.builders import policies


class InMemoryAccountRepository(AccountRepository):
    def __init__(
        self,
        readers: Iterable[Reader] = (),
        staff: Iterable[Staff] = (),
        accounts: Iterable[UserAccount] = (),
    ) -> None:
        self._readers = {reader.user_code: reader for reader in readers}
        self._staff = {person.user_code: person for person in staff}
        self._accounts = {account.user_code: account for account in accounts}

    def account(self, user_code: str) -> UserAccount | None:
        return self._accounts.get(user_code)

    def reader(self, user_code: str, *, lock: bool = False) -> Reader | None:
        return self._readers.get(user_code)

    def staff(self, user_code: str) -> Staff | None:
        return self._staff.get(user_code)


class InMemoryCatalogRepository(CatalogRepository):
    def __init__(self, copies: Iterable[Copy] = ()) -> None:
        self._copies = {copy.accession_no: copy for copy in copies}
        self._titles = {copy.title.title_id: copy.title for copy in self._copies.values()}

    def search(self, by: SearchBy, words: list[str], limit: int) -> tuple[int, list[Title]]:
        found = [title for title in self._titles.values() if _matches(title, by, words)]
        return len(found), sorted(found, key=lambda title: (fold(title.name), title.title_id))[:limit]

    def title(self, title_id: int) -> Title | None:
        return self._titles.get(title_id)

    def copies(self, numbers: Iterable[str], *, lock: bool = False) -> dict[str, Copy]:
        return {number: self._copies[number] for number in numbers if number in self._copies}


def _matches(title: Title, by: SearchBy, words: list[str]) -> bool:
    if by == SearchBy.ISBN:
        return title.isbn == words[0]
    if by == SearchBy.DDC:
        return title.ddc.startswith(words[0])
    values = [title.name] if by == SearchBy.NAME else [t.value for t in title.terms if t.kind == by]
    if by == SearchBy.COURSE:
        return words[0] in map(fold, values)
    return any(all(word in fold(value) for word in words) for value in values)


class InMemoryPolicyRepository(PolicyRepository):
    def __init__(self, policies: Iterable[LendingPolicy] = ()) -> None:
        self._policies = sorted(policies, key=lambda p: p.type_code)

    def policies_of(self, group_code: str) -> dict[str, LendingPolicy]:
        return {p.type_code: p for p in self._policies if p.group_code == group_code}


class InMemoryLoanRepository(LoanRepository):
    def __init__(self, loans: Iterable[Loan] = ()) -> None:
        self._loans: list[Loan] = []
        for loan in loans:
            self.add(loan)

    def open_of(self, reader: str) -> list[Loan]:
        mine = [loan for loan in self._loans if loan.reader_code == reader and loan.returned_on is None]
        return sorted(mine, key=lambda loan: (loan.borrowed_on, loan.loan_id))

    def open_for(self, copy_no: str) -> Loan | None:
        found = (loan for loan in self._loans if loan.accession_no == copy_no and loan.returned_on is None)
        return next(found, None)

    def get(self, loan_id: int, *, lock: bool = False) -> Loan | None:
        return next((loan for loan in self._loans if loan.loan_id == loan_id), None)

    def add(self, loan: Loan) -> None:
        if loan.loan_id is None:
            loan.loan_id = max((other.loan_id for other in self._loans), default=0) + 1
        self._loans.append(loan)


class InMemoryRequestRepository(RequestRepository):
    def __init__(self, requests: Iterable[BorrowRequest] = ()) -> None:
        self._requests = {request.request_id: request for request in requests}

    def get(self, request_id: int, *, lock: bool = False) -> BorrowRequest | None:
        return self._requests.get(request_id)

    def unfinished(self, reader: str | None = None, *, lock: bool = False) -> list[BorrowRequest]:
        found = [r for r in self._requests.values() if r.status in UNFINISHED]
        mine = [r for r in found if reader in (None, r.reader_code)]
        return sorted(mine, key=lambda r: (r.requested_at, r.request_id))

    def of_reader(self, reader: str) -> list[BorrowRequest]:
        mine = [r for r in self._requests.values() if r.reader_code == reader]
        return sorted(mine, key=lambda r: (r.requested_at, r.request_id), reverse=True)

    def holding(self, copy_no: str) -> BorrowRequest | None:
        found = (r for r in self.unfinished() if copy_no in {item.accession_no for item in r.picked})
        return next(found, None)

    def add(self, request: BorrowRequest) -> None:
        request.request_id = max(self._requests, default=0) + 1
        for item in request.items:
            item.request_id = request.request_id
        self._requests[request.request_id] = request


def a_library(*, readers=(), copies=(), loans=(), requests=()) -> dict:
    """Mọi thứ LoanService và RequestService cần, trừ đồng hồ. Bản trong lượt mượn, trong phiếu thì tự có."""
    in_requests = [item.copy for request in requests for item in request.items]
    return {
        "accounts": InMemoryAccountRepository(readers),
        "catalog": InMemoryCatalogRepository([*copies, *(loan.copy for loan in loans), *in_requests]),
        "policies": InMemoryPolicyRepository(policies()),
        "loans": InMemoryLoanRepository(loans),
        "requests": InMemoryRequestRepository(requests),
        "rules": LendingRules(),
    }
