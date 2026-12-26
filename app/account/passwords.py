"""Băm mật khẩu bằng scrypt có sẵn trong Python (NFR-03).

Chuỗi lưu trong CSDL: scrypt$N$r$p$salt$khóa, đủ để kiểm tra lại mà không cần nhớ tham số ở chỗ khác.
"""

import base64
import hashlib
import hmac
import secrets

# N quyết định lượng bộ nhớ phải tốn cho mỗi lần thử (128 * N * r = 16 MB), p là số lần lặp lại.
COST_N, BLOCK_R, PARALLEL_P = 2**14, 8, 5
SALT_BYTES, KEY_BYTES = 16, 32


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(SALT_BYTES)
    key = _scrypt(password, salt, COST_N, BLOCK_R, PARALLEL_P)
    parts = (COST_N, BLOCK_R, PARALLEL_P, base64.b64encode(salt).decode(), base64.b64encode(key).decode())
    return "scrypt$" + "$".join(map(str, parts))


def password_matches(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        expected = base64.b64decode(key, validate=True)
        actual = _scrypt(password, base64.b64decode(salt, validate=True), int(n), int(r), int(p))
    except ValueError:  # chuỗi hỏng hoặc không đúng định dạng: coi như sai mật khẩu
        return False
    return scheme == "scrypt" and hmac.compare_digest(actual, expected)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=KEY_BYTES)
