"""Chạy website bằng một lệnh: python -m app [--open]

Lần đầu thì tự tạo bảng và nạp dữ liệu mẫu, các lần sau giữ nguyên dữ liệu.
"""

import logging
import sys
import webbrowser
from collections.abc import Callable
from datetime import date, datetime

import uvicorn
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.container import Container
from app.database import Database
from app.main import create_app
from app.setup_db import create_mysql_database, set_up


class Server(uvicorn.Server):
    """Báo địa chỉ và mở trình duyệt đúng lúc cổng đã nhận được kết nối."""

    def __init__(self, config: uvicorn.Config, address: str, open_browser: bool) -> None:
        super().__init__(config)
        self._address = address
        self._open_browser = open_browser

    async def startup(self, sockets=None) -> None:
        await super().startup(sockets)
        print(f"Website chạy ở {self._address} . Bấm Ctrl+C để dừng.", flush=True)
        if self._open_browser:
            webbrowser.open(self._address)


def open_database(url: str) -> Database:
    try:
        database = Database(url)
        create_mysql_database(url)
        if set_up(database):
            print("Đã tạo 12 bảng và nạp dữ liệu mẫu.")
    except (SQLAlchemyError, ImportError) as error:
        sys.exit(f"Chưa mở được cơ sở dữ liệu. Xem lại THUVIEN_DATABASE_URL trong file .env.\n{error}")
    return database


def clock(pretend: date | None) -> Callable[[], datetime]:
    """Đồng hồ của website. THUVIEN_TODAY chỉ đổi ngày, giờ phút vẫn là giờ thật."""

    def now() -> datetime:
        moment = datetime.now().replace(microsecond=0)  # MySQL làm tròn phần lẻ, có khi nhảy sang giây sau
        return datetime.combine(pretend, moment.time()) if pretend else moment

    return now


def main() -> None:
    settings = Settings()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    container = Container(open_database(settings.database_url), clock(settings.today))
    app = create_app(container, settings.secret_key, settings.cookie_secure)
    if settings.today:
        print(f"Đang giả làm ngày {settings.today:%d/%m/%Y} theo THUVIEN_TODAY.")

    config = uvicorn.Config(app, host=settings.host, port=settings.port, log_level="warning")
    try:
        Server(config, f"http://127.0.0.1:{settings.port}", open_browser="--open" in sys.argv[1:]).run()
    except KeyboardInterrupt:
        print("Đã dừng.")
    except SystemExit:
        sys.exit(
            f"Cổng {settings.port} đang bận, có thể website đang chạy ở một cửa sổ khác. "
            "Dùng cửa sổ đó, hoặc đổi THUVIEN_PORT trong file .env."
        )


if __name__ == "__main__":
    main()
