#!/usr/bin/env python3
"""Select and, when necessary, boot the project's default virtual device."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


ROOT = Path(__file__).resolve().parents[2]
IOS_DEFAULT_UDID = "806717FC-839D-461B-B4A0-DAEE93A128B8"
ANDROID_DEFAULT_AVD = "Pixel_6a_API_35"


def fail(message):
    raise SystemExit(message)


def run(*args):
    completed = subprocess.run(args, capture_output=True, text=True)
    if completed.returncode:
        fail(f"{' '.join(map(str, args))} failed: {completed.stderr.strip() or completed.stdout.strip()}")
    return completed.stdout


def android_sdk_dir():
    props = ROOT / "local.properties"
    if props.exists():
        for line in props.read_text().splitlines():
            if line.startswith("sdk.dir="):
                return Path(line.partition("=")[2])
    value = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
    if value:
        return Path(value)
    fail("Android SDK location is missing from local.properties and the environment")


def android_devices(adb):
    lines = run(str(adb), "devices", "-l").splitlines()[1:]
    result = {}
    for line in lines:
        fields = line.split()
        if len(fields) >= 2 and fields[0].startswith("emulator-"):
            result[fields[0]] = fields[1]
    return result


def android_target():
    sdk = android_sdk_dir()
    adb = sdk / "platform-tools" / "adb"
    emulator = sdk / "emulator" / "emulator"
    if not adb.is_file() or not emulator.is_file():
        fail(f"Android SDK tools are missing under {sdk}")
    selected = os.environ.get("ANDROID_SERIAL")
    devices = android_devices(adb)
    if selected:
        if devices.get(selected) != "device":
            fail(f"ANDROID_SERIAL={selected} is not a ready emulator; found: {devices}")
    else:
        ready = [serial for serial, state in devices.items() if state == "device"]
        if len(ready) > 1:
            fail(f"Multiple Android emulators are running: {ready}; set ANDROID_SERIAL")
        if ready:
            selected = ready[0]
        else:
            if devices:
                fail(f"Android emulator is not ready: {devices}")
            avds = run(str(emulator), "-list-avds").splitlines()
            if ANDROID_DEFAULT_AVD not in avds:
                fail(f"Default AVD {ANDROID_DEFAULT_AVD} is unavailable; found: {avds}")
            log_path = Path(tempfile.gettempdir()) / "foreignwordsreader-android-emulator.log"
            with log_path.open("w") as log:
                subprocess.Popen(
                    [str(emulator), "-avd", ANDROID_DEFAULT_AVD, "-no-boot-anim"],
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                time.sleep(3)
                devices = android_devices(adb)
                ready = [serial for serial, state in devices.items() if state == "device"]
                if len(ready) > 1:
                    fail(f"Multiple Android emulators became ready: {ready}; set ANDROID_SERIAL")
                if ready:
                    selected = ready[0]
                    break
            if not selected:
                fail(f"Android emulator did not appear within 180 seconds; inspect {log_path}")
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if run(str(adb), "-s", selected, "shell", "getprop", "sys.boot_completed").strip() == "1":
            return selected
        time.sleep(3)
    fail(f"Android emulator {selected} did not finish booting within 180 seconds")


def ios_target():
    data = json.loads(run("xcrun", "simctl", "list", "devices", "available", "--json"))
    devices = [device for group in data["devices"].values() for device in group]
    selected = os.environ.get("IOS_SIMULATOR_ID")
    if selected:
        matches = [device for device in devices if device["udid"] == selected]
        if not matches:
            fail(f"IOS_SIMULATOR_ID={selected} is unavailable")
        device = matches[0]
    else:
        booted = [device for device in devices if device["state"] == "Booted"]
        if len(booted) > 1:
            fail(f"Multiple iOS simulators are booted: {[d['udid'] for d in booted]}; set IOS_SIMULATOR_ID")
        if booted:
            device = booted[0]
        else:
            matches = [device for device in devices if device["udid"] == IOS_DEFAULT_UDID]
            if not matches:
                fail(f"Default iOS simulator {IOS_DEFAULT_UDID} is unavailable")
            device = matches[0]
    if device["state"] != "Booted":
        run("xcrun", "simctl", "boot", device["udid"])
    run("xcrun", "simctl", "bootstatus", device["udid"], "-b")
    return device["udid"]


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"android", "ios"}:
        fail("Usage: python3 scripts/mobile/resolve-target.py android|ios")
    print(android_target() if sys.argv[1] == "android" else ios_target())
