"""Short-lived, reproducible export jobs without persisted report files."""

import io
import time
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

import cairocffi as cairo
from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy.orm import Session

from .auth import context, database, permit
from .db import uid
from .domain import audit, fail, request_digest
from .sales_reports import export_sales, report_lines
from .schemas import Input
from .store_operations import Key, append_event, event_query, replay
from .store_operations_models import InventoryEvent as Event

router = APIRouter(prefix="/api/v1/reports/exports", tags=["Sales reports"])
TTL = 600


class Filters(Input):
    start: date | None = None
    end: date | None = None
    store_id: str | None = Field(None, pattern=r"^[0-9a-f]{32}$")
    sku: str | None = Field(None, min_length=1, max_length=80)
    format: Literal["csv", "json", "pdf"]


def snapshot(db, ctx, data, cutoff):
    rows = report_lines(data.start, data.end, data.store_id, data.sku, ctx, db, cutoff)
    fingerprint = request_digest(
        {
            "filters": data.model_dump(mode="json"),
            "rows": [row.model_dump(mode="json") for row in rows],
        }
    )
    return rows, fingerprint


def available(job):
    if job["expires"] <= int(time.time()):
        fail("Export expired. Create a new job.", 410)
    return {k: job[k] for k in ("id", "format", "expires", "count", "state")}


@router.post("", status_code=201)
def create(
    data: Filters, idempotency_key: Key, ctx=Depends(context), db: Session = Depends(database)
):
    permit(ctx, "owner", "manager", "accountant")
    prior, fp = replay(db, ctx, idempotency_key, "sales_export", data.model_dump(mode="json"))
    if prior:
        return available(prior.payload)
    cutoff = datetime.now(UTC)
    rows, fingerprint = snapshot(db, ctx, data, cutoff)
    if data.format == "pdf" and len(rows) > 1500:
        fail("Narrow the report to 1,500 lines for a PDF.", 422)
    job = {
        "id": uid(),
        "format": data.format,
        "cutoff": cutoff.isoformat(),
        "expires": int(time.time()) + TTL,
        "digest": fingerprint,
        "count": len(rows),
        "state": "ready",
    }
    append_event(db, ctx, idempotency_key, fp, "sales_export", job["id"], job, job["id"])
    return available(job)


def render_pdf(rows):
    stream = io.BytesIO()
    surface = cairo.PDFSurface(stream, 842, 595)
    surface.set_metadata(cairo.PDF_METADATA_TITLE, "Issued sales · INR")
    page = cairo.Context(surface)
    page.select_font_face("DejaVu Sans")

    def print_row(y, values):
        for (x, width), value in zip(
            [
                (26, 75),
                (106, 115),
                (226, 93),
                (324, 178),
                (507, 74),
                (586, 72),
                (663, 65),
                (733, 84),
            ],
            values,
            strict=True,
        ):
            text = " ".join(str(value).replace(chr(0), "").split())
            while page.text_extents(text)[4] > width:
                text = text[:-1]
            page.move_to(x, y)
            page.show_text(text)

    def rupees(value):
        return f"{Decimal(value) / 100:.2f}"

    for start in range(0, max(1, len(rows)), 30):
        page.set_font_size(13)
        page.move_to(26, 28)
        page.show_text(f"Issued sales   /   INR   /   Asia/Kolkata   /   page {1 + start // 30}")
        page.set_font_size(9)
        print_row(
            52,
            [
                "Issued",
                "Invoice",
                "Store",
                "SKU and product",
                "Quantity",
                "Taxable",
                "GST",
                "Gross",
            ],
        )
        for i, r in enumerate(rows[start : start + 30]):
            print_row(
                70 + 15 * i,
                [
                    r.issued_on,
                    r.number,
                    r.store,
                    r.sku + " " + r.product,
                    r.quantity + " " + r.unit,
                    rupees(r.taxable_minor),
                    rupees(r.tax_minor),
                    rupees(r.gross_minor),
                ],
            )
        page.move_to(26, 548)
        page.show_text(
            "Includes unpaid sales before returns. Long labels are shortened. Use JSON for complete text."
        )
        page.move_to(26, 567)
        page.show_text(
            f"All {len(rows)} matching lines   /   gross INR {rupees(sum(r.gross_minor for r in rows))}"
        )
        page.show_page()
    surface.finish()
    return stream.getvalue()


@router.post(
    "/{job_id}/download",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}, "application/json": {}, "application/pdf": {}}}},
)
def download(job_id: str, data: Filters, ctx=Depends(context), db: Session = Depends(database)):
    permit(ctx, "owner", "manager", "accountant")
    row = db.scalar(
        event_query(ctx).where(
            Event.actor_id == ctx.user.id, Event.id == job_id, Event.kind == "sales_export"
        )
    )
    if not row:
        fail("Unknown export", 404)
    job = row.payload
    available(job)
    if data.format != job["format"]:
        fail("Export format changed", 409)
    rows, fingerprint = snapshot(db, ctx, data, datetime.fromisoformat(job["cutoff"]))
    if fingerprint != job["digest"]:
        fail("Report or access changed. Create a new export.", 409)
    if data.format == "csv":
        return export_sales(rows, ctx, db)
    audit(db, ctx, "sales.lines_exported", job_id)
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="issued-sales.{data.format}"',
    }
    if data.format == "json":
        return JSONResponse([row.model_dump(mode="json") for row in rows], headers=headers)
    return Response(render_pdf(rows), headers=headers, media_type="application/pdf")
