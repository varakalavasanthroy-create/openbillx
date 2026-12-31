"""Allowlisted image decoders and receipt rendering."""

import io
from decimal import Decimal

import cairocffi as cairo
import pyvips


def decode(raw):
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        loader, mime = pyvips.Image.pngload_buffer, "image/png"
    elif raw.startswith(b"\xff\xd8\xff"):
        loader, mime = pyvips.Image.jpegload_buffer, "image/jpeg"
    else:
        raise ValueError("Unsupported image")
    try:
        image = loader(raw, fail_on="warning", access="sequential")
        if image.width * image.height > 16_000_000:
            raise ValueError("Image too large")
        # Force decoding now, before persisting an upload. Keep EXIF orientation.
        return image.copy_memory(), mime
    except pyvips.Error as exc:
        raise ValueError("Invalid image") from exc


def ocr_input(raw):
    image, _ = decode(raw)
    try:
        gray = image.autorot().colourspace("b-w")[0]
        low, high = gray.min(), gray.max()
        if high > low:
            gray = ((gray - low) * (255 / (high - low))).cast("uchar")
        return gray.pngsave_buffer(strip=True)
    except pyvips.Error as exc:
        raise ValueError("Invalid image") from exc


def pdf_bytes(snapshot):
    stream = io.BytesIO()
    surface = cairo.PDFSurface(stream, 420, 595)
    surface.set_metadata(cairo.PDF_METADATA_TITLE, "Receipt " + snapshot["number"])
    surface.set_metadata(cairo.PDF_METADATA_CREATE_DATE, snapshot["issued_on"])
    page = cairo.Context(surface)
    page.select_font_face("DejaVu Sans")

    def write(y, value, right=False):
        value = value.replace("\x00", "")
        page.move_to(395 - page.text_extents(value)[4] if right else 25, y)
        page.show_text(value)

    def amount(key):
        return f"{Decimal(snapshot[key]) / 100:.2f}"

    def heading():
        page.set_font_size(11)
        write(30, snapshot["merchant"][:55])
        write(51, snapshot["number"] + "  " + snapshot["issued_on"])
        write(71, "Currency INR · Line totals include tax")
        page.set_font_size(9)

    heading()
    y = 100
    for line in snapshot["lines"]:
        if y > 505:
            page.show_page()
            heading()
            y = 100
        label = f"{line['quantity']} x {line['name']}"
        while page.text_extents(label)[4] > 245:
            label = label[:-1]
        write(y, label)
        write(y, f"{Decimal(line['total_minor']) / 100:.2f}", True)
        y += 20
    write(y + 15, "Tax INR " + amount("tax_minor"))
    write(y + 35, "Total INR " + amount("total_minor"))
    footer = snapshot.get("template", {}).get("footer")
    if footer:
        page.set_font_size(8)
        while page.text_extents(footer)[4] > 366:
            footer = footer[:-1]
        write(y + 52, footer)
    surface.finish()
    return stream.getvalue()
