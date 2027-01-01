"""Vector receipt layouts. All financial values come from the immutable invoice."""

from collections import defaultdict
from decimal import Decimal
from io import BytesIO

import cairocffi as cairo
import segno

POINTS_PER_MM = 72 / 25.4
PAPER_MM = {"a4": (210, 297), "80mm": (80, 420), "58mm": (58, 420)}


def amount(value: int) -> str:
    return f"{Decimal(value) / 100:.2f}"


def pdf_bytes(snapshot, format="a4", link=None):
    width_mm, height_mm = PAPER_MM[format]
    width, height = width_mm * POINTS_PER_MM, height_mm * POINTS_PER_MM
    thermal = format != "a4"
    margin = 10 if thermal else 32
    size = 8 if width_mm == 58 else 9 if thermal else 11
    inner = width - margin * 2
    stream = BytesIO()
    surface = cairo.PDFSurface(stream, width, height)
    surface.set_metadata(cairo.PDF_METADATA_TITLE, "Receipt " + snapshot["number"])
    surface.set_metadata(cairo.PDF_METADATA_CREATE_DATE, snapshot["issued_on"])

    def start_page():
        # Cairo can discard drawing operations if a PDF page is resized after
        # drawing starts. Record each page, then set its size before painting.
        recording = cairo.RecordingSurface(cairo.CONTENT_COLOR_ALPHA, (0, 0, width, height))
        context = cairo.Context(recording)
        context.select_font_face("DejaVu Sans")
        context.set_font_size(size)
        return context

    page = start_page()
    y = margin

    def finish_page():
        if thermal:
            surface.set_size(width, min(height, y + margin))
        target = cairo.Context(surface)
        target.set_source_surface(page.get_target())
        target.paint()
        target.show_page()

    def reserve(points):
        nonlocal y, page
        if y + points > height - margin:
            finish_page()
            page = start_page()
            y = margin
            write("Continued " + snapshot["number"])

    def write(value, bold=False):
        nonlocal y
        value = " ".join(str(value).replace("\x00", "").split())
        while value:
            reserve(size + 5)
            page.select_font_face(
                "DejaVu Sans",
                cairo.FONT_SLANT_NORMAL,
                cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
            )
            # Split at a measured boundary, including long unbroken serials.
            low, high = 1, len(value)
            while low < high:
                mid = (low + high + 1) // 2
                if page.text_extents(value[:mid])[4] <= inner:
                    low = mid
                else:
                    high = mid - 1
            if low < len(value):
                space = value.rfind(" ", 0, low + 1)
                if space > 0:
                    low = space
            y += size + 4
            page.move_to(margin, y)
            page.show_text(value[:low])
            value = value[low:].lstrip()

    def rule():
        nonlocal y
        reserve(10)
        y += 5
        page.set_line_width(0.5)
        page.move_to(margin, y)
        page.line_to(width - margin, y)
        page.stroke()
        y += 4

    write(snapshot["merchant"], True)
    store = snapshot.get("store") or {}
    write(store.get("address") or "")
    write("GSTIN " + (snapshot.get("gstin") or "Unregistered"))
    write(snapshot["number"] + "  " + snapshot["issued_on"])
    if snapshot.get("place_of_supply"):
        write("Place of supply " + snapshot["place_of_supply"])
    rule()
    groups = defaultdict(lambda: defaultdict(int))
    fields = ("taxable", "cgst", "sgst", "igst", "cess", "buyer_tax")
    for line in snapshot["lines"]:
        reserve((size + 4) * 2)
        write(f"{line['quantity']} x {line['name']}")
        write("INR " + amount(line["total_minor"]), True)
        if line.get("discount_minor"):
            write("Discount INR " + amount(line["discount_minor"]))
        for key, label in (("serial_numbers", "S/N"), ("imei_numbers", "IMEI")):
            for code in line.get(key, []):
                write(f"{label} {code}")
        if months := line.get("warranty_months"):
            write(f"Warranty {months} months")
        key = (line.get("hsn") or "-", line.get("tax_bps", 0),
               line.get("cess_bps", 0), bool(line.get("reverse_charge")))
        for field in fields:
            groups[key][field] += line.get(field + "_minor", 0)
    rule()
    write("HSN/SAC summary", True)
    for (hsn, rate, cess, reverse), sums in groups.items():
        write(f"{hsn}  GST {amount(rate)}%  Cess {amount(cess)}%")
        write("Taxable " + amount(sums["taxable"]))
        if reverse:
            write("Reverse charge: buyer tax " + amount(sums["buyer_tax"]))
        else:
            write("CGST " + amount(sums["cgst"]) + "  SGST " + amount(sums["sgst"]))
            write("IGST " + amount(sums["igst"]) + "  Cess " + amount(sums["cess"]))
    rule()
    write("Tax INR " + amount(snapshot["tax_minor"]))
    write("Total INR " + amount(snapshot["total_minor"]), True)
    write((snapshot.get("template") or {}).get("footer") or "")
    if link:
        code = segno.make(link, error="m", micro=False)
        cells = code.symbol_size(border=4)[0]
        side = min(112, inner)
        reserve(side + 16)
        step = side / cells
        y += 8
        page.save()
        page.translate((width - side) / 2, y)
        page.scale(step, step)
        page.set_antialias(cairo.ANTIALIAS_NONE)
        for row, bits in enumerate(code.matrix_iter(border=4)):
            for col, dark in enumerate(bits):
                if dark:
                    page.rectangle(col, row, 1, 1)
        page.fill()
        page.restore()
        y += side
    finish_page()
    surface.finish()
    return stream.getvalue()
