"""Chỗ duy nhất đọc và ghi bảng title, search_term, copy."""

from abc import ABC, abstractmethod
from collections.abc import Iterable

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.catalog.models import Copy, SearchBy, SearchTerm, Title
from app.database import folded


class CatalogRepository(ABC):
    @abstractmethod
    def search(self, by: SearchBy, words: list[str], limit: int) -> tuple[int, list[Title]]:
        """Số nhan đề khớp, và `limit` nhan đề đầu xếp theo tên. words có ít nhất một từ, đã qua fold().

        Nhan đề, tác giả, từ khóa: cùng một giá trị có đủ mọi từ, thứ tự nào cũng được.
        ISBN, mã học phần: đúng bằng từ đó. Kí hiệu phân loại: bắt đầu bằng từ đó.
        """

    @abstractmethod
    def title(self, title_id: int) -> Title | None: ...

    @abstractmethod
    def copies(self, numbers: Iterable[str], *, lock: bool = False) -> dict[str, Copy]:
        """Tra theo số ĐKCB; số nào không có thì vắng mặt trong kết quả. lock=True thì giữ các dòng này."""


class SqlCatalogRepository(CatalogRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def search(self, by: SearchBy, words: list[str], limit: int) -> tuple[int, list[Title]]:
        matching = _matching(by, words)
        total = self._session.scalars(select(func.count()).select_from(Title).where(matching)).one()
        query = (
            select(Title)
            .where(matching)
            .order_by(folded(Title.name), Title.title_id)
            .limit(limit)
            # Lấy luôn loại, tác giả, các bản bằng ba câu SQL, thay vì hỏi lại cho từng nhan đề.
            .options(joinedload(Title.type), selectinload(Title.terms), selectinload(Title.copies))
        )
        return total, list(self._session.scalars(query))

    def title(self, title_id: int) -> Title | None:
        return self._session.get(Title, title_id)

    def copies(self, numbers: Iterable[str], *, lock: bool = False) -> dict[str, Copy]:
        # Luôn khóa theo thứ tự số ĐKCB, để hai quầy không chờ vòng quanh nhau (deadlock).
        query = select(Copy).where(Copy.accession_no.in_(list(numbers))).order_by(Copy.accession_no)
        if lock:
            # populate_existing: lấy số liệu vừa khóa được, không dùng lại bản session đã đọc từ trước.
            query = query.with_for_update().execution_options(populate_existing=True)
        return {copy.accession_no: copy for copy in self._session.scalars(query)}


def _matching(by: SearchBy, words: list[str]) -> ColumnElement[bool]:
    if by == SearchBy.NAME:
        return _has_all(Title.name, words)
    if by == SearchBy.ISBN:
        return Title.isbn == words[0]
    if by == SearchBy.DDC:
        return Title.ddc.startswith(words[0], autoescape=True)
    value = SearchTerm.value
    matching = folded(value) == words[0] if by == SearchBy.COURSE else _has_all(value, words)
    return Title.title_id.in_(select(SearchTerm.title_id).where(SearchTerm.kind == by, matching))


def _has_all(column, words: list[str]) -> ColumnElement[bool]:
    # autoescape: người dùng gõ % hay _ thì đó là ký tự thường, không phải ký tự đại diện của LIKE.
    return and_(*(folded(column).contains(word, autoescape=True) for word in words))
