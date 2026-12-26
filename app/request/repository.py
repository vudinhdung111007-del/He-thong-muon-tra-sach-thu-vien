"""Chỗ duy nhất đọc và ghi bảng borrow_request, request_item."""

from abc import ABC, abstractmethod

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.account.models import Reader
from app.catalog.models import Copy, Title
from app.request.models import UNFINISHED, BorrowRequest, ItemResult, RequestItem


class RequestRepository(ABC):
    """lock=True thì giữ các phiếu tìm được cùng mọi dòng tài liệu của chúng đến hết transaction."""

    @abstractmethod
    def get(self, request_id: int, *, lock: bool = False) -> BorrowRequest | None: ...

    @abstractmethod
    def unfinished(self, reader: str | None = None, *, lock: bool = False) -> list[BorrowRequest]:
        """Các phiếu đang xử lý hoặc sẵn sàng nhận, gửi trước đứng trước. Không nêu bạn đọc: của mọi người."""

    @abstractmethod
    def of_reader(self, reader: str) -> list[BorrowRequest]:
        """Mọi phiếu của một bạn đọc, phiếu mới đứng trước."""

    @abstractmethod
    def holding(self, copy_no: str) -> BorrowRequest | None:
        """Phiếu chưa xong đang giữ chỗ bản này."""

    @abstractmethod
    def add(self, request: BorrowRequest) -> None:
        """Lưu phiếu mới và điền request_id cho nó."""


class SqlRequestRepository(RequestRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, request_id: int, *, lock: bool = False) -> BorrowRequest | None:
        found = self._read(select(BorrowRequest).where(BorrowRequest.request_id == request_id), lock)
        return found[0] if found else None

    def unfinished(self, reader: str | None = None, *, lock: bool = False) -> list[BorrowRequest]:
        query = select(BorrowRequest).where(BorrowRequest.status.in_(UNFINISHED))
        if reader is not None:
            query = query.where(BorrowRequest.reader_code == reader)
        return self._read(query.order_by(BorrowRequest.requested_at, BorrowRequest.request_id), lock)

    def of_reader(self, reader: str) -> list[BorrowRequest]:
        query = select(BorrowRequest).where(BorrowRequest.reader_code == reader)
        newest_first = query.order_by(BorrowRequest.requested_at.desc(), BorrowRequest.request_id.desc())
        return self._read(newest_first, lock=False)

    def holding(self, copy_no: str) -> BorrowRequest | None:
        query = (
            select(BorrowRequest)
            .join(BorrowRequest.items)
            .where(
                RequestItem.accession_no == copy_no,
                RequestItem.result == ItemResult.PICKED,
                BorrowRequest.status.in_(UNFINISHED),
            )
        )
        return self._session.scalars(query).one_or_none()

    def add(self, request: BorrowRequest) -> None:
        self._session.add(request)
        self._session.flush()  # gửi INSERT ngay để có request_id

    def _read(self, query: Select, lock: bool) -> list[BorrowRequest]:
        if lock:
            # Một câu lệnh đọc và khóa cả phiếu lẫn các dòng của nó, rồi lấy đúng số liệu vừa khóa được.
            query = query.options(joinedload(BorrowRequest.items)).with_for_update()
            query = query.execution_options(populate_existing=True)
        else:
            # Chỉ để xem: lấy luôn bạn đọc, nhan đề, tác giả bằng vài câu SQL, thay vì hỏi lại cho từng dòng.
            copies = selectinload(BorrowRequest.items).joinedload(RequestItem.copy)
            query = query.options(
                joinedload(BorrowRequest.reader).joinedload(Reader.account),
                copies.joinedload(Copy.title).selectinload(Title.terms),
            )
        return list(self._session.scalars(query).unique())
