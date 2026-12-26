"""Request API: bạn đọc viết phiếu yêu cầu (UC-03), CBTV vào kho tìm tài liệu (UC-04)."""

from datetime import datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.api_errors import errors
from app.catalog.models import Copy
from app.deps import MAX_ITEMS, Code, ReaderUser, RowId, Services, StaffUser
from app.log import log_event
from app.request.models import BorrowRequest, ItemResult
from app.request.service import Draft

router = APIRouter(tags=["Phiếu yêu cầu"], responses=errors(401, 403, 422))


class DocumentOut(BaseModel):
    """Một dòng của BM.01: đủ thông tin để vào kho lấy sách."""

    accession_no: str
    title: str
    authors: list[str]
    ddc: str
    cutter: str

    @classmethod
    def of(cls, copy: Copy, **more) -> Self:
        title = copy.title
        return cls(
            accession_no=copy.accession_no,
            title=title.name,
            authors=title.authors,
            ddc=title.ddc,
            cutter=title.cutter,
            **more,
        )


class RequestItemOut(DocumentOut):
    result: str = Field(description="searching, picked, not_found")


class RequestOut(BaseModel):
    request_id: int
    reader_code: str
    reader_name: str
    requested_at: datetime
    status: str = Field(description="processing, ready, closed, cancelled")
    items: list[RequestItemOut]

    @classmethod
    def of(cls, request: BorrowRequest) -> "RequestOut":
        return cls(
            request_id=request.request_id,
            reader_code=request.reader_code,
            reader_name=request.reader.account.full_name,
            requested_at=request.requested_at,
            status=request.status,
            items=[RequestItemOut.of(item.copy, result=item.result) for item in request.items],
        )


# ---- UC-03 ----
class DraftOut(BaseModel):
    reader_code: str
    reader_name: str
    group_name: str
    unit: str
    items: list[DocumentOut] = Field(description="theo đúng thứ tự gửi lên, số không có thì bỏ qua")

    @classmethod
    def of(cls, draft: Draft) -> "DraftOut":
        reader = draft.reader
        return cls(
            reader_code=reader.user_code,
            reader_name=reader.account.full_name,
            group_name=reader.group.name,
            unit=reader.unit,
            items=[DocumentOut.of(copy) for copy in draft.copies],
        )


@router.get("/me/requests/preview", summary="Phiếu điền sẵn, chưa lưu")
def preview(
    user: ReaderUser,
    services: Services,
    copy: Annotated[list[Code], Query(default_factory=list, max_length=MAX_ITEMS)],
) -> DraftOut:
    with services.requests() as service:
        return DraftOut.of(service.preview(user.user_code, copy))


class RequestIn(BaseModel):
    copies: Annotated[list[Code], Field(min_length=1, max_length=MAX_ITEMS)]


@router.post("/me/requests", status_code=201, summary="Gửi phiếu", responses=errors(409))
def submit(body: RequestIn, user: ReaderUser, services: Services) -> RequestOut:
    with services.requests() as service:
        answer = RequestOut.of(service.submit(user.user_code, body.copies))
    log_event(
        "INFO",
        "requested",
        reader=user.user_code,
        request=answer.request_id,
        copies=[item.accession_no for item in answer.items],
    )
    return answer


@router.get("/me/requests", summary="Các phiếu của tôi, phiếu mới đứng trước")
def mine(user: ReaderUser, services: Services) -> list[RequestOut]:
    with services.requests() as service:
        return [RequestOut.of(request) for request in service.mine(user.user_code)]


# ---- UC-04 ----
class RequestSummaryOut(BaseModel):
    request_id: int
    reader_code: str
    reader_name: str
    requested_at: datetime
    status: str = Field(description="processing: còn cuốn phải tìm; ready: chờ bạn đọc đến nhận")
    searching: int = Field(description="số tài liệu còn phải tìm")
    picked: int = Field(description="số bản đang giữ chỗ")

    @classmethod
    def of(cls, request: BorrowRequest) -> "RequestSummaryOut":
        results = [item.result for item in request.items]
        return cls(
            request_id=request.request_id,
            reader_code=request.reader_code,
            reader_name=request.reader.account.full_name,
            requested_at=request.requested_at,
            status=request.status,
            searching=results.count(ItemResult.SEARCHING),
            picked=results.count(ItemResult.PICKED),
        )


@router.get("/requests", summary="Các phiếu chưa xong, phiếu gửi trước đứng trước")
def queue(user: StaffUser, services: Services) -> list[RequestSummaryOut]:
    with services.requests() as service:
        return [RequestSummaryOut.of(request) for request in service.queue()]


@router.get("/requests/{id}", summary="Một phiếu, kèm DDC và Cutter để lấy sách", responses=errors(404))
def open_request(request_id: RowId, user: StaffUser, services: Services) -> RequestOut:
    with services.requests() as service:
        return RequestOut.of(service.find(request_id))


class ResultIn(BaseModel):
    result: Literal[ItemResult.PICKED, ItemResult.NOT_FOUND]


@router.put(
    "/requests/{id}/items/{no}",
    summary="Ghi đã lấy (picked) hoặc không tìm thấy (not_found)",
    responses=errors(404, 409),
)
def record(request_id: RowId, no: Code, body: ResultIn, user: StaffUser, services: Services) -> RequestOut:
    with services.requests() as service:
        answer = RequestOut.of(service.record(request_id, no, body.result))
    log_event(
        "INFO",
        "result_recorded",
        reader=answer.reader_code,
        staff=user.user_code,
        request=request_id,
        copies=[no],
        result=body.result,
    )
    return answer


@router.put(
    "/requests/{id}/cancel", summary="Hủy phiếu, trả các bản đang giữ chỗ", responses=errors(404, 409)
)
def cancel(request_id: RowId, user: StaffUser, services: Services) -> RequestOut:
    with services.requests() as service:
        answer = RequestOut.of(service.cancel(request_id))
    log_event(
        "INFO", "request_cancelled", reader=answer.reader_code, staff=user.user_code, request=request_id
    )
    return answer
