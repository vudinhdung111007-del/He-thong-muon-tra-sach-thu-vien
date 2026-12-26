"""Lý do từ chối và các lỗi mà service báo lên. Ở đây không nhắc đến HTTP: lớp API mới chọn mã trả về."""

from collections.abc import Mapping


class Problem(str):
    """Một lý do từ chối. Bản thân nó là câu để hiện ra, kèm code để chương trình phân biệt."""

    code: str

    def __new__(cls, code: str, message: str) -> "Problem":
        problem = super().__new__(cls, message)
        problem.code = code
        return problem


class AppError(Exception):
    """Cả lời gọi bị từ chối. fields nói ô nào sai và sai vì sao."""

    def __init__(self, problem: Problem, fields: Mapping[str, str] | None = None) -> None:
        super().__init__(problem)
        self.problem = problem
        self.fields = dict(fields or {})


class InvalidInputError(AppError):
    """Dữ liệu gửi lên thiếu ô hoặc sai dạng."""


class NotLoggedInError(AppError):
    """Chưa đăng nhập, hoặc sai tên đăng nhập, mật khẩu."""


class ForbiddenError(AppError):
    """Đã đăng nhập nhưng không đúng vai trò."""


class NotFoundError(AppError):
    """Không có mã đó."""


class RefusedError(AppError):
    """Trái quy định, hoặc dữ liệu vừa bị người khác đổi."""
