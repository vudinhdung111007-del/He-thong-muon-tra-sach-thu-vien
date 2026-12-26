"""Kết nối CSDL và transaction. Cùng một code chạy với MySQL lẫn SQLite, chỉ khác chuỗi kết nối."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, MetaData, String, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.sql.functions import GenericFunction

from app.text import fold

LOCK_WAIT_SECONDS = 15


class Base(DeclarativeBase):
    """Cha của mọi entity class. Khóa ngoại và ràng buộc đặt tên theo cùng quy ước với csdl/schema.sql."""

    metadata = MetaData(
        naming_convention={
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
        }
    )


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_engine(url, pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            _make_sqlite_behave_like_mysql(self.engine)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Ra khỏi khối with bình thường thì commit, có lỗi thì rollback toàn bộ."""
        with self._sessions.begin() as session:
            yield session


class folded(GenericFunction):  # noqa: N801  tên hàm SQL viết thường như func.count
    """Một cột đã qua fold(), để so với chữ người dùng gõ cũng đã qua fold()."""

    type = String()
    inherit_cache = True


@compiles(folded, "mysql")
def _folded_on_mysql(element, compiler, **options) -> str:
    # Collation utf8mb4_0900_ai_ci tự bỏ qua hoa thường và dấu, chỉ còn coi đ khác d.
    column = compiler.process(element.clauses, **options)
    return f"REPLACE(REPLACE({column}, 'đ', 'd'), 'Đ', 'D')"


def _make_sqlite_behave_like_mysql(engine: Engine) -> None:
    """SQLite mặc định bỏ qua khóa ngoại, không có SELECT ... FOR UPDATE và phân biệt dấu, nên phải bù vào."""

    @event.listens_for(engine, "connect")
    def on_connect(connection, _record) -> None:
        connection.isolation_level = None  # để on_begin tự phát lệnh BEGIN
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {LOCK_WAIT_SECONDS * 1000}")
        connection.create_function("folded", 1, fold, deterministic=True)

    @event.listens_for(engine, "begin")
    def on_begin(connection) -> None:
        # Thay cho khóa dòng: giữ quyền ghi cả file ngay từ đầu, quầy sau phải chờ quầy trước xong.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
