"""Loan Service: xuất trình thẻ (UC-01), làm thủ tục cho mượn (UC-05), trả tài liệu (UC-06)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date

from app.account.models import Reader
from app.account.repository import AccountRepository
from app.catalog.models import Copy, CopyStatus
from app.catalog.repository import CatalogRepository
from app.errors import InvalidInputError, NotFoundError, Problem, RefusedError
from app.loan.models import Loan
from app.loan.repository import LoanRepository
from app.policy.models import LendingPolicy
from app.policy.repository import PolicyRepository
from app.request.models import BorrowRequest, RequestStatus
from app.request.repository import RequestRepository
from app.rules import Basket, LendingRules, Limit, copy_not_found, request_not_found


@dataclass(frozen=True)
class TypeCount:
    """Số cuốn đang giữ của một loại, đặt cạnh hạn mức."""

    type_code: str
    type_name: str
    held: int
    max_copies: int


@dataclass(frozen=True)
class ReaderStatus:
    """Câu trả lời cho UC-01. card_problem là None thì thẻ hợp lệ."""

    reader: Reader
    card_problem: Problem | None
    loans: list[Loan]
    counts: list[TypeCount]


@dataclass(frozen=True)
class LoanLine:
    """Một tài liệu trong lần mượn. lend() chỉ dùng ba ô đầu của người gọi, các ô sau service tự điền."""

    accession_no: str
    due_on: date | None = None  # CBTV nhập, chỉ dùng khi quy định không nêu số ngày
    unlimited: bool = False  # CBTV chọn không giới hạn, cũng chỉ dùng khi quy định không nêu
    title: str = ""
    type_code: str = ""
    type_name: str = ""
    due_by_hand: bool = False  # quy định không nêu số ngày, CBTV phải nhập hạn trả
    problem: Problem | None = None


@dataclass(frozen=True)
class LendResult:
    """Ghi được một phần vẫn là thành công: mỗi tài liệu nằm ở đúng một trong hai danh sách."""

    lent: list[Loan]
    rejected: list[LoanLine]


NOTHING_LENT = Problem("NOTHING_LENT", "Chưa ghi mượn được tài liệu nào. Xem lý do ở từng cuốn.")
DUE_REQUIRED = Problem(
    "DUE_REQUIRED", "Quy định không nêu số ngày mượn, còn tài liệu chưa có hạn trả hợp lệ."
)
DUPLICATE = Problem("DUPLICATE", "Số ĐKCB này đã có trong danh sách.")


class LoanService:
    def __init__(
        self,
        accounts: AccountRepository,
        catalog: CatalogRepository,
        policies: PolicyRepository,
        loans: LoanRepository,
        requests: RequestRepository,
        rules: LendingRules,
        today: Callable[[], date],
    ) -> None:
        self._accounts = accounts
        self._catalog = catalog
        self._policies = policies
        self._loans = loans
        self._requests = requests
        self._rules = rules
        self._today = today

    # ---- UC-01 ----
    def check_reader(self, reader: str) -> ReaderStatus:
        """Thẻ không hợp lệ vẫn trả về bình thường, lý do nằm ở card_problem."""
        person = self._find_reader(reader)
        loans = self._loans.open_of(person.user_code)
        basket = Basket(loan.copy.title.type_code for loan in loans)
        counts = [
            TypeCount(code, policy.type.name, basket.held(code).of_type, policy.max_copies)
            for code, policy in self._policies.policies_of(person.group_code).items()
        ]
        return ReaderStatus(person, self._rules.card_problem(person, self._today()), loans, counts)

    # ---- UC-05 ----
    def preview(self, reader: str, copies: list[str]) -> list[LoanLine]:
        """Bước 3, 4: xét từng tài liệu và tính hạn trả. Chưa ghi gì."""
        person = self._find_reader(reader)
        self._require_valid_card(person)
        return self._examine(person, [LoanLine(number) for number in copies], self._catalog.copies(copies))

    def lend(
        self, reader: str, lines: list[LoanLine], staff: str, request_id: int | None = None
    ) -> LendResult:
        """Bước 6: khóa, kiểm tra lại từ đầu, rồi mới ghi."""
        # Ba lệnh khóa đứng trước mọi lệnh đọc khác: quầy đến sau phải chờ, và khi được đi tiếp thì đọc thấy
        # số liệu mới nhất (NFR-02). Mọi service đều khóa theo thứ tự bạn đọc, phiếu, bản, nên không ai chờ
        # vòng quanh ai (deadlock). Khóa cả bản đang giữ chỗ, vì bản nào không lấy thì sẽ trả về giá.
        person = self._find_reader(reader, lock=True)
        waiting = self._requests.unfinished(person.user_code, lock=True)
        held = [item.accession_no for request in waiting for item in request.picked]
        copies = self._catalog.copies([*held, *(line.accession_no for line in lines)], lock=True)

        self._require_valid_card(person)
        request = None if request_id is None else self._request_to_collect(request_id, person)
        accepted, rejected = self._sort_out(person, lines, copies)
        collected = self._collected(request, [copies[line.accession_no] for line in accepted])
        lent = [self._record(person, copies[line.accession_no], line, staff) for line in accepted]
        for each in collected:
            each.close()
        return LendResult(lent, rejected)

    # ---- UC-06 ----
    def open_loan(self, copy_no: str) -> Loan:
        loan = self._loans.open_for(copy_no)
        if loan is not None:
            return loan
        if copy_no not in self._catalog.copies([copy_no]):
            raise NotFoundError(copy_not_found(copy_no))
        raise NotFoundError(
            Problem(
                "NO_OPEN_LOAN",
                f"Bản {copy_no} không có lượt mượn nào đang mở. Kiểm tra lại số dán trên tài liệu.",
            )
        )

    def take_back(self, loan_id: int, staff: str) -> Loan:
        """Trả sau hạn vẫn nhận (nhánh 2a)."""
        loan = self._loans.get(loan_id, lock=True)
        if loan is None:
            raise NotFoundError(Problem("LOAN_NOT_FOUND", f"Không có lượt mượn số {loan_id}."))
        if loan.returned_on is not None:
            raise RefusedError(
                Problem(
                    "ALREADY_RETURNED",
                    f"Bản này đã được nhận trả ngày {loan.returned_on:%d/%m/%Y}. Không phải ghi lại.",
                )
            )
        loan.close(self._today(), staff)
        loan.copy.take_back()
        return loan

    # ---- Phần dùng chung ----
    def _find_reader(self, code: str, *, lock: bool = False) -> Reader:
        person = self._accounts.reader(code, lock=lock)
        if person is None:
            raise NotFoundError(
                Problem("READER_NOT_FOUND", f"Không có mã bạn đọc {code}. Kiểm tra lại mã ghi trên thẻ.")
            )
        return person

    def _require_valid_card(self, person: Reader) -> None:
        if problem := self._rules.card_problem(person, self._today()):
            raise RefusedError(problem)

    def _request_to_collect(self, request_id: int, person: Reader) -> BorrowRequest:
        request = self._requests.get(request_id)
        if request is None:
            raise NotFoundError(request_not_found(request_id))
        if request.reader_code != person.user_code:
            raise RefusedError(Problem("REQUEST_OF_OTHER", f"Phiếu số {request_id} là của bạn đọc khác."))
        if request.status != RequestStatus.READY:
            raise RefusedError(
                Problem(
                    "REQUEST_NOT_READY",
                    f"Phiếu số {request_id} không ở trạng thái sẵn sàng nhận. "
                    "Xem lại ở trang Vào kho tìm tài liệu.",
                )
            )
        return request

    def _sort_out(
        self, person: Reader, lines: list[LoanLine], copies: dict[str, Copy]
    ) -> tuple[list[LoanLine], list[LoanLine]]:
        """Các cuốn ghi được, và các cuốn bị từ chối. Không ghi được cuốn nào thì từ chối cả lời gọi."""
        examined = self._examine(person, lines, copies)
        accepted = [line for line in examined if line.problem is None]
        rejected = [_say_just_taken(line) for line in examined if line.problem is not None]
        if not accepted:
            raise RefusedError(NOTHING_LENT, _reasons(rejected))
        self._check_due_dates(accepted)
        return accepted, rejected

    def _collected(self, request: BorrowRequest | None, copies: list[Copy]) -> set[BorrowRequest]:
        """Các phiếu sẽ đóng: phiếu CBTV đang mở, và phiếu của bản giữ chỗ được gõ tay.

        Phải hỏi trước khi ghi mượn, vì ghi xong thì bản không còn ở trạng thái giữ chỗ.
        """
        held = [copy.accession_no for copy in copies if copy.status == CopyStatus.HELD]
        found = [request, *(self._requests.holding(number) for number in held)]
        return {each for each in found if each is not None}

    def _examine(self, person: Reader, lines: list[LoanLine], copies: dict[str, Copy]) -> list[LoanLine]:
        """Xét lần lượt theo thứ tự gửi lên. Cuốn được nhận thì tính luôn vào hạn mức của các cuốn sau."""
        open_loans = self._loans.open_of(person.user_code)
        borrowed = {loan.accession_no: loan for loan in open_loans}
        basket = Basket(loan.copy.title.type_code for loan in open_loans)
        policies = self._policies.policies_of(person.group_code)
        seen: set[str] = set()
        examined = []
        for line in lines:
            number = line.accession_no
            copy = copies.get(number)
            if copy is None:
                examined.append(replace(line, problem=copy_not_found(number)))
                continue
            line = _describe(line, copy)
            problem: Problem | None
            if number in seen:
                problem = DUPLICATE
            elif number in borrowed:
                problem = _already_borrowed(borrowed[number])
            else:
                problem = self._copy_problem(copy, person) or self._rules.limit_problem(
                    Limit.of(person, policies[line.type_code]), basket.held(line.type_code)
                )
            if problem is None:
                basket.add(line.type_code)
                line = self._with_due_date(line, policies[line.type_code])
            seen.add(number)
            examined.append(replace(line, problem=problem))
        return examined

    def _copy_problem(self, copy: Copy, person: Reader) -> Problem | None:
        if copy.status == CopyStatus.HELD:
            request = self._requests.holding(copy.accession_no)
            copy.held_for = request.reader_code if request else None
            if request and copy.held_for == person.user_code and request.status != RequestStatus.READY:
                return Problem(
                    "REQUEST_NOT_READY",
                    f"Bản này giữ chỗ theo phiếu số {request.request_id} của bạn đọc này, "
                    "nhưng phiếu chưa tìm xong. Ghi kết quả các tài liệu còn lại rồi mới ghi mượn được.",
                )
        return self._rules.copy_problem(copy, person.user_code)

    def _with_due_date(self, line: LoanLine, policy: LendingPolicy) -> LoanLine:
        if policy.loan_days is None:
            return replace(line, due_by_hand=True)
        due_on = self._rules.due_date(self._today(), policy.loan_days)
        return replace(line, due_on=due_on, unlimited=False)

    def _check_due_dates(self, lines: list[LoanLine]) -> None:
        """Nhánh 4a: hạn trả do CBTV nhập phải có và không được ở quá khứ."""
        wrong = {}
        for line in lines:
            if line.due_by_hand and not line.unlimited:
                if line.due_on is None:
                    wrong[line.accession_no] = "Nhập hạn trả, hoặc chọn không giới hạn."
                elif line.due_on < self._today():
                    wrong[line.accession_no] = "Hạn trả không được trước ngày hôm nay."
        if wrong:
            raise InvalidInputError(DUE_REQUIRED, wrong)

    def _record(self, person: Reader, copy: Copy, line: LoanLine, staff: str) -> Loan:
        copy.lend()
        loan = Loan(
            reader_code=person.user_code,
            accession_no=copy.accession_no,
            reader=person,
            copy=copy,
            borrowed_on=self._today(),
            due_on=None if line.unlimited else line.due_on,
            lent_by=staff,
        )
        self._loans.add(loan)
        return loan


def _describe(line: LoanLine, copy: Copy) -> LoanLine:
    kind = copy.title.type
    return replace(line, title=copy.title.name, type_code=kind.type_code, type_name=kind.name)


def _already_borrowed(loan: Loan) -> Problem:
    due = f"hạn trả {loan.due_on:%d/%m/%Y}" if loan.due_on else "không giới hạn thời gian"
    return Problem(
        "ALREADY_BORROWED",
        f"Bạn đọc này đang giữ chính bản này rồi, {due}. Nếu họ mang trả thì ghi ở trang Trả tài liệu.",
    )


def _reasons(rejected: list[LoanLine]) -> dict[str, str]:
    """Lý do theo số ĐKCB. Dòng lặp thì bỏ, vì dòng đầu đã nói lý do thật."""
    return {line.accession_no: line.problem for line in rejected if line.problem not in (None, DUPLICATE)}


def _say_just_taken(line: LoanLine) -> LoanLine:
    """Lúc xem trước còn trống mà lúc ghi đã có người mượn (nhánh 6a)."""
    if line.problem is None or line.problem.code != "ON_LOAN":
        return line
    return replace(line, problem=Problem("ON_LOAN", "Bản này vừa có người mượn. Hãy lấy bản khác."))
