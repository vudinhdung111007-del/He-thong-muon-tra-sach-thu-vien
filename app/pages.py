"""Gửi các trang HTML. Trang không chứa dữ liệu nào: JavaScript trong trang gọi REST API để lấy."""

import mimetypes
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from app.account.service import Role
from app.deps import MaybeUser

STATIC = Path(__file__).resolve().parent / "static"

# Trên Windows, Python lấy kiểu file từ registry. Có máy khai .js là text/plain, trình duyệt sẽ không chạy.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

NO_GUESSING = {"X-Content-Type-Options": "nosniff"}  # trình duyệt không được tự đoán kiểu file
HEADERS = NO_GUESSING | {
    "Cache-Control": "no-store",  # bấm Back sau khi đăng xuất không thấy lại trang cũ
    # Chỉ chạy JavaScript và CSS của chính website; trang khác không nhúng được trang này.
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}


class FreshStaticFiles(StaticFiles):
    """Trình duyệt phải hỏi lại trước khi dùng file đang cất, để cập nhật xong không chạy tiếp mã cũ."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers.update(NO_GUESSING | {"Cache-Control": "no-cache"})
        return response


static_files = FreshStaticFiles(directory=STATIC)
router = APIRouter(include_in_schema=False)


def page(file: str, status: int = 200) -> FileResponse:
    return FileResponse(STATIC / file, status_code=status, headers=HEADERS)


# Địa chỉ của trang: (file, vai trò được mở). None là ai cũng mở được, kể cả khi chưa đăng nhập.
PAGES = {
    "/search": ("search.html", None),
    "/login": ("login.html", None),
    "/mine": ("mine.html", Role.READER),
    "/lend": ("lend.html", Role.STAFF),
    "/return": ("return.html", Role.STAFF),
    "/queue": ("queue.html", Role.STAFF),
}


@router.get("/")
def front_door(user: MaybeUser) -> RedirectResponse:
    """UF-1: ai cũng bắt đầu ở Tra cứu tài liệu, trừ CBTV thì vào thẳng việc ở quầy."""
    first = "/lend" if user and Role.STAFF in user.roles else "/search"
    return RedirectResponse(first, status_code=303)


def open_to_all(request: Request) -> Response:
    file, _ = PAGES[request.url.path]
    return page(file)


def for_one_role(request: Request, user: MaybeUser) -> Response:
    file, role = PAGES[request.url.path]
    if user is None:
        here = f"{request.url.path}?{request.url.query}".rstrip("?")
        return RedirectResponse(f"/login?next={quote(here)}", status_code=303)
    if role not in user.roles:
        return page("forbidden.html", 403)
    return page(file)


for path, (_, role) in PAGES.items():
    router.add_api_route(path, open_to_all if role is None else for_one_role)
