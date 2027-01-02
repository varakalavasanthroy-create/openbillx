"""Exercise the simulator runner's safety checks without using a developer device."""

import importlib.util
import json
import plistlib
from pathlib import Path
from unittest.mock import Mock

import pytest

path = Path(__file__).resolve().parents[1] / "scripts/smoke_ios.py"
spec = importlib.util.spec_from_file_location("smoke_ios", path)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

IOS = "com.apple.CoreSimulator.SimRuntime.iOS-"
PHONE = "com.apple.CoreSimulator.SimDeviceType.iPhone-16"
AVAILABLE = {"deviceTypeIdentifier": PHONE, "isAvailable": True, "udid": "personal"}


def test_only_available_iphone_profiles_are_selected():
    devices = {
        IOS + "18-4": [AVAILABLE],
        IOS + "26-1": [AVAILABLE],
        IOS + "26-2": [{**AVAILABLE, "isAvailable": False}],
        IOS + "26-3": [{**AVAILABLE, "deviceTypeIdentifier": "iPad"}],
        "watchOS-27": [AVAILABLE],
    }
    assert runner.phone_configuration(devices) == (PHONE, IOS + "26-1")
    with pytest.raises(RuntimeError):
        runner.phone_configuration({IOS + "26-2": devices[IOS + "26-2"]})


def test_ios_smoke_rejects_device_builds_and_wrong_role(tmp_path, monkeypatch):
    simctl = Mock()
    monkeypatch.setattr(runner, "simctl", simctl)
    for platform, role in (("iphoneos", "consumer"), ("iphonesimulator", "merchant")):
        info = {"DTPlatformName": platform, "CFBundleIdentifier": "dev.openbillx." + role}
        (tmp_path / "Info.plist").write_bytes(plistlib.dumps(info))
        with pytest.raises(ValueError):
            runner.smoke("mobile-consumer", tmp_path)
    simctl.assert_not_called()


def test_simulator_relaunch_and_cleanup_on_screen_failure(monkeypatch, tmp_path):
    info = {"DTPlatformName": "iphonesimulator", "CFBundleIdentifier": "dev.openbillx.consumer"}
    (tmp_path / "Info.plist").write_bytes(plistlib.dumps(info))
    devices = json.dumps({"devices": {IOS + "26-1": [AVAILABLE]}})
    commands = []

    def simulate(command, *args, **kwargs):
        commands.append((command, *args))
        if command == "install":
            assert 90 < kwargs["timeout"] <= 360
        if command == "list":
            return devices
        if command == "create":
            return "disposable"
        assert args[0] == "disposable"

    monkeypatch.setattr(runner, "simctl", simulate)
    monkeypatch.setattr(runner.subprocess, "run", Mock())

    def start(command, **kwargs):
        assert command[:4] == ["xcrun", "simctl", "launch", "disposable"]
        assert kwargs["stdout"] == runner.subprocess.DEVNULL
        commands.append(("launch", "disposable"))
        return Mock(returncode=0, poll=Mock(return_value=0))

    monkeypatch.setattr(runner.subprocess, "Popen", start)
    check = Mock(side_effect=[None, RuntimeError("no sign-in form")])
    monkeypatch.setattr(runner, "confirm_screen", check)
    with pytest.raises(RuntimeError, match="no sign-in form"):
        runner.smoke("mobile-consumer", tmp_path)
    assert check.call_count == 2 and check.call_args.args[-2] == "Wallet"
    assert [c[0] for c in commands] == [
        "list",
        "create",
        "bootstatus",
        "install",
        "launch",
        "terminate",
        "launch",
        "shutdown",
        "delete",
    ]


def test_relaunch_discards_the_first_screenshot(tmp_path, monkeypatch):
    screen = tmp_path / "login.png"
    screen.write_bytes(b"first launch")
    snapshots = []

    def capture(*args, **kwargs):
        assert args[:3] == ("io", "disposable", "screenshot")
        assert not screen.exists()
        snapshots.append(1)
        if len(snapshots) == 1:
            screen.write_bytes(b"partial")
            raise runner.subprocess.TimeoutExpired("screenshot", 90)
        screen.write_bytes(b"second launch")

    monkeypatch.setattr(runner, "simctl", capture)
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)
    results = Mock(side_effect=[Mock(returncode=1), Mock(returncode=0)])
    monkeypatch.setattr(runner.subprocess, "run", results)
    runner.confirm_screen("disposable", "reader", screen, "Wallet", Mock(poll=Mock(return_value=0)))
    assert len(snapshots) == 3 and results.call_count == 2


def test_failed_simulator_launch_cannot_accept_an_old_frame(tmp_path, monkeypatch):
    proc = Mock(poll=Mock(return_value=42), args=["xcrun", "simctl", "launch"])
    capture = Mock()
    monkeypatch.setattr(runner, "simctl", capture)
    with pytest.raises(runner.subprocess.CalledProcessError):
        runner.confirm_screen("disposable", "reader", tmp_path / "old.png", "Merchant", proc)
    capture.assert_not_called()


def test_stalled_launch_is_reaped_if_screen_check_fails(monkeypatch):
    proc = Mock(poll=Mock(return_value=None))
    monkeypatch.setattr(runner.subprocess, "Popen", Mock(return_value=proc))
    with pytest.raises(RuntimeError, match="screen failed"):
        with runner.launching("disposable", "dev.openbillx.consumer"):
            raise RuntimeError("screen failed")
    proc.kill.assert_called_once()
    proc.wait.assert_called_once()
