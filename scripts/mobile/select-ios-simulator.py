#!/usr/bin/env python3
"""Choose one available iOS Simulator for the rebuild convenience script."""

import argparse
import json
import subprocess
import sys


def available_devices():
    result = subprocess.run(
        ["xcrun", "simctl", "list", "devices", "available", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    devices = [device for group in data["devices"].values() for device in group]
    return sorted(devices, key=lambda device: (
        device["state"] != "Booted", device["name"], device["udid"]
    ))


def show_devices(devices):
    for index, device in enumerate(devices, start=1):
        print(
            f"  {index}. {device['name']} [{device['state']}] {device['udid']}",
            file=sys.stderr,
        )


def select_device(devices, simulator_id, running_only, stdin=sys.stdin):
    candidates = [
        device for device in devices
        if not running_only or device["state"] == "Booted"
    ]
    if simulator_id:
        match = next((device for device in devices if device["udid"] == simulator_id), None)
        if match is None:
            show_devices(devices)
            raise ValueError(f"Simulator {simulator_id} is unavailable.")
        if running_only and match["state"] != "Booted":
            raise ValueError(f"Simulator {simulator_id} is not booted.")
        return match

    if not candidates:
        show_devices(devices)
        raise ValueError("No eligible iOS simulators are available.")
    print("Choose an iOS simulator:", file=sys.stderr)
    show_devices(candidates)
    if not stdin.isatty():
        raise ValueError("Interactive selection requires a terminal; pass --simulator-id.")
    while True:
        print(f"Select 1-{len(candidates)}: ", end="", flush=True, file=sys.stderr)
        choice = stdin.readline().strip()
        if not choice:
            raise ValueError("Simulator selection was cancelled.")
        if choice.isdecimal() and 1 <= int(choice) <= len(candidates):
            return candidates[int(choice) - 1]
        print("Invalid selection.", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulator-id")
    parser.add_argument("--running-only", action="store_true")
    args = parser.parse_args()
    try:
        device = select_device(available_devices(), args.simulator_id, args.running_only)
    except (KeyError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError, OSError) as error:
        print(f"iOS simulator selection failed: {error}", file=sys.stderr)
        return 1
    print(f"{device['udid']}\t{device['state']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
