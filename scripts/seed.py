"""Create synthetic examples only. Password is supplied by the operator."""

import os

from grove.access import bind_scope
from grove.auth import passwords
from grove.db import (
    Customer,
    Membership,
    Organization,
    Session,
    Store,
    Tenant,
    User,
    now,
    uid,
)
from sqlalchemy import MetaData, Table, inspect, select

password = os.environ.get("SEED_PASSWORD")
if not password or len(password) < 12:
    raise SystemExit("Set SEED_PASSWORD to a unique password of at least 12 characters.")
with Session.begin() as db:
    email = "owner@example.test"
    bind_scope(db, "lookup_email", email)
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit("Synthetic owner already exists. Existing records preserved.")
    tenant = Tenant(id=uid(), name="OpenBillX General Store")
    user = User(id=uid(), email=email, name="Demo Owner", password_hash=passwords.hash(password))
    bind_scope(db, "user_id", user.id)
    bind_scope(db, "tenant_id", tenant.id)
    db.add_all([tenant, user])
    db.flush()
    # The recovery drill seeds revision 0009. Migration 0018 backfills earlier businesses.
    if inspect(db.connection()).has_table("organizations"):
        db.add(Organization(tenant_id=tenant.id, name=tenant.name))
    store = Store(tenant_id=tenant.id, name="Main store", address="Synthetic demonstration store")
    db.add_all(
        [
            store,
            Membership(tenant_id=tenant.id, user_id=user.id, role="owner"),
            Customer(
                tenant_id=tenant.id,
                name="Example Shopper",
                contact="shopper@example.test",
            ),
        ]
    )
    db.flush()
    # Reflect the installed version so the same synthetic rows can be used before
    # and after the lot columns were introduced. Do not require a schema downgrade.
    metadata = MetaData()
    products = Table("products", metadata, autoload_with=db.connection())
    stocks = Table("stock_movements", metadata, autoload_with=db.connection())
    for sku, name, price, tax, unit in [
        ("TEA", "Assam breakfast tea", 18000, 500, "pack"),
        ("RICE", "Sona masoori rice", 7200, 0, "kg"),
        ("SOAP", "Handmade sandal soap", 9500, 1800, "bar"),
        ("BOOK", "Everyday notebook", 6500, 1200, "unit"),
        ("OIL", "Cold pressed groundnut oil", 28500, 500, "bottle"),
    ]:
        product_id = uid()
        db.execute(
            products.insert().values(
                id=product_id,
                created_at=now(),
                tenant_id=tenant.id,
                sku=sku,
                name=name,
                price_minor=price,
                tax_bps=tax,
                unit=unit,
                hsn="",
                reorder_level=5,
                active=True,
                track_cost=False,
                tax_inclusive=False,
            )
        )
        db.execute(
            stocks.insert().values(
                id=uid(),
                created_at=now(),
                tenant_id=tenant.id,
                store_id=store.id,
                product_id=product_id,
                quantity=50,
                reason="synthetic opening stock",
                reference="",
            )
        )
print("Created synthetic owner@example.test. Use your supplied SEED_PASSWORD to sign in.")
