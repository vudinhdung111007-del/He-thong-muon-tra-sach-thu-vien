"""Phiếu yêu cầu (BM.01) và từng tài liệu trong phiếu."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.account.models import Reader
from app.catalog.models import Copy, CopyStatus
from app.database import Base


class RequestStatus(StrEnum):
    PROCESSING = "processing"  # đang xử lý
    READY = "ready"  # sẵn sàng nhận
    CLOSED = "closed"
    CANCELLED = "cancelled"


UNFINISHED = (RequestStatus.PROCESSING, RequestStatus.READY)


class ItemResult(StrEnum):
    SEARCHING = "searching"  # đang tìm
    PICKED = "picked"  # đã lấy
    NOT_FOUND = "not_found"


class BorrowRequest(Base):
    __tablename__ = "borrow_request"
    __table_args__ = (
        CheckConstraint("status IN ('processing', 'ready', 'closed', 'cancelled')", name="status"),
        Index("ix_queue", "status", "requested_at"),
    )

    request_id: Mapped[int] = mapped_column(primary_key=True)
    reader_code: Mapped[str] = mapped_column(String(20), ForeignKey(Reader.user_code))
    requested_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(12), server_default=RequestStatus.PROCESSING)

    reader: Mapped[Reader] = relationship()
    items: Mapped[list["RequestItem"]] = relationship(order_by="RequestItem.accession_no")

    @property
    def picked(self) -> list["RequestItem"]:
        """Các tài liệu đã lấy ra quầy, giữ chỗ cho bạn đọc."""
        return [item for item in self.items if item.result == ItemResult.PICKED]

    @property
    def awaited(self) -> list["RequestItem"]:
        """Các tài liệu bạn đọc còn chờ: đang tìm, hoặc đã lấy."""
        return [item for item in self.items if item.result != ItemResult.NOT_FOUND]

    def item(self, copy_no: str) -> "RequestItem | None":
        return next((item for item in self.items if item.accession_no == copy_no), None)

    def record(self, copy_no: str, result: ItemResult) -> None:
        """CBTV ghi kết quả một tài liệu. Đủ kết quả thì phiếu tự đi tiếp theo SM-2."""
        item = self.item(copy_no)
        if item is None or item.result != ItemResult.SEARCHING:
            raise RuntimeError(f"phiếu {self.request_id}: bản {copy_no} không phải đang tìm")
        if result == ItemResult.PICKED:
            item.copy.hold()
        item.result = result
        if all(each.result != ItemResult.SEARCHING for each in self.items):
            self.status = RequestStatus.READY if self.picked else RequestStatus.CLOSED

    def close(self) -> None:
        """Bạn đọc đã đến nhận: bản nào không ghi mượn thì hủy giữ chỗ."""
        self._finish(RequestStatus.CLOSED)

    def cancel(self) -> None:
        """Bạn đọc không đến nhận: mọi bản đang giữ chỗ trở về sẵn sàng."""
        self._finish(RequestStatus.CANCELLED)

    def _finish(self, after: RequestStatus) -> None:
        if self.status != RequestStatus.READY:
            raise RuntimeError(f"phiếu {self.request_id}: SM-2 không cho đi từ {self.status} sang {after}")
        for item in self.picked:
            if item.copy.status == CopyStatus.HELD:
                item.copy.release()
        self.status = after


class RequestItem(Base):
    __tablename__ = "request_item"
    __table_args__ = (CheckConstraint("result IN ('searching', 'picked', 'not_found')", name="result"),)

    request_id: Mapped[int] = mapped_column(ForeignKey(BorrowRequest.request_id), primary_key=True)
    accession_no: Mapped[str] = mapped_column(String(20), ForeignKey(Copy.accession_no), primary_key=True)
    result: Mapped[str] = mapped_column(String(12), server_default=ItemResult.SEARCHING)

    copy: Mapped[Copy] = relationship()
