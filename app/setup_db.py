"""Tạo 12 bảng và nạp dữ liệu mẫu: python -m app.setup_db [--reset]

MySQL dùng đúng csdl/schema.sql của bước thiết kế. SQLite không hiểu vài từ khóa của MySQL nên bảng được tạo
từ entity class; tests/test_database.py giữ cho hai bên luôn khớp nhau.
"""

import re
import sys
from pathlib import Path

from sqlalchemy import Connection, create_engine, inspect, make_url, text
from sqlalchemy.exc import ArgumentError

import app.loan.models
import app.request.models  # noqa: F401  hai dòng này nạp entity class của cả 12 bảng
from app.database import Base, Database

SQL_DIR = Path(__file__).resolve().parent.parent / "csdl"
SCHEMA, SEED = SQL_DIR / "schema.sql", SQL_DIR / "seed.sql"
TABLES = Base.metadata.sorted_tables  # bảng được tham chiếu đứng trước


def run_script(connection: Connection, path: Path) -> None:
    script = re.sub(r"--[^\n]*", "", path.read_text(encoding="utf-8"))
    for statement in re.split(r";\s*(?:\n|$)", script):
        if statement.strip():
            connection.exec_driver_sql(statement)


def set_up(db: Database) -> bool:
    """Trả về False và không đụng gì nếu CSDL đã có bảng."""
    if inspect(db.engine).has_table(TABLES[0].name):
        return False
    with db.engine.begin() as connection:
        if db.engine.dialect.name == "mysql":
            run_script(connection, SCHEMA)
        else:
            Base.metadata.create_all(connection)
        run_script(connection, SEED)
    return True


def erase(db: Database) -> None:
    """Xóa cả 12 bảng cùng dữ liệu. Chỉ chạy khi người dùng gõ --reset, hoặc trong test."""
    with db.engine.begin() as connection:
        Base.metadata.drop_all(connection)


def create_mysql_database(url: str) -> None:
    """MySQL đòi có sẵn CSDL rồi mới tạo được bảng. SQLite tự tạo file nên không cần."""
    target = make_url(url)
    if target.get_backend_name() != "mysql":
        return
    if not target.database:
        raise ArgumentError("Địa chỉ thiếu tên cơ sở dữ liệu ở cuối, ví dụ /thu_vien.")
    server = create_engine(target.set(database="information_schema"))
    with server.begin() as connection:
        found = text("SELECT COUNT(*) FROM schemata WHERE schema_name = :name")
        if not connection.scalar(found, {"name": target.database}):
            name = server.dialect.identifier_preparer.quote(target.database)
            connection.execute(text(f"CREATE DATABASE {name} CHARACTER SET utf8mb4"))
    server.dispose()


if __name__ == "__main__":
    from app.config import Settings

    settings = Settings()
    create_mysql_database(settings.database_url)
    database = Database(settings.database_url)
    if "--reset" in sys.argv[1:]:
        erase(database)
    print("Đã tạo bảng và nạp dữ liệu mẫu." if set_up(database) else "CSDL đã có sẵn, không thay đổi gì.")
