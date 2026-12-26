"""Gõ không dấu vẫn tìm ra (UC-02): đưa chữ về dạng đem so được."""

import unicodedata

import pytest

from app.text import fold


@pytest.mark.parametrize(
    ("text", "folded"),
    [
        ("Hướng đối tượng", "huong doi tuong"),
        ("ĐIỆN TỬ", "dien tu"),
        ("Đỗ Khánh Linh", "do khanh linh"),
        ("UML 2.5, C++", "uml 2.5, c++"),
    ],
)
def test_case_and_accents_disappear(text, folded):
    assert fold(text) == folded


def test_letters_typed_on_a_mac_are_the_same_letters():
    """macOS có khi gửi chữ và dấu thành hai ký tự rời."""
    assert fold(unicodedata.normalize("NFD", "cơ sở dữ liệu")) == "co so du lieu"
