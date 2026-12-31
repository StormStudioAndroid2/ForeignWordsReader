#!/usr/bin/env python3
"""Run Android instrumentation on one emulator without Gradle uninstall cleanup."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = "com.example.myapplication.android"
RUNNER = f"{PACKAGE}.test/androidx.test.runner.AndroidJUnitRunner"
APP_APK = ROOT / "app-android/build/outputs/apk/debug/app-android-debug.apk"
TEST_APK = ROOT / "app-android/build/outputs/apk/androidTest/debug/app-android-debug-androidTest.apk"


def run(command, *, env=None):
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True)
    if result.returncode:
        details = (result.stdout + "\n" + result.stderr).strip()
        raise RuntimeError(f"{' '.join(map(str, command))} failed:\n{details[-5000:]}")
    return result.stdout


def passed_test_count(output):
    match = re.search(r"^OK \((\d+) tests?\)$", output, re.MULTILINE)
    if not match or "FAILURES!!!" in output:
        raise RuntimeError(f"Android instrumentation did not pass:\n{output}")
    test_count = int(match.group(1))
    if test_count == 0:
        raise RuntimeError(f"Android instrumentation ran no tests:\n{output}")
    return test_count


def main():
    serial = run([sys.executable, str(ROOT / "scripts/mobile/resolve-target.py"), "android"]).strip()
    run([str(ROOT / "gradlew"), ":app-android:assembleDebug", ":app-android:assembleDebugAndroidTest"])
    for apk in (APP_APK, TEST_APK):
        if not apk.is_file() or apk.stat().st_size == 0:
            raise RuntimeError(f"Built APK is missing or empty: {apk}")

    sdk_dir = None
    for line in (ROOT / "local.properties").read_text().splitlines():
        if line.startswith("sdk.dir="):
            sdk_dir = Path(line.partition("=")[2])
            break
    if sdk_dir is None:
        value = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
        if not value:
            raise RuntimeError("Android SDK location is missing")
        sdk_dir = Path(value)
    adb = str(sdk_dir / "platform-tools/adb")

    run([adb, "-s", serial, "install", "-r", str(APP_APK)])
    run([adb, "-s", serial, "install", "-r", "-t", str(TEST_APK)])
    output = run([adb, "-s", serial, "shell", "am", "instrument", "-w", RUNNER])
    test_count = passed_test_count(output)
    if PACKAGE not in run([adb, "-s", serial, "shell", "pm", "path", PACKAGE]):
        raise RuntimeError("Application is no longer installed after instrumentation")

    report_dir = ROOT / "app-android/build/test-results/manual"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"android-ui-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')}.json"
    report_path.write_text(json.dumps({
        "result": "Passed",
        "serial": serial,
        "tests": test_count,
        "runner": RUNNER,
        "output": output.strip(),
    }, indent=2) + "\n")
    print(f"Passed {test_count} Android UI test(s) on {serial}")
    print(report_path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
