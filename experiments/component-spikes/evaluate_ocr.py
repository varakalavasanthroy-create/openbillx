"""Exercise actual language packs with freshly rendered synthetic printed receipts."""

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pyvips
from grove.ocr import extract

labels = {
    "eng": ("Noto Sans", "Tea", "Date", "Total"),
    "hin": ("Noto Sans Devanagari", "चाय", "दिनांक", "कुल"),
    "tel": ("Noto Sans Telugu", "టీ", "తేదీ", "మొత్తం"),
    "tam": ("Noto Sans Tamil", "தேநீர்", "தேதி", "மொத்தம்"),
}


def run():
    directory = Path(os.getenv("TESSDATA_PREFIX", "/usr/share/tesseract-ocr/5/tessdata"))
    report = {
        "engine": subprocess.check_output(["tesseract", "--version"], text=True).splitlines()[0],
        "scope": "Clean synthetic print. Compare single language with an English fallback. No sensitivity, handwriting or production conclusions.",
        "languages": {},
    }
    for lang, (font, item, day, total) in labels.items():
        for packs in [lang] if lang == "eng" else [lang, lang + "+eng"]:
            os.environ["OCR_LANGUAGES"] = packs
            model = directory / (lang + ".traineddata")
            cases = []
            for i, (size, amount) in enumerate(((32, 2100), (42, 9200), (54, 12050)), 1):
                expected_date = f"2026-03-0{i}"
                lines = [
                    f"{day} {expected_date}",
                    f"{item} 2 x {amount / 200:.2f} = {amount / 100:.2f}",
                    f"{total} {amount / 100:.2f}",
                ]
                mask = pyvips.Image.text(
                    "\n".join(lines), font=f"{font} {size}", dpi=96, spacing=20
                )
                image = (255 - mask.embed(60, 40, mask.width + 120, mask.height + 80)).cast("uchar")
                result = extract(image.pngsave_buffer())
                expected = {
                    "name": item,
                    "quantity": 2,
                    "unit_minor": amount // 2,
                    "total_minor": amount,
                }
                cases.append(
                    {
                        "font_size": size,
                        "source": lines,
                        "recognized": result["text"].strip(),
                        "total_exact": result["suggested_total_minor"] == amount,
                        "date_exact": result["suggested_purchased_on"] == expected_date,
                        "line_exact": result["suggested_items"] == [expected],
                        "latency_ms": result["latency_ms"],
                    }
                )
            scores = {
                k: sum(c[k] for c in cases) for k in ("date_exact", "total_exact", "line_exact")
            }
            report["languages"][packs] = {
                "font": font,
                "bytes": model.stat().st_size,
                "sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
                "matches": scores,
                "cases": cases,
            }
            print(packs, scores, flush=True)
    Path("docs/quality/ocr-language-trial.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    run()
