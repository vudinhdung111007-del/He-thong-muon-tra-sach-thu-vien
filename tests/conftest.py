"""Đồ dùng chung cho test có CSDL.

Mặc định chạy trên SQLite. Đặt biến TEST_MYSQL_URL thì mỗi test có CSDL chạy thêm một lượt trên MySQL thật:
    TEST_MYSQL_URL=mysql+pymysql://root:matkhau@127.0.0.1:3306/thu_vien_test
CSDL ghi trong biến đó bị xóa sạch rồi nạp lại dữ liệu mẫu trước mỗi test, nên đừng trỏ vào CSDL đang dùng.
"""

import os
import shutil

import pytest
from fastapi.testclient import TestClient

from app.container import Container
from app.database import Database
from app.main import create_app
from app.setup_db import SEED, TABLES, create_mysql_database, erase, run_script, set_up
from tests.builders import NOW

MYSQL_URL = os.environ.get("TEST_MYSQL_URL")


@pytest.fixture(scope="session")
def sqlite_sample(tmp_path_factory):
    """Một file SQLite đã nạp dữ liệu mẫu; mỗi test chép ra một bản riêng."""
    path = tmp_path_factory.mktemp("mau") / "mau.db"
    db = Database(f"sqlite:///{path.as_posix()}")
    set_up(db)
    db.engine.dispose()
    return path


@pytest.fixture(scope="session")
def mysql_sample():
    create_mysql_database(MYSQL_URL)
    db = Database(MYSQL_URL)
    erase(db)
    set_up(db)
    yield db
    db.engine.dispose()


@pytest.fixture(params=["sqlite", "mysql"])
def db(request, tmp_path):
    """CSDL có đúng dữ liệu mẫu, không dính gì từ test trước."""
    if request.param == "sqlite":
        path = tmp_path / "thu.db"
        shutil.copy(request.getfixturevalue("sqlite_sample"), path)
        database = Database(f"sqlite:///{path.as_posix()}")
        yield database
        database.engine.dispose()
        return
    if not MYSQL_URL:
        pytest.skip("chưa đặt TEST_MYSQL_URL")
    database = request.getfixturevalue("mysql_sample")
    with database.engine.begin() as connection:
        for table in reversed(TABLES):
            connection.execute(table.delete())
        for table in ("loan", "borrow_request"):  # để số tự tăng lại đếm từ 1
            connection.exec_driver_sql(f"ALTER TABLE {table} AUTO_INCREMENT = 1")
        run_script(connection, SEED)
    yield database


SECRET = "khoa-chi-dung-khi-thu"


@pytest.fixture
def container(db):
    return Container(db, now=lambda: NOW)


@pytest.fixture
def client(container):
    """Trình duyệt giả, chưa đăng nhập."""
    with TestClient(create_app(container, secret_key=SECRET)) as client:
        yield client


@pytest.fixture(scope="session")
def cookies():
    """Cookie của từng tài khoản. Băm mật khẩu cố ý chậm, nên mỗi tài khoản chỉ đăng nhập thật một lần."""
    return {}


@pytest.fixture
def log_in(client, cookies):
    def as_(code: str) -> TestClient:
        if code not in cookies:
            client.cookies.clear()
            answer = client.post("/api/v1/session", json={"username": code, "password": "thuvien123"})
            assert answer.status_code == 200, answer.text
            cookies[code] = client.cookies["session"]
        client.cookies.clear()  # mỗi lúc chỉ một người dùng trình duyệt này
        client.cookies.set("session", cookies[code])
        return client

    return as_


@pytest.fixture
def desk(log_in):
    """CBTV Ngô Mai Lan đã đăng nhập."""
    return log_in("TV001")
