"""Cấu hình, đọc từ biến môi trường hoặc file .env (chép từ .env.example). Không đặt gì vẫn chạy được."""

import secrets
from datetime import date
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="THUVIEN_",
        env_file=ROOT / ".env",
        env_file_encoding="utf-8-sig",  # Notepad hay thêm BOM ở đầu file
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str = f"sqlite:///{(ROOT / 'thu_vien.db').as_posix()}"
    # Khóa ký cookie. Không đặt thì sinh mới mỗi lần chạy, nên khởi động lại là phải đăng nhập lại.
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    today: date | None = None  # giả làm một ngày khác để trình diễn; bỏ trống là ngày thật
    host: str = "127.0.0.1"  # chỉ máy này mở được; trong Docker là 0.0.0.0 để bên ngoài container gọi vào
    port: int = 8000
    cookie_secure: bool = False  # đặt true khi chạy sau HTTPS
