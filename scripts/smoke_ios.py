"""Launch and relaunch one unsigned Flutter build in a fresh iOS simulator."""

import argparse
import json
import plistlib
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

TITLES = {"mobile-merchant": "Merchant", "mobile-consumer": "Wallet"}


def phone_configuration(devices):
    """Use an installed iPhone configuration, never boot or erase an existing phone."""
    ios = "com.apple.CoreSimulator.SimRuntime.iOS-"
    phone = "com.apple.CoreSimulator.SimDeviceType.iPhone-"
    candidates = []
    for runtime, models in devices.items():
        if not runtime.startswith(ios):
            continue
        version = tuple(int(n) for n in runtime[len(ios) :].split("-"))
        for model in models:
            kind = model.get("deviceTypeIdentifier", "")
            if model.get("isAvailable") and kind.startswith(phone):
                candidates.append((version, kind, runtime))
    if not candidates:
        raise RuntimeError("Xcode needs an installed iOS runtime with an available iPhone model")
    _, kind, runtime = max(candidates)
    return kind, runtime


def simctl(*args, timeout=90):
    print(f"simctl {args[0]} (limit {timeout}s)", flush=True)
    return subprocess.check_output(["xcrun", "simctl", *args], text=True, timeout=timeout).strip()


def confirm_screen(device, reader, screen, title):
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        time.sleep(2)
        screen.unlink(missing_ok=True)
        simctl("io", device, "screenshot", str(screen), timeout=45)
        result = subprocess.run([reader, screen, title], timeout=45)
        if result.returncode == 0:
            return
        if result.returncode != 1:
            raise RuntimeError("The local screen reader failed")
    raise RuntimeError(f"{title} did not display its signed-out screen")


def smoke(app, bundle):
    expected = "dev.openbillx." + app.removeprefix("mobile-")
    with (bundle / "Info.plist").open("rb") as handle:
        info = plistlib.load(handle)
    if info["CFBundleIdentifier"] != expected or info["DTPlatformName"] != "iphonesimulator":
        raise ValueError("Expected the matching iPhone Simulator app")
    model, runtime = phone_configuration(
        json.loads(simctl("list", "devices", "available", "-j"))["devices"]
    )
    print(f"Testing {expected} on {model} with {runtime}", flush=True)
    with TemporaryDirectory() as folder:
        reader = Path(folder) / "check-login"
        screen = Path(folder) / "login.png"
        source = Path(__file__).with_name("check_login.swift")
        subprocess.run(["xcrun", "swiftc", source, "-o", reader], check=True, timeout=120)
        device = simctl("create", "OpenBillX-" + app, model, runtime)
        try:
            simctl("bootstatus", device, "-b", timeout=480)
            simctl("install", device, str(bundle), timeout=360)
            for phase in ("launch", "relaunch"):
                simctl(
                    "launch",
                    device,
                    expected,
                    "-AppleLanguages",
                    "(en)",
                    "-AppleLocale",
                    "en_US",
                    timeout=180,
                )
                confirm_screen(device, reader, screen, TITLES[app])
                # A crash after rendering must still fail this phase.
                simctl("terminate", device, expected)
                print(
                    f"PASS {app} {phase} displayed the role, email and password fields", flush=True
                )
        finally:
            try:
                simctl("shutdown", device)
            finally:
                simctl("delete", device)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=TITLES)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    smoke(args.app, args.bundle.resolve())
