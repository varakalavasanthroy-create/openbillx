"""Append-only receipts, transfer events and reconciled stock counts."""

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import TenantRecord


class InventoryEvent(TenantRecord):
    __tablename__ = "inventory_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_key"),
        Index("ix_inventory_events_kind", "tenant_id", "kind", "created_at"),
    )

    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    resource_id: Mapped[str] = mapped_column(String(32), index=True)
    request_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSON)
