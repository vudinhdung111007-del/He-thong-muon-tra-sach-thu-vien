"""Request Service: viết phiếu yêu cầu (UC-03), vào kho tìm tài liệu (UC-04)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from app.account.models import Reader
from app.account.repository import AccountRepository
from app.catalog.models import Copy, CopyStatus
from app.catalog.repository import CatalogRepository
from app.errors import NotFoundError, Problem, RefusedError
from app.loan.repository import LoanRepository
from app.policy.repository import PolicyRepository
from app.request.models import BorrowRequest, ItemResult, RequestItem, RequestStatus
from app.request.repository import RequestRepository
from app.rules import Basket, LendingRules, Limit, copy_not_found, request_not_found


@dataclass(frozen=True)
class Draft:
    """Phiếu điền sẵn: hồ sơ bạn đọc, và thông tin các bản theo thứ tự đã thêm."""

    reader: Reader
    copies: list[Copy]


NOT_SENT = Problem("REQUEST_REFUSED", "Chưa gửi được phiếu. Bỏ những bản bị từ chối rồi gửi lại.")
RESULT_NAMES: dict[str, str] = {ItemResult.PICKED: "đã lấy", ItemResult.NOT_FOUND: "không tìm thấy"}
WHY_TAKEN: dict[str, str] = {
    CopyStatus.ON_LOAN: "Bản này vừa có người mượn.",
    CopyStatus.HELD: "Bản này đang giữ chỗ cho phiếu khác.",
}


class RequestService:
    def __init__(
        self,
        accounts: AccountRepository,
        catalog: CatalogRepository,
        policies: PolicyRepository,
        loans: LoanRepository,
        requests: RequestRepository,
        rules: LendingRules,
        now: Callable[[], datetime],
    ) -> None:
        self._accounts = accounts
        self._catalog = catalog
        self._policies = policies
        self._loans = loans
        self._requests = requests
        self._rules = rules
        self._now = now

    # ---- UC-03 ----
    def preview(self, reader: str, copies: list[str]) -> Draft:
        """Bước 2: chỉ điền sẵn, chưa kiểm tra và chưa ghi gì."""
        person = self._sender(reader)
        found = self._catalog.copies(copies)
        return Draft(person, [found[number] for number in copies if number in found])

    def submit(self, reader: str, copies: list[str]) -> BorrowRequest:
        """Bước 4, 5: khóa, kiểm tra, rồi mới lưu. Sai một bản thì chưa lưu gì."""
        # Khóa hồ sơ đứng trước mọi lệnh đọc khác: gửi hai phiếu cùng lúc thì phiếu sau đếm được phiếu trước.
        person = self._sender(reader, lock=True)
        now = self._now()
        if problem := self._rules.card_problem(person, now.date()):
            raise RefusedError(problem)
        numbers = list(dict.fromkeys(copies))  # bỏ số lặp, giữ thứ tự thêm
        found = self._catalog.copies(numbers)
        if problems := self._problems(person, numbers, found):
            raise RefusedError(NOT_SENT, problems)
        request = BorrowRequest(
            reader_code=person.user_code,
            reader=person,
            requested_at=now,
            status=RequestStatus.PROCESSING,
            items=[
                RequestItem(accession_no=number, copy=found[number], result=ItemResult.SEARCHING)
                for number in sorted(numbers)
            ],
        )
        self._requests.add(request)
        return request

    def mine(self, reader: str) -> list[BorrowRequest]:
        """Bước 6: mọi phiếu của bạn đọc này, phiếu mới đứng trước."""
        return self._requests.of_reader(reader)

    # ---- UC-04 ----
    def queue(self) -> list[BorrowRequest]:
        """Bước 1: các phiếu chưa xong, gửi trước đứng trước."""
        return self._requests.unfinished()

    def find(self, request_id: int, *, lock: bool = False) -> BorrowRequest:
        request = self._requests.get(request_id, lock=lock)
        if request is None:
            raise NotFoundError(request_not_found(request_id))
        return request

    def record(self, request_id: int, copy_no: str, result: ItemResult) -> BorrowRequest:
        """Bước 3, 4: ghi "đã lấy" thì giữ chỗ bản đó; đủ kết quả thì phiếu tự đi tiếp."""
        # Khóa phiếu rồi mới khóa bản, cùng thứ tự với cancel() và LoanService.lend().
        request = self.find(request_id, lock=True)
        item = request.item(copy_no)
        if item is None:
            raise NotFoundError(Problem("ITEM_NOT_FOUND", f"Phiếu số {request_id} không có bản {copy_no}."))
        if item.result == result:
            return request  # bấm hai lần, hoặc mất mạng rồi bấm lại
        if item.result != ItemResult.SEARCHING:
            raise RefusedError(
                Problem(
                    "ALREADY_RECORDED",
                    f"Bản này đã được ghi “{RESULT_NAMES[item.result]}” trước đó, không ghi đè được. "
                    "Tải lại trang để xem kết quả mới nhất.",
                )
            )
        copy = self._catalog.copies([copy_no], lock=True)[copy_no]
        if result == ItemResult.PICKED and copy.status != CopyStatus.AVAILABLE:
            raise RefusedError(
                Problem(
                    "COPY_TAKEN",
                    f"{WHY_TAKEN[copy.status]} Hãy ghi “không tìm thấy” để bạn đọc chọn bản khác.",
                )
            )
        request.record(copy_no, result)
        return request

    def cancel(self, request_id: int) -> BorrowRequest:
        """Nhánh 5a: bạn đọc không đến nhận."""
        request = self.find(request_id, lock=True)
        if request.status == RequestStatus.CANCELLED:
            return request  # bấm hai lần, hoặc mất mạng rồi bấm lại
        if request.status == RequestStatus.PROCESSING:
            raise RefusedError(
                Problem(
                    "REQUEST_NOT_READY",
                    f"Phiếu số {request_id} chưa tìm xong. Ghi kết quả các tài liệu còn lại rồi mới hủy.",
                )
            )
        if request.status == RequestStatus.CLOSED:
            raise RefusedError(
                Problem("REQUEST_NOT_READY", f"Phiếu số {request_id} đã đóng, không còn gì để hủy.")
            )
        self._catalog.copies([item.accession_no for item in request.picked], lock=True)
        request.cancel()
        return request

    # ---- Phần dùng chung ----
    def _sender(self, code: str, *, lock: bool = False) -> Reader:
        person = self._accounts.reader(code, lock=lock)
        if person is None:  # API chỉ cho vai trò bạn đọc vào đây, nên đây là lỗi lập trình
            raise RuntimeError(f"{code} không có hồ sơ bạn đọc")
        return person

    def _problems(self, person: Reader, numbers: list[str], copies: dict[str, Copy]) -> dict[str, Problem]:
        """Xét lần lượt theo thứ tự thêm vào phiếu. Bản đạt thì tính luôn vào hạn mức của các bản sau."""
        unfinished = self._requests.unfinished(person.user_code)
        waiting = {item.accession_no: item for request in unfinished for item in request.awaited}
        basket = Basket(
            (loan.copy.title.type_code for loan in self._loans.open_of(person.user_code)),
            waiting=(item.copy.title.type_code for item in waiting.values()),
        )
        policies = self._policies.policies_of(person.group_code)
        problems = {}
        for number in numbers:
            copy = copies.get(number)
            problem: Problem | None
            if copy is None:
                problem = copy_not_found(number)
            elif number in waiting:
                problem = Problem(
                    "ALREADY_REQUESTED", f"Bản này đã có trong phiếu số {waiting[number].request_id} của bạn."
                )
            else:
                kind = copy.title.type_code
                problem = self._rules.copy_problem(copy) or self._rules.limit_problem(
                    Limit.of(person, policies[kind]), basket.held(kind)
                )
            if problem is None:
                basket.add(kind)
            else:
                problems[number] = problem
        return problems
