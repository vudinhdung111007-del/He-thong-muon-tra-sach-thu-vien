"""NFR-03: mật khẩu chỉ lưu dạng băm."""

import pytest

from app.account.passwords import hash_password, password_matches


def test_only_the_right_password_matches():
    stored = hash_password("mật khẩu đúng")
    assert password_matches("mật khẩu đúng", stored)
    assert not password_matches("mật khẩu sai", stored)


def test_hash_hides_the_password_and_differs_each_time():
    first, second = hash_password("thuvien123"), hash_password("thuvien123")
    assert first != second  # salt khác nhau, hai người trùng mật khẩu cũng không lộ
    assert "thuvien123" not in first
    assert len(first) <= 255  # vừa cột password_hash


@pytest.mark.parametrize("broken", ["", "chua-dat", "scrypt$16384$8$5$khong-phai-base64", "md5$abc"])
def test_unreadable_hash_never_lets_anyone_in(broken):
    assert not password_matches("thuvien123", broken)
