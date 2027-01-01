from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .warranty import valid_imei


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(Input):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)


class Register(Credentials):
    name: str = Field(min_length=1, max_length=120)
    business: str | None = Field(
        default=None, min_length=1, max_length=160, pattern=r"^[^\p{Cc}]+$"
    )


class StoreInput(Input):
    name: str = Field(min_length=1, max_length=120)
    address: str = Field(default="", max_length=500)


class ProductInput(Input):
    category: str = Field(default="", max_length=80)
    variant_group: str = Field(default="", max_length=80)
    variant: str = Field(default="", max_length=80)
    barcode: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")
    pack_unit: str = Field(default="", max_length=12)
    pack_size: Decimal = Field(default=Decimal(1), gt=0, max_digits=12, decimal_places=3)
    batch_tracking: bool = False

    @model_validator(mode="after")
    def validate_variant(self):
        if bool(self.variant_group) != bool(self.variant):
            raise ValueError("Specify the variant group and option together")
        if (
            not self.unit
            or (self.pack_unit and self.pack_unit.casefold() == self.unit.casefold())
            or (not self.pack_unit and self.pack_size != 1)
        ):
            raise ValueError("Specify a base unit and a distinct pack unit for conversion")
        return self

    track_cost: bool = False
    tax_inclusive: bool = False
    cess_bps: int = Field(default_factory=int, ge=0, le=10000, strict=True)
    reverse_charge: bool = Field(default_factory=bool, strict=True)
    sku: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    price_minor: int = Field(ge=0, le=100000000)
    tax_bps: int = Field(default=0, ge=0, le=10000)
    hsn: str = Field(default="", pattern=r"^([0-9]{4}|[0-9]{6}|[0-9]{8})?$")
    unit: str = Field(default="unit", max_length=12)
    reorder_level: int = Field(default=5, ge=0, le=2147483647)


class LotFields(Input):
    batch: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")
    expires_on: date | None = None


class StockInput(LotFields):
    input_unit: str | None = Field(default=None, min_length=1, max_length=12)
    unit_cost_minor: int | None = Field(default=None, ge=0, le=100000000)
    store_id: str
    product_id: str
    quantity: Decimal = Field(max_digits=15, decimal_places=3)
    reason: str = Field(min_length=3, max_length=160)


class CatalogQuote(Input):
    price_minor: int = Field(ge=0, le=100000000)
    tax_bps: int = Field(ge=0, le=10000)
    tax_inclusive: bool
    cess_bps: int = Field(default_factory=int, ge=0, le=10000, strict=True)
    reverse_charge: bool = Field(default_factory=bool, strict=True)


class SaleLine(Input):
    serial_numbers: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9._/-]{1,64}$")]] = Field(
        default_factory=list, max_length=100
    )
    imei_numbers: list[str] = Field(default_factory=list, max_length=200)
    warranty_months: int | None = Field(default=None, ge=1, le=240, strict=True)

    batch: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._-]{1,64}$")
    quote: CatalogQuote | None = None
    product_id: str
    quantity: Decimal = Field(gt=0, le=100000, max_digits=9, decimal_places=3)
    discount_minor: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def devices(self):
        if self.serial_numbers or self.imei_numbers:
            if self.quantity != int(self.quantity):
                raise ValueError("Device quantities must be whole units")
            if self.serial_numbers and len(self.serial_numbers) != self.quantity:
                raise ValueError("Provide one serial per unit")
            if self.imei_numbers and len(self.imei_numbers) not in (self.quantity, self.quantity * 2):
                raise ValueError("Provide one or two IMEIs per unit")
        if not all(valid_imei(number) for number in self.imei_numbers):
            raise ValueError("Invalid IMEI")
        return self


STATE_CODE = r"^(0[1-9]|1[0-9]|2[0-4679]|3[0-8]|97)$"


class Sale(Input):
    price_list_id: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")
    coupon: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")
    store_id: str
    customer_id: str | None = None
    lines: list[SaleLine] = Field(min_length=1, max_length=200)
    tender: Literal["cash", "external_pending"] = "cash"
    place_of_supply: str = Field(default="36", pattern=STATE_CODE)

    @model_validator(mode="after")
    def unique_devices(self):
        for field in ("serial_numbers", "imei_numbers"):
            values = [value.casefold() for line in self.lines for value in getattr(line, field)]
            if len(values) != len(set(values)):
                raise ValueError("Duplicate device identifier")
        return self


class ReturnLine(Input):
    product_id: str
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)


class RefundInput(Input):
    reason: str = Field(min_length=3, max_length=500)
    restock: bool = False
    lines: list[ReturnLine] | None = Field(default=None, min_length=1, max_length=200)


class CustomerInput(Input):
    name: str = Field(min_length=1, max_length=120)
    contact: str = Field(default="", max_length=254)
    tags: str = Field(default="", max_length=500)


class ConsentInput(Input):
    customer_id: str
    purpose: Literal["marketing", "receipt_delivery"]
    granted: bool
    policy_version: str = Field(min_length=1, max_length=30)


class CampaignInput(Input):
    scheduled_at: int | None = Field(default=None, ge=0, le=4102444800, strict=True)
    recipient_cap: int = Field(default=1000, ge=1, le=10000, strict=True)
    audience: Literal["all", "new", "regular", "high_value", "lapsed", "no_purchase"] = "all"
    title: str = Field(min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=1000)
    channel: Literal["local", "whatsapp", "email", "sms", "push"] = "local"


class WalletInput(Input):
    merchant: str = Field(min_length=1, max_length=200)
    purchased_on: date
    amount_minor: int = Field(ge=0, le=100000000)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    category: str = Field(default="Other", max_length=60)
    notes: str = Field(default="", max_length=2000)
    warranty_until: date | None = None
    return_until: date | None = None


class ReviewedReceipt(WalletInput):
    confirmed: Literal[True]


class WalletUpdate(Input):
    category: str = Field(default="Other", max_length=60)
    notes: str = Field(default="", max_length=2000)
    warranty_until: date | None = None
    return_until: date | None = None


class BudgetInput(Input):
    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    category: str = Field(min_length=1, max_length=60)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    limit_minor: int = Field(strict=True, ge=0, le=2**53 - 1)


class StoreAccess(Input):
    store_ids: list[str] = Field(max_length=500)


class InvitationInput(Input):
    store_ids: list[str] | None = Field(default=None, min_length=1, max_length=500)
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    role: Literal["manager", "cashier", "inventory", "accountant", "support"]


class InvitationAccept(Register):
    token: str


class Claim(Input):
    token: str = Field(min_length=20, max_length=100)


class CorrectionInput(Input):
    buyer_gstin: str = Field(min_length=15, max_length=15)


class RedeemInput(Input):
    points: int = Field(gt=0, le=1000000)


class SplitInput(Input):
    participants: list[str] = Field(min_length=2, max_length=30)

    @field_validator("participants")
    @classmethod
    def distinct(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Participants must be distinct")
        return value


class SupplierInput(Input):
    name: str = Field(min_length=1, max_length=150)
    contact: str = Field(default="", max_length=254)


class PurchaseLine(Input):
    product_id: str
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)


class OrderLine(PurchaseLine):
    unit_cost_minor: int | None = Field(default=None, ge=0, le=100000000)


class PurchaseInput(Input):
    supplier_id: str
    store_id: str
    lines: list[OrderLine] = Field(min_length=1, max_length=100)


VerticalKind = Literal[
    "restaurant", "pharmacy", "electronics", "clothing", "services", "retail_media"
]


class VerticalInput(Input):
    kind: VerticalKind
    reference: str = Field(min_length=1, max_length=100)
    details: dict


class SandboxIntent(Input):
    invoice_id: str


class SandboxEvent(Input):
    payment_id: str
    amount_minor: int = Field(ge=0)
    state: Literal["captured", "failed"]
    event_id: str = Field(min_length=8, max_length=80)
    timestamp: int


class CashPayout(Input):
    state: Literal["initiated", "settled"]
    amount_minor: int = Field(gt=0)
    reference: str = Field(min_length=3, max_length=100)
