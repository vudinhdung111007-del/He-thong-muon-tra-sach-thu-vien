"""Catalog API: hai endpoint tra cứu (UC-02). Ai cũng gọi được, không cần đăng nhập."""

from typing import Annotated, Self

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from app.api_errors import ProblemOut, errors
from app.catalog.models import SearchBy
from app.catalog.service import TitleOnShelf
from app.deps import RowId, Services

router = APIRouter(prefix="/titles", tags=["Tra cứu"], responses=errors(422))

Typed = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class TitleOut(BaseModel):
    title_id: int
    name: str
    authors: list[str] = Field(description="xếp theo bảng chữ cái")
    type_code: str
    type_name: str
    available: int = Field(description="số bản mượn về được ngay")
    read_only: bool = Field(description="true: mọi bản chỉ đọc tại chỗ")

    @classmethod
    def of(cls, found: TitleOnShelf, **more) -> Self:
        title = found.title
        return cls(
            title_id=title.title_id,
            name=title.name,
            authors=title.authors,
            type_code=title.type_code,
            type_name=title.type.name,
            available=found.available,
            read_only=found.read_only,
            **more,
        )


class SearchOut(BaseModel):
    total: int = Field(description="số nhan đề khớp, có thể nhiều hơn số nhan đề trả về")
    titles: list[TitleOut] = Field(description="nhiều nhất 50 nhan đề, xếp theo tên")


class CopyOut(BaseModel):
    accession_no: str
    status: str
    problem: ProblemOut | None = Field(description="null là thêm được vào phiếu")


class TitleDetailOut(TitleOut):
    publisher: str | None
    publish_place: str | None
    publish_year: int | None
    isbn: str | None
    ddc: str
    cutter: str
    copies: list[CopyOut]


@router.get("", summary="Tìm nhan đề, kèm số bản sẵn sàng")
def search(by: SearchBy, q: Annotated[Typed, Query()], services: Services) -> SearchOut:
    with services.catalog() as service:
        result = service.search(by, q)
        return SearchOut(total=result.total, titles=[TitleOut.of(found) for found in result.titles])


@router.get("/{id}", summary="Một nhan đề và trạng thái từng bản", responses=errors(404))
def open_title(title_id: RowId, services: Services) -> TitleDetailOut:
    with services.catalog() as service:
        found = service.open(title_id)
        title = found.title
        return TitleDetailOut.of(
            found,
            publisher=title.publisher,
            publish_place=title.publish_place,
            publish_year=title.publish_year,
            isbn=title.isbn,
            ddc=title.ddc,
            cutter=title.cutter,
            copies=[
                CopyOut(
                    accession_no=each.copy.accession_no,
                    status=each.copy.status,
                    problem=ProblemOut.of(each.problem),
                )
                for each in found.copies
            ],
        )
