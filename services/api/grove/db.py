import os
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def active_request() -> str | None:
    return request_id.get()


def uid():
    return uuid4().hex


def now():
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Record(Base):
    __abstract__ = True
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Tenant(Record):
    __tablename__ = "tenants"
    name: Mapped[str] = mapped_column(String(160))
    state_code: Mapped[str] = mapped_column(String(2), default="36")
    gstin: Mapped[str | None] = mapped_column(String(15))
    sequence: Mapped[int] = mapped_column(BigInteger, default=0)
    locked_through: Mapped[str] = mapped_column(String(10), default="0000-00-00")


class User(Record):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(120))
    disabled: Mapped[bool] = mapped_column(default=False)


class Membership(Record):
    __tablename__ = "memberships"
    store_ids: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))


class LoginSession(Record):
    __tablename__ = "sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int] = mapped_column(Integer)


class TenantRecord(Record):
    __abstract__ = True
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)


class Store(TenantRecord):
    __tablename__ = "stores"
    __table_args__ = (Index("uq_store_tenant_id", "tenant_id", "id", unique=True),)
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str] = mapped_column(Text, default="")


class Organization(TenantRecord):
    __tablename__ = "organizations"
    __table_args__ = (UniqueConstraint("tenant_id"),)
    name: Mapped[str] = mapped_column(String(160))
    revision: Mapped[int] = mapped_column(Integer, default=1)


class Device(TenantRecord):
    __tablename__ = "devices"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "store_id"], ["stores.tenant_id", "stores.id"]),
        UniqueConstraint("tenant_id", "id"),
        Index("ix_devices_page", "tenant_id", "created_at", "id"),
    )
    store_id: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(80))
    registered_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    revoked_at: Mapped[int | None] = mapped_column(BigInteger)


class ServiceCredential(TenantRecord):
    __tablename__ = "service_credentials"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "device_id"], ["devices.tenant_id", "devices.id"]),
        CheckConstraint("scope='store:read'"),
        CheckConstraint(
            "(phase='revoked' AND token_hash IS NULL) OR (phase IN ('pairing','active') AND token_hash IS NOT NULL)"
        ),
    )
    device_id: Mapped[str] = mapped_column(String(32), unique=True)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    phase: Mapped[str] = mapped_column(String(12))
    scope: Mapped[str] = mapped_column(String(30))
    expires_at: Mapped[int] = mapped_column(BigInteger)
    generation: Mapped[int] = mapped_column(Integer)


class ProvisionAction(Record):
    __tablename__ = "provision_actions"
    tenant_id: Mapped[str | None] = mapped_column(ForeignKey("tenants.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[str] = mapped_column(String(32))


class Invitation(TenantRecord):
    __tablename__ = "invitations"
    store_ids: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    email: Mapped[str] = mapped_column(String(254))
    role: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int]
    accepted: Mapped[bool] = mapped_column(default=False)


class Product(TenantRecord):
    __tablename__ = "products"
    track_cost: Mapped[bool] = mapped_column(default=False)
    cess_bps: Mapped[int] = mapped_column(default=0)
    reverse_charge: Mapped[bool] = mapped_column(default=False)
    tax_inclusive: Mapped[bool] = mapped_column(default=False)
    __table_args__ = (
        UniqueConstraint("tenant_id", "sku"),
        Index("uq_product_barcode", "tenant_id", "barcode", unique=True),
    )
    category: Mapped[str] = mapped_column(String(80), default="")
    variant_group: Mapped[str] = mapped_column(String(80), default="")
    variant: Mapped[str] = mapped_column(String(80), default="")
    barcode: Mapped[str | None] = mapped_column(String(64))
    pack_unit: Mapped[str] = mapped_column(String(12), default="")
    pack_size: Mapped[object] = mapped_column(Numeric(12, 3), default=1)
    batch_tracking: Mapped[bool] = mapped_column(default=False)
    sku: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200))
    price_minor: Mapped[int] = mapped_column(BigInteger)
    tax_bps: Mapped[int] = mapped_column(default=0)
    hsn: Mapped[str] = mapped_column(String(8), default="")
    unit: Mapped[str] = mapped_column(String(12), default="unit")
    reorder_level: Mapped[int] = mapped_column(default=5)
    active: Mapped[bool] = mapped_column(default=True)


class Stock(TenantRecord):
    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_store_lot", "tenant_id", "product_id", "batch", "store_id"),)
    batch: Mapped[str | None] = mapped_column(String(64))
    expires_on: Mapped[str | None] = mapped_column(String(10))
    value_minor: Mapped[int | None] = mapped_column(BigInteger)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id"), index=True)
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"), index=True)
    quantity: Mapped[object] = mapped_column(Numeric(18, 3))
    reason: Mapped[str] = mapped_column(String(160))
    reference: Mapped[str] = mapped_column(String(80), default="")


class Customer(TenantRecord):
    __tablename__ = "customers"
    name: Mapped[str] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(254), default="")
    tags: Mapped[str] = mapped_column(String(500), default="")


class Consent(TenantRecord):
    __tablename__ = "consents"
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    purpose: Mapped[str] = mapped_column(String(30))
    granted: Mapped[bool]
    policy_version: Mapped[str] = mapped_column(String(30))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class Invoice(TenantRecord):
    __tablename__ = "invoices"
    __table_args__ = (
        UniqueConstraint("tenant_id", "number"),
        UniqueConstraint("tenant_id", "idempotency_key"),
    )
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"))
    number: Mapped[str] = mapped_column(String(16))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)
    total_minor: Mapped[int] = mapped_column(BigInteger)
    tax_minor: Mapped[int] = mapped_column(BigInteger)
    subtotal_minor: Mapped[int] = mapped_column(BigInteger)
    payment_status: Mapped[str] = mapped_column(String(30))
    refunded_minor: Mapped[int] = mapped_column(BigInteger, default=0)
    receipt_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    receipt_expires: Mapped[int]
    claimed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    revoked: Mapped[bool] = mapped_column(default=False)


class Refund(TenantRecord):
    __tablename__ = "refunds"
    __table_args__ = (UniqueConstraint("tenant_id", "request_key"),)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(500))
    request_key: Mapped[str] = mapped_column(String(100))
    restock: Mapped[bool]
    lines: Mapped[list | None] = mapped_column(JSON)
    request_hash: Mapped[str | None] = mapped_column(String(64))


class Journal(TenantRecord):
    __tablename__ = "journals"
    __table_args__ = (UniqueConstraint("tenant_id", "source"),)
    source: Mapped[str] = mapped_column(String(100))
    lines: Mapped[list] = mapped_column(JSON)
    currency: Mapped[str] = mapped_column(String(3), default="INR")


class Points(TenantRecord):
    __tablename__ = "points"
    __table_args__ = (UniqueConstraint("tenant_id", "source"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    delta: Mapped[int]
    source: Mapped[str] = mapped_column(String(100))


class Campaign(TenantRecord):
    scheduled_at: Mapped[int | None] = mapped_column(BigInteger)
    recipient_cap: Mapped[int] = mapped_column(Integer, default=1000)
    __tablename__ = "campaigns"
    audience: Mapped[str] = mapped_column(String(20), default="all")
    title: Mapped[str] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(String(1000))
    channel: Mapped[str] = mapped_column(String(20), default="local")
    status: Mapped[str] = mapped_column(String(30), default="draft")


class Outbox(TenantRecord):
    __tablename__ = "outbox"
    request_id: Mapped[str | None] = mapped_column(String(24), default=active_request)
    __table_args__ = (UniqueConstraint("tenant_id", "dedup_key"),)
    topic: Mapped[str] = mapped_column(String(80))
    payload: Mapped[dict] = mapped_column(JSON)
    dedup_key: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(30), default="pending")
    attempts: Mapped[int] = mapped_column(default=0)


class WalletReceipt(Record):
    __tablename__ = "wallet_receipts"
    __table_args__ = (UniqueConstraint("user_id", "invoice_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"))
    merchant: Mapped[str] = mapped_column(String(200))
    purchased_on: Mapped[str] = mapped_column(String(10))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    category: Mapped[str] = mapped_column(String(60), default="Other")
    notes: Mapped[str] = mapped_column(String(2000), default="")
    warranty_items: Mapped[list] = mapped_column(JSON, default=list)
    warranty_until: Mapped[str | None] = mapped_column(String(10))
    return_until: Mapped[str | None] = mapped_column(String(10))
    provenance: Mapped[str] = mapped_column(String(30), default="manual")


class Budget(Record):
    __tablename__ = "budgets"
    __table_args__ = (UniqueConstraint("user_id", "month", "category", "currency"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    month: Mapped[str] = mapped_column(String(7))
    category: Mapped[str] = mapped_column(String(60))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    limit_minor: Mapped[int] = mapped_column(BigInteger)


class Share(Record):
    __tablename__ = "shares"
    __table_args__ = (UniqueConstraint("receipt_id", "recipient_id"),)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    revoked: Mapped[bool] = mapped_column(default=False)


class Document(Record):
    attempts: Mapped[int] = mapped_column(default=0)
    next_retry_at: Mapped[int | None] = mapped_column(BigInteger)
    __table_args__ = (Index("ix_documents_retry", "state", "next_retry_at", "created_at"),)
    storage_digest: Mapped[str | None] = mapped_column(String(64))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    __tablename__ = "documents"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    checksum: Mapped[str] = mapped_column(String(64))
    mime: Mapped[str] = mapped_column(String(30))
    state: Mapped[str] = mapped_column(String(30), default="pending")
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class PrivacyRequest(Record):
    __tablename__ = "privacy_requests"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(80), default="review_pending")


class Correction(TenantRecord):
    __tablename__ = "corrections"
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    buyer_gstin: Mapped[str] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(40), default="merchant_review_required")


class Supplier(TenantRecord):
    __tablename__ = "suppliers"
    name: Mapped[str] = mapped_column(String(150))
    contact: Mapped[str] = mapped_column(String(254), default="")


class Purchase(TenantRecord):
    __tablename__ = "purchases"
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"))
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"))
    lines: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="draft")


class VerticalRecord(TenantRecord):
    __tablename__ = "vertical_records"
    kind: Mapped[str] = mapped_column(String(30))
    reference: Mapped[str] = mapped_column(String(100))
    details: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(30), default="open")


class Audit(TenantRecord):
    __tablename__ = "audit_events"
    request_id: Mapped[str | None] = mapped_column(String(24), default=active_request)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(80))
    resource_id: Mapped[str] = mapped_column(String(100))


def make_engine(url):
    db = create_engine(
        url,
        connect_args={"check_same_thread": False, "timeout": 30}
        if url.startswith("sqlite")
        else {},
        pool_pre_ping=True,
    )
    if url.startswith("sqlite"):

        @event.listens_for(db, "connect")
        def configure(connection, _):
            connection.isolation_level = None
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA journal_mode=WAL")

        @event.listens_for(db, "begin")
        def begin(connection):
            connection.exec_driver_sql("BEGIN IMMEDIATE")

    return db


engine = make_engine(os.getenv("DATABASE_URL", "sqlite:///./grove.db"))
Session = sessionmaker(engine, expire_on_commit=False)


class SandboxPayment(TenantRecord):
    __tablename__ = "sandbox_payments"
    __table_args__ = (UniqueConstraint("tenant_id", "request_key"),)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"))
    request_key: Mapped[str] = mapped_column(String(100))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(30), default="sandbox_pending")
    event_hash: Mapped[str | None] = mapped_column(String(64))


class ProviderEvent(TenantRecord):
    __tablename__ = "provider_events"
    __table_args__ = (UniqueConstraint("provider", "event_hash"),)
    provider: Mapped[str] = mapped_column(String(30))
    event_hash: Mapped[str] = mapped_column(String(64))
    payload_hash: Mapped[str] = mapped_column(String(64))
    payment_id: Mapped[str] = mapped_column(ForeignKey("sandbox_payments.id"))
    outcome: Mapped[str] = mapped_column(String(32))


class RefundEvent(TenantRecord):
    __tablename__ = "refund_events"
    __table_args__ = (UniqueConstraint("refund_id", "state"),)
    refund_id: Mapped[str] = mapped_column(ForeignKey("refunds.id"))
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    state: Mapped[str] = mapped_column(String(32))
    reference: Mapped[str | None] = mapped_column(String(100))


class DocumentImport(Record):
    __tablename__ = "document_imports"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), unique=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))


class BankEntry(TenantRecord):
    __tablename__ = "bank_entries"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_key"),
        UniqueConstraint("tenant_id", "reference"),
    )
    invoice_id: Mapped[str] = mapped_column(ForeignKey("invoices.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    reference: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(16))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    fee_minor: Mapped[int] = mapped_column(BigInteger)
    request_key: Mapped[str] = mapped_column(String(100))


class AccountSecurity(Record):
    __tablename__ = "account_security"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True)
    encrypted_seed: Mapped[str | None] = mapped_column(Text)
    enrollment_expires: Mapped[int | None] = mapped_column(BigInteger)
    last_step: Mapped[int | None] = mapped_column(BigInteger)
    backup_hashes: Mapped[list] = mapped_column(JSON, default=list)
    recovery_hash: Mapped[str | None] = mapped_column(String(64))
    recovery_expires: Mapped[int | None] = mapped_column(BigInteger)


class Reminder(Record):
    __tablename__ = "reminders"
    __table_args__ = (UniqueConstraint("user_id", "receipt_id", "kind"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"))
    kind: Mapped[str] = mapped_column(String(16))
    timezone: Mapped[str] = mapped_column(String(64))
    days_before: Mapped[int] = mapped_column(Integer)


class SplitPlan(Record):
    __tablename__ = "split_plans"
    __table_args__ = (UniqueConstraint("user_id", "request_key"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"), index=True)
    request_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))
    amount_minor: Mapped[int] = mapped_column(BigInteger)
    obligations: Mapped[list] = mapped_column(JSON)


class SplitEvent(Record):
    __tablename__ = "split_events"
    __table_args__ = (UniqueConstraint("user_id", "request_key"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    plan_id: Mapped[str] = mapped_column(ForeignKey("split_plans.id"), index=True)
    request_key: Mapped[str] = mapped_column(String(100))
    participant: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(16))


class WalletProfile(Record):
    __tablename__ = "wallet_profiles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"), unique=True)
    revision: Mapped[int] = mapped_column(Integer)
    tags: Mapped[list] = mapped_column(JSON)
    items: Mapped[list] = mapped_column(JSON)
    proofs: Mapped[list] = mapped_column(JSON)
    returned_on: Mapped[str | None] = mapped_column(String(10))


class CareRecord(Record):
    __tablename__ = "care_records"
    __table_args__ = (UniqueConstraint("user_id", "request_key"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_id: Mapped[str | None] = mapped_column(ForeignKey("wallet_receipts.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int] = mapped_column(Integer)
    details: Mapped[dict] = mapped_column(JSON)
    request_key: Mapped[str] = mapped_column(String(100))
    request_hash: Mapped[str] = mapped_column(String(64))


class DeliveryClock(Record):
    """Time and opaque identity only. The worker has no need for private payloads."""

    __tablename__ = "delivery_clock"
    due_at: Mapped[int] = mapped_column(BigInteger)
    delivered_at: Mapped[int | None] = mapped_column(BigInteger)


class WalletAlert(Record):
    __tablename__ = "wallet_alerts"
    __table_args__ = (UniqueConstraint("user_id", "kind", "resource_id"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    clock_id: Mapped[str] = mapped_column(ForeignKey("delivery_clock.id"), unique=True)
    kind: Mapped[str] = mapped_column(String(24))
    resource_id: Mapped[str] = mapped_column(String(32))
    deadline: Mapped[str] = mapped_column(String(10))
    timezone: Mapped[str] = mapped_column(String(64))
    opened_at: Mapped[int | None] = mapped_column(BigInteger)


class PrivateAction(Record):
    __tablename__ = "private_actions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(48))
    resource_id: Mapped[str] = mapped_column(String(32))
    request_id: Mapped[str | None] = mapped_column(String(24), default=active_request)


class CustomerEvent(TenantRecord):
    """Private, append-only support and messaging history, never an external dispatch."""

    __tablename__ = "customer_events"
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    resource_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    data: Mapped[dict] = mapped_column(JSON)


class SponsoredOffer(TenantRecord):
    __tablename__ = "sponsored_offers"
    sponsor: Mapped[str] = mapped_column(String(60))
    terms: Mapped[str] = mapped_column(String(180))
    through: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(12))
    served: Mapped[int] = mapped_column(BigInteger, default=0)
    referred: Mapped[int] = mapped_column(BigInteger, default=0)


class RewardLink(TenantRecord):
    sponsored_day: Mapped[str | None] = mapped_column(String(10))
    __tablename__ = "reward_links"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), unique=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    expires: Mapped[int] = mapped_column(BigInteger)


class Conversation(TenantRecord):
    __tablename__ = "conversations"
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    subject: Mapped[str] = mapped_column(String(120))
    assignee: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    closed: Mapped[bool] = mapped_column(default=False)


class CampaignReview(TenantRecord):
    __tablename__ = "campaign_reviews"
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id"), unique=True)
    reviewer: Mapped[str] = mapped_column(ForeignKey("users.id"))
    budget_minor: Mapped[int] = mapped_column(BigInteger)
    unit_minor: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)


class LocalDelivery(TenantRecord):
    __tablename__ = "local_deliveries"
    __table_args__ = (UniqueConstraint("tenant_id", "dedup"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    campaign_id: Mapped[str | None] = mapped_column(ForeignKey("campaigns.id"), index=True)
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"))
    consent_id: Mapped[str] = mapped_column(ForeignKey("consents.id"))
    channel: Mapped[str] = mapped_column(String(20))
    dedup: Mapped[str] = mapped_column(String(128))
    state: Mapped[str] = mapped_column(String(20))
    attempts: Mapped[int] = mapped_column(default=0)
    finished_at: Mapped[int | None] = mapped_column(BigInteger)


class WorkTick(Record):
    """Opaque routing IDs, no recipient or payload. Scoped data is read after the tenant lock."""

    __tablename__ = "work_ticks"
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"))
    delivery_id: Mapped[str] = mapped_column(ForeignKey("local_deliveries.id"), unique=True)
    due_at: Mapped[int] = mapped_column(BigInteger, index=True)


class IntegrationStatus(TenantRecord):
    __tablename__ = "integration_status"
    __table_args__ = (UniqueConstraint("tenant_id", "provider"),)
    provider: Mapped[str] = mapped_column(String(40))
    state: Mapped[str] = mapped_column(String(20))
    last_sync: Mapped[int | None] = mapped_column(BigInteger)
    version: Mapped[int] = mapped_column(default=1)


class ContactChannel(TenantRecord):
    __tablename__ = "contact_channels"
    __table_args__ = (UniqueConstraint("customer_id", "kind"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    address: Mapped[str] = mapped_column(String(254))


class ExpenseRule(Record):
    __tablename__ = "expense_rules"
    __table_args__ = (UniqueConstraint("user_id", "merchant_key", "currency"),)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    merchant_key: Mapped[str] = mapped_column(String(600))
    merchant: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3))
    category: Mapped[str] = mapped_column(String(60))


class ExpenseAllocation(Record):
    __tablename__ = "expense_allocations"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"), unique=True)
    net_minor: Mapped[int] = mapped_column(BigInteger)
    mode: Mapped[str] = mapped_column(String(16))
    item_digest: Mapped[str | None] = mapped_column(String(64))
    parts: Mapped[list] = mapped_column(JSON)


class WalletMember(Record):
    __tablename__ = "wallet_members"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    group_name: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(60))
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    expires_at: Mapped[int] = mapped_column(BigInteger)
    state: Mapped[str] = mapped_column(String(12))


class WalletGrant(Record):
    __tablename__ = "wallet_grants"
    __table_args__ = (UniqueConstraint("member_id", "receipt_id"),)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    member_id: Mapped[str] = mapped_column(ForeignKey("wallet_members.id"))
    receipt_id: Mapped[str] = mapped_column(ForeignKey("wallet_receipts.id"))
    snapshot: Mapped[dict] = mapped_column(JSON)


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"
    bucket_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    window_epoch: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
