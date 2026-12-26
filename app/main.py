"""Ghép ứng dụng: cookie phiên làm việc, các API, trang web, cách trả lời khi có lỗi."""

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.account.api import router as account_router
from app.api_errors import handle_errors
from app.catalog.api import router as catalog_router
from app.container import Container
from app.loan.api import router as loan_router
from app.pages import router as page_router
from app.pages import static_files
from app.request.api import router as request_router

PREFIX = "/api/v1"
SESSION_SECONDS = 8 * 60 * 60  # một ca làm việc


def create_app(container: Container, secret_key: str, cookie_secure: bool = False) -> FastAPI:
    app = FastAPI(title="Hệ thống quản lý mượn trả sách thư viện", version="1.0.0")
    app.state.container = container
    app.add_middleware(
        SessionMiddleware,
        secret_key=secret_key,
        max_age=SESSION_SECONDS,
        same_site="lax",  # trang lạ không gửi kèm cookie này được
        https_only=cookie_secure,
    )
    for router in (account_router, catalog_router, request_router, loan_router):
        app.include_router(router, prefix=PREFIX)
    app.include_router(page_router)
    app.mount("/static", static_files)
    handle_errors(app)
    return app
