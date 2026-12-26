"""Loan API: năm endpoint của khâu quầy (UC-01, UC-05, UC-06). Ở đây chỉ đổi qua lại giữa JSON và service."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api_errors import ProblemOut, errors
from app.deps import MAX_ID, MAX_ITEMS, Code, RowId, Services, StaffUser
from app.loan.models import Loan
from app.loan.service import LoanLine, ReaderStatus
from app.log import log_event

router = APIRouter(tags=["Khâu quầy"], responses=errors(401, 403, 422))


# ---- UC-01 ----
class HeldLoanOut(BaseModel):
    accession_no: str
    title: str
    borrowed_on: date
    due_on: date | None = Field(description="null là không giới hạn")


class TypeCountOut(BaseModel):
    type_code: str
    type_name: str
    held: int
    max_copies: int


class ReaderOut(BaseModel):
    user_code: str
    full_name: str
    group_name: str
    unit: str
    card_expires_on: date
    card_problem: ProblemOut | None = Field(description="null là thẻ hợp lệ")
    max_per_loan: int | None = Field(description="null là quy định không nêu")
    max_total: int | None = Field(description="null là không tính chung mọi loại")
    counts: list[TypeCountOut]
    loans: list[HeldLoanOut]

    @classmethod
    def of(cls, status: ReaderStatus) -> "ReaderOut":
        reader = status.reader
        return cls(
            user_code=reader.user_code,
            full_name=reader.account.full_name,
            group_name=reader.group.name,
            unit=reader.unit,
            card_expires_on=reader.card_expires_on,
            card_problem=ProblemOut.of(status.card_problem),
            max_per_loan=reader.group.max_per_loan,
            max_total=reader.group.max_total,
            counts=[TypeCountOut(**vars(count)) for count in status.counts],
            loans=[
                HeldLoanOut(
                    accession_no=loan.accession_no,
                    title=loan.copy.title.name,
                    borrowed_on=loan.borrowed_on,
                    due_on=loan.due_on,
                )
                for loan in status.loans
            ],
        )


@router.get("/readers/{code}", summary="Kiểm tra thẻ và số cuốn đang giữ", responses=errors(404))
def check_reader(code: Code, user: StaffUser, services: Services) -> ReaderOut:
    with services.loans() as service:
        return ReaderOut.of(service.check_reader(code))


# ---- UC-05 ----
class PreviewItemOut(BaseModel):
    accession_no: str
    title: str
    type_code: str
    type_name: str
    due_on: date | None
    due_by_hand: bool = Field(description="true: quy định không nêu số ngày, CBTV phải nhập hạn trả")
    problem: ProblemOut | None = Field(description="null là được nhận")

    @classmethod
    def of(cls, line: LoanLine) -> "PreviewItemOut":
        return cls(
            accession_no=line.accession_no,
            title=line.title,
            type_code=line.type_code,
            type_name=line.type_name,
            due_on=line.due_on,
            due_by_hand=line.due_by_hand,
            problem=ProblemOut.of(line.problem),
        )


class PreviewOut(BaseModel):
    items: list[PreviewItemOut] = Field(description="theo đúng thứ tự gửi lên")


@router.get(
    "/loans/preview",
    summary="Kiểm tra từng bản và tính hạn trả, chưa ghi gì",
    responses=errors(404, 409),
)
def preview(
    reader: Code,
    copy: Annotated[list[Code], Query(min_length=1, max_length=MAX_ITEMS)],
    user: StaffUser,
    services: Services,
) -> PreviewOut:
    with services.loans() as service:
        return PreviewOut(items=[PreviewItemOut.of(line) for line in service.preview(reader, copy)])


class LoanItemIn(BaseModel):
    accession_no: Code
    due_on: date | None = Field(None, description="chỉ dùng khi quy định không nêu số ngày mượn")
    unlimited: bool = Field(False, description="không giới hạn, cũng chỉ dùng khi quy định không nêu")


class LoanIn(BaseModel):
    reader_code: Code
    request_id: Annotated[int, Field(ge=1, le=MAX_ID)] | None = Field(None, description="mượn theo phiếu")
    items: Annotated[list[LoanItemIn], Field(min_length=1, max_length=MAX_ITEMS)]


class LentOut(BaseModel):
    loan_id: int
    accession_no: str
    due_on: date | None


class RejectedOut(BaseModel):
    accession_no: str
    code: str
    message: str


class LendOut(BaseModel):
    lent: list[LentOut]
    rejected: list[RejectedOut]


@router.post("/loans", status_code=201, summary="Ghi mượn các bản đã nhận", responses=errors(404, 409))
def lend(body: LoanIn, user: StaffUser, services: Services) -> LendOut:
    lines = [LoanLine(item.accession_no, item.due_on, item.unlimited) for item in body.items]
    with services.loans() as service:
        result = service.lend(body.reader_code, lines, user.user_code, body.request_id)
        answer = LendOut(
            lent=[
                LentOut(loan_id=loan.loan_id, accession_no=loan.accession_no, due_on=loan.due_on)
                for loan in result.lent
            ],
            rejected=[
                RejectedOut(accession_no=line.accession_no, code=line.problem.code, message=line.problem)
                for line in result.rejected
                if line.problem is not None
            ],
        )
    # Ra khỏi with là đã commit: từ đây trở đi mới được ghi log và trả lời.
    log_event(
        "INFO",
        "lent",
        reader=body.reader_code,
        staff=user.user_code,
        copies=[loan.accession_no for loan in answer.lent],
        rejected={line.accession_no: line.code for line in answer.rejected},
    )
    return answer


# ---- UC-06 ----
class LoanOut(BaseModel):
    loan_id: int
    accession_no: str
    title: str
    reader_code: str
    reader_name: str
    borrowed_on: date
    due_on: date | None = Field(description="null là không giới hạn")
    returned_on: date | None = Field(description="null là đang mượn")

    @classmethod
    def of(cls, loan: Loan) -> "LoanOut":
        return cls(
            loan_id=loan.loan_id,
            accession_no=loan.accession_no,
            title=loan.copy.title.name,
            reader_code=loan.reader_code,
            reader_name=loan.reader.account.full_name,
            borrowed_on=loan.borrowed_on,
            due_on=loan.due_on,
            returned_on=loan.returned_on,
        )


@router.get("/copies/{no}/loan", summary="Lượt mượn đang mở của một bản", responses=errors(404))
def open_loan(no: Code, user: StaffUser, services: Services) -> LoanOut:
    with services.loans() as service:
        return LoanOut.of(service.open_loan(no))


@router.put("/loans/{id}/return", summary="Ghi nhận trả", responses=errors(404, 409))
def take_back(loan_id: RowId, user: StaffUser, services: Services) -> LoanOut:
    with services.loans() as service:
        answer = LoanOut.of(service.take_back(loan_id, user.user_code))
    log_event(
        "INFO", "returned", reader=answer.reader_code, staff=user.user_code, copies=[answer.accession_no]
    )
    return answer
