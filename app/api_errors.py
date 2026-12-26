"""Chỗ duy nhất đổi lỗi thành câu trả lời HTTP. Service và repository không biết gì về HTTP.

Mọi lỗi cùng một dạng JSON: {"error": {"code", "message", "fields"}}.
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError
from starlette.exceptions import HTTPException

from app.errors import (
    AppError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    NotLoggedInError,
    Problem,
    RefusedError,
)
from app.log import log_event
from app.pages import page


class ErrorBody(BaseModel):
    code: str
    message: str
    fields: dict[str, str]


class ErrorOut(BaseModel):
    error: ErrorBody


class ProblemOut(BaseModel):
    """Lý do từ chối của riêng một thẻ, một bản. Cả lời gọi vẫn là 200."""

    code: str
    message: str

    @classmethod
    def of(cls, problem: Problem | None) -> "ProblemOut | None":
        return cls(code=problem.code, message=problem) if problem else None


STATUS = {
    NotLoggedInError: 401,
    ForbiddenError: 403,
    NotFoundError: 404,
    RefusedError: 409,
    InvalidInputError: 422,
}
MEANING = {
    401: "Chưa đăng nhập, hoặc sai tên đăng nhập, mật khẩu",
    403: "Đã đăng nhập nhưng không đúng vai trò",
    404: "Không có mã đó",
    409: "Trái quy định, hoặc dữ liệu vừa bị người khác đổi",
    422: "Dữ liệu gửi lên thiếu ô hoặc sai dạng",
}


def errors(*codes: int) -> dict[int | str, dict]:
    """Ghi các mã lỗi có thể gặp vào trang /docs."""
    return {code: {"model": ErrorOut, "description": MEANING[code]} for code in codes}


def error_response(status: int, problem: Problem, fields: dict[str, str] | None = None) -> JSONResponse:
    body = ErrorBody(code=problem.code, message=problem, fields=fields or {})
    return JSONResponse(ErrorOut(error=body).model_dump(), status_code=status)


INVALID_INPUT = Problem("INVALID_INPUT", "Dữ liệu gửi lên thiếu ô hoặc sai dạng.")
CHANGED_BY_OTHER = Problem("CHANGED_BY_OTHER", "Dữ liệu vừa bị quầy khác đổi. Kiểm tra lại rồi ghi lần nữa.")
DATABASE_DOWN = Problem(
    "DATABASE_DOWN", "Chưa kết nối được cơ sở dữ liệu, hoặc đang bận. Chưa ghi gì, chờ một lát rồi thử lại."
)
SERVER_ERROR = Problem(
    "SERVER_ERROR", "Hệ thống gặp lỗi, chưa ghi gì. Thử lại, vẫn lỗi thì báo người quản trị."
)
NO_SUCH_ADDRESS = Problem("NO_SUCH_ADDRESS", "Không có địa chỉ này, hoặc gọi sai cách.")

WRONG_SHAPE = {
    "missing": "Thiếu ô này.",
    "string_too_short": "Không được để trống.",
    "too_short": "Cần ít nhất một tài liệu.",
    "too_long": "Dài quá mức cho phép.",
    "string_too_long": "Dài quá mức cho phép.",
    "int_parsing": "Phải là số nguyên.",
    "date_from_datetime_parsing": "Ngày phải viết dạng năm-tháng-ngày, ví dụ 2027-01-09.",
    "json_invalid": "Nội dung gửi lên không phải JSON.",
}


def _json_or_page(request: Request, status: int, problem: Problem, file: str) -> Response:
    """Gọi API thì trả JSON, còn mở một trang thì người dùng phải thấy trang."""
    if request.url.path.startswith("/api/"):
        return error_response(status, problem)
    return page(file, status)


def handle_errors(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def refused(request: Request, error: AppError) -> JSONResponse:
        log_event("WARN", "request_refused", path=request.url.path, reason=error.problem.code)
        return error_response(STATUS[type(error)], error.problem, error.fields)

    @app.exception_handler(RequestValidationError)
    def malformed(request: Request, error: RequestValidationError) -> JSONResponse:
        fields = {}
        for detail in error.errors():
            place = ".".join(str(part) for part in detail["loc"][1:])
            fields[place or "body"] = WRONG_SHAPE.get(detail["type"], "Giá trị không hợp lệ.")
        log_event("WARN", "request_refused", path=request.url.path, reason=INVALID_INPUT.code)
        return error_response(422, INVALID_INPUT, fields)

    @app.exception_handler(IntegrityError)
    def changed_by_other(request: Request, error: IntegrityError) -> JSONResponse:
        log_event("ERROR", "integrity_error", path=request.url.path, reason=str(error.orig))
        return error_response(409, CHANGED_BY_OTHER)

    @app.exception_handler(OperationalError)
    def database_down(request: Request, error: OperationalError) -> Response:
        log_event("ERROR", "database_down", path=request.url.path, reason=str(error.orig))
        return _json_or_page(request, 503, DATABASE_DOWN, "broken.html")

    @app.exception_handler(HTTPException)
    def no_such_address(request: Request, error: HTTPException) -> Response:
        return _json_or_page(request, error.status_code, NO_SUCH_ADDRESS, "not-found.html")

    @app.exception_handler(Exception)
    def programmer_error(request: Request, error: Exception) -> Response:
        # Chi tiết lỗi nằm trong log của uvicorn, người dùng chỉ cần biết phải làm gì tiếp.
        return _json_or_page(request, 500, SERVER_ERROR, "broken.html")
