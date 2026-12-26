"""Vài điều phải đúng trên toàn bộ code, không riêng cụm nào."""

from datetime import datetime
from pathlib import Path

from app.container import Container
from app.database import Database
from app.main import create_app

APP = Path(__file__).resolve().parent.parent / "app"


def test_services_and_rules_know_neither_http_nor_sql():
    """Bốn tầng của AR-1."""
    files = [APP / "rules.py", APP / "errors.py", *APP.glob("*/service.py")]
    assert len(files) == 6
    for file in files:
        imports = [
            x for x in file.read_text(encoding="utf-8").splitlines() if x.startswith(("from", "import"))
        ]
        for word in ("fastapi", "starlette", "sqlalchemy", "Sql"):
            assert not any(word in line for line in imports), f"{file.name} dùng {word}"


def test_loans_and_requests_are_never_deleted():
    """NFR-07: chỉ phiên đăng nhập xóa được, phiếu và lượt mượn chỉ đổi trạng thái."""
    website = create_app(
        Container(Database("sqlite://"), now=datetime.now), secret_key="khoa-chi-dung-khi-thu"
    )
    paths = website.openapi()["paths"]
    assert {path for path, methods in paths.items() if "delete" in methods} == {"/api/v1/session"}
    for file in APP.glob("*/repository.py"):
        assert "delete(" not in file.read_text("utf-8"), file.parent.name
