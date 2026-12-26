"""UC-07 qua REST API: đăng nhập, phiên làm việc, phân quyền."""

import base64
import json

import pytest
from sqlalchemy import text

SESSION = "/api/v1/session"


@pytest.mark.parametrize(
    ("code", "name", "roles"),
    [
        ("SV001", "Nguyễn Hoàng An", ["reader"]),
        ("TV001", "Ngô Mai Lan", ["staff"]),
        ("TV002", "Đặng Quốc Minh", ["reader", "staff"]),
    ],
)
def test_logging_in_tells_who_and_which_roles(log_in, code, name, roles):
    """UC-07 bước 3: một người có thể mang hai vai trò."""
    answer = log_in(code).get(SESSION)
    assert answer.status_code == 200
    assert answer.json() == {"user_code": code, "full_name": name, "roles": roles}


def test_wrong_name_and_wrong_password_get_the_same_answer(client):
    """UC-07 nhánh 2a: một câu chung, không nói sai phần nào."""
    wrong_password = client.post(SESSION, json={"username": "TV001", "password": "sai"})
    wrong_name = client.post(SESSION, json={"username": "TV999", "password": "thuvien123"})
    assert wrong_password.status_code == wrong_name.status_code == 401
    assert wrong_password.json() == wrong_name.json()
    assert wrong_password.json()["error"]["code"] == "WRONG_LOGIN"
    assert "session" not in client.cookies


def test_the_name_may_be_typed_in_lower_case_with_spaces(client):
    answer = client.post(SESSION, json={"username": " tv001 ", "password": "thuvien123"})
    assert answer.json()["user_code"] == "TV001"


def test_the_cookie_is_out_of_reach_of_scripts_and_keeps_no_secret(client):
    """ADR ở bước 4: cookie có chữ ký, HttpOnly, SameSite=Lax, hết hạn sau 8 giờ; bên trong chỉ có mã."""
    answer = client.post(SESSION, json={"username": "TV001", "password": "thuvien123"})
    header = answer.headers["set-cookie"].lower()
    assert "httponly" in header
    assert "samesite=lax" in header
    assert "max-age=28800" in header
    assert json.loads(base64.b64decode(client.cookies["session"].split(".")[0])) == {"user": "TV001"}


def test_a_forged_cookie_means_not_logged_in(desk):
    """Sửa cookie để giả làm người khác: chữ ký không khớp nên coi như chưa đăng nhập."""
    _, *signature = desk.cookies["session"].split(".")
    forged = base64.b64encode(json.dumps({"user": "TV002"}).encode()).decode()
    desk.cookies.set("session", ".".join([forged, *signature]))
    assert desk.get(SESSION).status_code == 401


def test_logging_out_ends_the_session(client):
    client.post(SESSION, json={"username": "TV001", "password": "thuvien123"})
    assert client.get(SESSION).status_code == 200
    assert client.delete(SESSION).status_code == 200
    answer = client.get(SESSION)
    assert answer.status_code == 401
    assert answer.json()["error"]["code"] == "NOT_LOGGED_IN"


def test_a_change_of_role_takes_effect_at_once(db, log_in):
    """Vai trò đọc từ CSDL ở mỗi lời gọi, không chép vào cookie."""
    client = log_in("SV001")
    for change, status in (
        ("INSERT INTO staff (user_code) VALUES ('SV001')", 200),
        ("DELETE FROM staff WHERE user_code = 'SV001'", 403),
    ):
        with db.transaction() as session:
            session.execute(text(change))
        assert client.get("/api/v1/readers/SV001").status_code == status


# ---- Phân quyền của mọi endpoint (FR-13) ----
ANYONE, LOGGED_IN, READER, STAFF = "ai cũng được", "đã đăng nhập", "bạn đọc", "CBTV"
WHO_MAY_CALL = {
    ("POST", "/session"): ANYONE,
    ("GET", "/session"): LOGGED_IN,
    ("DELETE", "/session"): LOGGED_IN,
    ("GET", "/readers/{code}"): STAFF,
    ("GET", "/loans/preview"): STAFF,
    ("POST", "/loans"): STAFF,
    ("GET", "/copies/{no}/loan"): STAFF,
    ("PUT", "/loans/{id}/return"): STAFF,
    ("GET", "/titles"): ANYONE,
    ("GET", "/titles/{id}"): ANYONE,
    ("GET", "/me/requests/preview"): READER,
    ("POST", "/me/requests"): READER,
    ("GET", "/me/requests"): READER,
    ("GET", "/requests"): STAFF,
    ("GET", "/requests/{id}"): STAFF,
    ("PUT", "/requests/{id}/items/{no}"): STAFF,
    ("PUT", "/requests/{id}/cancel"): STAFF,
}
ACCOUNTS = {
    "SV001": {ANYONE, LOGGED_IN, READER},
    "TV001": {ANYONE, LOGGED_IN, STAFF},
    "TV002": {ANYONE, LOGGED_IN, READER, STAFF},
}
REFUSAL = {READER: "READER_ONLY", STAFF: "STAFF_ONLY"}


EXAMPLES = {"code": "SV001", "no": "TK000304", "id": 9}


def call(client, method, path):
    return client.request(method, "/api/v1" + path.format(**EXAMPLES))


def test_every_endpoint_has_a_line_in_the_table_of_roles(client):
    """Endpoint thêm sau này mà chưa nói ai được gọi thì test này đỏ."""
    paths = client.app.openapi()["paths"]
    real = {(method.upper(), path.removeprefix("/api/v1")) for path in paths for method in paths[path]}
    assert real == set(WHO_MAY_CALL)


def test_a_stranger_gets_only_what_is_open_to_anyone(client):
    """FR-13: chưa đăng nhập thì chỉ tra cứu và đăng nhập được."""
    for (method, path), role in WHO_MAY_CALL.items():
        status = call(client, method, path).status_code
        assert (status == 401) == (role != ANYONE), (method, path, status)


@pytest.mark.parametrize("code", ACCOUNTS)
def test_each_account_reaches_only_what_its_roles_allow(log_in, code):
    """AC-16, UC-07 nhánh 3a: sai vai trò thì bị từ chối, câu trả lời không lẫn dữ liệu nào."""
    for (method, path), role in WHO_MAY_CALL.items():
        answer = call(log_in(code), method, path)
        if role in ACCOUNTS[code]:
            assert answer.status_code not in (401, 403), (method, path)
        else:
            assert answer.status_code == 403, (method, path)
            assert set(answer.json()) == {"error"}
            assert answer.json()["error"]["code"] == REFUSAL[role]
