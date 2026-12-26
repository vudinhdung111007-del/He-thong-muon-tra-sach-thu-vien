"""Đưa chữ về dạng đem so được: chữ thường, không dấu. Gõ "huong doi tuong" cũng ra "hướng đối tượng"."""

import unicodedata


def fold(text: str) -> str:
    # NFD tách "ướ" thành chữ cái và dấu rời nhau; riêng "đ" là một chữ cái khác hẳn nên phải tự đổi.
    letters = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(letter for letter in letters if not unicodedata.combining(letter))
