#!/usr/bin/env python3
"""Safety checks for the interactive iOS simulator convenience script."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/rebuild-ios-simulator.sh"
SELECTOR = ROOT / "scripts/mobile/select-ios-simulator.py"
FIRST = "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"
SECOND = "BBBBBBBB-BBBB-BBBB-BBBB-BBBBBBBBBBBB"


class TerminalInput(io.StringIO):
    def isatty(self):
        return True


class RebuildIosSimulatorTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.bin_dir = self.directory / "bin"
        self.bin_dir.mkdir()
        self.derived_data = self.directory / "derived-data"
        self.log = self.directory / "commands.log"
        self.devices = [
            {"name": "iPhone A", "udid": FIRST, "state": "Booted"},
            {"name": "iPhone B", "udid": SECOND, "state": "Booted"},
        ]
        self.env = os.environ.copy()
        for key in ("IOS_SIMULATOR_ID", "SIMULATOR_ID", "OPEN_SIMULATOR_UI"):
            self.env.pop(key, None)
        self.env.update({
            "PATH": f"{self.bin_dir}:{self.env['PATH']}",
            "DERIVED_DATA_PATH": str(self.derived_data),
            "FWR_TEST_LOG": str(self.log),
        })
        self.write_executable("xcrun", """#!/usr/bin/env python3
import os
import sys
args = sys.argv[1:]
if args == ['simctl', 'list', 'devices', 'available', '--json']:
    print(os.environ['FWR_TEST_DEVICES'])
else:
    with open(os.environ['FWR_TEST_LOG'], 'a') as log:
        log.write('xcrun ' + ' '.join(args) + '\\n')
""")
        self.write_executable("xcodebuild", """#!/usr/bin/env python3
import os
from pathlib import Path
import sys
with open(os.environ['FWR_TEST_LOG'], 'a') as log:
    log.write('xcodebuild ' + ' '.join(sys.argv[1:]) + '\\n')
binary = Path(os.environ['DERIVED_DATA_PATH']) / 'Build/Products/Debug-iphonesimulator/app-ios-swift.app/app-ios-swift'
binary.parent.mkdir(parents=True, exist_ok=True)
binary.write_bytes(b'built app')
""")

    def write_executable(self, name, contents):
        path = self.bin_dir / name
        path.write_text(contents)
        path.chmod(0o755)

    def run_script(self, *args):
        self.env["FWR_TEST_DEVICES"] = json.dumps({"devices": {"iOS": self.devices}})
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            cwd=ROOT,
            env=self.env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def commands(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def built_app(self):
        return self.derived_data / "Build/Products/Debug-iphonesimulator/app-ios-swift.app/app-ios-swift"

    def test_no_target_without_terminal_lists_devices_and_does_not_install(self):
        result = self.run_script()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(FIRST, result.stderr)
        self.assertIn(SECOND, result.stderr)
        self.assertIn("requires a terminal", result.stderr)
        self.assertEqual(self.commands(), [])

    def test_interactive_script_installs_on_selected_device(self):
        self.env["FWR_TEST_DEVICES"] = json.dumps({"devices": {"iOS": self.devices}})
        master, slave = pty.openpty()
        try:
            os.write(master, b"2\n")
            result = subprocess.run(
                ["bash", str(SCRIPT)],
                cwd=ROOT,
                env=self.env,
                stdin=slave,
                capture_output=True,
                text=True,
                timeout=10,
            )
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"simctl install {SECOND}", self.commands()[1])

    def test_argument_overrides_environment_and_targets_only_requested_device(self):
        self.env["IOS_SIMULATOR_ID"] = FIRST
        self.env["SIMULATOR_ID"] = FIRST
        result = self.run_script("--simulator-id", SECOND)
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands()
        self.assertEqual(len(commands), 3)
        self.assertIn(f"platform=iOS Simulator,id={SECOND}", commands[0])
        self.assertIn(f"simctl install {SECOND}", commands[1])
        self.assertIn(f"simctl launch --terminate-running-process {SECOND}", commands[2])

    def test_legacy_environment_variable_selects_device(self):
        self.env["SIMULATOR_ID"] = SECOND
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"simctl install {SECOND}", self.commands()[1])

    def test_install_running_uses_existing_bundle_without_build_or_launch(self):
        self.built_app().parent.mkdir(parents=True)
        self.built_app().write_bytes(b'existing app')
        result = self.run_script("--install-running", "--simulator-id", SECOND)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.commands()), 1)
        self.assertIn(f"simctl install {SECOND}", self.commands()[0])

    def test_install_running_rejects_shutdown_device(self):
        self.devices[1]["state"] = "Shutdown"
        self.built_app().parent.mkdir(parents=True)
        self.built_app().write_bytes(b'existing app')
        result = self.run_script("--install-running", "--simulator-id", SECOND)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("is not booted", result.stderr)
        self.assertEqual(self.commands(), [])

    def test_full_run_boots_selected_shutdown_device(self):
        self.devices[1]["state"] = "Shutdown"
        result = self.run_script("--simulator-id", SECOND)
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands()
        self.assertEqual(commands[0], f"xcrun simctl boot {SECOND}")
        self.assertEqual(commands[1], f"xcrun simctl bootstatus {SECOND} -b")
        self.assertIn(f"simctl install {SECOND}", commands[3])

    def test_interactive_selection_uses_chosen_index(self):
        spec = importlib.util.spec_from_file_location("select_ios_simulator", SELECTOR)
        selector = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selector)
        output = io.StringIO()
        with contextlib.redirect_stderr(output):
            device = selector.select_device(self.devices, None, False, TerminalInput("2\n"))
        self.assertEqual(device["udid"], SECOND)
        self.assertIn("1. iPhone A", output.getvalue())
        self.assertIn("2. iPhone B", output.getvalue())


if __name__ == "__main__":
    unittest.main()
