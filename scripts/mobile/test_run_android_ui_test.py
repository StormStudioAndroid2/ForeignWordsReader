"""Checks that the Android UI runner reports only executed tests as passed."""

import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).with_name("run-android-ui-test.py")
SPEC = importlib.util.spec_from_file_location("run_android_ui_test", SCRIPT)
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)


class PassedTestCountTest(unittest.TestCase):
    def test_positive_test_count_passes(self):
        self.assertEqual(RUNNER.passed_test_count("OK (1 test)\n"), 1)
        self.assertEqual(RUNNER.passed_test_count("OK (2 tests)\n"), 2)

    def test_zero_tests_fail(self):
        with self.assertRaisesRegex(RuntimeError, "ran no tests"):
            RUNNER.passed_test_count("OK (0 tests)\n")

    def test_failures_and_missing_success_fail(self):
        for output in ("OK (1 test)\nFAILURES!!!\n", "No tests found\n"):
            with self.subTest(output=output):
                with self.assertRaisesRegex(RuntimeError, "did not pass"):
                    RUNNER.passed_test_count(output)


if __name__ == "__main__":
    unittest.main()
