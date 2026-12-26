"""Entity class khớp thiết kế ở bước 3, và CSDL tự chặn được dữ liệu sai."""

import re

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.exc import IntegrityError

from app.account.models import UserAccount
from app.catalog.models import Copy, Title
from app.loan.models import Loan
from app.request.models import BorrowRequest
from app.setup_db import SCHEMA, TABLES, set_up

SAME_TYPE = {"INTEGER": "INT", "BOOL": "BOOLEAN"}


def tables_in_schema_sql() -> dict[str, dict]:
    """Đọc csdl/schema.sql thành bảng, cột, ràng buộc, index để so với entity class."""
    found = {}
    for name, body in re.findall(
        r"CREATE TABLE (\w+) \((.*?)\n\) ENGINE", SCHEMA.read_text(encoding="utf-8"), re.S
    ):
        columns, keys, checks, indexes, primary = {}, {}, {}, {}, set()
        for line in body.strip("\n").split("\n"):
            line = re.sub(r",?\s*(--.*)?$", "", line.strip())
            if key := re.match(r"CONSTRAINT (\w+) FOREIGN KEY \((\w+)\) REFERENCES (\w+) \((\w+)\)", line):
                keys[key[1]] = (key[2], f"{key[3]}.{key[4]}")
            elif check := re.match(r"CONSTRAINT (\w+) CHECK \((.*)\)$", line):
                checks[check[1]] = check[2]
            elif index := re.match(r"(UNIQUE )?INDEX (\w+) \((.*)\)$", line):
                indexes[index[2]] = (bool(index[1]), index[3].replace(" ", ""))
            elif line.startswith("PRIMARY KEY"):
                primary = set(re.findall(r"\w+", line)[2:])
            else:
                column, kind, rest = re.match(r"(\w+)\s+([A-Z]+(?:\(\d+\))?)(.*)$", line).groups()
                if "PRIMARY KEY" in rest:
                    primary = {column}
                nullable = "NOT NULL" not in rest and "PRIMARY KEY" not in rest
                columns[column] = (kind, nullable, "UNIQUE" in rest, "DEFAULT" in rest)
        found[name] = {
            "columns": columns,
            "keys": keys,
            "checks": checks,
            "indexes": indexes,
            "primary": primary,
        }
    return found


def _last_name(expression) -> str:
    """loan.returned_on thành returned_on, bỏ khoảng trắng, để so được với chữ trong schema.sql."""
    return str(expression).split(".")[-1].replace(" ", "")


def tables_in_code() -> dict[str, dict]:
    dialect = mysql.dialect()
    found = {}
    for table in TABLES:
        columns = {}
        for column in table.columns:
            kind = column.type.compile(dialect=dialect)
            has_default = column.server_default is not None
            columns[column.name] = (
                SAME_TYPE.get(kind, kind),
                column.nullable,
                bool(column.unique),
                has_default,
            )
        found[table.name] = {
            "columns": columns,
            "keys": {
                key.name: (key.column_keys[0], key.elements[0].target_fullname)
                for key in table.foreign_key_constraints
            },
            "checks": {c.name: str(c.sqltext) for c in table.constraints if hasattr(c, "sqltext")},
            "indexes": {
                index.name: (bool(index.unique), ",".join(_last_name(e) for e in index.expressions))
                for index in table.indexes
            },
            "primary": {column.name for column in table.primary_key},
        }
    return found


def test_entity_classes_match_the_designed_schema():
    """Bước 3 thiết kế 12 bảng; code lệch một cột, một khóa hay một CHECK là test này đỏ."""
    designed, coded = tables_in_schema_sql(), tables_in_code()
    assert len(designed) == 12
    assert set(coded) == set(designed)
    for name in designed:
        assert coded[name] == designed[name], name


def test_sample_data_is_complete(db):
    with db.transaction() as session:
        counts = [
            session.scalar(select(func.count()).select_from(t))
            for t in (UserAccount, Title, Copy, Loan, BorrowRequest)
        ]
    assert counts == [10, 12, 33, 16, 4]


def test_setting_up_twice_keeps_existing_data(db):
    """Khởi động lại chương trình không được làm mất lượt mượn đã ghi."""
    with db.transaction() as session:
        session.execute(text("UPDATE user_account SET full_name = 'Tên đã sửa' WHERE user_code = 'SV001'"))
    assert set_up(db) is False
    with db.transaction() as session:
        assert session.get(UserAccount, "SV001").full_name == "Tên đã sửa"


@pytest.mark.parametrize(
    "bad_loan",
    [
        "('SV005', 'TK000301', '2026-12-25', 'TV001')",  # bản này SV002 đang mượn
        "('TV001', 'GT000106', '2026-12-25', 'TV001')",  # TV001 không phải bạn đọc
        "('SV005', 'GT000106', '2026-12-25', 'SV005')",  # SV005 không phải cán bộ thư viện
    ],
    ids=["hai_luot_mot_ban", "khong_phai_ban_doc", "khong_phai_CBTV"],
)
def test_database_itself_refuses_impossible_loans(db, bad_loan):
    """Chốt chặn cuối: khóa ngoại và uq_loan_open phải có hiệu lực, kể cả trên SQLite."""
    with pytest.raises(IntegrityError), db.transaction() as session:
        session.execute(
            text(f"INSERT INTO loan (reader_code, accession_no, borrowed_on, lent_by) VALUES {bad_loan}")
        )


def test_an_error_undoes_the_whole_transaction(db):
    def half_done():
        with db.transaction() as session:
            session.execute(text("UPDATE copy SET status = 'on_loan' WHERE accession_no = 'GT000106'"))
            raise RuntimeError("hỏng giữa chừng")

    with pytest.raises(RuntimeError):
        half_done()
    with db.transaction() as session:
        assert session.get(Copy, "GT000106").status == "available"
