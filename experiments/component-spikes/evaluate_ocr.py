"""Exercise actual language packs with freshly rendered synthetic printed receipts."""

import csv
import hashlib
import io
import json
import os
import platform
import resource
import subprocess
import sys
from pathlib import Path

import pyvips
from grove.media import ocr_input
from grove.ocr import extract


def amount_confidence(raw, packs):
    """Characterize the OCR engine separately from the timed production pass."""
    result = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", packs, "--psm", "6", "-c", "tessedit_create_tsv=1"],
        input=ocr_input(raw),
        capture_output=True,
        timeout=25,
        check=True,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    words = [
        r
        for r in csv.DictReader(io.StringIO(result.stdout.decode()), delimiter="\t")
        if r["level"] == "5" and r["text"].strip()
    ]
    if not words:
        return None
    value = float(words[-1]["conf"])
    return value / 100 if 0 <= value <= 100 else None


labels = {
    "eng": ("Noto Sans", "Tea", "Date", "Total"),
    "hin": ("Noto Sans Devanagari", "चाय", "दिनांक", "कुल"),
    "tel": ("Noto Sans Telugu", "టీ", "తేదీ", "మొత్తం"),
    "tam": ("Noto Sans Tamil", "தேநீர்", "தேதி", "மொத்தம்"),
}


def run():
    directory = Path(os.getenv("TESSDATA_PREFIX", "/usr/share/tesseract-ocr/5/tessdata"))
    report = {
        "host": {
            "architecture": platform.machine(),
            "os": platform.system(),
            "python": platform.python_version(),
            "logical_cpus_visible": os.cpu_count(),
            "threads_per_recognizer": 1,
            "cpu_quota": Path("/sys/fs/cgroup/cpu.max").read_text().strip()
            if Path("/sys/fs/cgroup/cpu.max").exists()
            else None,
        },
        "unique_images": len(labels) * 3,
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
                raw = image.pngsave_buffer()
                result = extract(raw)
                confidence = amount_confidence(raw, packs)

                expected = {
                    "name": item,
                    "quantity": 2,
                    "unit_minor": amount // 2,
                    "total_minor": amount,
                }
                cases.append(
                    {
                        "font_size": size,
                        "image_sha256": hashlib.sha256(raw).hexdigest(),
                        "last_token_confidence": confidence,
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
    scale = 1024 * 1024 if sys.platform == "darwin" else 1024
    report["peak_child_mib"] = round(
        resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / scale, 2
    )
    report["peak_driver_mib"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / scale, 2)
    Path("docs/quality/ocr-language-trial.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    run()
