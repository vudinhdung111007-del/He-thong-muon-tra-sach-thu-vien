"""Cấu hình, và lệnh chạy duy nhất: python -m app."""

import os
import re
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.request
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from app.__main__ import clock
from app.config import Settings

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def clean_environment(monkeypatch):
    for name in os.environ:
        if name.startswith("THUVIEN_"):
            monkeypatch.delenv(name)


def test_without_settings_it_runs_on_a_local_file(clean_environment):
    """Giải nén ra là chạy được: SQLite, ngày thật, khóa ký cookie sinh ngẫu nhiên."""
    first, second = Settings(_env_file=None), Settings(_env_file=None)
    assert re.fullmatch(r"sqlite:///.+/thu_vien\.db", first.database_url)
    assert first.today is None
    assert len(first.secret_key) >= 32
    assert first.secret_key != second.secret_key


def test_the_env_file_may_come_from_notepad(clean_environment, tmp_path):
    """Notepad hay thêm BOM ở đầu file; ô để trống thì coi như không đặt."""
    file = tmp_path / ".env"
    file.write_text("THUVIEN_PORT=8123\nTHUVIEN_TODAY=\nTHUVIEN_SECRET_KEY=bí mật\n", encoding="utf-8-sig")
    settings = Settings(_env_file=file)
    assert (settings.port, settings.today, settings.secret_key) == (8123, None, "bí mật")


def test_pretending_another_day_keeps_the_real_time_of_day():
    """THUVIEN_TODAY đổi ngày; giờ gửi phiếu vẫn thật, và không có phần lẻ của giây để MySQL làm tròn."""
    before = datetime.now().replace(microsecond=0)
    real, pretended = clock(None)(), clock(date(2020, 2, 29))()
    assert before <= real <= before + timedelta(seconds=5)
    assert pretended.date() == date(2020, 2, 29)
    assert timedelta(0) <= datetime.combine(real.date(), pretended.time()) - real <= timedelta(seconds=5)
    assert (real.microsecond, pretended.microsecond) == (0, 0)


@pytest.fixture
def start(tmp_path):
    """Chạy `python -m app` như người dùng gõ, với một file SQLite riêng trong thư mục có dấu tiếng Việt."""
    folder = tmp_path / "thư mục có dấu"
    folder.mkdir()
    running = []

    def run(**settings) -> subprocess.Popen:
        environment = os.environ | {
            "THUVIEN_DATABASE_URL": f"sqlite:///{(folder / 'thu.db').as_posix()}",
            "PYTHONUTF8": "1",
            **{f"THUVIEN_{name.upper()}": str(value) for name, value in settings.items()},
        }
        website = subprocess.Popen(
            [sys.executable, "-m", "app"],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        running.append(website)
        return website

    yield run
    for website in running:
        website.kill()
        website.wait()


@pytest.fixture
def port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def open_when_ready(website: subprocess.Popen, port: int) -> str:
    deadline = time.monotonic() + 20
    while True:
        try:
            return urllib.request.urlopen(f"http://127.0.0.1:{port}/login", timeout=2).read().decode()
        except OSError:
            assert website.poll() is None, website.stdout.read()
            assert time.monotonic() < deadline, "quá 20 giây chưa chạy"
            time.sleep(0.1)


def test_one_command_starts_the_website(start, port):
    """Lần đầu thì tự tạo bảng và nạp dữ liệu mẫu, rồi mở được trang đăng nhập."""
    website = start(port=port)
    assert "Đăng nhập • Thư viện" in open_when_ready(website, port)
    website.terminate()
    output = website.communicate(timeout=10)[0]
    assert "nạp dữ liệu mẫu" in output
    assert f"http://127.0.0.1:{port}" in output


@pytest.mark.skipif(os.name == "nt", reason="Windows không gửi được Ctrl+C cho riêng một chương trình")
def test_ctrl_c_stops_it_quietly(start, port):
    website = start(port=port)
    open_when_ready(website, port)
    website.send_signal(signal.SIGINT)
    assert "Traceback" not in website.communicate(timeout=10)[0]
    assert website.returncode == 0


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS không có sẵn địa chỉ 127.0.0.2")
@pytest.mark.parametrize(
    ("settings", "reachable"), [({}, False), ({"host": "0.0.0.0"}, True)], ids=["mặc_định", "trong_docker"]
)
def test_other_machines_reach_it_only_when_told_so(start, port, settings, reachable):
    """127.0.0.2 đóng vai địa chỉ thứ hai của máy. Container phải mở địa chỉ đó thì bên ngoài mới gọi được."""
    open_when_ready(start(port=port, **settings), port)
    with socket.socket() as caller:
        caller.settimeout(2)
        assert (caller.connect_ex(("127.0.0.2", port)) == 0) is reachable


def test_starting_it_twice_says_the_port_is_taken(start, port):
    """Bấm đúp chay.bat hai lần: cửa sổ thứ hai phải nói rõ, không hiện mã lỗi của hệ điều hành."""
    open_when_ready(start(port=port), port)
    second = start(port=port)
    output = second.communicate(timeout=20)[0]
    assert second.returncode == 1
    assert f"Cổng {port} đang bận" in output


@pytest.mark.parametrize(
    "url",
    [
        "mysql+pymysql://root:sai@127.0.0.1:1/thu_vien",
        "mysql://root:sai@127.0.0.1/thu_vien",
        "thu_vien.db",
    ],
    ids=["mysql_chưa_chạy", "thiếu_pymysql", "viết_sai"],
)
def test_a_wrong_database_address_is_explained(start, port, url):
    website = start(port=port, database_url=url)
    output = website.communicate(timeout=30)[0]
    assert website.returncode == 1
    assert "Xem lại THUVIEN_DATABASE_URL" in output
    assert "Traceback" not in output


def test_a_mysql_address_without_a_database_name_is_explained(start, port):
    """Chép thiếu /thu_vien ở cuối: phải nói đúng chỗ thiếu, dù MySQL có đang chạy hay không."""
    website = start(port=port, database_url="mysql+pymysql://root:sai@127.0.0.1:1")
    output = website.communicate(timeout=30)[0]
    assert website.returncode == 1
    assert "thiếu tên cơ sở dữ liệu" in output
    assert "Traceback" not in output


def test_the_reset_command_brings_the_sample_data_back(tmp_path):
    """README chỉ lệnh này để làm lại từ đầu. Không gõ --reset thì không được mất dữ liệu đã có."""
    file = tmp_path / "thu.db"

    def set_up(*options: str) -> str:
        command = [sys.executable, "-m", "app.setup_db", *options]
        environment = os.environ | {
            "THUVIEN_DATABASE_URL": f"sqlite:///{file.as_posix()}",
            "PYTHONUTF8": "1",
        }
        done = subprocess.run(command, cwd=ROOT, env=environment, capture_output=True, encoding="utf-8")
        assert done.returncode == 0, done.stderr
        return done.stdout

    def loans() -> int:
        with closing(sqlite3.connect(file)) as database:
            return database.execute("SELECT COUNT(*) FROM loan").fetchone()[0]

    assert "Đã tạo bảng và nạp dữ liệu mẫu" in set_up()
    sample = loans()
    with closing(sqlite3.connect(file)) as database, database:
        database.execute("DELETE FROM loan WHERE returned_on IS NOT NULL")
    left = loans()
    assert 0 < left < sample
    assert "không thay đổi gì" in set_up()
    assert loans() == left
    assert "Đã tạo bảng và nạp dữ liệu mẫu" in set_up("--reset")
    assert loans() == sample
