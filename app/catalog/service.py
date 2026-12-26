"""Catalog Service: tra cứu tài liệu (UC-02)."""

import re
from dataclasses import dataclass

from app.catalog.models import Copy, CopyStatus, SearchBy, Title
from app.catalog.repository import CatalogRepository
from app.errors import NotFoundError, Problem
from app.rules import LendingRules
from app.text import fold

MAX_SHOWN = 50  # nhan đề mỗi lần tìm; nhiều hơn thì người dùng gõ thêm từ


@dataclass(frozen=True)
class CopyOnShelf:
    """problem là None thì mượn về được ngay."""

    copy: Copy
    problem: Problem | None


@dataclass(frozen=True)
class TitleOnShelf:
    title: Title
    copies: list[CopyOnShelf]

    @property
    def available(self) -> int:
        """Số bản sẵn sàng, tức là số bản mượn về được ngay."""
        return sum(each.problem is None for each in self.copies)

    @property
    def read_only(self) -> bool:
        """Mọi bản đang ở trên giá mà vẫn không mượn về được: dấu đỏ, báo, tạp chí (BR-04)."""
        on_shelf = (each.problem and each.copy.status == CopyStatus.AVAILABLE for each in self.copies)
        return bool(self.copies) and all(on_shelf)


@dataclass(frozen=True)
class SearchResult:
    total: int
    titles: list[TitleOnShelf]


class CatalogService:
    def __init__(self, catalog: CatalogRepository, rules: LendingRules) -> None:
        self._catalog = catalog
        self._rules = rules

    def search(self, by: SearchBy, text: str) -> SearchResult:
        """Không có kết quả vẫn trả về bình thường, total là 0 (nhánh 2a)."""
        words = _words(by, text)
        if not words:
            return SearchResult(0, [])
        total, titles = self._catalog.search(by, words, MAX_SHOWN)
        return SearchResult(total, [self._on_shelf(title) for title in titles])

    def open(self, title_id: int) -> TitleOnShelf:
        title = self._catalog.title(title_id)
        if title is None:
            raise NotFoundError(Problem("TITLE_NOT_FOUND", f"Không có nhan đề số {title_id}. Hãy tìm lại."))
        return self._on_shelf(title)

    def _on_shelf(self, title: Title) -> TitleOnShelf:
        return TitleOnShelf(title, [CopyOnShelf(c, self._rules.copy_problem(c)) for c in title.copies])


def _words(by: SearchBy, text: str) -> list[str]:
    """Đưa chữ người dùng gõ về đúng dạng CatalogRepository.search() cần."""
    if by == SearchBy.ISBN:
        whole = re.sub(r"[\s-]", "", text).upper()  # trên bìa in là 978-0-201-63361-0
    elif by in (SearchBy.DDC, SearchBy.COURSE):
        whole = fold(text).strip()
    else:
        return [word for word in re.split(r"[\s,;]+", fold(text)) if word]
    return [whole] if whole else []
