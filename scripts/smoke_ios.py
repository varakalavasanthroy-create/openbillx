"""Launch and relaunch one unsigned Flutter build in a fresh iOS simulator."""

import argparse
import json
import plistlib
import subprocess
import time
from contextlib import contextmanager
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
    cmd = ["xcrun", "simctl", *args]
    if args[0] in ("list", "create"):
        return subprocess.check_output(cmd, text=True, timeout=timeout).strip()
    subprocess.run(cmd, stdout=subprocess.DEVNULL, check=True, timeout=timeout)
    return ""


@contextmanager
def launching(device, bundle_id):
    # Do not wait for a stdout pipe to close before observing the simulator.
    command = [
        "xcrun",
        "simctl",
        "launch",
        device,
        bundle_id,
        "-AppleLanguages",
        "(en)",
        "-AppleLocale",
        "en_US",
    ]
    print(f"Starting {bundle_id}", flush=True)
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        yield process
        process.wait(timeout=60)
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def confirm_screen(device, reader, screen, title, process):
    deadline = time.monotonic() + 360
    while time.monotonic() < deadline:
        status = process.poll()
        if status:
            raise subprocess.CalledProcessError(status, process.args)
        time.sleep(3)
        screen.unlink(missing_ok=True)
        try:
            simctl("io", device, "screenshot", str(screen), timeout=90)
            result = subprocess.run([reader, screen, title], timeout=90)
        except subprocess.TimeoutExpired:
            # Discard any partial capture before trying again within this phase.
            print("Timed out reading a simulator frame. Retrying.", flush=True)
            continue
        if result.returncode == 0:
            print(f"Observed {title} sign-in screen", flush=True)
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
                with launching(device, expected) as process:
                    confirm_screen(device, reader, screen, TITLES[app], process)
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
