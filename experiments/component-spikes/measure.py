"""Small, local component measurements with synthetic input and no runtime downloads."""

import json
import platform
import resource
import sys
import time
from importlib.metadata import version
from pathlib import Path

base = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(base / "services/api"))
start = time.perf_counter_ns()

import segno  # noqa: E402
from grove.main import app  # noqa: E402
from grove.ocr import fields  # noqa: E402


def elapsed_ms(since):
    return round((time.perf_counter_ns() - since) / 1_000_000, 2)


cold_import = elapsed_ms(start)
iterations = 100
times = {}
for name, operation in {
    "receipt_qr_encode": lambda: segno.make("https://receipt.example.test/r/test", micro=False),
    "receipt_text_parse": lambda: fields("Date: 2026-01-02\nTotal INR 101.02"),
}.items():
    measurements = []
    for _ in range(iterations):
        started = time.perf_counter_ns()
        result = operation()
        measurements.append(elapsed_ms(started))
        if name == "receipt_text_parse":
            assert result["suggested_total_minor"] == 10102
        else:
            assert result.symbol_size()[0] >= 21
    times[name] = {"median_ms": sorted(measurements)[49], "p95_ms": sorted(measurements)[94]}
print(
    json.dumps(
        {
            "system": platform.system(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "versions": {n: version(n) for n in ("fastapi", "segno", "sqlalchemy")},
            "app": app.version,
            "import_ms": cold_import,
            "peak_rss_native_units": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "cpu_seconds": round(time.process_time(), 3),
            "samples_per_operation": iterations,
            "timings": times,
            "limitations": "Local process only. Import includes module initialization. Peak RSS uses KiB on Linux. QR does not test camera decoding. Text parsing excludes OCR image recognition.",
        },
        indent=2,
    )
)
