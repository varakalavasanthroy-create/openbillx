"""Allowlisted image decoders and receipt rendering."""

import math

import pyvips

from .receipt_pdf import pdf_bytes as pdf_bytes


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


def skew_degrees(gray):
    """Estimate baseline slope from a bounded thumbnail, ignoring photos and sparse pages."""
    scale = min(1, 512 / max(gray.width, gray.height))
    small = gray.resize(scale).cast("uchar").copy_memory()
    width, height = small.width, small.height
    if min(width, height) < 32:
        return 0
    pixels = bytes(small.write_to_memory())
    ink = [(i % width, i // width) for i, pixel in enumerate(pixels) if pixel < 150]
    if not 160 <= len(ink) <= len(pixels) * 0.27:
        return 0
    points = ink[:: max(1, len(ink) // 12000)]

    def score(angle):
        slope = math.tan(math.radians(angle))
        rows = [0] * (height + 100)
        for x, y in points:
            rows[round(y - x * slope) + 50] += 1
        return sum(n * n for n in rows)

    scores = {step / 2: score(step / 2) for step in range(-8, 9)}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > scores[0] * 1.12 else 0


def ocr_input(raw):
    return prepare_ocr(raw)[0]


def prepare_ocr(raw):
    image, _ = decode(raw)
    try:
        gray = image.autorot().colourspace("b-w")[0]
        if max(gray.width, gray.height) > 2600:
            gray = gray.resize(2600 / max(gray.width, gray.height))
        low, high = gray.min(), gray.max()
        if high > low:
            gray = ((gray - low) * (255 / (high - low))).cast("uchar")
        gray = gray.cast("uchar").copy_memory()
        angle = skew_degrees(gray)
        if angle:
            gray = gray.rotate(-angle, background=[255])
        # Remove only broad white margins. Keep padding around small edge marks.
        left = top = 0
        if min(gray.width, gray.height) > 80:
            x, y, w, h = gray.find_trim(background=[255], threshold=16)
            if w > 30 and h > 20:
                left, top = max(0, x - 32), max(0, y - 32)
                right, bottom = min(gray.width, x + w + 32), min(gray.height, y + h + 32)
                gray = gray.crop(left, top, right - left, bottom - top)
        return gray.pngsave_buffer(strip=True), {
            "correction_degrees": -angle,
            "crop_left": left,
            "crop_top": top,
            "width": gray.width,
            "height": gray.height,
            "coordinates": "processed_pixels",
        }
    except pyvips.Error as exc:
        raise ValueError("Invalid image") from exc
